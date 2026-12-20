# Finbeam firmware

C for the PIC18F4520 that points the laser. The Mac sends angles over UART, and the gimbal example turns them into servo pulses.

| Path | Contents |
|---|---|
| [`gimbal/`](gimbal/README.md) | Two-axis servo driver, zigzag scan and the UART bench example |
| [`gimbal/assembly.pdf`](gimbal/assembly.pdf) | Mounting, wiring and calibration (Chinese) |
| [`lib/coords2angle.h`](lib/coords2angle.h) | Tank coordinates to absolute pan and tilt for a fixed camera and the laser |
| [`lib/pic18f4520_hal.h`](lib/pic18f4520_hal.h) | Single-header hardware abstraction layer for XC8 |
| [`lib/pic18f4520_config.h`](lib/pic18f4520_config.h) | Configuration bits for the HAL |

## Quick start

1. Create an MPLAB X project for the PIC18F4520 with XC8 and add `gimbal/example/main.c`, `gimbal/gimbal.c` and `gimbal/gimbal_scan.c`. On the bench, MPLAB X v6.20 and XC8 4.00 build it from the git-ignored `tmp/FinbeamGimbal.X`.
2. Flash it with a PICkit 3. Keep the PICkit's target power off when the board has its own supply.
3. Wire the board as below and open a serial terminal at 1200 baud, 8N1.
4. Type `5,0` and press Enter. The PIC answers `X=5 Y=0` and the pan servo turns.

To aim at fish, run [laser-follow](../tools/laser-follow/README.md) on the Mac. It sends the same commands.

## Wiring

| PIC pin | Connects to |
|---|---|
| RD0 | Pan servo (X) signal |
| RD1 | Tilt servo (Y) signal |
| RC6/TX | USB–UART adapter RX |
| RC7/RX | USB–UART adapter TX |
| GND | Adapter ground and servo supply ground |

Power the MG90S servos from a separate 5 V supply and join its ground to the PIC's. The example runs from the internal 8 MHz oscillator, the only clock at which the gimbal module produces correct angles.

## UART protocol

The example reads one command per line at 1200 baud, 8N1, and echoes each character it receives.

| Command | Reply |
|---|---|
| `X,Y` in whole degrees, for example `-5,3` | `X=-5 Y=3` after moving, or `ERR: type X,Y in degrees, or s` |
| `s` | `scan on` or `scan off`. A new angle also stops the scan. |

At startup the PIC prints `gimbal ready, X=0 Y=0`. While idle it rewrites the prompt `Enter angle X,Y (s = scan):` every 2 seconds, so an open terminal soon shows whether the PIC is talking. Both axes accept −90 to 90, and `0,0` is the trimmed center.

The firmware assumes X+ right and Y+ up, seen from behind the laser. On the current bench mount, +Y moves the beam down. laser-follow learns each axis's direction in its startup check, so it works either way.

### When the PIC does not answer

A `/dev/cu.usbserial-*` port only shows that the Mac sees the adapter. Close every program holding the port, including laser-follow and `screen`, then list the ports and watch the raw output from `vision/`:

```sh
uv run python -m serial.tools.list_ports -v
uv run python -m serial.tools.miniterm /dev/cu.usbserial-1240 1200
```

Replace the device name with your adapter's and press **Ctrl+]** to leave miniterm. Without the idle prompt, check the PIC's power, the flashed program, the adapter's logic level, the common ground and the TX/RX pair. If typed characters come back at any baud rate but the prompt never appears, the adapter's TX and RX are shorted and the PIC is not on the line.

## Libraries

`coords2angle()` maps a point in the fixed camera's tank rectangle, from `(0, 0)` at the top left to `(1, 1)` at the bottom right, to absolute pan and tilt for the laser. Straight ahead is 90° on both axes, so subtract 90 before calling `gimbal_set_angle()`. It returns false for invalid geometry or coordinates. Measure each `CameraPosition` in centimeters: X rightward from the tank's left edge, Y upward from the bottom edge, and the distance perpendicular to the front glass. `fish_depth_cm` extends the camera's ray behind the glass; use 0 for the glass plane, since one image cannot measure depth.

`pic18f4520_hal.h` defines `putch()` and `getch()` for XC8 standard I/O and runs the internal oscillator at 500 kHz by default. It also uses Timer1, which the gimbal module owns, so the two cannot share a program until one of them moves to another timer.

On the Mac, `fish-calibrate` computes the same angles for the glass plane. See [From camera to motor](../docs/architecture.md#from-camera-to-motor).
