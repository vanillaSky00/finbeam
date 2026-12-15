"""Web control panel for fish detection: the real camera, plus videos and photos for testing.

    uv run fish-ui          # opens http://127.0.0.1:7860 in the browser

The tank can hold several fish. The panel lists them all and aims at one, which the
user can change.
Three sources (camera, video, photo) share one feed, one x/y/z readout and one set of
controls (model, confidence, how z is worked out).
"""

import threading
import time
from dataclasses import dataclass, replace
from pathlib import Path

import cv2
import gradio as gr
import numpy as np

from fishvision.config import FishSettings, load_settings
from fishvision.detect_fish import FishDetector
from fishvision.fish_position import (
    DEFAULT_HORIZONTAL_FOV_DEG,
    ApparentSizeDepth,
    DepthEstimator,
    FixedDepth,
    Lens,
    LocatedFish,
    locate,
)
from fishvision.laser_panel import LaserControl, build_laser_panel, build_tank_edges
from fishvision.link import PicLink
from fishvision.main import CAMERA_BACKEND, FpsMeter
from fishvision.tank import TankPoint, draw_tank, to_tank_point
from fishvision.target import TargetLock, aim_point, draw_crosshair
from fishvision.viewer import Viewer

DEPTH_FIXED = "固定距離（魚都差不多遠）"
DEPTH_SIZE = "用魚的大小估（越小越遠）"
VIDEO_MAX_FPS = 15
MODELS = {
    "n（最快，但較容易漏魚）": "yolov8n-oiv7.pt",
    "s（較快，準度中等）": "yolov8s-oiv7.pt",
    "m（預設，最準但較慢）": "yolov8m-oiv7.pt",
}
NO_FISH_TEXT = "畫面裡沒找到魚。把信心度調低，或讓魚離鏡頭近一點。"
CAMERA_HINT_ZH = (
    "換個鏡頭編號試試；關掉 Teams、Zoom 等正在用鏡頭的程式；"
    "Windows 到「設定 > 隱私權與安全性 > 相機」開啟「讓桌面應用程式存取相機」。"
)
WAITING_TEXT = "選一個來源開始：鏡頭按「開始」，或放一段測試影片、一張測試照片。"
STYLE_PATH = Path(__file__).with_name("app.css")
# The palette is designed for light mode; without this, a browser set to dark mode
# makes Gradio switch to dark colours and the title becomes unreadable.
FORCE_LIGHT_MODE = """<script>
const url = new URL(window.location.href);
if (url.searchParams.get("__theme") !== "light") {
  url.searchParams.set("__theme", "light");
  window.location.replace(url.href);
}
</script>"""
THEME = gr.themes.Base(
    primary_hue=gr.themes.colors.pink,
    neutral_hue=gr.themes.colors.slate,
    radius_size=gr.themes.sizes.radius_sm,
    font=[
        gr.themes.GoogleFont("Space Grotesk"),
        gr.themes.GoogleFont("Noto Sans TC"),
        "Microsoft JhengHei",
        "sans-serif",
    ],
).set(
    body_background_fill="#f3eee0",
    body_text_color="#24358f",
    body_text_color_subdued="#4a5695",
    background_fill_primary="#fffdf6",
    background_fill_secondary="#f3eee0",
    border_color_primary="#24358f",
    block_background_fill="#fffdf6",
    block_border_color="#24358f",
    block_info_text_color="#4a5695",
    block_label_background_fill="#fffdf6",
    block_label_text_color="#24358f",
    block_title_text_color="#24358f",
    input_background_fill="#ffffff",
    input_border_color="#24358f",
    input_border_width="1px",
    button_primary_background_fill="#d81478",
    button_primary_background_fill_hover="#b00f5f",
    button_primary_text_color="#ffffff",
    button_secondary_background_fill="#fffdf6",
    button_secondary_background_fill_hover="#e3e6f5",
    button_secondary_text_color="#24358f",
    slider_color="#24358f",
    checkbox_border_color="#24358f",
    checkbox_background_color_selected="#d81478",
    checkbox_border_color_selected="#24358f",
    color_accent="#d81478",
    color_accent_soft="#fbdcec",
)
# As tall as the window allows with the settings below it still in view.
FEED_HEIGHT = "clamp(300px, calc(100vh - 345px), 520px)"
FOOTER_HINT = "red crosshair = target"


