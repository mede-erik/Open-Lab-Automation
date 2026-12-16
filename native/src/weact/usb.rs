// Copyright (C) 2025-2026 Erik Medeossi
// This file is part of Open Lab Automation.
// Licensed under the GNU General Public License v3.0; see the LICENSE file.

//! The WeAct Logic Analyzer V2 over USB (feature `usb`, the pure Rust `nusb` crate: no libusb).
//!
//! The commands go out on endpoint 0x01 and the replies come back on 0x81. The samples are a
//! continuous stream on 0x82 after the START command; a reader thread keeps
//! [`STREAM_TRANSFERS`] transfers of [`STREAM_CHUNK`] bytes in flight (with one at a time the
//! device FIFO overflows at high sample rates) and feeds the [`Engine`](super::Engine).

use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::{Arc, Mutex, MutexGuard};
use std::thread::JoinHandle;
use std::time::{Duration, Instant};

use nusb::transfer::{Buffer, Bulk, In, Out, TransferError};
use nusb::{Device, Endpoint, Interface, MaybeFuture};

use super::engine::{Engine, EngineConfig, State};
use super::protocol::{self, UsbSpeed, Width};
use crate::error::{Error, Result};

/// Timeout of a command and of its reply, and of the silence of the stream.
const TIMEOUT: Duration = Duration::from_millis(500);
/// Transfers in flight on the stream endpoint.
pub const STREAM_TRANSFERS: usize = 32;
/// Bytes of a stream transfer.
pub const STREAM_CHUNK: usize = 256 * 1024;
/// Silence that ends the discard of the old samples before a capture.
const STALE_SILENCE: Duration = Duration::from_millis(30);
/// Most transfers (16 packets each) the discard reads: a device that keeps streaming is not
/// drained for ever.
const STALE_MAX_TRANSFERS: usize = 256;

fn io_err(e: impl std::fmt::Display) -> Error {
    Error::Io(std::io::Error::other(e.to_string()))
}

fn lock<T>(m: &Mutex<T>) -> MutexGuard<'_, T> {
    m.lock().unwrap_or_else(|e| e.into_inner())
}

/// The command endpoints.
struct Control {
    out: Endpoint<Bulk, Out>,
    inp: Endpoint<Bulk, In>,
}

impl Control {
    /// Read and drop the replies still waiting on the reply endpoint.
    fn drain(&mut self) {
        for _ in 0..16 {
            let buf = self.inp.allocate(self.in_len());
            let done = self.inp.transfer_blocking(buf, Duration::from_millis(2));
            if done.status.is_err() || done.actual_len == 0 {
                break;
            }
        }
    }

    fn in_len(&self) -> usize {
        let mps = self.inp.max_packet_size().max(1);
        protocol::PACKET_IN.div_ceil(mps) * mps
    }

    fn send(&mut self, cmd: u8, payload: &[u8]) -> Result<()> {
        let packet = protocol::encode_command(cmd, payload)?;
        let done = self.out.transfer_blocking(Buffer::from(&packet[..]), TIMEOUT);
        match done.status {
            Ok(()) => Ok(()),
            Err(TransferError::Cancelled) => Err(Error::Timeout),
            Err(e) => Err(io_err(e)),
        }
    }

    /// Send a command and return the payload of its reply.
    fn exchange(&mut self, cmd: u8, payload: &[u8]) -> Result<Vec<u8>> {
        self.send(cmd, payload)?;
        let buf = self.inp.allocate(self.in_len());
        let done = self.inp.transfer_blocking(buf, TIMEOUT);
        match done.status {
            Ok(()) => protocol::parse_reply(cmd, &done.buffer[..done.actual_len]),
            Err(TransferError::Cancelled) => Err(Error::Timeout),
            Err(e) => Err(io_err(e)),
        }
    }
}

/// What the device is.
#[derive(Clone, Debug)]
pub struct Info {
    /// USB serial number.
    pub serial: String,
    /// Firmware version byte of the reply to command 0xAC.
    pub firmware: u8,
    /// Hardware version byte of the reply to command 0xAC (0 if the device sends none).
    pub hardware: u8,
    /// USB 2 or USB 3 link.
    pub speed: UsbSpeed,
}

/// What to start.
#[derive(Clone, Copy, Debug)]
pub struct StartConfig {
    /// The record, the trigger and the channels; the width is the one of the wire.
    pub engine: EngineConfig,
    /// Index in the rate table of the USB speed and width.
    pub rate_index: u8,
    /// Input threshold in volts at the pin, if it is to be set before the capture.
    pub threshold: Option<f64>,
    /// After this time without a trigger the capture starts anyway.
    pub trigger_timeout: Option<Duration>,
}

