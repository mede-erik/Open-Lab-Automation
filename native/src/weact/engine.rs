// Copyright (C) 2025-2026 Erik Medeossi
// This file is part of Open Lab Automation.
// Licensed under the GNU General Public License v3.0; see the LICENSE file.

//! The capture engine: from the byte stream of the device to one record of 16-bit words, with the
//! software trigger and the pre-trigger samples. No USB here: the engine is fed with chunks of
//! bytes (any size), which is how it is tested and how the reader thread uses it.
//!
//! A record is `record_len` samples; the trigger sample is at position `pre_trigger`. With no
//! trigger condition the record is simply the first `record_len` samples. The trigger is not
//! looked at before `pre_trigger` samples have been seen (the pre-trigger part is "prefilled", as
//! on the Digilent devices). Bit 0 of a word is channel 1.

use super::protocol::Width;
use crate::error::{Error, Result};

/// State of a capture.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum State {
    /// No capture started.
    Idle,
    /// Waiting for the trigger.
    Armed,
    /// The trigger was found; the rest of the record is being filled.
    Triggered,
    /// The record is complete.
    Done,
    /// The capture stopped on an error (see [`Engine::error`]).
    Failed,
}

/// Trigger conditions as masks of channels (bit 0 = channel 1); the conditions of the channels
/// are combined with AND. All the masks zero means "no trigger".
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub struct Trigger {
    /// Channels that must be high at the trigger sample.
    pub high: u16,
    /// Channels that must be low at the trigger sample.
    pub low: u16,
    /// Channels that must have a rising edge at the trigger sample.
    pub rising: u16,
    /// Channels that must have a falling edge at the trigger sample.
    pub falling: u16,
    /// Channels that must have any edge at the trigger sample.
    pub either: u16,
}

impl Trigger {
    /// True if no channel is in the trigger.
    pub fn is_empty(&self) -> bool {
        self.mask() == 0
    }

    /// Every channel the trigger uses.
    pub fn mask(&self) -> u16 {
        self.high | self.low | self.rising | self.falling | self.either
    }

    /// True if the sample `s` (after `p`) satisfies every condition.
    #[inline(always)]
    pub fn matches(&self, p: u16, s: u16) -> bool {
        (s & self.high) == self.high
            && (!s & self.low) == self.low
            && (!p & s & self.rising) == self.rising
            && (p & !s & self.falling) == self.falling
            && ((p ^ s) & self.either) == self.either
    }
}

/// What to capture.
#[derive(Clone, Copy, Debug)]
pub struct EngineConfig {
    /// Width of the samples on the wire.
    pub width: Width,
    /// Samples of the record (the pre-trigger samples included).
    pub record_len: usize,
    /// Samples of the record before the trigger sample.
    pub pre_trigger: usize,
    /// The trigger.
    pub trigger: Trigger,
    /// Channels kept in the words (bit 0 = channel 1); the other bits are 0.
    pub channel_mask: u16,
}

/// Most samples of one record (200 million: 400 MB of words).
pub const MAX_RECORD: usize = 200_000_000;

/// The capture engine.
pub struct Engine {
    cfg: EngineConfig,
    state: State,
    record: Vec<u16>,
    ring: Vec<u16>,
    ring_head: usize,
    seen: u64,
    prev: u16,
    have_prev: bool,
    carry: Option<u8>,
    force: bool,
    scratch: Vec<u16>,
    discarded: u64,
    error: Option<String>,
}

