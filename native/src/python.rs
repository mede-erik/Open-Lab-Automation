// Copyright (C) 2025-2026 Erik Medeossi
// This file is part of Open Lab Automation.
// Licensed under the GNU General Public License v3.0; see the LICENSE file.

//! Python bindings (feature `python`). The GIL is released during every blocking call,
//! so a long acquisition never freezes the GUI or other measurement threads.

use std::sync::{Mutex, MutexGuard};
use std::time::Duration;

use pyo3::create_exception;
use pyo3::exceptions::PyException;
use pyo3::prelude::*;
use pyo3::types::{PyBytes, PyString};

use crate::combos::{self, Params, Resistor};
use crate::conn::{Connection, Parity, SerialSettings};
use crate::error::Error;
use crate::weact::protocol::{self, UsbSpeed, Width};
use crate::weact::usb::{StartConfig, WeactDevice};
use crate::weact::{Engine, EngineConfig, State, Trigger};

create_exception!(ola_native, TransportError, PyException);
create_exception!(ola_native, TransportTimeout, TransportError);
create_exception!(ola_native, TransportClosed, TransportError);

fn to_py(e: Error) -> PyErr {
    let msg = e.to_string();
    match e {
        Error::Timeout => TransportTimeout::new_err(msg),
        Error::Closed => TransportClosed::new_err(msg),
        _ => TransportError::new_err(msg),
    }
}

fn ms(v: u64) -> Duration {
    Duration::from_millis(v)
}

fn opt_ms(v: Option<u64>) -> Option<Duration> {
    v.map(ms)
}

/// `bytes`-like input that also accepts `str`.
fn to_bytes(obj: &Bound<'_, PyAny>) -> PyResult<Vec<u8>> {
    if let Ok(s) = obj.cast::<PyString>() {
        return Ok(s.to_str()?.as_bytes().to_vec());
    }
    obj.extract::<Vec<u8>>()
}

fn decode(bytes: Vec<u8>) -> String {
    String::from_utf8_lossy(&bytes).into_owned()
}

#[pyclass(name = "Connection", module = "ola_native")]
struct PyConnection {
    // Mutex: PyO3 requires `Sync`, and it serialises concurrent use of one
    // connection from several Python threads (the I/O itself runs without the GIL).
    inner: Mutex<Connection>,
}

impl PyConnection {
    fn new(inner: Connection) -> Self {
        PyConnection { inner: Mutex::new(inner) }
    }

    fn conn(&self) -> MutexGuard<'_, Connection> {
        self.inner.lock().unwrap_or_else(|p| p.into_inner())
    }
}

#[pymethods]
impl PyConnection {
    #[staticmethod]
    #[pyo3(signature = (host, port=5025, timeout_ms=5000, connect_timeout_ms=3000))]
    fn open_tcp(py: Python<'_>, host: String, port: u16, timeout_ms: u64, connect_timeout_ms: u64) -> PyResult<Self> {
        let inner = py
            .detach(move || Connection::open_tcp(&host, port, ms(connect_timeout_ms), ms(timeout_ms)))
            .map_err(to_py)?;
        Ok(PyConnection::new(inner))
    }

    #[staticmethod]
    #[pyo3(signature = (path, baud=115200, timeout_ms=5000, data_bits=8, parity="N", stop_bits=1))]
    fn open_serial(
        py: Python<'_>,
        path: String,
        baud: u32,
        timeout_ms: u64,
        data_bits: u8,
        parity: &str,
        stop_bits: u8,
    ) -> PyResult<Self> {
        let parity = match parity.to_ascii_uppercase().as_str() {
            "N" => Parity::None,
            "E" => Parity::Even,
            "O" => Parity::Odd,
            other => {
                return Err(to_py(Error::InvalidArgument(format!("parity must be N, E or O, got {other:?}"))))
            }
        };
        let settings = SerialSettings { baud, data_bits, parity, stop_bits };
        let inner = py
            .detach(move || Connection::open_serial(&path, &settings, ms(timeout_ms)))
            .map_err(to_py)?;
        Ok(PyConnection::new(inner))
    }

    #[getter]
    fn peer(&self) -> String {
        self.conn().peer().to_string()
    }

    #[getter]
    fn is_open(&self) -> bool {
        self.conn().is_open()
    }

    #[getter]
    fn timeout_ms(&self) -> u64 {
        self.conn().timeout().as_millis() as u64
    }

    #[setter]
    fn set_timeout_ms(&self, value: u64) {
        self.conn().set_timeout(ms(value));
    }

