# Copyright (C) 2025-2026 Erik Medeossi
# This file is part of Open Lab Automation.
# Licensed under the GNU General Public License v3.0; see the LICENSE file.

"""Simulated instruments that speak the commands of the real models of the library (no Qt).

The other simulators (``ola.sim_bench``, ``ola.sim_scope``, ``ola.sim_vna``...) answer the *logical*
calls: they test a measurement, not the way to the instrument. The devices of this module answer the
**commands on the wire**, so a run on them goes through everything a run on the bench does: the
instrument file, the library entry of the model, the call planner, the steps, the parsers.

``ScpiDevice`` is the common part: it matches a command with the headers it knows (long and short
form, any case, optional nodes, numeric suffixes) and behaves like an instrument with a command it
does **not** know: a query gets no answer (the program sees a timeout) and an error goes in
``errors``. ``fail`` makes it stop answering from a chosen command on. The devices are the front
panels; what is connected between them is in ``ola.sim_rack``::

    supply = SelectSupply("Keysight Technologies,E36312A,SIM0001,1.0", channels=3)
    supply.respond("INST:SEL CH2"); supply.respond("VOLT 12"); supply.respond("OUTP ON")
    supply.outputs[2].on       # True: OUTP ON acts on the selected output

The semantics are those of the manuals where a measurement depends on them: the output switch of a
supply with several outputs acts on the *selected* output, a datalogger loses the integration time
of a channel at every ``CONFigure`` / ``MEASure``, a load draws current only with its input on, an
oscilloscope needs the time of its screen to fill the memory and gives data only when it is stopped
or has finished.
"""

from __future__ import annotations

import math
import random
import re
import struct
import time
from dataclasses import dataclass
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

from .errors import TransportClosed
from .sim import Reply

Handler = Callable[[Tuple[int, ...], List[str]], Reply]
OVERLOAD = 9.9e37  # what a Keysight meter answers when the input is beyond the range
_NODE = re.compile(r"\[?:?[A-Za-z*][A-Za-z0-9*]*#?\]?")


def compile_header(pattern: str) -> "re.Pattern[str]":
    """The regular expression of a command header written as in the manuals:
    ``"[:SENSe#]:VOLTage[:DC]:RANGe"`` accepts ``SENS1:VOLT:RANG``, ``:VOLTage:DC:RANGe``...
    ``#`` is an optional number (1 when it is left out); the capitals are the short form."""
    out = []
    for token in _NODE.findall(pattern):
        optional = token.startswith("[")
        word = token.strip("[]:")
        number = word.endswith("#")
        word = word.rstrip("#")
        short = re.match(r"[A-Z0-9*]+", word)
        rest = word[short.end():] if short else ""
        body = re.escape(short.group(0) if short else word)
        if rest:
            body += f"(?:{rest})?"
        body = ":?" + body + (r"(\d*)" if number else "")
        out.append(f"(?:{body})?" if optional else body)
    return re.compile("^" + "".join(out) + "$", re.IGNORECASE)


def split_args(text: str) -> List[str]:
    """The arguments of a command: separated by commas outside parentheses and quotes."""
    args, level, quote, word = [], 0, "", ""
    for c in text.strip():
        if quote:
            quote = "" if c == quote else quote
        elif c in "\"'":
            quote = c
        elif c in "()":
            level += 1 if c == "(" else -1
        elif c == "," and not level:
            args.append(word.strip())
            word = ""
            continue
        word += c
    return args + [word.strip()] if word.strip() or args else []


def channel_list(text: str) -> List[int]:
    """The channels of ``(@101,103:105)``."""
    out: List[int] = []
    for part in text.strip("()@ ").split(","):
        first, _, last = part.partition(":")
        out += range(int(first), int(last or first) + 1)
    return out


def is_on(text: str) -> bool:
    """``ON`` / ``1`` -> True."""
    return text.strip().upper() in ("ON", "1")


class ScpiDevice:
    """An instrument that answers commands; see the module docstring."""

    def __init__(self, idn: str):
        self.idn = idn
        self.log: List[str] = []  # every command received
        self.errors: List[str] = []  # the commands this instrument does not understand
        self._commands: List[Tuple["re.Pattern[str]", bool, Handler]] = []
        self._fail: Optional[Tuple["re.Pattern[str]", int, str]] = None
        self.on("*IDN", query=lambda n, a: self.idn)
        self.on("*OPC", query=lambda n, a: "1")
        self.on("*RST", lambda n, a: self.reset())
        self.on("*CLS", lambda n, a: self.errors.clear())
        self.on("SYSTem:ERRor", query=lambda n, a: '0,"No error"')

    def reset(self) -> None:
        """``*RST``: a device overrides it."""

    def on(
        self, header: str, write: Optional[Handler] = None, query: Optional[Handler] = None
    ) -> None:
        """Understand ``header`` (see ``compile_header``) as a command, a query or both."""
        pattern = compile_header(header)
        for is_query, handler in ((False, write), (True, query)):
            if handler is not None:
                self._commands.append((pattern, is_query, handler))

    def setting(self, header: str, store: Dict[str, Any], key: str, number: bool = True) -> None:
        """A setting that is only kept and read back: ``store[key]``."""

        def write(_n: Tuple[int, ...], args: List[str]) -> None:
            store[key] = float(args[0]) if number else args[0]

        self.on(header, write, lambda n, a: str(store[key]))

    def fail(self, command: str, after: int = 0, how: str = "timeout") -> None:
        """From the command that matches the regular expression ``command`` (after ``after`` of
        them) the instrument stops answering (``timeout``) or the link breaks (``closed``). With
        ``lost`` that command alone is carried out and then the link breaks: the program cannot
        know that it was done."""
        self._fail = (re.compile(command, re.IGNORECASE), after, how)
        self._dead = ""

    def repair(self) -> None:
        """Answer again."""
        self._fail = None

    def _failing(self, command: str) -> bool:
        if self._fail is None:
            return False
        pattern, left, how = self._fail
        if not self._dead and pattern.search(command):
            if left > 0:
                self._fail = (pattern, left - 1, how)
            else:
                self._dead = how
        if self._dead == "closed":
            raise TransportClosed("[TRN-004] connection closed")
        return bool(self._dead)

    def respond(self, command: str) -> Reply:
        """Run one command (what ``ola.sim.SimTransport`` asks)."""
        command = command.strip()
        self.log.append(command)
        if self._failing(command):
            if self._dead != "lost":
                return None
            self.repair()
            self._dead = ""
            self._carry_out(command)
            raise TransportClosed("[TRN-004] connection closed")
        return self._carry_out(command)

    def _carry_out(self, command: str) -> Reply:
        header, _, rest = command.partition(" ")
        query = header.endswith("?")
        for pattern, is_query, handler in self._commands:
            match = pattern.match(header.rstrip("?")) if is_query == query else None
            if match:
                numbers = tuple(int(g) if g else 1 for g in match.groups())
                try:
                    return handler(numbers, split_args(rest))
                except (ValueError, IndexError, KeyError) as exc:
                    self.errors.append(f"{command} ({type(exc).__name__}: {exc})")
                    return None
        self.errors.append(command)
        return None