struct Capture {
    engine: Arc<Mutex<Engine>>,
    stop: Arc<AtomicBool>,
    thread: Option<JoinHandle<()>>,
    stopped: bool,
}

/// An open WeAct Logic Analyzer V2.
pub struct WeactDevice {
    _device: Device,
    interface: Interface,
    control: Arc<Mutex<Control>>,
    info: Info,
    capture: Option<Capture>,
}

impl WeactDevice {
    /// The serial numbers of the Logic Analyzers V2 on the bus.
    pub fn list() -> Result<Vec<String>> {
        let devices = nusb::list_devices().wait().map_err(io_err)?;
        Ok(devices.filter(is_v2).map(|d| d.serial_number().unwrap_or("").to_string()).collect())
    }

    /// Open the device with this serial number (case does not matter), or the first one.
    pub fn open(serial: Option<&str>) -> Result<WeactDevice> {
        let devices = nusb::list_devices().wait().map_err(io_err)?;
        let found = devices.filter(is_v2).find(|d| {
            serial.is_none_or(|s| d.serial_number().is_some_and(|x| x.eq_ignore_ascii_case(s)))
        });
        let Some(found) = found else {
            let what = serial.map_or(String::new(), |s| format!(" with serial number {s}"));
            return Err(Error::Connect(format!(
                "no WeAct Logic Analyzer V2{what} (USB {:04X}:{:04X}); is it connected and \
                 are the permissions of the USB device right?",
                protocol::VENDOR_ID,
                protocol::PRODUCT_ID
            )));
        };
        let speed = if found.usb_version() >= 0x0300 { UsbSpeed::Usb3 } else { UsbSpeed::Usb2 };
        let serial = found.serial_number().unwrap_or("").to_string();
        let device = found
            .open()
            .wait()
            .map_err(|e| Error::Connect(format!("cannot open the USB device: {e}")))?;
        let interface = device
            .detach_and_claim_interface(0)
            .wait()
            .map_err(|e| Error::Connect(format!("cannot claim the USB interface: {e}")))?;
        let out = interface.endpoint::<Bulk, Out>(protocol::EP_CMD_OUT).map_err(io_err)?;
        let inp = interface.endpoint::<Bulk, In>(protocol::EP_CMD_IN).map_err(io_err)?;
        let mut control = Control { out, inp };
        control.drain();
        let version = control.exchange(protocol::CMD_GET_VERSION, &[])?;
        let info = Info {
            serial,
            firmware: version.first().copied().unwrap_or(0),
            hardware: version.get(1).copied().unwrap_or(0),
            speed,
        };
        Ok(WeactDevice {
            _device: device,
            interface,
            control: Arc::new(Mutex::new(control)),
            info,
            capture: None,
        })
    }

    /// What the device is.
    pub fn info(&self) -> &Info {
        &self.info
    }

    /// The sample rates of the link and the width.
    pub fn rates(&self, width: Width) -> &'static [f64] {
        protocol::rates(self.info.speed, width)
    }

    /// Start a capture; one that is running is stopped first.
    pub fn start(&mut self, cfg: StartConfig) -> Result<()> {
        self.stop()?;
        let engine = Engine::new(cfg.engine)?;
        {
            let mut control = lock(&self.control);
            control.drain();
            control.send(protocol::CMD_STOP_LOGIC, &[])?;
            if let Some(volts) = cfg.threshold {
                control.exchange(
                    protocol::CMD_SET_LOGIC_LEVEL,
                    &protocol::threshold_payload(volts)?,
                )?;
            }
            control.exchange(
                protocol::CMD_SET_LOGIC_PARAMS,
                &[cfg.engine.width.code(), cfg.rate_index, 0],
            )?;
        }
        let mut stream =
            self.interface.endpoint::<Bulk, In>(protocol::EP_DATA_IN).map_err(io_err)?;
        discard_stale(&mut stream);
        // the transfers are queued before START so that no sample is missed
        let chunk = STREAM_CHUNK.div_ceil(stream.max_packet_size().max(1))
            * stream.max_packet_size().max(1);
        for _ in 0..STREAM_TRANSFERS {
            let buf = stream.allocate(chunk);
            stream.submit(buf);
        }
        lock(&self.control).send(protocol::CMD_START_LOGIC, &[])?;

        let engine = Arc::new(Mutex::new(engine));
        let stop = Arc::new(AtomicBool::new(false));
        let thread = {
            let (engine, stop, control) = (engine.clone(), stop.clone(), self.control.clone());
            std::thread::Builder::new()
                .name("weact-stream".into())
                .spawn(move || reader(stream, engine, stop, control, cfg.trigger_timeout))
                .map_err(io_err)?
        };
        self.capture = Some(Capture { engine, stop, thread: Some(thread), stopped: false });
        Ok(())
    }

    /// The state of the capture; a capture that was stopped before it was complete is idle.
    pub fn state(&self) -> State {
        match &self.capture {
            None => State::Idle,
            Some(c) => {
                let state = lock(&c.engine).state();
                if c.stopped && state != State::Done && state != State::Failed {
                    State::Idle
                } else {
                    state
                }
            }
        }
    }

    /// The error that ended the capture, if any.
    pub fn error(&self) -> Option<String> {
        self.capture.as_ref().and_then(|c| lock(&c.engine).error().map(str::to_string))
    }

    /// The words of the record, two bytes per sample (low byte first); empty before a capture.
    pub fn record_bytes(&self) -> Vec<u8> {
        self.capture.as_ref().map_or_else(Vec::new, |c| lock(&c.engine).record_bytes())
    }

    /// Stop the stream (the record stays readable).
    pub fn stop(&mut self) -> Result<()> {
        let Some(c) = self.capture.as_mut() else {
            return Ok(());
        };
        if c.stopped {
            return Ok(());
        }
        c.stop.store(true, Ordering::SeqCst);
        if let Some(t) = c.thread.take() {
            let _ = t.join();
        }
        c.stopped = true;
        lock(&self.control).send(protocol::CMD_STOP_LOGIC, &[])
    }
}

