# Copyright (C) 2025-2026 Erik Medeossi
# This file is part of Open Lab Automation.
# Licensed under the GNU General Public License v3.0; see the LICENSE file.

"""A simulated laboratory: the instruments of ``ola.sim_scpi``, wired to a circuit (no Qt).

``SimRack`` holds the instruments and opens them by address for ``ola.connection.ProjectConnector``
in place of the VISA link; ``add`` makes the device of a model of the library and the entry of the
instrument file. A *circuit* gives what the instruments read: ``Converter`` (a DC-DC converter
with a supply, a load or resistors, a datalogger, a voltmeter and an oscilloscope around it) and
``Network`` (a generator, a circuit with a transfer function and an oscilloscope). For the network
analyzers the circuit is one of ``ola.sim_vna``::

    rack = SimRack(library)
    supply = rack.add("PSU1", "PSU_Keysight_E36312A")
    daq = rack.add("DAQ1", "DL_Agilent_34970A")
    converter = Converter(vout_v=5.0, efficiency=0.9)
    converter.supply(supply.outputs[1])
    daq.sources[101] = converter.vin
    rack.write_inst(folder / "bench.inst")
    connector = ProjectConnector(library, lambda: folder / "bench.inst", opener=rack.opener)

The measurement then sends to these devices the same commands it sends to the real models.
"""

from __future__ import annotations

import cmath
import json
import math
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

from .inst_complete import complete_entry
from .sim import SimTransport
from .sim_scpi import (
    ChromaLoad,
    Datalogger,
    FunctionLoad,
    Generator,
    GwinstekScope,
    Load,
    Multimeter,
    Output,
    RigolScope,
    RohdeVna,
    Scope,
    ScopeChannel,
    ScpiDevice,
    SelectSupply,
    SiglentScope,
    SiglentVna,
    Signal,
    Supply,
    SwitchUnit,
)

AC_CORNER_HZ = 5.0  # of the AC coupling of an oscilloscope input

INSTRUMENT_TYPES = {
    "power_supplies_series": "power_supply",
    "electronic_loads_series": "electronic_load",
    "dataloggers_series": "datalogger",
    "switch_units_series": "switch_unit",
    "multimeters_series": "multimeter",
    "oscilloscopes_series": "oscilloscope",
    "function_generators_series": "function_generator",
    "network_analyzers_series": "network_analyzer",
}

# the model of the library -> how its simulated device is made
MODELS: Dict[str, Callable[..., ScpiDevice]] = {
    "PSU_Keysight_E36312A": SelectSupply,
    "PSU_Rohde_Schwarz_HMP4040": SelectSupply,
    "PSU_OWON_ODP3033": SelectSupply,
    "PSU_TDK_GEN80_19": Supply,
    "EL_Siglent_SDL1030X_E": FunctionLoad,
    "EL_Keysight_EL4913A": FunctionLoad,
    "EL_Chroma_6330A": ChromaLoad,
    "DL_Agilent_34970A": Datalogger,
    "DL_Keysight_34972A": Datalogger,
    "DL_Keysight_DAQ970A": Datalogger,
    "MTR_Agilent_34401A": Multimeter,
    "DL_Agilent_3499A": SwitchUnit,
    "OSC_Siglent_SDS824X_HD": SiglentScope,
    "OSC_GWInstek_GDS1104B": GwinstekScope,
    "OSC_Rigol_DHO804": RigolScope,
    "FGEN_Rigol_DG1062Z": Generator,
    "FGEN_Agilent_33120A": Generator,
    "VNA_Siglent_SNA5004A": SiglentVna,
    "VNA_RS_ZVL6": RohdeVna,
}
OPTIONS: Dict[str, Dict[str, Any]] = {
    "PSU_Rohde_Schwarz_HMP4040": {"channels": 4},
    "PSU_OWON_ODP3033": {"together": True},
    "EL_Keysight_EL4913A": {"pulses": False},
    "FGEN_Agilent_33120A": {"channels": 1, "switch": False},
}


