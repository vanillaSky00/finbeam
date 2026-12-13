"""Web control panel for fish detection: the real camera, plus videos and photos for testing.

    uv run fish-ui          # opens http://127.0.0.1:7860 in the browser

Three tabs (camera, video, photo) share one set of controls (confidence, which fish to aim at, how z is worked
out). Each shows the picture with boxes and a red crosshair on the target, plus a table
of every fish's position.
"""

import time
from dataclasses import dataclass, replace
from pathlib import Path

import cv2
import gradio as gr
import numpy as np

from fishvision.config import FishSettings, load_settings
from fishvision.detect_fish import FishDetector, TrackedFish
from fishvision.fish_position import (
    DEFAULT_HORIZONTAL_FOV_DEG,
    ApparentSizeDepth,
    DepthEstimator,
    FixedDepth,
    Lens,
    LocatedFish,
    locate,
)
from fishvision.main import CAMERA_BACKEND, FpsMeter
from fishvision.target import TargetRule, aim_point, choose_target, draw_crosshair
from fishvision.viewer import Viewer

TABLE_HEADERS = [
    "編號",
    "信心度",
    "畫面位置 (px)",
    "x (cm)",
    "y (cm)",
    "z (cm)",
    "目標",
]
TARGET_RULES = {
    "最有把握的魚": TargetRule.MOST_CONFIDENT,
    "最靠近畫面中央的魚": TargetRule.NEAREST_CENTER,
    "看起來最大的魚": TargetRule.BIGGEST,
}
DEPTH_FIXED = "固定距離（魚都差不多遠）"
DEPTH_SIZE = "用魚的大小估（越小越遠）"
VIDEO_MAX_FPS = 15
MODELS = {
    "n（最快，但較容易漏魚）": "yolov8n-oiv7.pt",
    "s（建議，速度和準度平衡）": "yolov8s-oiv7.pt",
    "m（最準，但較慢）": "yolov8m-oiv7.pt",
}
NO_FISH_TEXT = "畫面裡沒找到魚。把信心度調低，或讓魚離鏡頭近一點。"
CAMERA_HINT_ZH = (
    "換個鏡頭編號試試；關掉 Teams、Zoom 等正在用鏡頭的程式；"
    "Windows 到「設定 > 隱私權與安全性 > 相機」開啟「讓桌面應用程式存取相機」。"
)
WAITING_TEXT = "選一個來源開始：鏡頭按「開始」，或放一段測試影片、一張測試照片。"
STYLE_PATH = Path(__file__).with_name("app.css")
THEME = gr.themes.Base(
    primary_hue=gr.themes.colors.teal,
    neutral_hue=gr.themes.colors.slate,
    radius_size=gr.themes.sizes.radius_sm,
    font=[gr.themes.GoogleFont("Noto Sans TC"), "Microsoft JhengHei", "sans-serif"],
).set(
    body_background_fill="#eef2f0",
    body_text_color="#13313a",
    block_background_fill="#ffffff",
    block_border_color="#d5dedb",
    block_label_text_color="#4d6870",
    block_title_text_color="#13313a",
    button_primary_background_fill="#2b6f77",
    button_primary_background_fill_hover="#1d555c",
    button_primary_text_color="#ffffff",
    button_secondary_background_fill="#e4dccb",
    button_secondary_background_fill_hover="#d8ceb8",
    button_secondary_text_color="#13313a",
    slider_color="#2b6f77",
    checkbox_background_color_selected="#2b6f77",
    color_accent="#2b6f77",
    color_accent_soft="#dbe9e8",
)
FOOTER_HINT = "red crosshair = target"


@dataclass(frozen=True)
class Controls:
    model: str
    confidence: float
    target_rule: TargetRule
    depth: DepthEstimator
    fov_deg: float


class Analyzer:
    """One detector + viewer. Use one per tab so tracking IDs don't mix between sources."""

    def __init__(self, fish_settings: FishSettings, trail_frames: int):
        self._fish_settings = fish_settings
        self._detector = FishDetector(fish_settings)
        self._trail_frames = trail_frames
        self._viewer = Viewer(trail_frames, warnings=[])
        self._meter = FpsMeter()

    def restart(self) -> None:
        """Call before a new video so IDs start at 1 and old trails disappear."""
        self._detector.reset_tracking()
        self._viewer = Viewer(self._trail_frames, warnings=[])
        self._meter = FpsMeter()

    def analyze(self, rgb: np.ndarray, controls: Controls, still: bool):
        """rgb frame in, (annotated rgb, table rows, target text) out."""
        frame = cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR)
        self._use_model(controls.model)
        self._detector.confidence = controls.confidence
        found = self._detector.detect(frame) if still else self._detector.track(frame)
        height, width = frame.shape[:2]
        lens = Lens.from_fov((width, height), controls.fov_deg)
        located = [
            LocatedFish(fish, locate(fish.box, lens, controls.depth)) for fish in found
        ]
        target = choose_target(located, (width, height), controls.target_rule)

        fps = 0.0 if still else self._meter.tick()
        canvas = self._viewer.render(frame, located, fps, FOOTER_HINT)
        if target is not None:
            draw_crosshair(canvas, aim_point(target))
        annotated = cv2.cvtColor(canvas, cv2.COLOR_BGR2RGB)
        return annotated, _table(located, target), _target_html(target)

    def _use_model(self, model: str) -> None:
        if model != self._fish_settings.model:
            self._fish_settings = replace(self._fish_settings, model=model)
            self._detector = FishDetector(self._fish_settings)


