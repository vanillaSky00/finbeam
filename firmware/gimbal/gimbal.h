/*
 * Two-axis laser gimbal: two MG90S servos on RD0 (X) and RD1 (Y).
 *
 * RD0/RD1 have no hardware PWM, so the pulses come from Timer1 + CCP2 compare
 * interrupts. This module owns Timer1 and CCP2; the RC1/RB3 pin is not used.
 * Requires Fosc = 8 MHz (1 Timer1 tick = 1 us).
 */
#ifndef GIMBAL_H
#define GIMBAL_H

/* Allowed travel in degrees. Narrow these if the mount hits something. */
#define GIMBAL_X_MIN_DEG (-90)
#define GIMBAL_X_MAX_DEG 90
#define GIMBAL_Y_MIN_DEG (-90)
#define GIMBAL_Y_MAX_DEG 90

/* Turning direction, 1 or -1. Seen from behind the laser, X+ must be right and
 * Y+ must be up. Flip the sign of an axis that moves the wrong way. */
#define GIMBAL_X_DIR (-1)
#define GIMBAL_Y_DIR 1

/* Centre correction: the angles you had to type to hit the centre mark while
 * both trims were 0. Afterwards 0,0 hits the mark. */
#define GIMBAL_X_TRIM_DEG 0
#define GIMBAL_Y_TRIM_DEG 0

/* Centres both servos and starts the pulses. Enable GIEH/GIEL afterwards. */
void gimbal_init(void);

/* X+ = right, Y+ = up, 0 = centre. Out-of-range angles are clamped.
 * Both axes change together at the start of the next 20 ms frame. */
void gimbal_set_angle(int x_deg, int y_deg);

/* Same, in tenths of a degree (305 = 30.5 degrees), for slow smooth motion. */
void gimbal_set_angle_tenths(int x_tenths, int y_tenths);

/* Call from the high-priority interrupt when PIR2bits.CCP2IF is set. */
void gimbal_isr(void);

#endif
