# Gimbal

Aims the laser with two MG90S servos: X (pan) on RD0, Y (tilt) on RD1. Seen from behind the laser, X+ is right and Y+ is up.

| File | Purpose |
|---|---|
| `gimbal.h`, `gimbal.c` | Point the laser at an angle |
| `gimbal_scan.h`, `gimbal_scan.c` | Zigzag search pattern (optional) |
| `example/main.c` | Bench test over a serial terminal, 1200 8N1. Not for the final firmware: it has its own `main()` |
| `assembly.pdf` | Mounting, wiring and calibration (Chinese) |

## Use

```c
#include "gimbal.h"

void __interrupt(high_priority) high_isr(void) {
    if (PIE2bits.CCP2IE && PIR2bits.CCP2IF) gimbal_isr();
}

void main(void) {
    OSCCONbits.IRCF = 0b111;      /* 8 MHz, required */
    gimbal_init();
    INTCONbits.GIEH = 1;
    gimbal_set_angle(30, -15);    /* X = 30, Y = -15 degrees */
    while (1) { }
}
```

## What it needs

- **Fosc = 8 MHz.** At any other clock the angles are wrong.
- **Timer1, CCP2, RD0 and RD1.** Nothing else may use them. The CCP2 pin itself stays free.
- **Interrupt priorities on.** `gimbal_init()` sets `IPEN`. Keep other work in the high-priority interrupt short, because delays there make the servos jitter.
- **A separate 5 V supply for the servos**, with its ground joined to the PIC's.

`GIMBAL_X_DIR`, `GIMBAL_Y_DIR` and the trims in `gimbal.h` belong to one physical build. Check them again after reassembling; the steps are in `assembly.pdf`.
