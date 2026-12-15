"""The laser section of fish-ui: serial connection, auto-aim and manual angles."""

import html

import gradio as gr
import serial

from fishvision.camera_to_laser import Angles, aim_angles
from fishvision.config import LaserOffset
from fishvision.fish_position import LocatedFish
from fishvision.link import MAX_ANGLE_DEG, SIMULATED_PORT, GimbalLink, available_ports

STATUS_REFRESH_S = 0.5


class LaserControl:
    """What the panel's buttons and the video loop share."""

    def __init__(self, offset: LaserOffset, link: GimbalLink | None = None):
        self.link = link or GimbalLink()
        self.offset = offset
        self.auto = False

    def set_auto(self, auto: bool) -> None:
        self.auto = auto

    def follow(self, target: LocatedFish | None) -> None:
        """Called for every analysed frame; sends only when the angles change."""
        if not self.auto or target is None:
            return
        angles = aim_angles(target.position, self.offset)
        status = self.link.status
        on_its_way = status.sent == angles and (status.waiting or status.confirmed)
        if angles is not None and not on_its_way:
            self.link.aim(angles)

    def aim_by_hand(self, angles: Angles) -> None:
        """Manual angles win: auto-aim would overwrite them on the next frame."""
        self.auto = False
        self.link.aim(angles)


def build_laser_panel(laser: LaserControl, ui: gr.Blocks) -> None:
    with gr.Accordion("雷射控制", open=True):
        status = gr.HTML(lambda: status_html(laser))
        port = gr.Dropdown(_port_choices(), value=SIMULATED_PORT, label="COM port")
        with gr.Row(elem_classes="actions"):
            connect = gr.Button("連線", variant="primary", min_width=80)
            disconnect = gr.Button("斷線", min_width=80)
            rescan = gr.Button("重新掃描", min_width=80)
        auto = gr.Checkbox(
            value=lambda: laser.auto,  # a reloaded page must show the real state
            label="自動瞄準",
            info="鏡頭或影片播放時，讓雷射跟著魚。沒看到魚就不送",
        )
        with gr.Row():
            x = _angle_input("X 角度", "往右為正")
            y = _angle_input("Y 角度", "往上為正")
        with gr.Row(elem_classes="actions"):
            send = gr.Button("送出角度", min_width=80)
            center = gr.Button("回到 0,0", min_width=80)

    def open_link(name):
        try:
            laser.link.connect(name)
        except (serial.SerialException, OSError) as error:
            raise gr.Error(f"連不上 {name}：{error}") from error
        return status_html(laser)

    def close_link():
        laser.set_auto(False)
        laser.link.disconnect()
        return status_html(laser), False

    def send_by_hand(x_deg, y_deg):
        if laser.link.status.port is None:
            raise gr.Error("還沒連線。先選 COM port 或模擬模式，再按連線。")
        laser.aim_by_hand(Angles(int(x_deg or 0), int(y_deg or 0)))
        return False

    connect.click(open_link, port, status, show_progress="hidden")
    disconnect.click(close_link, None, [status, auto], show_progress="hidden")
    rescan.click(lambda: gr.update(choices=_port_choices()), None, port)
    ui.load(lambda: gr.update(choices=_port_choices()), None, port)
    auto.change(laser.set_auto, auto, None, queue=False)
    send.click(send_by_hand, [x, y], auto, show_progress="hidden")
    center.click(lambda: (0, 0), None, [x, y], show_progress="hidden").then(
        send_by_hand, [x, y], auto, show_progress="hidden"
    )
    gr.Timer(STATUS_REFRESH_S).tick(
        lambda: status_html(laser), None, status, show_progress="hidden", queue=False
    )


def status_html(laser: LaserControl) -> str:
    status = laser.link.status
    if status.port is None:
        title = "連線中斷" if status.error else "未連線"
        lines = [status.error or "沒接硬體時可以選模擬模式"]
    else:
        title = "模擬模式" if status.port == SIMULATED_PORT else f"已連線 {status.port}"
        lines = _traffic_lines(laser)
    if laser.offset == LaserOffset():
        lines.append("雷射和鏡頭的距離還沒量（config.yaml 的 laser.offset_cm）")
    empty = " readout--empty" if status.port is None else ""
    body = "".join(f'<p class="readout-note">{html.escape(line)}</p>' for line in lines)
    return f'<div class="readout{empty}"><p class="readout-title">{title}</p>{body}</div>'


def _traffic_lines(laser: LaserControl) -> list[str]:
    status = laser.link.status
    if status.sent is None:
        return ["還沒送過指令"]
    reply = "等待中" if status.waiting else status.reply or "沒有回覆，檢查接線和電源"
    return [f"最後送出：{status.sent.x_deg},{status.sent.y_deg}", f"韌體回覆：{reply}"]


def _port_choices() -> list[tuple[str, str]]:
    found = [(f"{device}：{description}", device) for device, description in available_ports()]
    return [("模擬模式（不用接硬體）", SIMULATED_PORT), *found]


def _angle_input(label: str, info: str) -> gr.Number:
    return gr.Number(
        value=0,
        precision=0,
        minimum=-MAX_ANGLE_DEG,
        maximum=MAX_ANGLE_DEG,
        label=label,
        info=info,
        min_width=100,
    )