# ----- power supplies ---------------------------------------------------------------------------
@dataclass
class Output:
    """One output of a supply: the setpoints, the switch, and what the circuit draws."""

    volts: float = 0.0
    limit_a: float = 5.0
    on: bool = False
    draw: Optional[Callable[["Output"], Tuple[float, float]]] = None  # -> (volts, amperes) now

    def terminals(self) -> Tuple[float, float]:
        """The voltage and the current at the terminals."""
        if not self.on:
            return 0.0, 0.0
        return self.draw(self) if self.draw else (self.volts, 0.0)


class Supply(ScpiDevice):
    """A supply with one output (TDK-Lambda Genesys and the like)."""

    state_words = ("OFF", "ON")

    def __init__(self, idn: str, channels: int = 1, limit_a: float = 5.0):
        super().__init__(idn)
        self.outputs = {n: Output(limit_a=limit_a) for n in range(1, channels + 1)}
        self.selected = 1
        o = self._chosen
        self.on("[SOURce:]VOLTage[:LEVel]", lambda n, a: self._set("volts", a),
                lambda n, a: f"{o(a).volts:.4f}")  # fmt: skip
        self.on("[SOURce:]CURRent[:LEVel]", lambda n, a: self._set("limit_a", a),
                lambda n, a: f"{o(a).limit_a:.4f}")  # fmt: skip
        self.on("MEASure:VOLTage[:DC]", query=lambda n, a: f"{o(a).terminals()[0]:.5f}")
        self.on("MEASure:CURRent[:DC]", query=lambda n, a: f"{o(a).terminals()[1]:.5f}")
        self.on("MEASure:POWer", query=lambda n, a: f"{math.prod(o(a).terminals()):.5f}")
        self.on("OUTPut[:STATe]", lambda n, a: self.switch(is_on(a[0])),
                lambda n, a: self.state_words[int(o([]).on)])  # fmt: skip
        self.on("SYSTem:REMote", lambda n, a: None)
        self.on("SYSTem:SET", lambda n, a: None)

    def _chosen(self, args: Sequence[str]) -> Output:
        number = re.search(r"\d+", args[0]) if args else None
        return self.outputs[int(number.group(0)) if number else self.selected]

    def _set(self, field: str, args: List[str]) -> None:
        setattr(self._chosen([]), field, float(args[0]))

    def switch(self, on: bool) -> None:
        """The output switch: it acts on the selected output."""
        self.outputs[self.selected].on = on

    def reset(self) -> None:
        """``*RST``: everything at 0 and off."""
        self.selected = 1
        for output in self.outputs.values():
            output.volts, output.on = 0.0, False


class SelectSupply(Supply):
    """A supply with several outputs addressed by ``INSTrument:SELect`` / ``NSELect`` (Keysight
    E36300, OWON ODP, R&S HMP). ``together``: ``OUTPut`` switches all of them (HP E3631A)."""

    state_words = ("0", "1")

    def __init__(self, idn: str, channels: int = 3, together: bool = False, limit_a: float = 5.0):
        super().__init__(idn, channels, limit_a)
        self.together = together
        self.on("INSTrument[:SELect]", lambda n, a: self._select(a[0]),
                lambda n, a: f"CH{self.selected}")  # fmt: skip
        self.on("INSTrument:NSELect", lambda n, a: self._select(a[0]),
                lambda n, a: str(self.selected))  # fmt: skip

    def _select(self, text: str) -> None:
        number = int(re.search(r"\d+", text).group(0))
        if number not in self.outputs:
            raise ValueError(f"no output {number}")
        self.selected = number

    def switch(self, on: bool) -> None:
        """The switch of the selected output, or of every output with ``together``."""
        for number, output in self.outputs.items():
            if self.together or number == self.selected:
                output.on = on


