"""Messages match the serial protocol in docs/architecture.md."""

import time

import pytest
import serial

from fishvision.camera_to_laser import Angles
from fishvision.link import SIMULATED_PORT, PicLink, SimulatedPic
from fishvision.tank import TankPoint


class RecordingPic(SimulatedPic):
    def __init__(self):
        super().__init__()
        self.messages: list[bytes] = []
        self.closed = False

    def write(self, data: bytes) -> int:
        self.messages.append(data)
        return super().write(data)

    def close(self) -> None:
        self.closed = True


class SilentPic(RecordingPic):
    def write(self, data: bytes) -> int:
        self.messages.append(data)
        return len(data)


class UnpluggedPic(RecordingPic):
    def write(self, data: bytes) -> int:
        raise serial.SerialException("device removed")


def connected(port) -> PicLink:
    link = PicLink(opener=lambda name, baud: port, interval_s=0.1)
    link.connect("COM9")
    return link


def wait_for(condition) -> None:
    deadline = time.monotonic() + 5
    while not condition():
        assert time.monotonic() < deadline, "timed out"
        time.sleep(0.005)


def test_sends_the_position_and_shows_the_reply():
    port = RecordingPic()
    link = connected(port)
    link.send(TankPoint(0.75, 0.25))
    wait_for(lambda: link.status.received)
    assert port.messages == [b"0.750,0.250\n"]
    assert link.status.received == "OK 0.750,0.250"


def test_only_the_newest_position_is_sent_after_the_pause():
    port = RecordingPic()
    link = connected(port)
    link.send(TankPoint(0, 0))
    wait_for(lambda: port.messages)
    for step in range(1, 10):
        link.send(TankPoint(step / 10, 0))
    wait_for(lambda: len(port.messages) == 2)
    time.sleep(0.2)
    assert port.messages == [b"0.000,0.000\n", b"0.900,0.000\n"]


def test_cancel_discards_queued_data_and_keeps_the_connection_open():
    port = RecordingPic()
    link = connected(port)
    try:
        link.send(TankPoint(0.1, 0.1))
        wait_for(lambda: link.status.received)
        link.send(TankPoint(0.2, 0.2))
        link.cancel_pending()
        time.sleep(0.2)
        assert len(port.messages) == 1
        link.send(TankPoint(0.3, 0.3))
        wait_for(lambda: len(port.messages) == 2)
        assert port.messages[-1] == b"0.300,0.300\n"
    finally:
        link.disconnect()


def test_a_pic_that_never_answers_still_gets_positions():
    port = SilentPic()
    link = connected(port)
    link.send(TankPoint(0.1, 0.1))
    wait_for(lambda: len(port.messages) == 1)
    link.send(TankPoint(0.2, 0.2))
    wait_for(lambda: len(port.messages) == 2)


def test_unplugged_adapter_disconnects_with_an_error():
    port = UnpluggedPic()
    link = connected(port)
    link.send(TankPoint(0, 0))
    wait_for(lambda: link.status.port is None)
    assert "device removed" in link.status.error
    wait_for(lambda: port.closed)


def test_disconnect_closes_the_port_and_ignores_later_positions():
    port = RecordingPic()
    link = connected(port)
    link.disconnect()
    link.send(TankPoint(0, 0))
    assert port.closed
    assert port.messages == []
    assert link.status.port is None


def test_port_is_opened_at_the_configured_baud_rate():
    opened = []
    link = PicLink(baud=9600, opener=lambda *args: opened.append(args) or RecordingPic())
    link.connect("COM9")
    assert opened == [("COM9", 9600)]


def test_unknown_port_is_reported():
    with pytest.raises(serial.SerialException):
        PicLink().connect("NO_SUCH_PORT")


def test_simulated_mode_needs_no_hardware():
    link = PicLink()
    link.connect(SIMULATED_PORT)
    link.send(TankPoint(0.5, 0.5))
    wait_for(lambda: link.status.received)
    link.disconnect()


def test_signed_integer_command_and_simulated_gimbal_reply():
    port = RecordingPic()
    link = connected(port)
    try:
        link.send(Angles(-12, 7))
        wait_for(lambda: link.status.received)
        assert port.messages == [b"-12,7\n"]
        assert link.status.received == "X=-12 Y=7"
    finally:
        link.disconnect()


def test_idle_prompt_distinguishes_an_open_port_from_a_transmitting_pic():
    class IdlePic(RecordingPic):
        def read(self, size):
            return super().read(min(size, 12))

    port = IdlePic()
    port._output = b"\rEnter angle X,Y (s = scan): "
    link = connected(port)
    try:
        wait_for(lambda: link.status.prompt_seen)
        assert not link.status.sent and not link.status.received
        assert port.messages == []
        link.send(Angles(0, 0))
        wait_for(lambda: link.status.received == "X=0 Y=0")
        assert port.messages == [b"0,0\n"]
    finally:
        link.disconnect()
    assert not link.status.prompt_seen


@pytest.mark.parametrize("reply", [b"X=2 Y=-4", b"ERR: type X,Y in degrees, or s"])
def test_terminal_echo_and_prompts_do_not_overwrite_reply(reply):
    class Terminal(RecordingPic):
        def write(self, data):
            self._output = (
                b"\rEnter angle X,Y (s = scan): 2,-4\r\nX=0 Y=0\r\n"
                + reply
                + b"\r\n\rEnter angle X,Y (s = scan): "
            )
            return len(data)

        def read(self, size):
            return super().read(2)  # serial input can split any line

    port = Terminal()
    link = connected(port)
    try:
        link.send(Angles(2, -4))
        wait_for(lambda: link.status.received and not port.in_waiting)
        assert link.status.received == reply.decode()
    finally:
        link.disconnect()
