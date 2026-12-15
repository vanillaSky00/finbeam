"""Serial link to the PIC that drives the gimbal. Protocol: docs/architecture.md.

The PIC cannot receive while it prints its reply (about 0.4 s at 1200 baud), so a worker
thread sends one command at a time and waits for the reply. Only the newest angles are
kept; callers never block.
"""

import re
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, replace
from typing import Protocol

import serial
from serial.tools import list_ports

from fishvision.camera_to_laser import Angles

BAUD = 1200  # 8N1
SIMULATED_PORT = "simulated"
PROMPT_END = "(s = scan): "
MOVED = re.compile(r"X=(-?\d+) Y=(-?\d+)\r\n")
ANSWERED = re.compile(r"(X=-?\d+ Y=-?\d+|ERR[^\r\n]*)\r\n.*" + re.escape(PROMPT_END), re.DOTALL)
REPLY_TIMEOUT_S = 1.0
READ_POLL_S = 0.05
MAX_ANGLE_DEG = 90


class Port(Protocol):
    in_waiting: int

    def read(self, size: int) -> bytes: ...
    def write(self, data: bytes) -> int | None: ...
    def close(self) -> None: ...


@dataclass(frozen=True)
class LinkStatus:
    port: str | None = None  # None = not connected
    sent: Angles | None = None
    waiting: bool = False  # for the reply to sent
    reply: str = ""
    confirmed: bool = False  # the PIC answered with the angles we sent
    error: str = ""


def open_port(name: str) -> Port:
    if name == SIMULATED_PORT:
        return SimulatedGimbal()
    return serial.Serial(name, BAUD, timeout=READ_POLL_S, write_timeout=REPLY_TIMEOUT_S)


def available_ports() -> list[tuple[str, str]]:
    """(device, description) of each serial port, USB adapters first."""
    ports = sorted(list_ports.comports(), key=lambda port: (port.vid is None, port.device))
    return [(port.device, port.description) for port in ports]


class GimbalLink:
    def __init__(self, opener: Callable[[str], Port] = open_port):
        self._opener = opener
        self._changed = threading.Condition()
        self._status = LinkStatus()
        self._wanted: Angles | None = None
        self._stop = threading.Event()
        self._worker: threading.Thread | None = None

    @property
    def status(self) -> LinkStatus:
        return self._status

    def connect(self, name: str) -> None:
        """Raises serial.SerialException when the port cannot be opened."""
        self.disconnect()
        port = self._opener(name)
        self._stop = threading.Event()
        self._status = LinkStatus(port=name)
        self._worker = threading.Thread(target=self._run, args=(port, self._stop), daemon=True)
        self._worker.start()

    def disconnect(self) -> None:
        with self._changed:
            self._stop.set()
            self._wanted = None
            self._changed.notify_all()
        if self._worker is not None:
            self._worker.join()
            self._worker = None
        self._status = LinkStatus()

    def aim(self, angles: Angles) -> None:
        """Ask for these angles, replacing any not yet sent. Ignored when not connected."""
        with self._changed:
            if self._status.port is None:
                return
            self._wanted = Angles(_clamp(angles.x_deg), _clamp(angles.y_deg))
            self._changed.notify_all()

    def _run(self, port: Port, stop: threading.Event) -> None:
        try:
            while True:
                with self._changed:
                    self._changed.wait_for(lambda: self._wanted is not None or stop.is_set())
                    if stop.is_set():
                        return
                    angles, self._wanted = self._wanted, None
                self._status = LinkStatus(self._status.port, angles, waiting=True)
                reply, confirmed = _send(port, angles)
                self._status = replace(
                    self._status, waiting=False, reply=reply, confirmed=confirmed
                )
        except (serial.SerialException, OSError) as error:
            self._status = LinkStatus(error=str(error))  # e.g. the adapter was unplugged
        finally:
            port.close()


def _send(port: Port, angles: Angles) -> tuple[str, bool]:
    """Send one command; on a garbled or missing reply, try once more."""
    if port.in_waiting:  # the idle prompt is being printed: let it finish
        _read_until(port, lambda text: text.endswith(PROMPT_END))
    reply = ""
    for _ in range(2):
        port.write(f"{angles.x_deg},{angles.y_deg}\n".encode("ascii"))
        text = _read_until(port, lambda text: ANSWERED.search(text) is not None)
        moved = MOVED.findall(text)
        if moved and moved[-1] == (str(angles.x_deg), str(angles.y_deg)):
            return f"X={moved[-1][0]} Y={moved[-1][1]}", True
        answer = ANSWERED.search(text)
        reply = answer.group(1) if answer else ""
        port.write(b"\n")  # clear a half-received line so it cannot join the next command
        _read_until(port, lambda text: text.endswith(PROMPT_END))
    return reply, False


def _read_until(port: Port, done: Callable[[str], bool]) -> str:
    deadline = time.monotonic() + REPLY_TIMEOUT_S
    text = ""
    while not done(text) and time.monotonic() < deadline:
        text += port.read(max(1, port.in_waiting)).decode("ascii", errors="replace")
    return text


def _clamp(degrees: int) -> int:
    return max(-MAX_ANGLE_DEG, min(MAX_ANGLE_DEG, degrees))


class SimulatedGimbal:
    """Stands in for the PIC: same replies, same 1200 baud delay, no hardware."""

    def __init__(self):
        self._output = b""
        self._ready_at = 0.0

    @property
    def in_waiting(self) -> int:
        return len(self._output) if time.monotonic() >= self._ready_at else 0

    def write(self, data: bytes) -> int:
        command = data.decode("ascii").strip()
        answer = "\rEnter angle X,Y " + PROMPT_END
        if command:
            match = re.fullmatch(r"(-?\d+),(-?\d+)", command)
            in_range = match and all(abs(int(v)) <= MAX_ANGLE_DEG for v in match.groups())
            moved = f"X={match[1]} Y={match[2]}" if in_range else "ERR: type X,Y in degrees, or s"
            answer = f"{command}\r\n{moved}\r\n{answer}"
        self._output += answer.encode("ascii")
        self._ready_at = time.monotonic() + len(answer) * 10 / BAUD  # 10 bits per character
        return len(data)

    def read(self, size: int) -> bytes:
        if not self.in_waiting:
            time.sleep(READ_POLL_S)
            return b""
        data, self._output = self._output[:size], self._output[size:]
        return data

    def close(self) -> None:
        pass