# ----- electronic loads -------------------------------------------------------------------------
class Load(ScpiDevice):
    """An electronic load in constant current, resistance or power, or with its pulse running.
    ``source`` gives the voltage at its terminals for a current (set by the bench)."""

    def __init__(self, idn: str):
        super().__init__(idn)
        self.input_on = False
        self.mode = "CC"
        self.levels = {"CC": 0.0, "CV": 0.0, "CR": 1e6, "CP": 0.0}
        self.dynamic = False
        self.pulse = {"high": 0.0, "low": 0.0, "t_high": 1e-3, "t_low": 1e-3}
        self.source: Callable[[], float] = lambda: 0.0  # the voltage at the terminals
        self.on("MEASure:VOLTage[:DC]", query=lambda n, a: f"{self.source():.5f}")
        self.on("MEASure:CURRent[:DC]", query=lambda n, a: f"{self.measured_current():.5f}")
        self.on("MEASure:POWer[:DC]", query=lambda n, a:
                f"{self.source() * self.measured_current():.5f}")  # fmt: skip

    def wanted_current(self, volts: float) -> float:
        """The current the load asks for at this voltage (the average, with the pulse on)."""
        if not self.input_on or volts <= 0:
            return 0.0
        if self.dynamic:
            p = self.pulse
            period = p["t_high"] + p["t_low"]
            return (p["high"] * p["t_high"] + p["low"] * p["t_low"]) / period if period else 0.0
        if self.mode == "CC":
            return self.levels["CC"]
        if self.mode == "CR":
            return volts / max(self.levels["CR"], 1e-3)
        if self.mode == "CP":
            return self.levels["CP"] / volts
        return 0.0

    def measured_current(self) -> float:
        """The current that flows now."""
        return self.wanted_current(self.source())

    def _level(self, mode: str) -> Tuple[Handler, Handler]:
        def write(_n: Tuple[int, ...], args: List[str]) -> None:
            self.levels[mode] = float(args[0])

        return write, lambda n, a: str(self.levels[mode])

    def _pulse(self, key: str) -> Tuple[Handler, Handler]:
        def write(_n: Tuple[int, ...], args: List[str]) -> None:
            self.pulse[key] = float(args[0].rstrip("Ss"))

        return write, lambda n, a: str(self.pulse[key])

    def _switch(self, _n: Tuple[int, ...], args: List[str]) -> None:
        self.input_on = is_on(args[0])

    def reset(self) -> None:
        """``*RST``: the input off, 0 A."""
        self.input_on, self.dynamic, self.mode = False, False, "CC"
        self.levels["CC"] = 0.0


FUNCTION_MODES = {"CURR": "CC", "VOLT": "CV", "RES": "CR", "POW": "CP"}


class FunctionLoad(Load):
    """A load whose mode is ``FUNCtion CURRent|VOLTage|RESistance|POWer`` (Siglent SDL1000X;
    ``pulses=False``: Keysight EL4900, whose library entry has no dynamic mode)."""

    def __init__(self, idn: str, pulses: bool = True):
        super().__init__(idn)
        self.on("INPut[:STATe]", self._switch, lambda n, a: str(int(self.input_on)))
        self.on("FUNCtion", self._function, lambda n, a: next(
            k for k, v in FUNCTION_MODES.items() if v == self.mode))  # fmt: skip
        for header, mode in (("CURRent", "CC"), ("VOLTage", "CV"), ("RESistance", "CR"),
                             ("POWer", "CP")):  # fmt: skip
            self.on(header, *self._level(mode))
        if pulses:
            self.on("FUNCtion:TRANsient", self._transient)
            for header, key in (("ALEVel", "high"), ("BLEVel", "low"), ("AWIDth", "t_high"),
                                ("BWIDth", "t_low")):  # fmt: skip
                self.on(f"CURRent:TRANsient:{header}", *self._pulse(key))
            self.on("CURRent:TRANsient:MODE", lambda n, a: None, lambda n, a: "CONTINUOUS")

    def _function(self, _n: Tuple[int, ...], args: List[str]) -> None:
        name = args[0].upper()
        self.mode = next(v for k, v in FUNCTION_MODES.items() if name.startswith(k))
        self.dynamic = False

    def _transient(self, _n: Tuple[int, ...], args: List[str]) -> None:
        if not args[0].upper().startswith("CURR"):
            raise ValueError(args[0])
        self.mode, self.dynamic = "CC", True


class ChromaLoad(Load):
    """A Chroma 6330A mainframe: ``LOAD``, ``MODE CCL|CCH|CCDH...``, ``CURRent:STATic:L1``."""

    def __init__(self, idn: str):
        super().__init__(idn)
        self.channel = 1
        self.range = "CCL"
        self.on("LOAD[:STATe]", self._switch, lambda n, a: str(int(self.input_on)))
        self.on("MODE", self._mode, lambda n, a: self.range)
        self.on("CHANnel", self._select, lambda n, a: str(self.channel))
        self.on("CURRent:STATic:L1", *self._level("CC"))
        self.on("VOLTage:L1", *self._level("CV"))
        self.on("RESistance:L1", *self._level("CR"))
        self.on("POWer:STATic:L1", *self._level("CP"))
        for header, key in (("L1", "high"), ("L2", "low"), ("T1", "t_high"), ("T2", "t_low")):
            self.on(f"CURRent:DYNamic:{header}", *self._pulse(key))

    def _mode(self, _n: Tuple[int, ...], args: List[str]) -> None:
        self.range = args[0].upper()
        self.dynamic = self.range in ("CCDL", "CCDH")
        self.mode = self.range[:2]
        if self.mode not in self.levels:
            raise ValueError(args[0])

    def _select(self, _n: Tuple[int, ...], args: List[str]) -> None:
        self.channel = int(args[0])


# ----- meters and switches ----------------------------------------------------------------------
Source = Callable[[], float]  # what a channel sees now