impl Engine {
    /// A new engine in the state [`State::Armed`].
    pub fn new(cfg: EngineConfig) -> Result<Engine> {
        if cfg.record_len == 0 || cfg.record_len > MAX_RECORD {
            return Err(Error::InvalidArgument(format!(
                "record of {} samples (1 to {MAX_RECORD})",
                cfg.record_len
            )));
        }
        if cfg.channel_mask == 0 {
            return Err(Error::InvalidArgument("no channel enabled".into()));
        }
        if cfg.trigger.mask() & !cfg.channel_mask != 0 {
            return Err(Error::InvalidArgument("a trigger channel is not enabled".into()));
        }
        if cfg.pre_trigger >= cfg.record_len {
            return Err(Error::InvalidArgument(format!(
                "pre-trigger of {} samples in a record of {}",
                cfg.pre_trigger, cfg.record_len
            )));
        }
        let pre = if cfg.trigger.is_empty() { 0 } else { cfg.pre_trigger };
        Ok(Engine {
            cfg,
            state: State::Armed,
            record: Vec::with_capacity(cfg.record_len),
            ring: vec![0; pre],
            ring_head: 0,
            seen: 0,
            prev: 0,
            have_prev: false,
            carry: None,
            force: false,
            scratch: Vec::new(),
            discarded: 0,
            error: None,
        })
    }

    /// The state of the capture.
    pub fn state(&self) -> State {
        self.state
    }

    /// The configuration.
    pub fn config(&self) -> &EngineConfig {
        &self.cfg
    }

    /// The words stored so far (the whole record once the state is [`State::Done`]).
    pub fn record(&self) -> &[u16] {
        &self.record
    }

    /// The record as bytes, two per sample, low byte first.
    pub fn record_bytes(&self) -> Vec<u8> {
        let mut out = Vec::with_capacity(self.record.len() * 2);
        for w in &self.record {
            out.extend_from_slice(&w.to_le_bytes());
        }
        out
    }

    /// Samples read from the stream so far.
    pub fn samples_seen(&self) -> u64 {
        self.seen
    }

    /// Samples that arrived after the record was complete.
    pub fn discarded(&self) -> u64 {
        self.discarded
    }

    /// The error that stopped the capture, if any.
    pub fn error(&self) -> Option<&str> {
        self.error.as_deref()
    }

    /// Stop the capture with an error (a stream that went silent, a USB error).
    pub fn fail(&mut self, message: impl Into<String>) {
        if self.state != State::Done {
            self.state = State::Failed;
            self.error = Some(message.into());
        }
    }

    /// Start the capture at the next sample, trigger or not (the auto-trigger timeout); the
    /// pre-trigger samples must have been seen first.
    pub fn force_trigger(&mut self) {
        self.force = true;
    }

    /// Feed a chunk of the stream (any length); returns the state afterwards.
    pub fn feed(&mut self, data: &[u8]) -> State {
        if !matches!(self.state, State::Armed | State::Triggered) {
            self.discarded += (data.len() / self.cfg.width.bytes()) as u64;
            return self.state;
        }
        let mask = self.cfg.channel_mask;
        let mut scratch = std::mem::take(&mut self.scratch);
        scratch.clear();
        match self.cfg.width {
            Width::Bits8 => scratch.extend(data.iter().map(|&b| b as u16 & mask)),
            Width::Bits16 => {
                let mut rest = data;
                if let Some(low) = self.carry.take() {
                    if let Some((&high, tail)) = rest.split_first() {
                        scratch.push(u16::from_le_bytes([low, high]) & mask);
                        rest = tail;
                    } else {
                        self.carry = Some(low);
                    }
                }
                let pairs = rest.chunks_exact(2);
                if let [last] = pairs.remainder() {
                    self.carry = Some(*last);
                }
                scratch.extend(pairs.map(|p| u16::from_le_bytes([p[0], p[1]]) & mask));
            }
        }
        self.process(&scratch);
        self.scratch = scratch;
        self.state
    }