@dataclass(frozen=True)
class Controls:
    model: str
    confidence: float
    depth: DepthEstimator
    fov_deg: float


class Analyzer:
    """One detector + viewer. Use one per tab so tracking IDs don't mix between sources."""

    def __init__(
        self,
        fish_settings: FishSettings,
        trail_frames: int,
        laser: LaserControl,
        aims_laser: bool,
    ):
        self._laser = laser
        self._aims_laser = aims_laser
        self._fish_settings = fish_settings
        self._detector = FishDetector(fish_settings)
        self._trail_frames = trail_frames
        self._viewer = _viewer(trail_frames)
        self._meter = FpsMeter()
        self._target = TargetLock()
        self._lock = threading.Lock()  # a new video can start while the old one ends

    def restart(self) -> None:
        """Call before a new video so IDs start at 1 and old trails disappear."""
        with self._lock:
            self._detector.reset_tracking()
            self._viewer = _viewer(self._trail_frames)
            self._meter = FpsMeter()
            self._target = TargetLock()

    def next_fish(self) -> None:
        with self._lock:
            self._target.switch()

    def analyze(self, rgb: np.ndarray, controls: Controls, still: bool):
        """rgb frame in, (annotated rgb, target readout html) out."""
        with self._lock:
            return self._analyze(rgb, controls, still)

    def _analyze(self, rgb: np.ndarray, controls: Controls, still: bool):
        frame = cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR)
        self._use_model(controls.model)
        self._detector.confidence = controls.confidence
        found = self._detector.detect(frame) if still else self._detector.track(frame)
        height, width = frame.shape[:2]
        lens = Lens.from_fov((width, height), controls.fov_deg)
        located = [
            LocatedFish(fish, locate(fish.box, lens, controls.depth)) for fish in found
        ]
        # A photo has no next frame, so there is nothing to wait for.
        target = self._target.choose(located, 0) if still else self._target.choose(located)
        tank = self._laser.tank
        in_tank = to_tank_point(aim_point(target), (width, height), tank) if target else None
        if self._aims_laser:
            self._laser.follow(in_tank)

        fps = 0.0 if still else self._meter.tick()
        canvas = self._viewer.render(frame, located, fps, FOOTER_HINT)
        draw_tank(canvas, tank)
        if target is not None:
            draw_crosshair(canvas, aim_point(target))
        annotated = cv2.cvtColor(canvas, cv2.COLOR_BGR2RGB)
        return annotated, _target_html(target, in_tank, located, self._target.track_id)

    def _use_model(self, model: str) -> None:
        if model != self._fish_settings.model:
            self._fish_settings = replace(self._fish_settings, model=model)
            self._detector = FishDetector(self._fish_settings)


def _viewer(trail_frames: int) -> Viewer:
    viewer = Viewer(trail_frames, warnings=[])
    viewer.show_positions = True  # the panel always shows x, y, z on the box
    return viewer


class LiveControls:
    """Latest control values, so sliders moved during playback take effect on the next frame.

    Also decides which source is playing. Two at once would fight over the feed and the
    laser, so starting one ends the other at its next frame.
    """

    def __init__(self):
        self.raw: tuple = ()
        self.photo_tab_open = False
        self.repeat_video = True
        self.turn = object()

    def take_turn(self) -> object:
        self.turn = object()
        return self.turn

    def set(self, *raw) -> None:
        self.raw = raw

    def set_repeat(self, repeat: bool) -> None:
        self.repeat_video = repeat


def play(
    capture: cv2.VideoCapture,
    analyzer: Analyzer,
    live: LiveControls,
    turn: object,
    max_fps: float | None,
):
    """Yield analysed frames until the source ends, the user stops it or another source starts."""
    analyzer.restart()
    min_gap = 1 / max_fps if max_fps else 0.0
    try:
        while live.turn is turn:
            started = time.perf_counter()
            grabbed, frame = capture.read()
            if not grabbed:
                return
            rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            result = analyzer.analyze(rgb, _controls(*live.raw), still=False)
            if live.turn is not turn:  # another source started meanwhile
                return
            yield result
            time.sleep(max(0.0, min_gap - (time.perf_counter() - started)))
    finally:
        capture.release()