class LiveControls:
    """Latest control values, so sliders moved during playback take effect on the next frame."""

    def __init__(self):
        self.raw: tuple = ()
        self.photo_tab_open = False

    def set(self, *raw) -> None:
        self.raw = raw


def play(
    capture: cv2.VideoCapture,
    analyzer: Analyzer,
    live: LiveControls,
    max_fps: float | None,
):
    """Yield analysed frames from a camera or video until it ends or the user presses stop."""
    analyzer.restart()
    min_gap = 1 / max_fps if max_fps else 0.0
    try:
        while True:
            started = time.perf_counter()
            grabbed, frame = capture.read()
            if not grabbed:
                return
            rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            yield analyzer.analyze(rgb, _controls(*live.raw), still=False)
            time.sleep(max(0.0, min_gap - (time.perf_counter() - started)))
    finally:
        capture.release()


def _table(located: list[LocatedFish], target: LocatedFish | None) -> list[list]:
    return [_row(item, item is target) for item in located]


def _row(item: LocatedFish, is_target: bool) -> list:
    fish: TrackedFish = item.fish
    center_x, center_y = fish.box.center
    position = item.position
    return [
        f"#{fish.track_id}",
        f"{fish.confidence:.2f}",
        f"({center_x:.0f}, {center_y:.0f})",
        f"{position.x_cm:.1f}",
        f"{position.y_cm:.1f}",
        f"{position.z_cm:.1f}",
        "◎" if is_target else "",
    ]


def _target_html(target: LocatedFish | None) -> str:
    if target is None:
        return (
            '<div class="readout readout--empty"><p class="readout-title">沒有目標</p>'
            f"<p>{NO_FISH_TEXT}</p></div>"
        )
    x, y = aim_point(target)
    p = target.position
    axes = "".join(
        f'<div class="axis"><span class="axis-name">{name}</span>'
        f'<span class="axis-value">{value:.1f}</span><span class="axis-unit">cm</span>'
        f'<span class="axis-meaning">{meaning}</span></div>'
        for name, value, meaning in (
            ("x", p.x_cm, "往右為正"),
            ("y", p.y_cm, "往上為正"),
            ("z", p.z_cm, "離鏡頭多遠"),
        )
    )
    return (
        '<div class="readout">'
        f'<p class="readout-title">瞄準 #{target.fish.track_id}</p>'
        f'<div class="axes">{axes}</div>'
        f'<p class="readout-note">畫面座標 ({x}, {y}) px</p>'
        "</div>"
    )


def _controls(
    model_label,
    confidence,
    rule_label,
    depth_mode,
    distance_cm,
    fish_length_cm,
    fov_deg,
) -> Controls:
    if depth_mode == DEPTH_FIXED:
        depth: DepthEstimator = FixedDepth(float(distance_cm))
    else:
        depth = ApparentSizeDepth(float(fish_length_cm))
    return Controls(
        model=MODELS[model_label],
        confidence=float(confidence),
        target_rule=TARGET_RULES[rule_label],
        depth=depth,
        fov_deg=float(fov_deg),
    )