    fn process(&mut self, samples: &[u16]) {
        let mut samples = samples;
        if self.state == State::Armed {
            let Some(i) = self.find_trigger(samples) else {
                self.push_ring(samples);
                if let Some(&last) = samples.last() {
                    self.prev = last;
                    self.have_prev = true;
                }
                self.seen += samples.len() as u64;
                return;
            };
            // the record starts `pre` samples before the trigger sample: the last of the ring
            // (the samples before this chunk), then the samples of this chunk before index i
            let pre = self.ring.len();
            let in_chunk = i.min(pre);
            let from_ring = pre - in_chunk;
            self.record.clear();
            for k in 0..from_ring {
                self.record.push(self.ring[(self.ring_head + pre - from_ring + k) % pre]);
            }
            self.record.extend_from_slice(&samples[i - in_chunk..i]);
            self.seen += i as u64;
            self.state = State::Triggered;
            samples = &samples[i..];
        }
        // Triggered: store the rest of the record
        let room = self.cfg.record_len - self.record.len();
        let take = room.min(samples.len());
        self.record.extend_from_slice(&samples[..take]);
        self.seen += samples.len() as u64;
        self.discarded += (samples.len() - take) as u64;
        if self.record.len() == self.cfg.record_len {
            self.state = State::Done;
        }
    }

    /// Index in `samples` of the trigger sample, if there is one.
    fn find_trigger(&mut self, samples: &[u16]) -> Option<usize> {
        let pre = self.ring.len() as u64;
        let trigger = self.cfg.trigger;
        let mut prev = if self.have_prev { self.prev } else { samples.first().copied()? };
        // the first sample that may be the trigger one (the pre-trigger part must be complete)
        let first = pre.saturating_sub(self.seen).min(samples.len() as u64) as usize;
        if first > 0 {
            prev = samples[first - 1];
        }
        if trigger.is_empty() {
            // no trigger: the record starts at the first sample
            return if samples.is_empty() { None } else { Some(0) };
        }
        for (i, &s) in samples.iter().enumerate().skip(first) {
            if self.force || trigger.matches(prev, s) {
                self.force = false;
                return Some(i);
            }
            prev = s;
        }
        None
    }