class Meter(ScpiDevice):
    """What a multimeter and a datalogger have in common: a reading with a range and noise."""

    def __init__(self, idn: str, noise: float = 0.0, seed: int = 5):
        super().__init__(idn)
        self.noise = noise  # rms, relative to the reading
        self._random = random.Random(seed)

    def read(self, source: Source, range_: str = "AUTO") -> str:
        """The reading of ``source``; beyond 1.2 times a fixed range the meter answers 9.9E+37."""
        value = source() * (1 + self._random.gauss(0, self.noise) if self.noise else 1)
        try:
            limit = float(range_)
        except ValueError:
            limit = {"MIN": 0.1, "MAX": 300.0}.get(range_.upper(), math.inf)
        return f"{OVERLOAD if abs(value) > 1.2 * limit else value:+.8E}"


FUNCTIONS = {"VOLTage:DC": "VOLT:DC", "CURRent:DC": "CURR:DC", "RESistance": "RES",
             "TEMPerature": "TEMP"}  # fmt: skip


class Datalogger(Meter):
    """A Keysight 34970A / 34972A / DAQ970A: ``MEASure``, ``CONFigure``, scan list, relays."""

    def __init__(self, idn: str, sources: Optional[Dict[int, Source]] = None, **kwargs: Any):
        super().__init__(idn, **kwargs)
        self.sources: Dict[int, Source] = dict(sources or {})
        self.scan: List[int] = []
        self.config: Dict[int, Dict[str, str]] = {}  # per channel: function, range, nplc...
        self.closed: set = set()
        for header, name in FUNCTIONS.items():
            self.on(f"MEASure:{header}", query=self._measure(name))
            self.on(f"CONFigure:{header}", self._configure(name))
            self.on(f"[SENSe:]{header}:NPLCycles", self._store("nplc"), self._read_back("nplc"))
            self.on(f"[SENSe:]{header}:RANGe", self._store("range"), self._read_back("range"))
        self.on("INPut:IMPedance:AUTO", self._store("impedance"), self._read_back("impedance"))
        self.offsets: Dict[int, float] = {}  # of the zero (the scale), per channel
        self.scaled: set = set()
        self.on("CALCulate:SCALe:OFFSet:NULL", self._null)
        self.on("CALCulate:SCALe:OFFSet", self._set_offset, lambda n, a:
                f"{self.offsets.get(channel_list(a[0])[0], 0.0):+.8E}")  # fmt: skip
        self.on("CALCulate:SCALe:STATe", self._scale)
        self.on("ROUTe:SCAN", self._set_scan, lambda n, a:
                "(@" + ",".join(map(str, self.scan)) + ")")  # fmt: skip
        self.on("READ", query=lambda n, a: self._scan())
        self.on("ROUTe:CLOSe", self._relays(True), lambda n, a: ",".join(
            str(int(c in self.closed)) for c in channel_list(a[0])))  # fmt: skip
        self.on("ROUTe:OPEN", self._relays(False))

    def _channels(self, args: List[str]) -> List[int]:
        channels = channel_list(args[-1])
        unknown = [c for c in channels if c not in self.sources]
        if unknown:
            raise ValueError(f"nothing is connected to {unknown}")
        return channels

    def _measure(self, name: str) -> Handler:
        def run(_n: Tuple[int, ...], args: List[str]) -> str:
            channels = self._channels(args)
            for c in channels:  # MEASure presets the channel, like CONFigure
                self.config[c] = {"function": name, "range": args[0], "nplc": "1"}
            self.scan = channels
            return self._scan()

        return run

    def _configure(self, name: str) -> Handler:
        def run(_n: Tuple[int, ...], args: List[str]) -> None:
            channels = self._channels(args)
            for c in channels:
                self.config[c] = {"function": name, "range": args[0], "nplc": "1"}
            self.scan = channels

        return run

    def _store(self, key: str) -> Handler:
        def run(_n: Tuple[int, ...], args: List[str]) -> None:
            for c in self._channels(args):
                self.config.setdefault(c, {})[key] = args[0]

        return run

    def _read_back(self, key: str) -> Handler:
        return lambda n, a: ",".join(self.config[c][key] for c in channel_list(a[0]))

    def _set_scan(self, _n: Tuple[int, ...], args: List[str]) -> None:
        self.scan = sorted(self._channels(args))

    def _null(self, _n: Tuple[int, ...], args: List[str]) -> None:
        for c in self._channels(args):
            self.offsets[c] = self.sources[c]()

    def _set_offset(self, _n: Tuple[int, ...], args: List[str]) -> None:
        for c in self._channels(args):
            self.offsets[c] = float(args[0])

    def _scale(self, _n: Tuple[int, ...], args: List[str]) -> None:
        channels = set(self._channels(args))
        self.scaled = self.scaled | channels if is_on(args[0]) else self.scaled - channels

    def _scan(self) -> str:
        if not self.scan:
            raise ValueError("the scan list is empty")
        out = []
        for c in self.scan:
            config = self.config.get(c, {})
            fixed = config.get("range", "AUTO") if config.get("function") != "TEMP" else "AUTO"
            offset = self.offsets.get(c, 0.0) if c in self.scaled else 0.0
            text = self.read(self.sources[c], fixed)
            out.append(text if float(text) >= OVERLOAD else f"{float(text) - offset:+.8E}")
        return ",".join(out)

    def _relays(self, close: bool) -> Handler:
        def run(_n: Tuple[int, ...], args: List[str]) -> None:
            channels = set(channel_list(args[-1]))
            self.closed = self.closed | channels if close else self.closed - channels

        return run