def build_ui() -> gr.Blocks:
    settings = load_settings()
    trail = settings.view.trail_frames
    camera = Analyzer(settings.fish, trail)
    video = Analyzer(settings.fish, trail)
    photo = Analyzer(settings.fish, trail)
    default_depth = settings.depth
    live = LiveControls()

    with gr.Blocks(title="finbeam 找魚台", analytics_enabled=False) as ui:
        with gr.Row(elem_classes="masthead"):
            gr.HTML(
                '<h1 class="brand">finbeam 找魚台</h1>'
                '<p class="lede">綠框是找到的魚，紅色準心是雷射要打的位置。</p>'
            )

        with gr.Row(equal_height=False, elem_classes="workbench"):
            with gr.Column(scale=5, elem_classes="stage"):
                frame = gr.Image(
                    label="畫面",
                    type="numpy",
                    show_label=False,
                    interactive=False,
                    elem_classes="feed",
                    height=540,
                )
                with gr.Tabs(elem_classes="sources"):
                    with gr.Tab("鏡頭", id="camera") as camera_tab:
                        cam_index = gr.Number(
                            value=(
                                settings.camera.source
                                if isinstance(settings.camera.source, int)
                                else 0
                            ),
                            precision=0,
                            minimum=0,
                            label="鏡頭編號",
                            info="0 是筆電內建，1 是外接 USB 鏡頭",
                        )
                        with gr.Row(elem_classes="actions"):
                            cam_start = gr.Button("開始", variant="primary")
                            cam_stop = gr.Button("停止")
                    with gr.Tab("測試影片", id="video") as video_tab:
                        video_in = gr.File(
                            label="水族影片（mp4 或 mov）",
                            file_types=["video"],
                            type="filepath",
                            height=110,
                        )
                        with gr.Row(elem_classes="actions"):
                            video_play = gr.Button("播放", variant="primary")
                            video_stop = gr.Button("停止")
                    with gr.Tab("測試照片", id="photo") as photo_tab:
                        photo_in = gr.Image(
                            label="有魚的照片",
                            type="numpy",
                            sources=["upload", "clipboard"],
                            height=180,
                        )

            with gr.Column(scale=2, min_width=300, elem_classes="panel"):
                target = gr.HTML(
                    f'<div class="readout readout--empty"><p class="readout-title">還沒開始</p>'
                    f"<p>{WAITING_TEXT}</p></div>"
                )
                confidence = gr.Slider(
                    0.05,
                    0.9,
                    value=settings.fish.confidence,
                    step=0.05,
                    label="信心度門檻",
                    info="調低比較容易框到魚，但也比較容易框錯",
                )
                rule = gr.Radio(
                    list(TARGET_RULES), value="最有把握的魚", label="瞄準哪一隻"
                )
                model = gr.Dropdown(
                    list(MODELS),
                    value=_model_label(settings.fish.model),
                    label="模型",
                    info="第一次選某個模型會自動下載",
                )
                with gr.Accordion("距離設定", open=False):
                    depth_mode = gr.Radio(
                        [DEPTH_FIXED, DEPTH_SIZE],
                        value=(
                            DEPTH_FIXED
                            if default_depth and default_depth.distance_cm
                            else DEPTH_SIZE
                        ),
                        label="z 怎麼算",
                    )
                    distance = gr.Slider(
                        10,
                        150,
                        step=1,
                        label="固定距離 (cm)",
                        value=(
                            default_depth.distance_cm
                            if default_depth and default_depth.distance_cm
                            else 40
                        ),
                    )
                    fish_length = gr.Slider(
                        1,
                        30,
                        step=0.5,
                        label="魚的實際長度 (cm)",
                        value=(
                            default_depth.fish_length_cm
                            if default_depth and default_depth.fish_length_cm
                            else 5
                        ),
                    )
                    fov = gr.Slider(
                        40,
                        120,
                        step=1,
                        label="鏡頭水平視角 (度)",
                        value=settings.camera.horizontal_fov_deg
                        or DEFAULT_HORIZONTAL_FOV_DEG,
                        info="一般筆電內建鏡頭大約 70 度",
                    )

        table = gr.Dataframe(
            headers=TABLE_HEADERS,
            label="畫面裡的每一隻魚",
            interactive=False,
            elem_classes="fish-table",
        )
        gr.HTML(
            '<p class="footnote">目前瞄準點是魚框的中心，寄生蟲偵測做好後會改成對準貼紙。'
            "x、y、z 用針孔相機模型估算，沒算進玻璃和水的折射。</p>"
        )

        outputs = [frame, table, target]
        control_inputs = [
            model,
            confidence,
            rule,
            depth_mode,
            distance,
            fish_length,
            fov,
        ]

        def run_camera(index, *raw):
            capture = cv2.VideoCapture(int(index), CAMERA_BACKEND)
            if not capture.isOpened():
                raise gr.Error(f"打不開鏡頭 {int(index)}。{CAMERA_HINT_ZH}")
            live.set(*raw)
            yield from play(capture, camera, live, max_fps=None)

        def run_video(path, *raw):
            if not path:
                raise gr.Error("先放一段影片，再按播放。")
            live.set(*raw)
            yield from play(cv2.VideoCapture(path), video, live, max_fps=VIDEO_MAX_FPS)

        def run_photo(image, *raw):
            if image is None or not live.photo_tab_open:
                return gr.skip(), gr.skip(), gr.skip()
            return photo.analyze(image, _controls(*raw), still=True)

        camera_run = cam_start.click(
            run_camera, [cam_index, *control_inputs], outputs, show_progress="hidden"
        )
        cam_stop.click(None, cancels=[camera_run])
        video_run = video_play.click(
            run_video, [video_in, *control_inputs], outputs, show_progress="hidden"
        )
        video_stop.click(None, cancels=[video_run])

        def show_photo(image, *raw):
            live.photo_tab_open = True
            return run_photo(image, *raw)

        def leave_photo():
            live.photo_tab_open = False

        photo_tab.select(show_photo, [photo_in, *control_inputs], outputs)
        camera_tab.select(leave_photo, None, None, queue=False)
        video_tab.select(leave_photo, None, None, queue=False)
        photo_in.change(run_photo, [photo_in, *control_inputs], outputs)
        for control in control_inputs:
            control.change(live.set, control_inputs, None, queue=False)
            control.change(run_photo, [photo_in, *control_inputs], outputs)
    return ui


def _model_label(model_file: str) -> str:
    for label, file in MODELS.items():
        if file == model_file:
            return label
    return next(iter(MODELS))


def main() -> None:
    build_ui().launch(inbrowser=True, theme=THEME, css_paths=[STYLE_PATH])
