// Copyright (C) 2025-2026 Erik Medeossi
// This file is part of Open Lab Automation.
// Licensed under the GNU General Public License v3.0; see the LICENSE file.

//! Framing, sample rates and threshold of the WeAct Logic Analyzer V2 (see the module `weact`).

use crate::error::{Error, Result};

/// USB vendor id of the device.
pub const VENDOR_ID: u16 = 0x1a86;
/// USB product id of the device.
pub const PRODUCT_ID: u16 = 0x5537;
/// The serial number of a Logic Analyzer V2 starts with this text (lower case).
pub const SERIAL_PREFIX_V2: &str = "b5";

/// Command endpoint (host to device), 64-byte packets.
pub const EP_CMD_OUT: u8 = 0x01;
/// Reply endpoint (device to host), 32-byte packets.
pub const EP_CMD_IN: u8 = 0x81;
/// Logic sample stream (device to host).
pub const EP_DATA_IN: u8 = 0x82;

/// Size of a command packet.
pub const PACKET_OUT: usize = 64;
/// Size of a reply packet.
pub const PACKET_IN: usize = 32;
/// Largest payload of a command.
pub const MAX_PAYLOAD: usize = PACKET_OUT - 2;

/// Set the logic parameters: `[width, rate index, key stop]`.
pub const CMD_SET_LOGIC_PARAMS: u8 = 0xA0;
/// Set the input level: `[high byte, low byte]`.
pub const CMD_SET_LOGIC_LEVEL: u8 = 0xA1;
/// Start the sample stream.
pub const CMD_START_LOGIC: u8 = 0xA2;
/// Stop the sample stream.
pub const CMD_STOP_LOGIC: u8 = 0xA3;
/// Read the logic parameters.
pub const CMD_GET_LOGIC_PARAMS: u8 = 0xA4;
/// Read the versions: `[firmware, hardware]`.
pub const CMD_GET_VERSION: u8 = 0xAC;

/// Number of samples of the widest word.
pub const CHANNELS: usize = 16;

/// Speed of the USB link; the rate tables depend on it.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum UsbSpeed {
    /// USB 2.0 (high speed or lower).
    Usb2,
    /// USB 3.0 or faster.
    Usb3,
}

/// Width of a sample on the wire: channels 1 to 8 (one byte) or 1 to 16 (two bytes).
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Width {
    /// 8 bit, one byte per sample.
    Bits8,
    /// 16 bit, two bytes per sample (low byte first, unverified).
    Bits16,
}

impl Width {
    /// The value sent in the `SET_LOGIC_PARAMS` command.
    pub fn code(self) -> u8 {
        match self {
            Width::Bits8 => 0x08,
            Width::Bits16 => 0x10,
        }
    }

    /// Bytes per sample.
    pub fn bytes(self) -> usize {
        match self {
            Width::Bits8 => 1,
            Width::Bits16 => 2,
        }
    }

    /// The narrowest width that holds every channel of `mask` (bit 0 = channel 1).
    pub fn for_mask(mask: u16) -> Width {
        if mask & 0xFF00 == 0 {
            Width::Bits8
        } else {
            Width::Bits16
        }
    }
}

const RATES_USB3: [f64; 25] = [
    200.0e6, 187.5e6, 175.0e6, 162.5e6, 156.25e6, 150.0e6, 137.5e6, 125.0e6, 112.5e6, 100.0e6,
    93.75e6, 87.5e6, 81.25e6, 78.125e6, 75.0e6, 68.75e6, 50.0e6, 40.0e6, 30.0e6, 20.0e6, 16.0e6,
    12.0e6, 8.0e6, 6.0e6, 4.0e6,
];
const RATES_USB2_16: [f64; 6] = [20.0e6, 16.0e6, 12.0e6, 8.0e6, 6.0e6, 4.0e6];
const RATES_USB2_8: [f64; 8] = [40.0e6, 30.0e6, 20.0e6, 16.0e6, 12.0e6, 8.0e6, 6.0e6, 4.0e6];

/// The sample rates (Hz, highest first) the device has for this USB speed and width; the position
/// in the table is the index sent to the device.
pub fn rates(speed: UsbSpeed, width: Width) -> &'static [f64] {
    match (speed, width) {
        (UsbSpeed::Usb3, _) => &RATES_USB3,
        (UsbSpeed::Usb2, Width::Bits16) => &RATES_USB2_16,
        (UsbSpeed::Usb2, Width::Bits8) => &RATES_USB2_8,
    }
}

/// A command packet: `[cmd, len, payload...]` padded with zeros to 64 bytes.
pub fn encode_command(cmd: u8, payload: &[u8]) -> Result<[u8; PACKET_OUT]> {
    if payload.len() > MAX_PAYLOAD {
        return Err(Error::InvalidArgument(format!(
            "command payload of {} bytes (the limit is {MAX_PAYLOAD})",
            payload.len()
        )));
    }
    let mut packet = [0u8; PACKET_OUT];
    packet[0] = cmd;
    packet[1] = payload.len() as u8;
    packet[2..2 + payload.len()].copy_from_slice(payload);
    Ok(packet)
}

