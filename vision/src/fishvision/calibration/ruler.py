"""Check two ruler ticks against the configured front-glass projection."""

import argparse
import math

from fishvision.config import DepthMethod, load_settings
from fishvision.fish_position import Lens


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("axis", choices=("x", "y"))
    parser.add_argument("first", type=float, help="first tick coordinate in pixels")
    parser.add_argument("last", type=float, help="second tick coordinate in pixels")
    parser.add_argument("cm", type=float, help="known separation in centimeters")
    parser.add_argument("--width", type=int, default=1280, help="full frame width in pixels")
    args = parser.parse_args()
    settings = load_settings()
    depth = settings.depth
    if depth is None or depth.method != DepthMethod.FIXED or not depth.distance_cm:
        parser.error("Set depth.method to fixed and supply depth.distance_cm in config.yaml.")
    z = depth.distance_cm
    span = abs(args.last - args.first)
    if not all(math.isfinite(n) and n > 0 for n in (z, span, args.cm, args.width)):
        parser.error("Use positive distances and frame width, and two different ticks.")
    scale = span / args.cm
    print(f"{args.axis.upper()} span {span:g} px over {args.cm:g} cm = {scale:.3f} px/cm")
    if args.axis == "x":
        angle = math.degrees(2 * math.atan(args.width / (2 * scale * z)))
        print(f"Effective horizontal FOV from this span = {angle:.3f} degrees")
    fov = settings.camera.horizontal_fov_deg
    if fov is not None:
        focal_px = Lens.from_fov((args.width, 1), fov).focal_px
        measured = span * z / focal_px
        print(f"Current config gives {measured:.4f} cm, signed error {(measured - args.cm)*10:+.2f} mm")


if __name__ == "__main__":
    main()
