# Copyright (C) 2025-2026 Erik Medeossi
# This file is part of Open Lab Automation.
# Licensed under the GNU General Public License v3.0; see the LICENSE file.

"""Fake LAN instruments that speak the real wire protocols: HiSLIP (IVI-6.1) and VXI-11.

Both call ``reply(command) -> bytes | None`` for every message received and send the answer as one
message (END on its last byte), so the VISA layer is tested without an instrument::

    inst = FakeHislipInstrument(lambda cmd: b"1.5\\n" if cmd.endswith(b"?") else None)
    VisaConnection.open(inst.address, 1000, backend="@py")
"""

from __future__ import annotations

import queue
import socket
import struct
import threading
import time
from typing import Callable, List, Optional

Reply = Callable[[bytes], Optional[bytes]]

_HEADER = "!2sBBIQ"


def _exact(sock: socket.socket, n: int) -> bytes:
    data = b""
    while len(data) < n:
        chunk = sock.recv(n - len(data))
        if not chunk:
            raise ConnectionError("closed by the client")
        data += chunk
    return data


class _Server:
    """Listens on a free port of the loopback and serves each connection in a thread."""

    def __init__(self, reply: Reply):
        self.reply = reply
        self.received: List[bytes] = []
        self._clients: List[socket.socket] = []
        self._srv = socket.create_server(("127.0.0.1", 0))
        self.port = self._srv.getsockname()[1]
        threading.Thread(target=self._accept, daemon=True).start()

    def _accept(self) -> None:
        while True:
            try:
                conn, _ = self._srv.accept()
            except OSError:
                return
            conn.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            self._clients.append(conn)
            threading.Thread(target=self._guard, args=(conn,), daemon=True).start()

    def _guard(self, conn: socket.socket) -> None:
        try:
            self.serve(conn)
        except OSError:
            pass

    def serve(self, conn: socket.socket) -> None:
        raise NotImplementedError

    def drop_clients(self) -> None:
        """Cut every connection, as an instrument that is switched off."""
        for conn in self._clients:
            try:
                conn.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            conn.close()

    def close(self) -> None:
        try:
            self._srv.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass
        self._srv.close()
        self.drop_clients()


class FakeHislipInstrument(_Server):
    """HiSLIP server in synchronized mode. ``chunk``: largest payload of one message, so a long
    answer is split in Data messages closed by a DataEnd."""

    def __init__(self, reply: Reply, chunk: int = 1 << 20, stall: Optional[threading.Event] = None):
        self.chunk = chunk
        self.stall = stall  # if set, every answer stops in the middle until the event
        self.sub_address = b""
        super().__init__(reply)

    @property
    def address(self) -> str:
        return f"TCPIP0::127.0.0.1::hislip0,{self.port}::INSTR"

    def serve(self, conn: socket.socket) -> None:
        def send(kind: int, control: int = 0, parameter: int = 0, payload: bytes = b"") -> None:
            conn.sendall(
                struct.pack(_HEADER, b"HS", kind, control, parameter, len(payload)) + payload
            )

        message = b""
        while True:
            prologue, kind, _control, parameter, length = struct.unpack(_HEADER, _exact(conn, 16))
            assert prologue == b"HS"
            payload = _exact(conn, length)
            if kind == 0:  # Initialize -> InitializeResponse (version 1.0, session 7)
                self.sub_address = payload
                send(1, 0, (0x0100 << 16) | 7)
            elif kind == 17:  # AsyncInitialize
                send(18)
            elif kind == 15:  # AsyncMaxMsgSize
                send(16, payload=struct.pack("!Q", 1 << 20))
            elif kind in (6, 7):  # Data, DataEnd
                message += payload
                if kind == 6:
                    continue
                command, message = message, b""
                self.received.append(command)
                answer = self.reply(command.rstrip(b"\r\n"))
                if answer and self.stall is not None:
                    header = struct.pack(_HEADER, b"HS", 7, 0, parameter, len(answer))
                    conn.sendall(header + answer[:2])
                    self.stall.wait(5)
                    conn.sendall(answer[2:])
                    continue
                while answer:
                    part, answer = answer[: self.chunk], answer[self.chunk :]
                    send(6 if answer else 7, 0, parameter, part)


class FakeVxi11Instrument(_Server):
    """VXI-11 core channel (ONC RPC over TCP) reached without the port mapper."""

    @property
    def address(self) -> str:
        return f"TCPIP0::127.0.0.1,{self.port}::inst0::INSTR"

    def serve(self, conn: socket.socket) -> None:
        output: "queue.Queue[bytes]" = queue.Queue()
        pending = b""
        while True:
            size = struct.unpack("!I", _exact(conn, 4))[0] & 0x7FFFFFFF
            record = _exact(conn, size)
            xid, _call, _rpc, _prog, _vers, procedure = struct.unpack("!6I", record[:24])
            body = record[24 + 16 :]  # empty credentials and verifier
            if procedure == 10:  # create_link: error, link, abort port, max receive size
                result = struct.pack("!iiII", 0, 1, 0, 4096)
            elif procedure == 11:  # device_write
                length = struct.unpack("!I", body[16:20])[0]
                data = body[20 : 20 + length]
                self.received.append(data)
                answer = self.reply(data.rstrip(b"\r\n"))
                if answer:
                    output.put(answer)
                result = struct.pack("!iI", 0, length)
            elif procedure == 12:  # device_read
                _link, count, timeout, _lock, flags, term = struct.unpack("!iIIIiI", body[:24])
                deadline = time.monotonic() + timeout / 1000
                while not pending and time.monotonic() < deadline:
                    try:
                        pending = output.get(timeout=max(0.001, deadline - time.monotonic()))
                    except queue.Empty:
                        break
                if not pending:
                    result = struct.pack("!iiI", 15, 0, 0)  # I/O timeout
                else:
                    count = min(count, 4096)
                    reason = 0
                    if flags & 128:  # stop after the termination character
                        at = pending.find(bytes([term & 0xFF]), 0, count)
                        if at >= 0:
                            count, reason = at + 1, 2
                    part, pending = pending[:count], pending[count:]
                    reason |= 0 if pending else 4  # END
                    result = struct.pack("!iiI", 0, reason, len(part))
                    result += part + b"\0" * (-len(part) % 4)
            else:  # destroy_link and the others: no error
                result = struct.pack("!i", 0)
            reply = struct.pack("!6I", xid, 1, 0, 0, 0, 0) + result
            conn.sendall(struct.pack("!I", 0x80000000 | len(reply)) + reply)
