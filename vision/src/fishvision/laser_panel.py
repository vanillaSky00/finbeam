"""The laser section of fish-ui: serial connection, auto-aim, manual positions, tank edges."""

import html
import threading

import gradio as gr
import serial

from fishvision.config import TankEdges
from fishvision.link import SIMULATED_PORT, PicLink, available_ports
from fishvision.tank import TankPoint

STATUS_REFRESH_S = 0.5
MIN_TANK_PERCENT = 5


class LaserControl:
    """What the panel's buttons and the video loop share."""

    def __init__(self, tank: TankEdges, link: PicLink):
        self.link = link
        self.tank = tank
        self.auto = False
        self._lock = threading.Lock()

    def set_auto(self, auto: bool) -> None:
        with self._lock:
            if self.auto and not auto:
                self.link.cancel_pending()
            self.auto = auto

    def follow(self, point: TankPoint | None, *, tank: TankEdges | None = None) -> None:
        """Discard automatic updates when input ends or the tank changes mid-frame."""
        with self._lock:
            if not self.auto or (tank is not None and tank != self.tank):
                return
            if point is None:
                self.link.cancel_pending()
            else:
                self.link.send(point)

    def send_by_hand(self, point: TankPoint) -> None:
        """Manual positions win: auto-aim would overwrite them on the next frame."""
        with self._lock:
            self.auto = False
            self.link.send(point)

    def set_tank_percent(self, left: float, right: float, top: float, bottom: float) -> None:
        if right - left < MIN_TANK_PERCENT or bottom - top < MIN_TANK_PERCENT:
            raise gr.Error("魚缸範圍不對：右邊要大於左邊，下面要大於上面。")
        with self._lock:
            self.tank = TankEdges(left / 100, top / 100, right / 100, bottom / 100)
            if self.auto:
                self.link.cancel_pending()


def build_laser_panel(laser: LaserControl, ui: gr.Blocks) -> gr.Button:
    """Returns the "next fish" button: which fish there are is up to the caller."""
    with gr.Accordion("雷射控制", open=True, elem_classes="laser"):
        status = gr.HTML(lambda: status_html(laser))
        with gr.Row():
            with gr.Column(min_width=200):
                port = gr.Dropdown(_port_choices(), value=SIMULATED_PORT, label="COM port")
                with gr.Row(elem_classes="actions"):
                    connect = gr.Button("連線", variant="primary", min_width=50)
                    disconnect = gr.Button("斷線", min_width=50)
                    rescan = gr.Button("重新掃描", min_width=80)
            with gr.Column(min_width=200):
                with gr.Row():
                    x = _position_input("X（0 左，1 右）")
                    y = _position_input("Y（0 上，1 下）")
                with gr.Row(elem_classes="actions"):
                    send = gr.Button("送出位置", min_width=80)
                    center = gr.Button("送魚缸中心", min_width=80)
        with gr.Row(elem_classes="actions aim"):
            auto = gr.Checkbox(
                value=lambda: laser.auto,  # a reloaded page must show the real state
                label="自動瞄準",
                info="播放時一直送出瞄準的那隻魚的位置",
                min_width=200,
            )
            next_fish = gr.Button("換下一隻魚", min_width=120)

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

    def send_by_hand(x_ratio, y_ratio):
        if laser.link.status.port is None:
            raise gr.Error("還沒連線。先選 COM port 或模擬模式，再按連線。")
        laser.send_by_hand(TankPoint(float(x_ratio or 0), float(y_ratio or 0)))
        return False

    connect.click(open_link, port, status, show_progress="hidden")
    disconnect.click(close_link, None, [status, auto], show_progress="hidden")
    rescan.click(lambda: gr.update(choices=_port_choices()), None, port)
    ui.load(lambda: gr.update(choices=_port_choices()), None, port)
    auto.change(laser.set_auto, auto, None, queue=False)
    send.click(send_by_hand, [x, y], auto, show_progress="hidden")
    center.click(lambda: (0.5, 0.5), None, [x, y], show_progress="hidden").then(
        send_by_hand, [x, y], auto, show_progress="hidden"
    )
    gr.Timer(STATUS_REFRESH_S).tick(
        lambda: status_html(laser), None, status, show_progress="hidden", queue=False
    )
    return next_fish


def build_tank_edges(laser: LaserControl) -> None:
    gr.HTML('<p class="footnote">拉到藍框對準魚缸正面玻璃的四邊（%）。</p>')
    with gr.Row(elem_classes="edges"):
        edges = [
            gr.Slider(
                0,
                100,
                step=0.5,
                label=label,
                value=lambda read=read: read(laser.tank) * 100,
                min_width=180,
            )
            for label, read in (
                ("左邊", lambda tank: tank.left),
                ("右邊", lambda tank: tank.right),
                ("上面", lambda tank: tank.top),
                ("下面", lambda tank: tank.bottom),
            )
        ]
    for edge in edges:
        edge.change(laser.set_tank_percent, edges, None, trigger_mode="always_last")


def status_html(laser: LaserControl) -> str:
    status = laser.link.status
    if status.port is None:
        title = "連線中斷" if status.error else "未連線"
        lines = [status.error or "沒接硬體時可以選模擬模式"]
    else:
        title = "模擬模式" if status.port == SIMULATED_PORT else f"已連線 {status.port}"
        lines = [
            f"最後送出：{status.sent or '還沒送過'}",
            f"PIC 回覆：{status.received or '沒有'}",
        ]
    if laser.tank == TankEdges():
        lines.append("還沒標魚缸範圍，目前把整個畫面當成魚缸")
    empty = " readout--empty" if status.port is None else ""
    body = "".join(f'<p class="readout-note">{html.escape(line)}</p>' for line in lines)
    return f'<div class="readout{empty}"><p class="readout-title">{title}</p>{body}</div>'


def _port_choices() -> list[tuple[str, str]]:
    found = [(f"{device}：{description}", device) for device, description in available_ports()]
    return [("模擬模式（不用接硬體）", SIMULATED_PORT), *found]


def _position_input(label: str) -> gr.Number:
    return gr.Number(
        value=0.5, minimum=0, maximum=1, step=0.05, label=label, min_width=100
    )
