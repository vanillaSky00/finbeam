"""The laser section of fish-ui: serial connection, auto-aim, manual positions, tank edges."""

import html
import threading

import gradio as gr
import serial

from fishvision.camera_to_laser import Angles
from fishvision.config import TankEdges
from fishvision.link import SIMULATED_PORT, Command, PicLink, available_ports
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

    def follow(
        self, point: Command | None, *, tank: TankEdges | None = None, from_video: bool = False
    ) -> None:
        """Discard automatic updates when input ends or the tank changes mid-frame."""
        with self._lock:
            if not self.auto or (tank is not None and tank != self.tank):
                return
            if point is None or (from_video and self.link.status.port != SIMULATED_PORT):
                self.link.cancel_pending()
            else:
                self.link.send(point)

    def send_by_hand(self, point: Command) -> None:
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


def build_laser_panel(
    laser: LaserControl, ui: gr.Blocks, *, angle_mode: bool
) -> tuple[gr.Button, gr.Textbox]:
    """Returns the "next fish" button and the target color box: which fish there are is
    up to the caller."""
    title = "雙軸雲台 · UART 角度" if angle_mode else "UART 座標"
    with gr.Accordion(title, open=True, elem_classes="laser"):
        status = gr.HTML(lambda: status_html(laser))
        with gr.Row():
            with gr.Column(min_width=200):
                port = gr.Dropdown(_port_choices(), value=SIMULATED_PORT, label="串列埠")
                with gr.Row(elem_classes="actions"):
                    connect = gr.Button("連線", variant="primary", min_width=50)
                    disconnect = gr.Button("斷線", min_width=50)
                    rescan = gr.Button("重新掃描", min_width=80)
            with gr.Column(min_width=200):
                with gr.Row():
                    if angle_mode:
                        x = _angle_input("水平角 °（右正）")
                        y = _angle_input("俯仰角 °（上正）")
                    else:
                        x = _position_input("X（0 左，1 右）")
                        y = _position_input("Y（0 上，1 下）")
                with gr.Row(elem_classes="actions"):
                    send = gr.Button("送出角度" if angle_mode else "送出位置", min_width=80)
                    center = gr.Button("雲台回正" if angle_mode else "送魚缸中心", min_width=80)
        with gr.Row(elem_classes="actions aim"):
            auto = gr.Checkbox(
                value=lambda: laser.auto,  # a reloaded page must show the real state
                label="自動跟隨",
                info="實體輸出只接鏡頭，影片限模擬",
                min_width=200,
            )
            next_fish = gr.Button("換下一隻魚", min_width=120)
            target_color = gr.Textbox(
                label="目標顏色",
                placeholder="y 黃・g 綠・b 藍・r 紅，空白＝任何魚",
                max_lines=1,
                min_width=160,
            )

    def open_link(name):
        laser.set_auto(False)
        try:
            laser.link.connect(name)
        except (serial.SerialException, OSError) as error:
            raise gr.Error(f"連不上 {name}：{error}") from error
        return status_html(laser), False

    def close_link():
        laser.set_auto(False)
        laser.link.disconnect()
        return status_html(laser), False

    def send_by_hand(x_value, y_value):
        if laser.link.status.port is None:
            raise gr.Error("請先選串列埠或模擬模式，再按連線。")
        if x_value is None or y_value is None:
            raise gr.Error("請填入兩個數值。")
        if angle_mode:
            if not all(-90 <= v <= 90 and float(v).is_integer() for v in (x_value, y_value)):
                raise gr.Error("角度必須是 -90 到 90 之間的整數。")
            laser.send_by_hand(Angles(int(x_value), int(y_value)))
        else:
            laser.send_by_hand(TankPoint(float(x_value), float(y_value)))
        return False

    connect.click(open_link, port, [status, auto], show_progress="hidden")
    disconnect.click(close_link, None, [status, auto], show_progress="hidden")
    rescan.click(lambda: gr.update(choices=_port_choices()), None, port)
    ui.load(lambda: gr.update(choices=_port_choices()), None, port)
    auto.change(laser.set_auto, auto, None, queue=False)
    send.click(send_by_hand, [x, y], auto, show_progress="hidden")
    neutral = 0 if angle_mode else 0.5
    center.click(lambda: (neutral, neutral), None, [x, y], show_progress="hidden").then(
        send_by_hand, [x, y], auto, show_progress="hidden"
    )
    gr.Timer(STATUS_REFRESH_S).tick(
        lambda: status_html(laser), None, status, show_progress="hidden", queue=False
    )
    return next_fish, target_color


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
        simulated = status.port == SIMULATED_PORT
        title = "模擬模式" if simulated else f"串列埠已開啟 {status.port}"
        lines = [
            f"最後送出：{status.sent or '還沒送過'}",
            f"PIC 回覆：{status.received or '沒有'}",
        ]
        if not simulated and not status.sent:
            lines.append(
                "已收到雲台提示，尚未測試傳送" if status.prompt_seen else "尚未收到雲台提示"
            )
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


def _angle_input(label: str) -> gr.Number:
    return gr.Number(value=0, minimum=-90, maximum=90, step=1, precision=0, label=label, min_width=100)