def play_video(path: str, analyzer: Analyzer, live: LiveControls):
    """Play a video file, over and over while "repeat" is ticked. Each pass tracks afresh."""
    turn = live.take_turn()
    while live.turn is turn:
        played = False
        for result in play(cv2.VideoCapture(path), analyzer, live, turn, VIDEO_MAX_FPS):
            played = True
            yield result
        if not (played and live.repeat_video):  # an unreadable file must not loop forever
            return


def _target_html(
    target: LocatedFish | None,
    in_tank: TankPoint | None,
    located: list[LocatedFish],
    aimed_id: int | None,
) -> str:
    if target is None and located:
        return (
            '<div class="readout readout--empty">'
            f'<p class="readout-title">等 #{aimed_id} 再出現</p>'
            f"<p>看不到 #{aimed_id}，先不送位置。等 2 秒左右還沒出現，就改瞄準別隻。</p>"
            f"{_other_fish_html(located, None)}</div>"
        )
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
        f'<p class="readout-note">畫面座標 ({x}, {y}) px，信心度 {target.fish.confidence:.2f}</p>'
        f'<p class="readout-note">{_in_tank_text(in_tank)}</p>'
        f"{_other_fish_html(located, target)}"
        "</div>"
    )


def _in_tank_text(in_tank: TankPoint | None) -> str:
    if in_tank is None:
        return "在魚缸範圍外，不會送給 PIC"
    return f"在魚缸中的位置 ({in_tank.x:.2f}, {in_tank.y:.2f})"


def _other_fish_html(located: list[LocatedFish], target: LocatedFish | None) -> str:
    others = [item for item in located if item is not target]
    if not others:
        return ""
    notes = "".join(
        f'<p class="readout-note">#{item.fish.track_id}　x {item.position.x_cm:.1f}　'
        f"y {item.position.y_cm:.1f}　z {item.position.z_cm:.1f} cm</p>"
        for item in others
    )
    return f'<div class="readout-others"><p class="readout-note">其他 {len(others)} 隻</p>{notes}</div>'


def _controls(
    model_label,
    confidence,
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
        depth=depth,
        fov_deg=float(fov_deg),
    )


