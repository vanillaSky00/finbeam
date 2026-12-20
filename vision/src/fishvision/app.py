"""Web control panel for fish detection: the real camera, plus videos and photos for testing.

    uv run fish-ui          # opens http://127.0.0.1:7860 in the browser

The tank can hold several fish. The panel lists them all and aims at one, which the
user can change.
Three sources (camera, video, photo) share one feed, one x/y/z readout and one set of
controls (model, confidence, how z is worked out).
"""

import html
from contextlib import closing
from dataclasses import replace
from pathlib import Path

import cv2
import gradio as gr
import numpy as np

from fishvision.config import DepthMethod, DepthSettings, Settings, load_settings
from fishvision.fish_color import parse_color
from fishvision.fish_position import DEFAULT_FISH_LENGTH_CM, DEFAULT_HORIZONTAL_FOV_DEG, LocatedFish
from fishvision.laser_panel import LaserControl, build_laser_panel, build_tank_edges
from fishvision.link import PicLink
from fishvision.main import CAMERA_BACKEND
from fishvision.playback import Analysis, Analyzer, Playback
from fishvision.tank import TankPoint
from fishvision.target import aim_point

DEPTH_FIXED = "固定距離（投影到魚缸前玻璃）"
DEPTH_SIZE = "用魚的大小估（越小越遠）"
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
COLOR_NAMES_ZH = {"yellow": "黃", "green": "綠", "blue": "藍", "red": "紅"}
COLOR_HINT_ZH = "目標顏色請打 y（黃）、g（綠）、b（藍）或 r（紅）；空白＝任何魚。"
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


def _display(result: Analysis) -> tuple[np.ndarray, str]:
    return cv2.cvtColor(result.canvas, cv2.COLOR_BGR2RGB), _target_html(result)


def _target_html(result: Analysis) -> str:
    target, located = result.target, result.located
    if result.color is not None and not any(item.color == result.color for item in located):
        name = COLOR_NAMES_ZH[result.color]
        return (
            '<div class="readout readout--empty">'
            f'<p class="readout-title">沒有{name}色的魚</p>'
            f"<p>畫面裡還沒認出{name}色的魚，先不送位置。</p>"
            f"{_other_fish_html(located, None)}</div>"
        )
    if target is None and located:
        aimed_id = result.selected_id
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
    motor = ""
    if result.angles is not None:
        motor = (
            f'<p class="readout-note">雲台預覽　水平 {result.angles.pan}°　'
            f'俯仰 {result.angles.tilt}°</p>'
        )
    elif result.angle_error:
        motor = f'<p class="readout-note">暫停輸出。{html.escape(result.angle_error)}</p>'
    axes = "".join(
        f'<div class="axis"><span class="axis-name">{name}</span>'
        f'<span class="axis-value">{value}</span><span class="axis-unit">cm</span>'
        f'<span class="axis-meaning">{meaning}</span></div>'
        for name, value, meaning in (
            ("x", f"{p.x_cm:.1f}", "往右為正"),
            ("y", f"{p.y_cm:.1f}", "往上為正"),
            ("z", f"{p.z_cm:.2f}", "參考或估算距離"),
        )
    )
    return (
        '<div class="readout">'
        f'<p class="readout-title">瞄準 #{target.fish.track_id}{_color_text(target)}</p>'
        f'<div class="axes">{axes}</div>'
        f'<p class="readout-note">畫面座標 ({x}, {y}) px，信心度 {target.fish.confidence:.2f}</p>'
        f'<p class="readout-note">{_in_tank_text(result.in_tank)}</p>'
        f"{motor}"
        f"{_other_fish_html(located, target)}"
        "</div>"
    )


def _color_text(fish: LocatedFish) -> str:
    return f"・{COLOR_NAMES_ZH[fish.color]}色" if fish.color is not None else ""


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
        f"y {item.position.y_cm:.1f}　z {item.position.z_cm:.2f} cm</p>"
        for item in others
    )
    return f'<div class="readout-others"><p class="readout-note">其他 {len(others)} 隻</p>{notes}</div>'


def _controls(
    settings: Settings,
    model_label,
    confidence,
    depth_mode,
    distance_cm,
    fish_length_cm,
    fov_deg,
    *mount_values,
) -> Settings:
    """Convert Gradio values once per change, preserving unconfigured defaults."""
    if depth_mode == DEPTH_FIXED:
        depth = DepthSettings(DepthMethod.FIXED, distance_cm=float(distance_cm))
    elif settings.depth is None and fish_length_cm == DEFAULT_FISH_LENGTH_CM:
        depth = None
    else:
        depth = DepthSettings(DepthMethod.APPARENT_SIZE, fish_length_cm=float(fish_length_cm))
    fov = float(fov_deg)
    if settings.camera.horizontal_fov_deg is None and fov == DEFAULT_HORIZONTAL_FOV_DEG:
        fov = None
    mount = settings.gimbal
    if mount is not None and mount_values:
        right, up, glass = mount_values
        # Clear invalid measurements so playback cannot reuse the previous geometry.
        try:
            mount = replace(mount, right_cm=right, up_cm=up, glass_cm=glass)
        except ValueError:
            mount = replace(mount, right_cm=None, glass_cm=None)
    return replace(
        settings,
        gimbal=mount,
        fish=replace(settings.fish, model=MODELS[model_label], confidence=float(confidence)),
        camera=replace(settings.camera, horizontal_fov_deg=fov),
        depth=depth,
    )


