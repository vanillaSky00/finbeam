"""Messages match the serial protocol in docs/architecture.md."""

import time

import pytest
import serial

from fishvision.camera_to_laser import Angles
from fishvision.link import SIMULATED_PORT, GimbalLink, SimulatedGimbal


class RecordingGimbal(SimulatedGimbal):
    def __init__(self):
        super().__init__()
        self.commands: list[bytes] = []
        self.closed = False

    def write(self, data: bytes) -> int:
        self.commands.append(data)
        return super().write(data)

    def close(self) -> None:
        self.closed = True


class DroppingGimbal(RecordingGimbal):
    """Loses the first command, as the PIC does when it is busy printing."""

    def write(self, data: bytes) -> int:
        if not self.commands:
            self.commands.append(data)
            return len(data)
        return super().write(data)


class UnpluggedGimbal(RecordingGimbal):
    def write(self, data: bytes) -> int:
        raise serial.SerialException("device removed")


def connected(port) -> GimbalLink:
    link = GimbalLink(opener=lambda name: port)
    link.connect("COM9")
    return link


def wait_for(condition) -> None:
    deadline = time.monotonic() + 5
    while not condition():
        assert time.monotonic() < deadline, "timed out"
        time.sleep(0.01)


def test_sends_whole_degrees_and_reads_the_reply():
    port = RecordingGimbal()
    link = connected(port)
    link.aim(Angles(12, -5))
    wait_for(lambda: link.status.confirmed)
    assert port.commands == [b"12,-5\n"]
    assert link.status.reply == "X=12 Y=-5"


def test_only_the_newest_angles_are_sent_while_the_pic_is_busy():
    port = RecordingGimbal()
    link = connected(port)
    link.aim(Angles(1, 1))
    wait_for(lambda: port.commands)
    for x in range(2, 20):
        link.aim(Angles(x, 0))
    wait_for(lambda: link.status.confirmed and link.status.sent == Angles(19, 0))
    assert port.commands == [b"1,1\n", b"19,0\n"]


def test_lost_command_is_cleared_and_sent_again():
    port = DroppingGimbal()
    link = connected(port)
    link.aim(Angles(3, 4))
    wait_for(lambda: link.status.confirmed)
    assert port.commands == [b"3,4\n", b"\n", b"3,4\n"]


def test_angles_are_limited_to_the_servo_range():
    port = RecordingGimbal()
    link = connected(port)
    link.aim(Angles(120, -200))
    wait_for(lambda: link.status.confirmed)
    assert port.commands == [b"90,-90\n"]


def test_unplugged_adapter_disconnects_with_an_error():
    port = UnpluggedGimbal()
    link = connected(port)
    link.aim(Angles(0, 0))
    wait_for(lambda: link.status.port is None)
    assert "device removed" in link.status.error
    wait_for(lambda: port.closed)


def test_disconnect_closes_the_port_and_ignores_later_angles():
    port = RecordingGimbal()
    link = connected(port)
    link.disconnect()
    link.aim(Angles(1, 1))
    assert port.closed
    assert port.commands == []
    assert link.status.port is None


def test_unknown_port_is_reported():
    with pytest.raises(serial.SerialException):
        GimbalLink().connect("NO_SUCH_PORT")


def test_simulated_mode_needs_no_hardware():
    link = GimbalLink()
    link.connect(SIMULATED_PORT)
    link.aim(Angles(7, 8))
    wait_for(lambda: link.status.confirmed)
    link.disconnect()
