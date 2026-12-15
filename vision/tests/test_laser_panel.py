import pytest

from fishvision.camera_to_laser import Angles
from fishvision.config import LaserOffset
from fishvision.detect_fish import Box, TrackedFish
from fishvision.fish_position import LocatedFish, Position
from fishvision.laser_panel import LaserControl, status_html
from fishvision.link import LinkStatus

FISH_AT_45_RIGHT = LocatedFish(TrackedFish(1, Box(0, 0, 10, 10), 0.9), Position(20, 0, 20))


class FakeLink:
    def __init__(self):
        self.status = LinkStatus(port="COM9")
        self.aimed: list[Angles] = []

    def aim(self, angles):
        self.aimed.append(angles)


def laser_control() -> LaserControl:
    return LaserControl(LaserOffset(), FakeLink())


def test_auto_aim_is_off_until_asked():
    laser = laser_control()
    laser.follow(FISH_AT_45_RIGHT)
    assert laser.link.aimed == []


def test_auto_aim_follows_the_fish_and_ignores_empty_frames():
    laser = laser_control()
    laser.set_auto(True)
    laser.follow(None)
    laser.follow(FISH_AT_45_RIGHT)
    assert laser.link.aimed == [Angles(45, 0)]


@pytest.mark.parametrize("state", [{"waiting": True}, {"confirmed": True}])
def test_angles_already_sent_are_not_sent_again(state):
    laser = laser_control()
    laser.set_auto(True)
    laser.link.status = LinkStatus("COM9", Angles(45, 0), **state)
    laser.follow(FISH_AT_45_RIGHT)
    assert laser.link.aimed == []


def test_angles_without_a_reply_are_sent_again():
    laser = laser_control()
    laser.set_auto(True)
    laser.link.status = LinkStatus("COM9", Angles(45, 0))
    laser.follow(FISH_AT_45_RIGHT)
    assert laser.link.aimed == [Angles(45, 0)]


def test_manual_angles_switch_auto_aim_off():
    laser = laser_control()
    laser.set_auto(True)
    laser.aim_by_hand(Angles(10, 0))
    laser.follow(FISH_AT_45_RIGHT)
    assert laser.link.aimed == [Angles(10, 0)]


def test_status_escapes_text_from_the_serial_port():
    laser = laser_control()
    laser.link.status = LinkStatus(port="COM9", sent=Angles(1, 2), reply="ERR <b>")
    assert "ERR &lt;b&gt;" in status_html(laser)