class Multimeter(Meter):
    """An Agilent 34401A: ``MEASure:VOLTage:DC? range,resolution`` on its only input."""

    def __init__(self, idn: str, source: Source = lambda: 0.0, **kwargs: Any):
        super().__init__(idn, **kwargs)
        self.source = source
        self.range = "DEF"
        for header in ("VOLTage:DC", "CURRent:DC", "RESistance"):
            self.on(f"MEASure:{header}", query=self._measure)
            self.on(f"CONFigure:{header}", self._configure)
            self.on(f"{header}:RANGe:AUTO", lambda n, a: self._configure(n, ["DEF"]))
            self.on(f"{header}:RANGe:UPPer", self._configure)
        self.on("FUNCtion", lambda n, a: None)
        self.on("READ", query=lambda n, a: self.read(self.source, self.range))
        self.on("SYSTem:REMote", lambda n, a: None)

    def _configure(self, _n: Tuple[int, ...], args: List[str]) -> None:
        self.range = args[0] if args else "DEF"

    def _measure(self, n: Tuple[int, ...], args: List[str]) -> str:
        self._configure(n, args)
        return self.read(self.source, self.range)


class SwitchUnit(ScpiDevice):
    """An Agilent 3499A with relays: ``closed`` are the channels closed now."""

    def __init__(self, idn: str):
        super().__init__(idn)
        self.closed: set = set()
        self.on("ROUTe:CLOSe", self._move(True), lambda n, a: ",".join(
            str(int(c in self.closed)) for c in channel_list(a[0])))  # fmt: skip
        self.on("ROUTe:OPEN", self._move(False), lambda n, a: ",".join(
            str(int(c not in self.closed)) for c in channel_list(a[0])))  # fmt: skip
        self.on("ROUTe:CLOSe:STATe", query=lambda n, a:
                "(@" + ",".join(map(str, sorted(self.closed))) + ")")  # fmt: skip

    def _move(self, close: bool) -> Handler:
        def run(_n: Tuple[int, ...], args: List[str]) -> None:
            channels = set(channel_list(args[0]))
            self.closed = self.closed | channels if close else self.closed - channels

        return run

    def reset(self) -> None:
        """``*RST``: every relay open."""
        self.closed = set()


# ----- the function generator -------------------------------------------------------------------
class Generator(ScpiDevice):
    """A function generator: ``outputs[n]`` has ``frequency``, ``vpp``, ``offset``, ``shape`` and
    ``on``. ``switch=False``: an Agilent 33120A, whose output cannot be switched off."""

    def __init__(self, idn: str, channels: int = 2, switch: bool = True):
        super().__init__(idn)
        self.outputs = {
            n: {"frequency": 1000.0, "vpp": 5.0 if switch else 0.1, "offset": 0.0, "shape": "SIN",
                "on": not switch}
            for n in range(1, channels + 1)
        }  # fmt: skip
        source = "[SOURce#:]"
        self.on(f"{source}FREQuency", self._put("frequency"), self._get("frequency"))
        self.on(f"{source}VOLTage", self._put("vpp"), self._get("vpp"))
        self.on(f"{source}VOLTage:UNIT", lambda n, a: None)
        self.on(f"{source}VOLTage:OFFSet", self._put("offset"), self._get("offset"))
        self.on(f"{source}FUNCtion[:SHAPe]", self._shape)
        self.on(f"{source}FUNCtion:RAMP:SYMMetry", lambda n, a: None)
        self.on("SYSTem:REMote", lambda n, a: None)
        if switch:
            self.on("OUTPut#", self._switch, lambda n, a: "ON" if self.outputs[n[0]]["on"]
                    else "OFF")  # fmt: skip

    def _put(self, key: str) -> Handler:
        def run(n: Tuple[int, ...], args: List[str]) -> None:
            self.outputs[n[0]][key] = float(args[0])

        return run

    def _get(self, key: str) -> Handler:
        return lambda n, a: str(self.outputs[n[0]][key])

    def _shape(self, n: Tuple[int, ...], args: List[str]) -> None:
        self.outputs[n[0]]["shape"] = args[0].upper()[:3]

    def _switch(self, n: Tuple[int, ...], args: List[str]) -> None:
        self.outputs[n[0]]["on"] = is_on(args[0])

    def sine(self, channel: int = 1) -> Tuple[float, float, float]:
        """``(frequency, peak amplitude, offset)`` at the terminals of ``channel`` now."""
        o = self.outputs[channel]
        return (o["frequency"], *((o["vpp"] / 2, o["offset"]) if o["on"] else (0.0, 0.0)))


# ----- oscilloscopes ----------------------------------------------------------------------------
Signal = Callable[[float], float]  # volts at the probe tip against the time


@dataclass
class ScopeChannel:
    """The settings of one channel of an oscilloscope."""

    scale: float = 1.0
    offset: float = 0.0
    coupling: str = "DC"
    bandwidth: float = 0.0
    probe: float = 1.0
    shown: bool = True