    /// Keep the last `pre` samples seen.
    fn push_ring(&mut self, samples: &[u16]) {
        let pre = self.ring.len();
        if pre == 0 || samples.is_empty() {
            return;
        }
        let tail = if samples.len() > pre { &samples[samples.len() - pre..] } else { samples };
        let n1 = tail.len().min(pre - self.ring_head);
        self.ring[self.ring_head..self.ring_head + n1].copy_from_slice(&tail[..n1]);
        let n2 = tail.len() - n1;
        if n2 > 0 {
            self.ring[..n2].copy_from_slice(&tail[n1..]);
        }
        self.ring_head = (self.ring_head + tail.len()) % pre;
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn cfg16(record_len: usize, pre: usize, trigger: Trigger) -> EngineConfig {
        EngineConfig {
            width: Width::Bits16,
            record_len,
            pre_trigger: pre,
            trigger,
            channel_mask: 0xFFFF,
        }
    }

    fn bytes16(words: &[u16]) -> Vec<u8> {
        words.iter().flat_map(|w| w.to_le_bytes()).collect()
    }

    /// Feed `data` in chunks of `chunk` bytes.
    fn feed_chunks(e: &mut Engine, data: &[u8], chunk: usize) {
        for part in data.chunks(chunk) {
            e.feed(part);
        }
    }

    #[test]
    fn no_trigger_takes_the_first_samples_and_drops_the_rest() {
        let mut e = Engine::new(cfg16(5, 0, Trigger::default())).unwrap();
        e.feed(&bytes16(&[1, 2, 3]));
        assert_eq!(e.state(), State::Triggered);
        e.feed(&bytes16(&[4, 5, 6, 7]));
        assert_eq!(e.state(), State::Done);
        assert_eq!(e.record(), &[1, 2, 3, 4, 5]);
        assert_eq!(e.discarded(), 2);
        e.feed(&bytes16(&[9]));
        assert_eq!(e.record(), &[1, 2, 3, 4, 5]);
        assert_eq!(e.record_bytes(), bytes16(&[1, 2, 3, 4, 5]));
    }

    #[test]
    fn eight_bit_samples_are_widened() {
        let cfg = EngineConfig {
            width: Width::Bits8,
            record_len: 4,
            pre_trigger: 0,
            trigger: Trigger::default(),
            channel_mask: 0x00FF,
        };
        let mut e = Engine::new(cfg).unwrap();
        e.feed(&[0xAA, 0x01, 0xFF, 0x80]);
        assert_eq!(e.record(), &[0xAA, 0x01, 0xFF, 0x80]);
    }

    #[test]
    fn a_sample_split_between_two_chunks_is_joined() {
        let mut e = Engine::new(cfg16(3, 0, Trigger::default())).unwrap();
        let data = bytes16(&[0x1234, 0xABCD, 0x00FF]);
        feed_chunks(&mut e, &data, 1);
        assert_eq!(e.record(), &[0x1234, 0xABCD, 0x00FF]);
    }

    #[test]
    fn disabled_channels_read_zero() {
        let mut cfg = cfg16(2, 0, Trigger::default());
        cfg.channel_mask = 0x0005; // channels 1 and 3
        let mut e = Engine::new(cfg).unwrap();
        e.feed(&bytes16(&[0xFFFF, 0x0002]));
        assert_eq!(e.record(), &[0x0005, 0x0000]);
    }

    /// Low for `n` samples, then high.
    fn step(n: usize, total: usize) -> Vec<u16> {
        (0..total).map(|i| u16::from(i >= n)).collect()
    }

    #[test]
    fn rising_edge_with_pre_trigger_at_every_chunk_size() {
        let trigger = Trigger { rising: 1, ..Trigger::default() };
        let stream = step(100, 400);
        let data = bytes16(&stream);
        for chunk in [1usize, 2, 3, 7, 64, 199, 1000, 4096] {
            let mut e = Engine::new(cfg16(50, 20, trigger)).unwrap();
            feed_chunks(&mut e, &data, chunk);
            assert_eq!(e.state(), State::Done, "chunk {chunk}");
            // the edge (first high sample, stream index 100) is at position 20 of the record
            assert_eq!(e.record(), &stream[80..130], "chunk {chunk}");
            assert_eq!(e.record()[20], 1);
            assert_eq!(e.record()[19], 0);
        }
    }

    #[test]
    fn falling_either_and_levels() {
        let falling = Trigger { falling: 1, ..Trigger::default() };
        let stream: Vec<u16> = (0..200).map(|i| u16::from(i < 60)).collect();
        let mut e = Engine::new(cfg16(10, 5, falling)).unwrap();
        e.feed(&bytes16(&stream));
        assert_eq!(e.record(), &stream[55..65]);

        let either = Trigger { either: 1, ..Trigger::default() };
        let mut e = Engine::new(cfg16(10, 5, either)).unwrap();
        e.feed(&bytes16(&stream));
        assert_eq!(e.record(), &stream[55..65]);

        let high = Trigger { high: 1, ..Trigger::default() };
        let mut e = Engine::new(cfg16(4, 0, high)).unwrap();
        e.feed(&bytes16(&[0, 0, 1, 1, 0, 0]));
        assert_eq!(e.record(), &[1, 1, 0, 0]);

        let low = Trigger { low: 1, ..Trigger::default() };
        let mut e = Engine::new(cfg16(3, 0, low)).unwrap();
        e.feed(&bytes16(&[1, 1, 0, 1]));
        assert_eq!(e.record(), &[0, 1]);
        assert_eq!(e.state(), State::Triggered);
    }

    #[test]
    fn conditions_of_two_channels_are_anded() {
        // rising edge on channel 1 while channel 2 is high
        let trigger = Trigger { rising: 1, high: 2, ..Trigger::default() };
        let stream = [0u16, 1, 0, 2, 3, 2, 3, 2];
        let mut e = Engine::new(cfg16(2, 0, trigger)).unwrap();
        e.feed(&bytes16(&stream));
        // index 1 is a rising edge with channel 2 low, index 4 is the first with both
        assert_eq!(e.record(), &[3, 2]);
    }

    #[test]
    fn the_trigger_waits_for_the_pre_trigger_samples() {
        let trigger = Trigger { rising: 1, ..Trigger::default() };
        let stream = step(3, 100); // an edge after 3 samples, too early for 10 pre-trigger samples
        let mut e = Engine::new(cfg16(20, 10, trigger)).unwrap();
        e.feed(&bytes16(&stream));
        assert_eq!(e.state(), State::Armed);
    }

    #[test]
    fn forced_trigger_starts_after_the_prefill() {
        let trigger = Trigger { rising: 1, ..Trigger::default() };
        let mut e = Engine::new(cfg16(6, 2, trigger)).unwrap();
        e.force_trigger();
        e.feed(&bytes16(&[0, 0, 0, 0, 0, 0, 0, 0]));
        assert_eq!(e.state(), State::Done);
        assert_eq!(e.record().len(), 6);
    }

    #[test]
    fn invalid_configurations_are_refused() {
        assert!(Engine::new(cfg16(0, 0, Trigger::default())).is_err());
        assert!(Engine::new(cfg16(MAX_RECORD + 1, 0, Trigger::default())).is_err());
        assert!(Engine::new(cfg16(10, 10, Trigger::default())).is_err());
        let mut cfg = cfg16(10, 0, Trigger { rising: 0x100, ..Trigger::default() });
        cfg.channel_mask = 0x00FF;
        assert!(Engine::new(cfg).is_err());
        let mut cfg = cfg16(10, 0, Trigger::default());
        cfg.channel_mask = 0;
        assert!(Engine::new(cfg).is_err());
    }

    #[test]
    fn a_failed_capture_keeps_its_error() {
        let mut e = Engine::new(cfg16(10, 0, Trigger::default())).unwrap();
        e.fail("no data for 500 ms");
        assert_eq!(e.state(), State::Failed);
        assert_eq!(e.error(), Some("no data for 500 ms"));
        e.feed(&bytes16(&[1, 2]));
        assert_eq!(e.state(), State::Failed);
    }

    #[test]
    fn a_counter_arrives_without_a_jump() {
        // the test of the instrument, on synthetic data: no sample lost or doubled
        let n = 1_000_003;
        let stream: Vec<u16> = (0..n).map(|i| i as u16).collect();
        let mut e = Engine::new(cfg16(n, 0, Trigger::default())).unwrap();
        feed_chunks(&mut e, &bytes16(&stream), 262_139); // an odd chunk size
        assert_eq!(e.state(), State::Done);
        assert!(e.record().windows(2).all(|w| w[1] == w[0].wrapping_add(1)));
    }

    /// `cargo test --release -- --ignored --nocapture`: how fast the engine takes the stream
    /// (the instrument gives at most 400 MB/s).
    #[test]
    #[ignore]
    fn throughput() {
        let words = 8 * 1024 * 1024; // 16 MB chunks
        let chunk: Vec<u8> = (0..words as u32).flat_map(|i| (i as u16).to_le_bytes()).collect();
        for (name, trigger) in [
            ("no trigger", Trigger::default()),
            (
                "trigger that never fires",
                Trigger { rising: 0x8000, high: 0x4000, low: 0x4000, ..Trigger::default() },
            ),
        ] {
            let total = 64usize; // chunks: 1 GiB of data
            let mut e = Engine::new(cfg16(150_000_000, 1000, trigger)).unwrap();
            let start = std::time::Instant::now();
            for _ in 0..total {
                e.feed(&chunk);
            }
            let secs = start.elapsed().as_secs_f64();
            let mb = (total * chunk.len()) as f64 / 1e6;
            println!("{name}: {mb:.0} MB in {secs:.2} s = {:.0} MB/s", mb / secs);
        }
    }
}
