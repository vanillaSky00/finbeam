#include <xc.h>
#include <stdint.h>
#include "gimbal.h"

#define SERVO_X_LAT  LATDbits.LATD0
#define SERVO_X_TRIS TRISDbits.TRISD0
#define SERVO_Y_LAT  LATDbits.LATD1
#define SERVO_Y_TRIS TRISDbits.TRISD1

/* Pulse widths measured in lab 8: -90 deg = 500 us, +90 deg = 2400 us. */
#define SERVO_MIN_US 500u
#define SERVO_MAX_US 2400u
#define FRAME_US     20000u

/* Written by gimbal_set_angle(), taken by the ISR only when pending_ready is
 * set, so the ISR never sees a half-written 16-bit value. */
static volatile uint16_t pending_x_us, pending_y_us;
static volatile uint8_t pending_ready;

static uint16_t pulse_x_us, pulse_y_us;
static uint8_t phase;

static int clamp(int value, int low, int high) {
    if (value < low) return low;
    if (value > high) return high;
    return value;
}

static uint16_t tenths_to_us(int servo_tenths) {
    uint32_t from_min = (uint32_t)(clamp(servo_tenths, -900, 900) + 900);
    return (uint16_t)(SERVO_MIN_US + from_min * (SERVO_MAX_US - SERVO_MIN_US) / 1800u);
}

void gimbal_set_angle(int x_deg, int y_deg) {
    gimbal_set_angle_tenths(x_deg * 10, y_deg * 10);
}

void gimbal_set_angle_tenths(int x_tenths, int y_tenths) {
    x_tenths = clamp(x_tenths, GIMBAL_X_MIN_DEG * 10, GIMBAL_X_MAX_DEG * 10);
    y_tenths = clamp(y_tenths, GIMBAL_Y_MIN_DEG * 10, GIMBAL_Y_MAX_DEG * 10);
    uint16_t x_us = tenths_to_us(GIMBAL_X_DIR * (x_tenths + GIMBAL_X_TRIM_DEG * 10));
    uint16_t y_us = tenths_to_us(GIMBAL_Y_DIR * (y_tenths + GIMBAL_Y_TRIM_DEG * 10));

    pending_ready = 0;
    pending_x_us = x_us;
    pending_y_us = y_us;
    pending_ready = 1;
}

void gimbal_init(void) {
    SERVO_X_LAT = 0;
    SERVO_Y_LAT = 0;
    SERVO_X_TRIS = 0;
    SERVO_Y_TRIS = 0;

    phase = 0;
    gimbal_set_angle(0, 0);

    T3CONbits.T3CCP2 = 0;       /* CCP2 compares against Timer1 */
    T3CONbits.T3CCP1 = 0;
    T1CON = 0b10010000;         /* 16-bit access, Fosc/4, prescaler 1:2 = 1 us */
    TMR1H = 0;
    TMR1L = 0;
    CCP2CON = 0b00001010;       /* compare: interrupt only, pin untouched */
    CCPR2 = 1000;

    RCONbits.IPEN = 1;
    IPR2bits.CCP2IP = 1;        /* high priority: latency here is servo jitter */
    PIR2bits.CCP2IF = 0;
    PIE2bits.CCP2IE = 1;
    T1CONbits.TMR1ON = 1;
}

/* One 20 ms frame: X pulse, then Y pulse, then both low for the rest.
 * Each edge is scheduled from the previous one, so delays never add up. */
void gimbal_isr(void) {
    PIR2bits.CCP2IF = 0;

    if (phase == 0) {
        SERVO_X_LAT = 1;
        if (pending_ready) {
            pulse_x_us = pending_x_us;
            pulse_y_us = pending_y_us;
            pending_ready = 0;
        }
        CCPR2 += pulse_x_us;
        phase = 1;
    } else if (phase == 1) {
        SERVO_X_LAT = 0;
        SERVO_Y_LAT = 1;
        CCPR2 += pulse_y_us;
        phase = 2;
    } else {
        SERVO_Y_LAT = 0;
        CCPR2 += FRAME_US - pulse_x_us - pulse_y_us;
        phase = 0;
    }
}
