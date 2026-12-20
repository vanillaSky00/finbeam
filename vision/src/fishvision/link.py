"""Serial link to the PIC that drives the gimbal. Protocol: docs/architecture.md.

A worker thread sends one position at a time, with a pause so the PIC can keep up. Only
the newest position is kept; callers never block.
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
from fishvision.tank import TankPoint

Command = Angles | TankPoint

DEFAULT_BAUD = 1200  # 8N1
SIMULATED_PORT = "simulated"
SEND_INTERVAL_S = 0.5
WRITE_TIMEOUT_S = 1.0
READ_POLL_S = 0.05
GIMBAL_PROMPT = b"Enter angle X,Y (s = scan):"


class Port(Protocol):
    in_waiting: int

    def read(self, size: int) -> bytes: ...
    def write(self, data: bytes) -> int | None: ...
    def close(self) -> None: ...


@dataclass(frozen=True)
class LinkStatus:
    port: str | None = None  # None = not connected
    sent: str = ""
    received: str = ""  # matching reply or error, without terminal echo and prompts
    error: str = ""
    prompt_seen: bool = False  # idle prompt from the example, distinct from a command reply


def message(point: Command) -> str:
    """The gimbal example accepts signed integer degrees. Legacy XY uses decimals."""
    if isinstance(point, Angles):
        return f"{point.pan},{point.tilt}\n"
    return f"{point.x:.3f},{point.y:.3f}\n"


def open_port(name: str, baud: int) -> Port:
    if name == SIMULATED_PORT:
        return SimulatedPic()
    return serial.Serial(name, baud, timeout=READ_POLL_S, write_timeout=WRITE_TIMEOUT_S)


def available_ports() -> list[tuple[str, str]]:
    """(device, description) of each serial port, USB adapters first."""
    ports = sorted(list_ports.comports(), key=lambda port: (port.vid is None, port.device))
    return [(port.device, port.description) for port in ports]


class PicLink:
    def __init__(
        self,
        baud: int = DEFAULT_BAUD,
        opener: Callable[[str, int], Port] = open_port,
        interval_s: float = SEND_INTERVAL_S,
    ):
        self._baud = baud
        self._opener = opener
        self._interval_s = interval_s
        self._changed = threading.Condition()
        self._status = LinkStatus()
        self._wanted: Command | None = None
        self._stop = threading.Event()
        self._worker: threading.Thread | None = None

    @property
    def status(self) -> LinkStatus:
        return self._status

    def connect(self, name: str) -> None:
        """Raises serial.SerialException when the port cannot be opened."""
        self.disconnect()
        port = self._opener(name, self._baud)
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

    def send(self, point: Command) -> None:
        """Queue this position, replacing one not yet sent. Ignored when not connected."""
        with self._changed:
            if self._status.port is None or self._stop.is_set():
                return
            self._wanted = point
            self._changed.notify_all()

    def cancel_pending(self) -> None:
        """Drop queued data. A write already taken by the worker cannot be recalled."""
        with self._changed:
            self._wanted = None

    def _run(self, port: Port, stop: threading.Event) -> None:
        # The bench firmware prints its prompt even if the Mac never writes.
        # Poll physical ports while idle, but wake immediately for a command.
        poll = None if self._status.port == SIMULATED_PORT else 0.1
        tail = b""
        try:
            while True:
                with self._changed:
                    self._changed.wait_for(
                        lambda: self._wanted is not None or stop.is_set(), timeout=poll
                    )
                    if stop.is_set():
                        return
                    point, self._wanted = self._wanted, None
                if point is None:
                    if size := port.in_waiting:
                        data = tail + port.read(size)
                        if not self._status.prompt_seen and GIMBAL_PROMPT in data:
                            self._status = replace(self._status, prompt_seen=True)
                        tail = data[-len(GIMBAL_PROMPT):]
                    continue
                tail = b""
                text = message(point)
                if port.write(text.encode("ascii")) != len(text):
                    raise serial.SerialException("Incomplete UART write")
                self._status = replace(self._status, sent=text.strip(), received="")
                self._listen(port, stop, point)
        except (serial.SerialException, OSError) as error:
            with self._changed:
                self._wanted = None
                self._status = LinkStatus(error=str(error))
        finally:
            port.close()

    def _listen(self, port: Port, stop: threading.Event, point: Command) -> None:
        """Ignore the terminal echo and repeated prompts around the PIC's reply."""
        deadline = time.monotonic() + self._interval_s
        text = ""
        while time.monotonic() < deadline and not stop.is_set():
            text += port.read(max(1, port.in_waiting)).decode("ascii", errors="replace")
            if isinstance(point, Angles):
                while "\n" in text:
                    line, text = text.split("\n", 1)
                    line = line.strip()
                    if line.startswith("ERR") or line == f"X={point.pan} Y={point.tilt}":
                        self._status = replace(self._status, received=line)
            elif text.strip():
                self._status = replace(self._status, received=text.strip().splitlines()[-1])


class SimulatedPic:
    """Stands in for the PIC: acknowledges each position, no hardware needed."""

    def __init__(self):
        self._output = b""

    @property
    def in_waiting(self) -> int:
        return len(self._output)

    def write(self, data: bytes) -> int:
        if match := re.fullmatch(rb"(-?\d+),(-?\d+)\n", data):
            self._output += b"X=" + match[1] + b" Y=" + match[2] + b"\r\n"
        else:
            self._output += b"OK " + data
        return len(data)

    def read(self, size: int) -> bytes:
        if not self._output:
            time.sleep(READ_POLL_S)
        data, self._output = self._output[:size], self._output[size:]
        return data

    def close(self) -> None:
        pass
