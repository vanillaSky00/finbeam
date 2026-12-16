import gradio as gr
import pytest

from fishvision.camera_to_laser import Angles
from fishvision.config import TankEdges
from fishvision.laser_panel import LaserControl, status_html
from fishvision.link import SIMULATED_PORT, LinkStatus
from fishvision.tank import TankPoint

FISH = TankPoint(0.75, 0.25)


class FakeLink:
    def __init__(self):
        self.status = LinkStatus(port="COM9")
        self.sent: list[TankPoint] = []
        self.pending = None

    def send(self, point):
        self.sent.append(point)
        self.pending = point

    def cancel_pending(self):
        self.pending = None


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


def test_video_angles_can_only_go_to_simulation():
    laser = laser_control()
    laser.set_auto(True)
    laser.follow(Angles(1, 2), from_video=True)
    assert not laser.link.sent
    laser.link.status = LinkStatus(port=SIMULATED_PORT)
    laser.follow(Angles(1, 2), from_video=True)
    assert laser.link.sent == [Angles(1, 2)]


@pytest.mark.parametrize("event", ["lost", "disabled", "tank_changed"])
def test_obsolete_automatic_position_is_discarded(event):
    laser = laser_control()
    laser.set_auto(True)
    laser.follow(FISH)
    assert laser.link.pending == FISH
    if event == "lost":
        laser.follow(None)
    elif event == "disabled":
        laser.set_auto(False)
    else:
        laser.set_tank_percent(10, 90, 20, 70)
    assert laser.link.pending is None


def test_manual_position_survives_checkbox_update_and_end_of_stream():
    laser = laser_control()
    laser.set_auto(True)
    laser.follow(FISH)
    manual = TankPoint(0.5, 0.5)
    laser.send_by_hand(manual)
    laser.set_auto(False)
    laser.follow(None)
    assert laser.link.pending == manual


def test_frame_based_on_old_edges_cannot_replace_a_newer_position():
    laser = laser_control()
    laser.set_auto(True)
    previous = laser.tank
    laser.set_tank_percent(10, 90, 20, 70)
    laser.follow(FISH, tank=laser.tank)
    laser.follow(TankPoint(0.5, 0.5), tank=previous)
    assert laser.link.sent == [FISH]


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


def test_idle_prompt_status_does_not_claim_a_motor_reply():
    laser = laser_control()
    assert "尚未收到雲台提示" in status_html(laser)
    laser.link.status = LinkStatus(port="COM9", prompt_seen=True)
    assert "已收到雲台提示，尚未測試傳送" in status_html(laser)
    laser.link.status = LinkStatus(port=SIMULATED_PORT)
    assert "雲台提示" not in status_html(laser)