    fn set_terminators(&self, write_term: &Bound<'_, PyAny>, read_term: &Bound<'_, PyAny>) -> PyResult<()> {
        let (w, r) = (to_bytes(write_term)?, to_bytes(read_term)?);
        self.conn().set_terminators(&w, &r).map_err(to_py)
    }

    fn close(&self) {
        self.conn().close();
    }

    fn write(&self, py: Python<'_>, data: &Bound<'_, PyAny>) -> PyResult<()> {
        let data = to_bytes(data)?;
        py.detach(|| self.conn().write(&data)).map_err(to_py)
    }

    fn send(&self, py: Python<'_>, cmd: &Bound<'_, PyAny>) -> PyResult<()> {
        let cmd = to_bytes(cmd)?;
        py.detach(|| self.conn().send(&cmd)).map_err(to_py)
    }

    #[pyo3(signature = (cmd, timeout_ms=None))]
    fn query(&self, py: Python<'_>, cmd: &Bound<'_, PyAny>, timeout_ms: Option<u64>) -> PyResult<String> {
        let cmd = to_bytes(cmd)?;
        py.detach(|| self.conn().query(&cmd, opt_ms(timeout_ms))).map(decode).map_err(to_py)
    }

    #[pyo3(signature = (timeout_ms=None))]
    fn read_line(&self, py: Python<'_>, timeout_ms: Option<u64>) -> PyResult<String> {
        py.detach(|| self.conn().read_line(opt_ms(timeout_ms))).map(decode).map_err(to_py)
    }

    #[pyo3(signature = (term, timeout_ms=None))]
    fn read_until<'py>(
        &self,
        py: Python<'py>,
        term: &Bound<'py, PyAny>,
        timeout_ms: Option<u64>,
    ) -> PyResult<Bound<'py, PyBytes>> {
        let term = to_bytes(term)?;
        let out = py.detach(|| self.conn().read_until(&term, opt_ms(timeout_ms))).map_err(to_py)?;
        Ok(PyBytes::new(py, &out))
    }

    #[pyo3(signature = (n, timeout_ms=None))]
    fn read_exact<'py>(&self, py: Python<'py>, n: usize, timeout_ms: Option<u64>) -> PyResult<Bound<'py, PyBytes>> {
        let out = py.detach(|| self.conn().read_exact(n, opt_ms(timeout_ms))).map_err(to_py)?;
        Ok(PyBytes::new(py, &out))
    }

    #[pyo3(signature = (timeout_ms=None))]
    fn read_block<'py>(&self, py: Python<'py>, timeout_ms: Option<u64>) -> PyResult<Bound<'py, PyBytes>> {
        let out = py.detach(|| self.conn().read_block(opt_ms(timeout_ms))).map_err(to_py)?;
        Ok(PyBytes::new(py, &out))
    }

    fn flush_input(&self, py: Python<'_>) -> PyResult<()> {
        py.detach(|| self.conn().flush_input()).map_err(to_py)
    }

    fn __enter__(slf: PyRef<'_, Self>) -> PyRef<'_, Self> {
        slf
    }

    #[pyo3(signature = (*_args))]
    fn __exit__(&self, _args: &Bound<'_, pyo3::types::PyTuple>) {
        self.conn().close();
    }

    fn __repr__(&self) -> String {
        format!("<ola_native.Connection {} open={}>", self.conn().peer(), self.conn().is_open())
    }
}

/// `plan_combinations(ohms, watts, targets, vout, step, eps, ways, candidates, w_dev, w_change,
/// margin, vouts)`: the planned points as `(target, ohms, current, load, changes, tree)`, the tree as JSON
/// text (a number for a resistor, `["s", a, b]` series, `["p", a, b]` parallel). `ValueError` for
/// values that cannot be used. The GIL is released during the search.
#[pyfunction]
#[pyo3(signature = (ohms, watts, targets, vout, step, eps=0.01, ways=3, candidates=6, w_dev=10.0, w_change=1.0, margin=0.8, vouts=None))]
#[allow(clippy::too_many_arguments, clippy::type_complexity)]
fn plan_combinations(
    py: Python<'_>,
    ohms: Vec<f64>,
    watts: Vec<f64>,
    targets: Vec<f64>,
    vout: f64,
    step: f64,
    eps: f64,
    ways: usize,
    candidates: usize,
    w_dev: f64,
    w_change: f64,
    margin: f64,
    vouts: Option<Vec<f64>>,
) -> PyResult<Vec<(f64, f64, f64, f64, u32, String)>> {
    if ohms.len() != watts.len() {
        return Err(pyo3::exceptions::PyValueError::new_err("ohms and watts differ in length"));
    }
    let resistors: Vec<Resistor> =
        ohms.iter().zip(&watts).map(|(&o, &w)| Resistor { ohms: o, watts: w }).collect();
    let vouts = vouts.unwrap_or_default();
    let params = Params { vout, vouts, step, eps, ways, candidates, w_dev, w_change, margin };
    let points = py
        .detach(|| combos::plan(&resistors, &targets, &params))
        .map_err(pyo3::exceptions::PyValueError::new_err)?;
    Ok(points
        .into_iter()
        .map(|p| (p.target, p.ohms, p.current, p.load, p.changes, p.tree.to_json()))
        .collect())
}

