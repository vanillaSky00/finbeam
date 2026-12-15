import gradio as gr
import pytest

from fishvision.config import TankEdges
from fishvision.laser_panel import LaserControl, status_html
from fishvision.link import LinkStatus
from fishvision.tank import TankPoint

FISH = TankPoint(0.75, 0.25)


class FakeLink:
    def __init__(self):
        self.status = LinkStatus(port="COM9")
        self.sent: list[TankPoint] = []

    def send(self, point):
        self.sent.append(point)


def laser_control() -> LaserControl:
    return LaserControl(TankEdges(), FakeLink())


def test_auto_aim_is_off_until_asked():
    laser = laser_control()
    laser.follow(FISH)
    assert laser.link.sent == []


def test_auto_aim_follows_the_fish_and_ignores_empty_frames():
    laser = laser_control()
    laser.set_auto(True)
    laser.follow(None)
    laser.follow(FISH)
    assert laser.link.sent == [FISH]


def test_manual_position_switches_auto_aim_off():
    laser = laser_control()
    laser.set_auto(True)
    laser.send_by_hand(TankPoint(0.5, 0.5))
    laser.follow(FISH)
    assert laser.link.sent == [TankPoint(0.5, 0.5)]


def test_tank_edges_are_set_in_percent():
    laser = laser_control()
    laser.set_tank_percent(left=10, right=90, top=20, bottom=70)
    assert laser.tank == TankEdges(left=0.1, top=0.2, right=0.9, bottom=0.7)


def test_crossed_tank_edges_are_rejected_and_change_nothing():
    laser = laser_control()
    with pytest.raises(gr.Error):
        laser.set_tank_percent(left=60, right=40, top=0, bottom=100)
    assert laser.tank == TankEdges()


def test_status_escapes_text_from_the_serial_port():
    laser = laser_control()
    laser.link.status = LinkStatus(port="COM9", sent="0.5,0.5", received="ERR <b>")
    assert "ERR &lt;b&gt;" in status_html(laser)