class Scope(ScpiDevice):
    """An oscilloscope: ``signals[n]()`` gives the signal of channel ``n`` when it is captured.

    ``run`` starts a capture, that is finished after the time of the screen (``DIVISIONS`` x the
    timebase); ``stop`` ends it. A capture stopped before is **short**: the part of the memory that
    was not acquired is not there. A trace beyond ``HALF`` divisions is cut, as by the converter."""

    DIVISIONS = 10
    HALF = 127 / 30  # divisions the 8 bit converter reaches either side of the centre
    CODES = 30  # codes per division at 8 bit

    def __init__(self, idn: str, channels: int = 4, depth: int = 10_000, noise_v: float = 0.0005,
                 seed: int = 7):  # fmt: skip
        super().__init__(idn)
        self.channels = {n: ScopeChannel() for n in range(1, channels + 1)}
        self.signals: Dict[int, Callable[[ScopeChannel], Signal]] = {}
        self.timebase, self.depth, self.noise_v = 1e-3, depth, noise_v
        self.trigger: Dict[str, Any] = {"mode": "AUTO", "level": 0.0, "slope": "RIS", "source": 1}
        self.running = True
        self.short_captures = 0  # captures stopped before they were finished
        self._random = random.Random(seed)
        self._started, self._single = time.monotonic(), False
        self._t0, self._acquired = 0.0, self.depth

    def run(self) -> None:
        """Start a new capture."""
        self.running, self._started, self._single = True, time.monotonic(), False
        self._t0 = self._random.uniform(0.0, 1.0)

    def stop(self) -> None:
        """Stop: the memory keeps what was acquired."""
        if self.running:
            self.running = False
            done = (time.monotonic() - self._started) / (self.DIVISIONS * self.timebase)
            self._acquired = min(self.depth, int(done * self.depth))
            self.short_captures += self._acquired < self.depth

    def single(self) -> None:
        """One capture, then stop."""
        self.run()
        self._single = True

    def _finish_single(self) -> None:
        if self.running and self._single:
            if time.monotonic() - self._started >= self.DIVISIONS * self.timebase:
                self.stop()

    def status(self, stopped: str, armed: str, running: str) -> str:
        """The state of the trigger, in the words of the model."""
        self._finish_single()
        return (armed if self._single else running) if self.running else stopped

    def _mode(self, text: str) -> None:
        self.trigger["mode"] = text.upper()
        if text.upper().startswith("SING"):
            self.single()

    def sample_rate(self) -> float:
        """Samples per second."""
        return self.depth / (self.DIVISIONS * self.timebase)

    def record(self, number: int, first: int = 0, count: Optional[int] = None) -> List[float]:
        """The volts of a channel from the memory (as the converter saw them, not quantised)."""
        channel = self.channels[number]
        self._finish_single()
        if self.running:  # a running scope: every transfer is another capture
            self._t0, self._acquired = self._random.uniform(0.0, 1.0), self.depth
        signal = self.signals[number](channel) if number in self.signals else (lambda t: 0.0)
        noise = random.Random(int(self._t0 * 1e9) + 31 * number)
        dt = 1 / self.sample_rate()
        last = min(self._acquired, first + (count or self.depth))
        centre, half = -channel.offset, self.HALF * channel.scale
        out = []
        for k in range(first, last):
            v = signal(self._t0 + k * dt) + noise.gauss(0, self.noise_v)
            out.append(min(max(v, centre - half), centre + half))
        return out

    def _channel(self, header: str, field: str, number: bool = True) -> None:
        def write(n: Tuple[int, ...], args: List[str]) -> None:
            setattr(self.channels[n[0]], field, float(args[-1]) if number else args[-1].upper())

        self.on(f"CHANnel#:{header}", write,
                lambda n, a: str(getattr(self.channels[n[0]], field)))  # fmt: skip

    def _common(self) -> None:
        self._channel("SCALe", "scale")
        self._channel("COUPling", "coupling", number=False)
        self.on("TIMebase:SCALe", lambda n, a: self._timebase(float(a[0])),
                lambda n, a: f"{self.timebase:.2E}")  # fmt: skip

    def _timebase(self, value: float) -> None:
        if value <= 0:
            raise ValueError(value)
        self.timebase = value
        if self.running:
            self.run()

    def _bandwidth(self, n: Tuple[int, ...], args: List[str]) -> None:
        text = args[0].upper()
        table = {"20M": 20e6, "200M": 200e6, "FULL": 0.0, "OFF": 0.0, "ON": 20e6}
        self.channels[n[0]].bandwidth = table[text] if text in table else float(text)

    def _keep(self, header: str, key: str, number: bool = False) -> None:
        self.setting(header, self.trigger, key, number)


SIGLENT_DEPTHS = {"10K": 10_000, "100K": 100_000, "1M": 1_000_000, "10M": 10_000_000,
                  "25M": 25_000_000, "50M": 50_000_000, "100M": 100_000_000}  # fmt: skip