fn state_name(state: State) -> &'static str {
    match state {
        State::Idle => "IDLE",
        State::Armed => "ARMED",
        State::Triggered => "TRIGGERED",
        State::Done => "DONE",
        State::Failed => "OVERRUN",
    }
}

fn width_of(bits: u8) -> PyResult<Width> {
    match bits {
        8 => Ok(Width::Bits8),
        16 => Ok(Width::Bits16),
        other => Err(to_py(Error::InvalidArgument(format!(
            "width must be 8 or 16 bits, got {other}"
        )))),
    }
}

/// `(high, low, rising, falling, either)` channel masks, bit 0 = channel 1.
type TriggerMasks = (u16, u16, u16, u16, u16);

fn trigger_of(m: TriggerMasks) -> Trigger {
    Trigger {
        high: m.0,
        low: m.1,
        rising: m.2,
        falling: m.3,
        either: m.4,
    }
}

/// `weact_rates(usb3, bits)`: the sample rates (Hz, highest first) of the WeAct Logic Analyzer
/// V2 for a USB 3 or USB 2 link and a width of 8 or 16 bits; the position is the rate index.
#[pyfunction]
fn weact_rates(usb3: bool, bits: u8) -> PyResult<Vec<f64>> {
    let speed = if usb3 { UsbSpeed::Usb3 } else { UsbSpeed::Usb2 };
    Ok(protocol::rates(speed, width_of(bits)?).to_vec())
}

/// `weact_threshold(volts)`: the two bytes of the input level command for a threshold at the pin.
#[pyfunction]
fn weact_threshold(volts: f64) -> PyResult<Vec<u8>> {
    protocol::threshold_payload(volts)
        .map(|p| p.to_vec())
        .map_err(to_py)
}

/// The capture engine of the WeAct logic analyzer on its own (no USB): it is fed with the bytes of
/// the stream, which is how it is tested.
#[pyclass(name = "WeactEngine", module = "ola_native")]
struct PyWeactEngine {
    inner: Mutex<Engine>,
}

#[pymethods]
impl PyWeactEngine {
    #[new]
    #[pyo3(signature = (bits, record_len, pre_trigger=0, trigger=(0, 0, 0, 0, 0), channel_mask=0xFFFF))]
    fn new(
        bits: u8,
        record_len: usize,
        pre_trigger: usize,
        trigger: TriggerMasks,
        channel_mask: u16,
    ) -> PyResult<Self> {
        let cfg = EngineConfig {
            width: width_of(bits)?,
            record_len,
            pre_trigger,
            trigger: trigger_of(trigger),
            channel_mask,
        };
        Ok(PyWeactEngine {
            inner: Mutex::new(Engine::new(cfg).map_err(to_py)?),
        })
    }

    fn feed(&self, py: Python<'_>, data: &[u8]) -> &'static str {
        let state = py.detach(|| {
            let mut e = self.inner.lock().unwrap_or_else(|p| p.into_inner());
            e.feed(data)
        });
        state_name(state)
    }

    fn state(&self) -> &'static str {
        state_name(self.inner.lock().unwrap_or_else(|p| p.into_inner()).state())
    }

    fn record<'py>(&self, py: Python<'py>) -> Bound<'py, PyBytes> {
        let e = self.inner.lock().unwrap_or_else(|p| p.into_inner());
        PyBytes::new(py, &e.record_bytes())
    }
}

/// An open WeAct Logic Analyzer V2 (USB). Every blocking call releases the GIL.
#[pyclass(name = "WeactDevice", module = "ola_native")]
struct PyWeactDevice {
    /// None after `close`: the USB interface is free even if Python still holds the object.
    inner: Mutex<Option<WeactDevice>>,
}