class SimRack:
    """The simulated instruments of a project, by address (see the module docstring)."""

    def __init__(self, library: Any, catalog: Any = None):
        """``catalog`` (``frontend.core.LoadInstruments``) completes the entries of the instrument
        file with the channels of the model, as the program does."""
        self.library, self.catalog = library, catalog
        self.devices: Dict[str, ScpiDevice] = {}  # by instance name
        self.entries: List[Dict[str, Any]] = []  # of the instrument file
        self._by_address: Dict[str, ScpiDevice] = {}
        self.opened: List[str] = []

    def add(self, name: str, model_id: str, **options: Any) -> Any:
        """Put the instrument ``name`` of the model ``model_id`` in the rack and return its device
        (``options`` go to the device: noise, the circuit of a network analyzer...)."""
        ref = self.library.find_model(model_id)
        if ref is None or model_id not in MODELS:
            raise ValueError(f"no simulated device for the model {model_id!r}")
        number = len(self.entries) + 1
        maker, model = ref.model.get("manufacturer", "?"), ref.model.get("model", model_id)
        idn = f"{maker},{model},SIM{number:05d},1.00"
        device = MODELS[model_id](idn, **{**OPTIONS.get(model_id, {}), **options})
        address = f"TCPIP0::192.0.2.{number}::INSTR"  # a documentation address: never a real one
        entry = {
            "instrument_type": INSTRUMENT_TYPES[ref.category],
            "instance_name": name,
            "series": ref.series.get("series_id", ""),
            "model": model,
            "model_id": model_id,
            "connection_type": "LXI",
            "visa_address": address,
        }
        if self.catalog is not None:
            complete_entry(self.catalog, entry)
        self.entries.append(entry)
        self.devices[name] = self._by_address[address] = device
        return device

    def entry(self, name: str) -> Dict[str, Any]:
        """The entry of ``name`` in the instrument file (to enable a channel, to give a range)."""
        return next(e for e in self.entries if e["instance_name"] == name)

    def enable_channels(self, on: bool = True) -> None:
        """Tick (or not) every channel of every instrument in the entries, as the user does in the
        window of the instruments."""
        for entry in self.entries:
            for channel in entry.get("channels") or ():
                channel["enabled"] = on

    def write_inst(self, path: Path) -> Path:
        """Write the instrument file."""
        text = json.dumps({"instruments": self.entries}, indent=2)
        Path(path).write_text(text, encoding="utf-8")
        return Path(path)

    def opener(
        self,
        address: str,
        library: Any,
        model_id: str,
        timeout_ms: int,
        serial_override: Any = None,
    ) -> SimTransport:
        """The ``opener`` of ``ola.connection.ProjectConnector``."""
        device = self._by_address.get(address)
        if device is None:
            raise ConnectionError(f"nothing answers at {address}")
        self.opened.append(address)
        return SimTransport(device.respond, timeout_ms)

    def errors(self) -> Dict[str, List[str]]:
        """The commands the instruments did not understand, by instrument (empty when all is
        well)."""
        return {name: list(d.errors) for name, d in self.devices.items() if d.errors}