def build_ui() -> gr.Blocks:
    settings = load_settings()
    laser = LaserControl(settings.tank, PicLink(settings.baud))
    camera = Analyzer(settings)
    video = Analyzer(settings)
    photo = Analyzer(settings)
    default_depth = settings.depth
    live = Playback(settings, laser)

    with gr.Blocks(title="finbeam 找魚台", analytics_enabled=False) as ui:
        with gr.Row(elem_classes="masthead"):
            gr.HTML(
                '<h1 class="brand">finbeam 找魚台</h1>'
                '<p class="lede">綠框是找到的魚，紅色準心標示目前選取的魚。</p>'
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
                                step=0.01,
                                label="參考平面距離 (cm)",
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
                                    else DEFAULT_FISH_LENGTH_CM
                                ),
                            )
                            fov = gr.Slider(
                                40,
                                120,
                                step=0.1,
                                label="鏡頭視角 (度)",
                                min_width=150,
                                value=settings.camera.horizontal_fov_deg
                                or DEFAULT_HORIZONTAL_FOV_DEG,
                            )
                    mount_inputs = []
                    if settings.gimbal is not None:
                        with gr.Tab("雲台位置"):
                            gr.HTML(
                                '<p class="footnote">從鏡頭朝玻璃看，量到雲台旋轉中心。'
                                '鏡頭到玻璃的距離請在「距離設定」填寫。</p>'
                            )
                            with gr.Row():
                                right = gr.Number(
                                    label="相對鏡頭的水平偏移 X（cm，右正左負）",
                                    value=settings.gimbal.right_cm,
                                    placeholder="左右對齊填 0",
                                    precision=2,
                                    min_width=160,
                                )
                                up = gr.Number(
                                    label="相對鏡頭的高度偏移 Y（cm，上正下負）",
                                    value=settings.gimbal.up_cm,
                                    placeholder="同高填 0",
                                    precision=2,
                                    min_width=160,
                                )
                                glass = gr.Number(
                                    label="雲台到玻璃的前後距離 Z（cm）",
                                    value=settings.gimbal.glass_cm,
                                    placeholder="量旋轉中心到玻璃的距離，須大於 0",
                                    precision=2,
                                    min_width=160,
                                )
                            mount_inputs = [right, up, glass]

            with gr.Column(scale=2, min_width=420, elem_classes="controls"):
                target = gr.HTML(
                    f'<div class="readout readout--empty"><p class="readout-title">還沒開始</p>'
                    f"<p>{WAITING_TEXT}</p></div>"
                )
                next_fish, target_color = build_laser_panel(
                    laser, ui, angle_mode=settings.gimbal is not None
                )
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
            *mount_inputs,
        ]

        def update_settings(*raw):
            live.configure(_controls(settings, *raw))

        def run_camera(index, *raw):
            def open_camera():
                capture = cv2.VideoCapture(int(index), CAMERA_BACKEND)
                if not capture.isOpened():
                    capture.release()
                    raise gr.Error(f"打不開鏡頭 {int(index)}。{CAMERA_HINT_ZH}")
                return capture

            update_settings(*raw)
            with closing(live.play(camera, open_camera)) as stream:
                for result in stream:
                    yield _display(result)

        def run_video(path, repeat_video, *raw):
            if not path:
                raise gr.Error("先放一段影片，再按播放。")
            update_settings(*raw)
            live.set_repeat(repeat_video)
            with closing(live.play(video, lambda: cv2.VideoCapture(path), video=True)) as stream:
                for result in stream:
                    yield _display(result)

        def run_photo(image, *raw):
            if image is None or live.active is not photo:
                return gr.skip(), gr.skip()
            bgr = cv2.cvtColor(image, cv2.COLOR_RGB2BGR)
            result = photo.analyze(bgr, _controls(settings, *raw), laser.tank, still=True)
            return _display(result) if live.active is photo else (gr.skip(), gr.skip())

        camera_run = cam_start.click(
            run_camera, [cam_index, *control_inputs], outputs, show_progress="hidden"
        )
        cam_stop.click(lambda: live.stop(camera), cancels=[camera_run], queue=False)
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
        video_stop.click(lambda: live.stop(video), cancels=[video_run], queue=False)
        repeat.change(live.set_repeat, repeat, None, queue=False)

        def show_photo(image, *raw):
            live.start(photo)
            return run_photo(image, *raw)

        def leave_photo():
            live.stop(photo)

        def new_photo(image, *raw):
            if image is not None:
                photo.restart()  # the fish numbers of the last photo mean nothing here
            return run_photo(image, *raw)

        def aim_at_next_fish(image, *raw):
            active = live.active
            if active is not None:
                active.next_fish()
            return run_photo(image, *raw)

        next_fish.click(
            aim_at_next_fish, [photo_in, *control_inputs], outputs, show_progress="hidden"
        )

        def aim_at_color(text, image, *raw):
            try:
                color = parse_color(text or "")
            except ValueError as error:
                raise gr.Error(COLOR_HINT_ZH) from error
            for analyzer in (camera, video, photo):
                analyzer.set_target_color(color)
            return run_photo(image, *raw)

        target_color.change(
            aim_at_color, [target_color, photo_in, *control_inputs], outputs, show_progress="hidden"
        )
        photo_tab.select(show_photo, [photo_in, *control_inputs], outputs)
        camera_tab.select(leave_photo, None, None, queue=False)
        video_tab.select(leave_photo, None, None, queue=False)
        photo_in.change(new_photo, [photo_in, *control_inputs], outputs)
        for control in control_inputs:
            control.change(update_settings, control_inputs, None, queue=False)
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