class SiglentScope(Scope):
    """A Siglent SDS800X HD / SDS1000X HD: 12 bit, ``WAVeform`` with a WAVEDESC preamble."""

    def __init__(self, idn: str, max_points: int = 5_000_000, **kwargs: Any):
        super().__init__(idn, **kwargs)
        self.max_points = max_points
        self.wave = {"source": 1, "word": False, "start": 0, "points": 0}
        self._common()
        self._channel("OFFSet", "offset")
        self.on("CHANnel#:SWITch", lambda n, a: setattr(self.channels[n[0]], "shown", is_on(a[0])),
                lambda n, a: "ON" if self.channels[n[0]].shown else "OFF")  # fmt: skip
        self._channel("PROBe", "probe")
        self.on("CHANnel#:BWLimit", self._bandwidth)
        self.on("TRIGger:RUN", lambda n, a: self.run())
        self.on("TRIGger:STOP", lambda n, a: self.stop())
        self.on("TRIGger:MODE", lambda n, a: self._mode(a[0]), lambda n, a: self.trigger["mode"])
        self.on("TRIGger:STATus", query=lambda n, a: self.status("Stop", "Arm", "Auto"))
        self._keep("TRIGger:EDGE:SOURce", "source")
        self._keep("TRIGger:EDGE:SLOPe", "slope")
        self._keep("TRIGger:EDGE:LEVel", "level", True)
        self.on("ACQuire:SRATe", query=lambda n, a: f"{self.sample_rate():.2E}")
        self.on("ACQuire:TYPE", lambda n, a: None, lambda n, a: "NORMal")
        self.on("ACQuire:MDEPth", self._set_depth, lambda n, a: next(
            k for k, v in SIGLENT_DEPTHS.items() if v == self.depth))  # fmt: skip
        self.on("WAVeform:SOURce", lambda n, a: self._wave("source", int(a[0].strip("cC"))))
        self.on("WAVeform:WIDTh", lambda n, a: self._wave("word", a[0].upper() == "WORD"))
        self.on("WAVeform:STARt", lambda n, a: self._wave("start", int(float(a[0]))),
                lambda n, a: str(self.wave["start"]))  # fmt: skip
        self.on("WAVeform:POINt", lambda n, a: self._wave("points", int(float(a[0]))),
                lambda n, a: str(self.wave["points"]))  # fmt: skip
        self.on("WAVeform:MAXPoint", query=lambda n, a: str(self.max_points))
        self.on("WAVeform:PREamble", query=lambda n, a: self._descriptor())
        self.on("WAVeform:DATA", query=lambda n, a: self._codes())

    def _set_depth(self, _n: Tuple[int, ...], args: List[str]) -> None:
        self.depth = SIGLENT_DEPTHS[args[0].upper()]

    def _wave(self, key: str, value: Any) -> None:
        self.wave[key] = value

    def _count(self) -> int:
        return min(self.wave["points"] or self.max_points, self.max_points)

    def _descriptor(self) -> bytes:
        channel = self.channels[self.wave["source"]]
        d = bytearray(346)
        d[:8] = b"WAVEDESC"
        struct.pack_into("<h", d, 32, int(self.wave["word"]))
        count = min(self._count(), max(self._acquired - self.wave["start"], 0))
        struct.pack_into("<i", d, 116, count)
        struct.pack_into("<f", d, 156, channel.scale)
        struct.pack_into("<f", d, 160, channel.offset)
        struct.pack_into("<f", d, 164, self.CODES * 256.0)  # the 16 bit scale, also for bytes
        struct.pack_into("<f", d, 176, 1 / self.sample_rate())
        struct.pack_into("<d", d, 180, 0.0)
        return bytes(d)

    def _codes(self) -> bytes:
        channel = self.channels[self.wave["source"]]
        volts = self.record(self.wave["source"], self.wave["start"], self._count())
        factor, top = (256, 32767) if self.wave["word"] else (1, 127)
        k = self.CODES * factor / channel.scale
        codes = [min(max(round((v + channel.offset) * k), -top - 1), top) for v in volts]
        if self.wave["word"]:  # a 12 bit converter: the last 4 bits are 0
            codes = [c & ~0xF for c in codes]
        return struct.pack(f"<{len(codes)}{'h' if self.wave['word'] else 'b'}", *codes)


class GwinstekScope(Scope):
    """A GW Instek GDS-1000B: ``ACQuire<n>:MEMory?`` answers a text and 16 bit codes, 25 for each
    division."""

    CODES = 25
    HALF = 128 / 25

    def __init__(self, idn: str, **kwargs: Any):
        super().__init__(idn, **kwargs)
        self._common()
        self._channel("POSition", "offset")
        self.on("CHANnel#:DISPlay", lambda n, a: setattr(self.channels[n[0]], "shown", is_on(a[0])))
        self._channel("PROBe:RATio", "probe")
        self.on("CHANnel#:BWLimit", self._bandwidth)
        self.on("RUN", lambda n, a: self.run())
        self.on("STOP", lambda n, a: self.stop())
        self.on("HEADer", lambda n, a: None)
        self.on("SINGle", lambda n, a: self.single())
        self.on("FORCe", lambda n, a: None)
        self.on("TRIGger:STATe", query=lambda n, a: self.status("SAVE", "ARMED", "AUTO"))
        self._keep("TRIGger:MODe", "mode")
        self._keep("TRIGger:SOURce", "source")
        self._keep("TRIGger:EDGe:SLOP", "slope")
        self._keep("TRIGger:LEVel", "level", True)
        self.on("ACQuire:MODe", lambda n, a: None, lambda n, a: "SAMPle")
        self.on("ACQuire:RECOrdlength", self._set_depth, lambda n, a: f"{self.depth:.0f}")
        self.on("ACQuire#:MEMory", query=lambda n, a: self._memory(n[0]))

    def _set_depth(self, _n: Tuple[int, ...], args: List[str]) -> None:
        text = args[0].upper()
        scale = {"K": 1000, "M": 1_000_000}.get(text[-1], 1)
        self.depth = int(float(text.rstrip("KM")) * scale)

    def _memory(self, number: int) -> List[Any]:
        channel = self.channels[number]
        volts = self.record(number)
        k = self.CODES / channel.scale
        codes = [min(max(round(v * k), -32768), 32767) for v in volts]
        header = (
            f"Format,2.0B;Memory Length,{len(codes)};Trigger Address,{len(codes) // 2};"
            f"Trigger Level,0;Source,CH{number};Vertical Units,V;Vertical Scale,{channel.scale:E};"
            f"Vertical Position,{channel.offset:E};Horizontal Units,S;"
            f"Horizontal Scale,{self.timebase:E};Horizontal Position,0;"
            f"Sampling Period,{1 / self.sample_rate():E};Waveform Data;"
        )
        return [header, struct.pack(f">{len(codes)}h", *codes)]