class Converter:
    """A DC-DC converter and what is connected to it.

    The output is ``vout_v`` at 12 V in and no load; it moves with the input (``line_mv_per_v``) and
    falls with the current (``rout_ohm``). It takes ``efficiency`` of the input power (plus ``p0_w``
    with no load), works above ``uvlo_v`` and, with ``vaux`` connected, only while the auxiliary
    supply is above 3 V. A supply that cannot give the current goes to its limit and the converter
    switches off. ``ripple_pp_v`` at ``fsw_hz`` (and ``spike_v`` at the edges) is what an
    oscilloscope sees on the output."""

    def __init__(
        self,
        vout_v: float = 5.0,
        efficiency: float = 0.9,
        rout_ohm: float = 0.02,
        line_mv_per_v: float = 2.0,
        p0_w: float = 0.05,
        uvlo_v: float = 6.0,
        shunt_in_ohm: float = 0.01,
        shunt_out_ohm: float = 0.01,
        fsw_hz: float = 300e3,
        ripple_pp_v: float = 0.02,
        spike_v: float = 0.0,
        ambient_c: float = 25.0,
    ):
        self.vout_v, self.efficiency, self.rout_ohm = vout_v, efficiency, rout_ohm
        self.line_mv_per_v, self.p0_w, self.uvlo_v = line_mv_per_v, p0_w, uvlo_v
        self.shunt_in_ohm, self.shunt_out_ohm = shunt_in_ohm, shunt_out_ohm
        self.fsw_hz, self.ripple_pp_v, self.spike_v = fsw_hz, ripple_pp_v, spike_v
        self.ambient_c = ambient_c
        self.input: Optional[Output] = None
        self.aux: Optional[Output] = None
        self.load: Optional[Load] = None
        self.relays: Optional[Any] = None  # something with the set ``closed``
        self.resistors: Dict[int, float] = {}  # relay channel -> ohm
        self.fixed_ohm = 0.0  # a resistor connected by hand (0: none)
        self.overloads = 0

    # ----- the connections -------------------------------------------------------------------
    def supply(self, output: Output, aux: bool = False) -> None:
        """Connect an output of a supply to the input (or to the auxiliary input)."""
        if aux:
            self.aux = output
            output.draw = lambda o: (o.volts, 0.01)
        else:
            self.input = output
            output.draw = lambda o: self.solve()[:2]

    def connect_load(self, load: Load) -> None:
        """Connect an electronic load to the output."""
        self.load = load
        load.source = self.vout

    def connect_resistors(self, switch: Any, ohms: Dict[int, float]) -> None:
        """Connect resistors to the output through the relays of ``switch``."""
        self.relays, self.resistors = switch, dict(ohms)

    # ----- the state -------------------------------------------------------------------------
    def _output(self, vin: float) -> Tuple[float, float]:
        no_load = self.vout_v + (vin - 12.0) * self.line_mv_per_v / 1000
        conductance = 1 / self.fixed_ohm if self.fixed_ohm else 0.0
        if self.relays is not None:
            conductance += sum(1 / r for c, r in self.resistors.items() if c in self.relays.closed)
        volts, amperes = no_load, 0.0
        for _ in range(6):  # the load may depend on the voltage: a few turns are enough
            asked = self.load.wanted_current(volts) if self.load else 0.0
            amperes = asked + volts * conductance
            volts = max(no_load - amperes * self.rout_ohm, 0.0)
        return volts, amperes

    def solve(self) -> Tuple[float, float, float, float]:
        """``(vin, iin, vout, iout)`` now."""
        source = self.input
        if source is None or not source.on or source.volts <= 0:
            return 0.0, 0.0, 0.0, 0.0
        if self.aux is not None and not (self.aux.on and self.aux.volts > 3.0):
            return source.volts, 0.0, 0.0, 0.0
        if source.volts < self.uvlo_v:
            return source.volts, 0.0, 0.0, 0.0
        vout, iout = self._output(source.volts)
        iin = (vout * iout / self.efficiency + self.p0_w) / source.volts
        if iin > source.limit_a:  # the supply limits the current: the input falls, it stops
            self.overloads += 1
            return self.uvlo_v * 0.8, source.limit_a, 0.0, 0.0
        return source.volts, iin, vout, iout

    def vin(self) -> float:
        """The input voltage."""
        return self.solve()[0]

    def vout(self) -> float:
        """The output voltage."""
        return self.solve()[2]

    def iin(self) -> float:
        """The input current."""
        return self.solve()[1]

    def iout(self) -> float:
        """The output current."""
        return self.solve()[3]

    def shunt_in(self) -> float:
        """The voltage across the shunt of the input current."""
        return self.solve()[1] * self.shunt_in_ohm

    def shunt_out(self) -> float:
        """The voltage across the shunt of the output current."""
        return self.solve()[3] * self.shunt_out_ohm

    def temperature(self) -> float:
        """The temperature of the converter: 20 degrees above the ambient for each watt lost."""
        vin, iin, vout, iout = self.solve()
        return self.ambient_c + 20 * max(vin * iin - vout * iout, 0.0)

    def ripple(self, channel: ScopeChannel) -> Signal:
        """The output seen by an oscilloscope: the DC level, a triangle and a spike at the edges.
        The spike is weakened by the bandwidth limit; AC coupling takes the DC away."""
        level = 0.0 if channel.coupling == "AC" else self.vout()
        on = self.vout() > 0
        half = self.ripple_pp_v / 2 if on else 0.0
        spike = (self.spike_v if on else 0.0) * (0.2 if channel.bandwidth else 1.0)

        def volts(t: float) -> float:
            x = (t * self.fsw_hz) % 1.0
            triangle = (4 * x - 1 if x < 0.5 else 3 - 4 * x) * half
            return level + triangle + (spike * math.exp(-x * 60) if x < 0.1 else 0.0)

        return volts


class Network:
    """A circuit with the transfer function ``plant(f) -> complex`` between a generator and an
    oscilloscope: ``connect`` puts the generator on one channel and the output on another."""

    def __init__(self, plant: Callable[[float], complex]):
        self.plant = plant

    def connect(
        self, generator: Generator, scope: Scope, source: int = 1, first: int = 1, second: int = 2
    ) -> None:
        """Wire the output ``source`` of the generator, the input of the circuit to the channel
        ``first`` of the oscilloscope and its output to ``second``."""

        def signal(after: bool) -> Callable[[ScopeChannel], Signal]:
            def make(channel: ScopeChannel) -> Signal:
                f, amplitude, offset = generator.sine(source)
                h = self.plant(f) if after else 1.0 + 0j
                if channel.coupling == "AC":
                    h, offset = h / (1 - 1j * AC_CORNER_HZ / f), 0.0
                elif after:
                    offset *= abs(self.plant(1e-3))
                size, phase, w = abs(h) * amplitude, cmath.phase(h), 2 * math.pi * f
                return lambda t: offset + size * math.sin(w * t + phase)

            return make

        scope.signals[first], scope.signals[second] = signal(False), signal(True)
