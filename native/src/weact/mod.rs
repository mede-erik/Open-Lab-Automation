// Copyright (C) 2025-2026 Erik Medeossi
// This file is part of Open Lab Automation.
// Licensed under the GNU General Public License v3.0; see the LICENSE file.

//! Capture core of the WeAct Studio Logic Analyzer V2 (16 channels, up to 200 MHz).
//!
//! The device streams its samples over USB (400 MB/s at 16 channels and 200 MHz), too much for a
//! Python loop, so the capture is done here:
//!
//! * [`protocol`]: the framing of the commands, the sample rate tables and the input threshold
//!   code. Plain Rust.
//! * [`engine`]: turns the byte stream into 16-bit words, runs the software trigger with the
//!   pre-trigger samples and fills the record. Plain Rust, no USB.
//! * `usb` (feature `usb`): opens the device and keeps 32 transfers of 256 kB in flight on the
//!   stream endpoint, feeding the engine from a reader thread.
//!
//! The protocol is the one of the open source host driver of the U3LogicAnalyzer software
//! (`libsigrok/src/hardware/wch-ch32h417-libusb`, GPL-3.0-or-later,
//! <https://github.com/WeActStudio/WeActStudio.U3LogicAnalyzer>), written down in
//! `Instruments_LIB/docs/WeAct/LogicAnalyzerV2/PROTOCOL.md`. The firmware is not public in that
//! folder, so the bit and byte order of the 16-bit stream and the clock of each rate index are
//! unverified until a test on the instrument.

pub mod engine;
pub mod protocol;
#[cfg(feature = "usb")]
pub mod usb;

pub use engine::{Engine, EngineConfig, State, Trigger};
pub use protocol::{UsbSpeed, Width};