impl Drop for WeactDevice {
    fn drop(&mut self) {
        let _ = self.stop();
    }
}

/// Read and drop what the device still holds on the stream endpoint after the previous capture
/// (measured: one burst of 16 kB, 8192 16-bit samples, that otherwise opens the next record with
/// samples of the old rate). It is read before START, while the device is stopped, so no valid
/// sample is lost; it ends at the first 30 ms of silence.
fn discard_stale(stream: &mut Endpoint<Bulk, In>) {
    let chunk = stream.max_packet_size().max(1) * 16;
    let buf = stream.allocate(chunk);
    stream.submit(buf);
    for _ in 0..STALE_MAX_TRANSFERS {
        match stream.wait_next_complete(STALE_SILENCE) {
            Some(done) if done.status.is_ok() && done.actual_len > 0 => stream.submit(done.buffer),
            Some(_) => return,
            None => break,
        }
    }
    stream.cancel_all();
    for _ in 0..100 {
        if stream.pending() == 0 {
            break;
        }
        let _ = stream.wait_next_complete(Duration::from_millis(50));
    }
}

fn is_v2(d: &nusb::DeviceInfo) -> bool {
    d.vendor_id() == protocol::VENDOR_ID
        && d.product_id() == protocol::PRODUCT_ID
        && d.serial_number()
            .is_some_and(|s| s.to_ascii_lowercase().starts_with(protocol::SERIAL_PREFIX_V2))
}

/// The reader thread: takes the completed transfers, feeds the engine, queues the next one.
fn reader(
    mut stream: Endpoint<Bulk, In>,
    engine: Arc<Mutex<Engine>>,
    stop: Arc<AtomicBool>,
    control: Arc<Mutex<Control>>,
    trigger_timeout: Option<Duration>,
) {
    let started = Instant::now();
    let mut last_data = started;
    let mut ended_by_itself = false;
    while !stop.load(Ordering::Relaxed) {
        match stream.wait_next_complete(Duration::from_millis(50)) {
            None => {
                if last_data.elapsed() > TIMEOUT {
                    lock(&engine).fail(format!(
                        "no data from the instrument for {} ms",
                        TIMEOUT.as_millis()
                    ));
                    ended_by_itself = true;
                    break;
                }
            }
            Some(done) => {
                if let Err(e) = done.status {
                    lock(&engine).fail(format!("USB stream error: {e}"));
                    ended_by_itself = true;
                    break;
                }
                last_data = Instant::now();
                let state = {
                    let mut e = lock(&engine);
                    if trigger_timeout.is_some_and(|t| started.elapsed() >= t) {
                        e.force_trigger();
                    }
                    e.feed(&done.buffer[..done.actual_len])
                };
                if matches!(state, State::Done | State::Failed) {
                    ended_by_itself = true;
                    break;
                }
                stream.submit(done.buffer);
            }
        }
    }
    stream.cancel_all();
    for _ in 0..100 {
        if stream.pending() == 0 {
            break;
        }
        let _ = stream.wait_next_complete(Duration::from_millis(50));
    }
    if ended_by_itself {
        let _ = lock(&control).send(protocol::CMD_STOP_LOGIC, &[]);
    }
}