/// The payload of the reply to `cmd`: `[cmd | 0x10, len, status, payload...]`, where `len` counts
/// the status byte and the payload. A length of 0 is a reply with no status and no payload.
pub fn parse_reply(cmd: u8, reply: &[u8]) -> Result<Vec<u8>> {
    if reply.len() < 2 {
        return Err(Error::Protocol(format!("reply of {} bytes", reply.len())));
    }
    let expected = cmd | 0x10;
    if reply[0] != expected {
        return Err(Error::Protocol(format!(
            "reply {:#04x} to command {cmd:#04x} (expected {expected:#04x})",
            reply[0]
        )));
    }
    let len = reply[1] as usize;
    if len == 0 {
        return Ok(Vec::new());
    }
    if reply.len() < 2 + len {
        return Err(Error::Protocol(format!(
            "reply of {} bytes is shorter than its length field ({len})",
            reply.len()
        )));
    }
    if reply[2] != 0 {
        return Err(Error::Protocol(format!(
            "the device answered command {cmd:#04x} with status {:#04x}",
            reply[2]
        )));
    }
    Ok(reply[3..2 + len].to_vec())
}

/// Lowest and highest input threshold (V at the pin) the device accepts.
pub const THRESHOLD_MIN: f64 = 0.60;
/// Highest input threshold (V at the pin).
pub const THRESHOLD_MAX: f64 = 1.50;

/// The two bytes of the `SET_LOGIC_LEVEL` command for a threshold in volts at the pin (0.60 to
/// 1.50 V): the level of the input stage is `1.0 + (threshold - 0.6) * 2.3 / 0.9` volts, sent in
/// tenths of a volt with bit 15 set, high byte first.
pub fn threshold_payload(volts: f64) -> Result<[u8; 2]> {
    if !volts.is_finite() || !(THRESHOLD_MIN - 1e-9..=THRESHOLD_MAX + 1e-9).contains(&volts) {
        return Err(Error::InvalidArgument(format!(
            "threshold {volts} V is outside {THRESHOLD_MIN} to {THRESHOLD_MAX} V"
        )));
    }
    let level = 1.0 + (volts - 0.6) * (3.3 - 1.0) / (1.5 - 0.6);
    let code = (level * 10.0).round() as u16;
    let value = code | 0x8000;
    Ok([(value >> 8) as u8, (value & 0xFF) as u8])
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn command_is_padded_to_64_bytes() {
        let p = encode_command(CMD_SET_LOGIC_PARAMS, &[0x10, 3, 0]).unwrap();
        assert_eq!(&p[..5], &[0xA0, 3, 0x10, 3, 0]);
        assert!(p[5..].iter().all(|&b| b == 0));
        assert!(encode_command(0xA0, &[0; 63]).is_err());
    }

    #[test]
    fn reply_status_and_payload() {
        assert_eq!(parse_reply(0xAC, &[0xBC, 3, 0, 2, 1]).unwrap(), vec![2, 1]);
        assert_eq!(parse_reply(0xA1, &[0xB1, 0]).unwrap(), Vec::<u8>::new());
        assert!(parse_reply(0xA1, &[0xB1, 1, 5]).is_err()); // status not 0
        assert!(parse_reply(0xA1, &[0xB2, 1, 0]).is_err()); // wrong command
        assert!(parse_reply(0xAC, &[0xBC, 9, 0, 1]).is_err()); // truncated
        assert!(parse_reply(0xAC, &[0xBC]).is_err());
    }

    #[test]
    fn rate_tables_have_the_documented_sizes() {
        assert_eq!(rates(UsbSpeed::Usb3, Width::Bits16).len(), 25);
        assert_eq!(rates(UsbSpeed::Usb3, Width::Bits8).len(), 25);
        assert_eq!(rates(UsbSpeed::Usb2, Width::Bits16), &[20e6, 16e6, 12e6, 8e6, 6e6, 4e6]);
        assert_eq!(rates(UsbSpeed::Usb2, Width::Bits8)[0], 40e6);
    }

    #[test]
    fn threshold_codes() {
        assert_eq!(threshold_payload(0.60).unwrap(), [0x80, 10]);
        assert_eq!(threshold_payload(1.50).unwrap(), [0x80, 33]);
        // 1.0 V at the pin: level 1.0 + 0.4 * 2.3 / 0.9 = 2.022 V -> code 20
        assert_eq!(threshold_payload(1.00).unwrap(), [0x80, 20]);
        assert!(threshold_payload(0.5).is_err());
        assert!(threshold_payload(1.6).is_err());
    }

    #[test]
    fn width_follows_the_highest_channel() {
        assert_eq!(Width::for_mask(0x00FF), Width::Bits8);
        assert_eq!(Width::for_mask(0x0100), Width::Bits16);
        assert_eq!(Width::Bits16.code(), 0x10);
        assert_eq!(Width::Bits8.bytes(), 1);
    }
}
