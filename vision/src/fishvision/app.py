"""Web control panel for fish detection: the real camera, plus videos and photos for testing.

    uv run fish-ui          # opens http://127.0.0.1:7860 in the browser

Three tabs (camera, video, photo) share one set of controls (confidence, which fish to aim at, how z is worked
out). Each shows the picture with boxes and a red crosshair on the target, plus a table
of every fish's position.
"""

import time
from dataclasses import dataclass, replace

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
from fishvision.main import CAMERA_BACKEND, CAMERA_PERMISSION_HINT, FpsMeter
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
NO_FISH_TEXT = "沒找到魚。試試把信心度調低，或換一張魚比較清楚的畫面。"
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
        return annotated, _table(located, target), _target_text(target)

    def _use_model(self, model: str) -> None:
        if model != self._fish_settings.model:
            self._fish_settings = replace(self._fish_settings, model=model)
            self._detector = FishDetector(self._fish_settings)


class LiveControls:
    """Latest control values, so sliders moved during playback take effect on the next frame."""

    def __init__(self):
        self.raw: tuple = ()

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


def _target_text(target: LocatedFish | None) -> str:
    if target is None:
        return NO_FISH_TEXT
    x, y = aim_point(target)
    p = target.position
    return (
        f"### 🎯 目標：#{target.fish.track_id}\n"
        f"畫面位置 **({x}, {y})** px　→　離鏡頭 x **{p.x_cm:.1f}**、y **{p.y_cm:.1f}**、"
        f"z **{p.z_cm:.1f}** cm\n\n"
        "x 往右為正、y 往上為正、z 是離鏡頭多遠。之後雷射就是要打這一點。"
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

    with gr.Blocks(title="finbeam 找魚測試台", analytics_enabled=False) as ui:
        gr.Markdown(
            "# 🐟 finbeam 找魚測試台\n"
            "不用魚缸也能測：丟一張魚的照片、一段水族影片，或把手機播的魚影片對著鏡頭。"
            "綠框是找到的魚，藍線是軌跡，**紅色準心是雷射要打的目標**。"
        )

        with gr.Row():
            model = gr.Dropdown(
                list(MODELS),
                value=_model_label(settings.fish.model),
                label="模型大小",
                info="第一次選某個模型會自動下載",
            )
            confidence = gr.Slider(
                0.05,
                0.9,
                value=settings.fish.confidence,
                step=0.05,
                label="信心度門檻",
                info="越低越容易框到魚，但也越容易框錯",
            )
            rule = gr.Radio(
                list(TARGET_RULES), value="最有把握的魚", label="要瞄準哪一隻"
            )
        with gr.Accordion("距離怎麼算（進階）", open=False):
            depth_mode = gr.Radio(
                [DEPTH_FIXED, DEPTH_SIZE],
                value=DEPTH_FIXED
                if default_depth and default_depth.distance_cm
                else DEPTH_SIZE,
                label="z（離鏡頭多遠）怎麼算",
            )
            with gr.Row():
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
        control_inputs = [
            model,
            confidence,
            rule,
            depth_mode,
            distance,
            fish_length,
            fov,
        ]
        live = LiveControls()
        for control in control_inputs:
            control.change(live.set, control_inputs, None, queue=False)

        with gr.Tabs():
            with gr.Tab("🎥 鏡頭（正式用）"):
                gr.Markdown(
                    "直接讀電腦上的鏡頭，跟正式架在魚缸前的流程一樣。"
                    "沒魚缸時：用手機全螢幕播水族影片，或拿印出來的魚照片，對著鏡頭慢慢移動。"
                )
                with gr.Row():
                    cam_index = gr.Number(
                        value=settings.camera.source
                        if isinstance(settings.camera.source, int)
                        else 0,
                        precision=0,
                        minimum=0,
                        label="鏡頭編號",
                        info="0 = 內建鏡頭，1 = 外接 USB 鏡頭",
                    )
                    cam_start = gr.Button("開始", variant="primary")
                    cam_stop = gr.Button("停止")
                cam_out = gr.Image(label="鏡頭畫面", type="numpy")
                cam_target = gr.Markdown()
                cam_table = gr.Dataframe(
                    headers=TABLE_HEADERS, label="每隻魚的位置", interactive=False
                )

                def run_camera(index, *raw):
                    capture = cv2.VideoCapture(int(index), CAMERA_BACKEND)
                    if not capture.isOpened():
                        raise gr.Error(
                            f"打不開鏡頭 {int(index)}，換個編號試試。{CAMERA_PERMISSION_HINT}"
                        )
                    live.set(*raw)
                    yield from play(capture, camera, live, max_fps=None)

                camera_run = cam_start.click(
                    run_camera,
                    [cam_index, *control_inputs],
                    [cam_out, cam_table, cam_target],
                )
                cam_stop.click(None, cancels=[camera_run])

            with gr.Tab("🎞️ 影片（測試用）"):
                with gr.Row():
                    video_in = gr.File(
                        label="放一段水族影片（mp4 / mov）",
                        file_types=["video"],
                        type="filepath",
                    )
                    video_out = gr.Image(label="播放中", type="numpy")
                video_target = gr.Markdown()
                video_table = gr.Dataframe(
                    headers=TABLE_HEADERS, label="每隻魚的位置", interactive=False
                )
                with gr.Row():
                    video_btn = gr.Button("開始播放並找魚", variant="primary")
                    video_stop = gr.Button("停止")

                def run_video(path, *raw):
                    if not path:
                        raise gr.Error("先放一段影片。")
                    live.set(*raw)
                    yield from play(
                        cv2.VideoCapture(path), video, live, max_fps=VIDEO_MAX_FPS
                    )

                playing = video_btn.click(
                    run_video,
                    [video_in, *control_inputs],
                    [video_out, video_table, video_target],
                )
                video_stop.click(None, cancels=[playing])

            with gr.Tab("📷 照片（測試用）"):
                with gr.Row():
                    photo_in = gr.Image(
                        label="放一張有魚的照片",
                        type="numpy",
                        sources=["upload", "clipboard"],
                    )
                    photo_out = gr.Image(label="結果", type="numpy")
                photo_target = gr.Markdown()
                photo_table = gr.Dataframe(
                    headers=TABLE_HEADERS, label="每隻魚的位置", interactive=False
                )

                def run_photo(image, *raw):
                    if image is None:
                        return None, [], ""
                    return photo.analyze(image, _controls(*raw), still=True)

                photo_outputs = [photo_out, photo_table, photo_target]
                photo_in.change(run_photo, [photo_in, *control_inputs], photo_outputs)
                for control in control_inputs:
                    control.change(
                        run_photo, [photo_in, *control_inputs], photo_outputs
                    )

        gr.Markdown(
            "ℹ️ 目前目標點是「魚框的中心」。寄生蟲（暗色貼紙）偵測做好後，準心會改成對準貼紙。"
            "x/y/z 是用針孔相機模型估的，沒考慮玻璃和水的折射，只是近似值。"
        )
    return ui


def _model_label(model_file: str) -> str:
    for label, file in MODELS.items():
        if file == model_file:
            return label
    return next(iter(MODELS))


def main() -> None:
    build_ui().launch(inbrowser=True)