impl PyWeactDevice {
    fn slot(&self) -> MutexGuard<'_, Option<WeactDevice>> {
        self.inner.lock().unwrap_or_else(|p| p.into_inner())
    }

    fn with<R>(&self, f: impl FnOnce(&mut WeactDevice) -> R) -> PyResult<R> {
        self.slot().as_mut().map(f).ok_or_else(|| to_py(Error::Closed))
    }
}

#[pymethods]
impl PyWeactDevice {
    /// The serial numbers of the Logic Analyzers V2 on the USB bus.
    #[staticmethod]
    fn list(py: Python<'_>) -> PyResult<Vec<String>> {
        py.detach(WeactDevice::list).map_err(to_py)
    }

    /// Open the device with this serial number, or the first one found.
    #[staticmethod]
    #[pyo3(signature = (serial=None))]
    fn open(py: Python<'_>, serial: Option<String>) -> PyResult<Self> {
        let dev = py
            .detach(move || WeactDevice::open(serial.as_deref()))
            .map_err(to_py)?;
        Ok(PyWeactDevice {
            inner: Mutex::new(Some(dev)),
        })
    }

    /// `(serial, firmware, hardware, usb3)`.
    fn info(&self) -> PyResult<(String, u8, u8, bool)> {
        self.with(|d| {
            let i = d.info();
            (
                i.serial.clone(),
                i.firmware,
                i.hardware,
                i.speed == UsbSpeed::Usb3,
            )
        })
    }

    /// The sample rates of the link for a width of 8 or 16 bits.
    fn rates(&self, bits: u8) -> PyResult<Vec<f64>> {
        let width = width_of(bits)?;
        self.with(|d| d.rates(width).to_vec())
    }

    /// Start a capture. `trigger` is `(high, low, rising, falling, either)` as channel masks.
    #[pyo3(signature = (bits, rate_index, record_len, pre_trigger=0, trigger=(0, 0, 0, 0, 0), channel_mask=0xFFFF, threshold=None, trigger_timeout_s=None))]
    #[allow(clippy::too_many_arguments)]
    fn start(
        &self,
        py: Python<'_>,
        bits: u8,
        rate_index: u8,
        record_len: usize,
        pre_trigger: usize,
        trigger: TriggerMasks,
        channel_mask: u16,
        threshold: Option<f64>,
        trigger_timeout_s: Option<f64>,
    ) -> PyResult<()> {
        let cfg = StartConfig {
            engine: EngineConfig {
                width: width_of(bits)?,
                record_len,
                pre_trigger,
                trigger: trigger_of(trigger),
                channel_mask,
            },
            rate_index,
            threshold,
            trigger_timeout: trigger_timeout_s
                .filter(|s| *s > 0.0)
                .map(Duration::from_secs_f64),
        };
        py.detach(|| self.with(|d| d.start(cfg)))?.map_err(to_py)
    }

    /// IDLE, ARMED, TRIGGERED, DONE or OVERRUN (the stream stopped on an error: see `error`).
    fn state(&self) -> PyResult<&'static str> {
        self.with(|d| state_name(d.state()))
    }

    /// The error that ended the capture, or None.
    fn error(&self) -> PyResult<Option<String>> {
        self.with(|d| d.error())
    }

    /// The record: two bytes per sample, low byte first, bit 0 = channel 1.
    fn record<'py>(&self, py: Python<'py>) -> PyResult<Bound<'py, PyBytes>> {
        let bytes = py.detach(|| self.with(|d| d.record_bytes()))?;
        Ok(PyBytes::new(py, &bytes))
    }

    fn stop(&self, py: Python<'_>) -> PyResult<()> {
        py.detach(|| self.with(|d| d.stop()))?.map_err(to_py)
    }

    /// Stop a running capture and release the USB interface; a second call does nothing.
    fn close(&self, py: Python<'_>) {
        py.detach(|| drop(self.slot().take()));
    }
}

#[pymodule]
fn ola_native(m: &Bound<'_, PyModule>) -> PyResult<()> {
    m.add_class::<PyConnection>()?;
    m.add_class::<PyWeactDevice>()?;
    m.add_class::<PyWeactEngine>()?;
    m.add_function(wrap_pyfunction!(weact_rates, m)?)?;
    m.add_function(wrap_pyfunction!(weact_threshold, m)?)?;
    m.add_function(wrap_pyfunction!(plan_combinations, m)?)?;
    m.add("TransportError", m.py().get_type::<TransportError>())?;
    m.add("TransportTimeout", m.py().get_type::<TransportTimeout>())?;
    m.add("TransportClosed", m.py().get_type::<TransportClosed>())?;
    m.add("__version__", env!("CARGO_PKG_VERSION"))?;
    Ok(())
}