class RigolScope(Scope):
    """A Rigol DHO800: the settings and the acquisition (its library entry has no waveform
    reading as time and voltage)."""

    def __init__(self, idn: str, **kwargs: Any):
        super().__init__(idn, **kwargs)
        self._common()
        self._channel("OFFSet", "offset")
        self.on("CHANnel#:DISPlay", lambda n, a: setattr(self.channels[n[0]], "shown", is_on(a[0])))
        self._channel("PROBe", "probe")
        self.on("CHANnel#:BWLimit", self._bandwidth)
        self.on("RUN", lambda n, a: self.run())
        self.on("STOP", lambda n, a: self.stop())
        self._keep("TRIGger:SWEep", "mode")
        self._keep("TRIGger:EDGE:SOURce", "source")
        self._keep("TRIGger:EDGE:SLOPe", "slope")
        self._keep("TRIGger:EDGE:LEVel", "level", True)
        self.on("ACQuire:TYPE", lambda n, a: None, lambda n, a: "NORM")
        self.on("ACQuire:MDEPth", lambda n, a: None, lambda n, a: f"{self.depth:.3E}")


# ----- network analyzers ------------------------------------------------------------------------
class NetworkAnalyzer(ScpiDevice):
    """An SCPI network analyzer that measures ``device`` (an ``ola.sim_vna.SimVna``, or one of its
    amplifier, component and crystal): the ``SENSe`` / ``SOURce`` / ``INITiate`` commands common to
    Siglent and Rohde & Schwarz. ``max_points`` is the longest sweep it takes and ``band`` its
    lowest and highest frequency: what is outside is refused, and the setting stays as it was."""

    def __init__(
        self,
        idn: str,
        device: Any,
        calibrated: bool = True,
        max_points: int = 10_001,
        band: Tuple[float, float] = (0.0, math.inf),
    ):
        super().__init__(idn)
        self.device, self.corrected, self.max_points = device, calibrated, max_points
        self.band = band
        self.settings: Dict[str, Any] = {
            "start": 1e6, "stop": 3e9, "points": 201, "type": "LIN", "power": 0.0, "ifbw": 10e3,
        }  # fmt: skip
        self.sweeps = 0
        s = self.settings
        self.on("SENSe#:FREQuency:STARt", lambda n, a: self._frequency("start", a),
                lambda n, a: str(s["start"]))  # fmt: skip
        self.on("SENSe#:FREQuency:STOP", lambda n, a: self._frequency("stop", a),
                lambda n, a: str(s["stop"]))  # fmt: skip
        self.on("SENSe#:SWEep:POINts", self._points, lambda n, a: str(s["points"]))
        self.on("SENSe#:SWEep:TYPE", lambda n, a: s.update(type=a[0].upper()[:3]),
                lambda n, a: s["type"])  # fmt: skip
        self.setting("SENSe#:BANDwidth:RESolution", s, "ifbw")
        self.setting("SOURce#:POWer:LEVel:IMMediate:AMPLitude", s, "power")
        self.on("INITiate#:CONTinuous", lambda n, a: None)
        self.on("INITiate#:IMMediate", lambda n, a: self._sweep())
        self.on("FORMat[:DATA]", lambda n, a: None)
        self.on("SENSe#:CORRection:STATe", lambda n, a: self._correct(is_on(a[0])),
                lambda n, a: str(int(self.corrected)))  # fmt: skip

    def _frequency(self, edge: str, args: List[str]) -> None:
        value = float(args[0])
        if not self.band[0] <= value <= self.band[1]:
            raise ValueError(f"{value:g} Hz: data out of range")
        self.settings[edge] = value

    def _points(self, _n: Tuple[int, ...], args: List[str]) -> None:
        points = int(float(args[0]))
        if not 2 <= points <= self.max_points:
            raise ValueError(f"{points} points: data out of range")
        self.settings["points"] = points

    def _correct(self, on: bool) -> None:
        self.corrected = on

    def _sweep(self) -> None:
        s = self.settings
        self.device._set_sweep(
            s["start"], s["stop"], s["points"], "log" if s["type"] == "LOG" else "linear",
            s["ifbw"], s["power"],
        )  # fmt: skip
        self.sweeps += 1

    def frequencies(self) -> str:
        """The frequencies of the last sweep, as text."""
        return ",".join(f"{f:.12E}" for f in self.device._frequencies())

    def values(self, parameter: str) -> str:
        """``real, imaginary, real, ...`` of an S-parameter of the last sweep."""
        got = self.device._read(parameter.strip("'\" ").upper())["values"]
        return ",".join(f"{re_:.8E},{im:.8E}" for re_, im in got)


class SiglentVna(NetworkAnalyzer):
    """A Siglent SNA5000A / SNA6000A."""

    def __init__(self, idn: str, device: Any, **kwargs: Any):
        super().__init__(idn, device, **kwargs)
        self.on("SENSe#:FREQuency:DATA", query=lambda n, a: self.frequencies())
        self.on("SENSe#:DATA:CORRdata", query=lambda n, a: self.values(a[0]))


class RohdeVna(NetworkAnalyzer):
    """A Rohde & Schwarz ZVL / ZNB: the S-parameters are read from traces defined by name."""

    def __init__(self, idn: str, device: Any, **kwargs: Any):
        super().__init__(idn, device, **kwargs)
        self.traces: Dict[str, str] = {}
        self.selected = ""
        self.on("CALCulate#:PARameter:SDEFine", self._define)
        self.on("CALCulate#:PARameter:SELect", self._select)
        self.on("CALCulate#:DATA:STIMulus", query=lambda n, a: self.frequencies())
        self.on("CALCulate#:DATA", query=lambda n, a: self.values(self.traces[self.selected]))

    def _define(self, _n: Tuple[int, ...], args: List[str]) -> None:
        self.traces[args[0]] = args[1]

    def _select(self, _n: Tuple[int, ...], args: List[str]) -> None:
        if args[0] not in self.traces:
            raise KeyError(args[0])
        self.selected = args[0]