def build_ui() -> gr.Blocks:
    settings = load_settings()
    trail = settings.view.trail_frames
    laser = LaserControl(settings.tank, PicLink(settings.baud))
    camera = Analyzer(settings.fish, trail, laser, aims_laser=True)
    video = Analyzer(settings.fish, trail, laser, aims_laser=True)
    photo = Analyzer(settings.fish, trail, laser, aims_laser=False)
    default_depth = settings.depth
    live = LiveControls()

    with gr.Blocks(title="finbeam 找魚台", analytics_enabled=False) as ui:
        with gr.Row(elem_classes="masthead"):
            gr.HTML(
                '<h1 class="brand">finbeam 找魚台</h1>'
                '<p class="lede">綠框是找到的魚，紅色準心是雷射要打的位置。</p>'
            )

        with gr.Row(equal_height=False, elem_classes="workbench"):
            with gr.Column(scale=3, min_width=520, elem_classes="stage"):
                frame = gr.Image(
                    label="畫面",
                    type="numpy",
                    format="jpeg",  # the default, webp, takes 0.3 s per frame to encode
                    show_label=False,
                    interactive=False,
                    elem_classes="feed",
                    height=FEED_HEIGHT,
                )
                with gr.Tabs(elem_classes="sources"):
                    with gr.Tab("鏡頭", id="camera") as camera_tab:
                        with gr.Row(elem_classes="source"):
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
                        with gr.Row(elem_classes="source"):
                            video_in = gr.File(
                                label="水族影片（mp4 或 mov）",
                                file_types=["video"],
                                type="filepath",
                                height=84,
                            )
                            with gr.Row(elem_classes="actions"):
                                repeat = gr.Checkbox(value=True, label="重複播放", min_width=100)
                                video_play = gr.Button("播放", variant="primary", min_width=80)
                                video_stop = gr.Button("停止", min_width=80)
                    with gr.Tab("測試照片", id="photo") as photo_tab:
                        photo_in = gr.Image(
                            label="有魚的照片",
                            type="numpy",
                            sources=["upload", "clipboard"],
                            height=120,
                        )
                    with gr.Tab("魚缸範圍"):
                        build_tank_edges(laser)
                    with gr.Tab("距離設定"):
                        depth_mode = gr.Radio(
                            [DEPTH_FIXED, DEPTH_SIZE],
                            value=(
                                DEPTH_FIXED
                                if default_depth and default_depth.distance_cm
                                else DEPTH_SIZE
                            ),
                            label="z 怎麼算（估算值，沒算進玻璃和水的折射）",
                        )
                        with gr.Row():
                            distance = gr.Slider(
                                10,
                                150,
                                step=1,
                                label="固定距離 (cm)",
                                min_width=150,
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
                                label="魚長 (cm)",
                                min_width=150,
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
                                label="鏡頭視角 (度)",
                                min_width=150,
                                value=settings.camera.horizontal_fov_deg
                                or DEFAULT_HORIZONTAL_FOV_DEG,
                            )

            with gr.Column(scale=2, min_width=420, elem_classes="controls"):
                target = gr.HTML(
                    f'<div class="readout readout--empty"><p class="readout-title">還沒開始</p>'
                    f"<p>{WAITING_TEXT}</p></div>"
                )
                next_fish = build_laser_panel(laser, ui)
                with gr.Row(elem_classes="settings"):
                    confidence = gr.Slider(
                        0.05,
                        0.9,
                        value=settings.fish.confidence,
                        step=0.05,
                        label="信心度門檻",
                        info="調低比較容易框到魚，但也比較容易框錯",
                    )
                    model = gr.Dropdown(
                        list(MODELS),
                        value=_model_label(settings.fish.model),
                        label="模型",
                        info="第一次選某個模型會自動下載",
                    )

        outputs = [frame, target]
        control_inputs = [
            model,
            confidence,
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
            yield from play(capture, camera, live, live.take_turn(), max_fps=None)

        def run_video(path, repeat_video, *raw):
            if not path:
                raise gr.Error("先放一段影片，再按播放。")
            live.set(*raw)
            live.set_repeat(repeat_video)
            yield from play_video(path, video, live)

        def run_photo(image, *raw):
            if image is None or not live.photo_tab_open:
                return gr.skip(), gr.skip()
            return photo.analyze(image, _controls(*raw), still=True)

        camera_run = cam_start.click(
            run_camera, [cam_index, *control_inputs], outputs, show_progress="hidden"
        )
        cam_stop.click(None, cancels=[camera_run])
        video_run = video_play.click(
            run_video,
            [video_in, repeat, *control_inputs],
            outputs,
            show_progress="hidden",
            # Pressing play again, or in another window, must start at once: by default
            # Gradio would wait for the playing video, and a repeating one never ends.
            trigger_mode="multiple",
            concurrency_limit=None,
        )
        video_stop.click(None, cancels=[video_run])
        repeat.change(live.set_repeat, repeat, None, queue=False)

        def show_photo(image, *raw):
            live.photo_tab_open = True
            live.take_turn()  # the camera or video must not overwrite the photo
            return run_photo(image, *raw)

        def leave_photo():
            live.photo_tab_open = False

        def new_photo(image, *raw):
            if image is not None:
                photo.restart()  # the fish numbers of the last photo mean nothing here
            return run_photo(image, *raw)

        def aim_at_next_fish(image, *raw):
            if not live.photo_tab_open:
                camera.next_fish()
                video.next_fish()
                return gr.skip(), gr.skip()
            photo.next_fish()
            return run_photo(image, *raw)

        next_fish.click(
            aim_at_next_fish, [photo_in, *control_inputs], outputs, show_progress="hidden"
        )
        photo_tab.select(show_photo, [photo_in, *control_inputs], outputs)
        camera_tab.select(leave_photo, None, None, queue=False)
        video_tab.select(leave_photo, None, None, queue=False)
        photo_in.change(new_photo, [photo_in, *control_inputs], outputs)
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
    build_ui().launch(
        inbrowser=True, theme=THEME, css_paths=[STYLE_PATH], head=FORCE_LIGHT_MODE
    )
