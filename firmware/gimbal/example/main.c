/*
 * Bench test for the gimbal. Serial terminal: 1200 8N1, end lines with Enter.
 *   30,-15   move to X = 30, Y = -15 degrees (stops a scan)
 *   s        start / stop the scan
 */
#pragma config OSC = INTIO67
#pragma config WDT = OFF
#pragma config PWRT = ON
#pragma config BOREN = ON
#pragma config PBADEN = OFF
#pragma config LVP = OFF
#pragma config CPD = OFF
#pragma config MCLRE = OFF      /* same as the lab projects: no MCLR pull-up needed */

#include <xc.h>
#include <stdint.h>
#include <stdio.h>
#include "../gimbal.h"
#include "../gimbal_scan.h"

#define _XTAL_FREQ 8000000

/* The PIC cannot tell when the terminal is opened, so while it waits for input
 * it keeps rewriting the prompt on the same line. */
#define PROMPT           "\rEnter angle X,Y (s = scan): "
#define PROMPT_REPEAT_MS 2000

static uint8_t scanning;

static char line[16];
static uint8_t line_length;

void __interrupt(high_priority) high_isr(void) {
    if (PIE2bits.CCP2IE && PIR2bits.CCP2IF) {
        gimbal_isr();
    }
}

static void uart_init(void) {
    TRISCbits.TRISC6 = 1;
    TRISCbits.TRISC7 = 1;
    BAUDCONbits.BRG16 = 0;
    SPBRG = 103;                /* 8 MHz / (64 * 104) = 1202 baud */
    TXSTA = 0b00100000;         /* TXEN, BRGH = 0 */
    RCSTA = 0b10010000;         /* SPEN, CREN */
}

void putch(char c) {
    while (!PIR1bits.TXIF) { }
    TXREG = c;
}

/* Reads one signed integer and moves *text past it. Returns 0 if there is none. */
static uint8_t read_int(const char **text, int *value) {
    const char *p = *text;
    uint8_t negative = 0;
    int n = 0;

    while (*p == ' ' || *p == ',') p++;
    if (*p == '-') {
        negative = 1;
        p++;
    }
    if (*p < '0' || *p > '9') return 0;
    while (*p >= '0' && *p <= '9') {
        if (n < 1000) n = n * 10 + (int)(*p - '0');
        p++;
    }
    *value = negative ? -n : n;
    *text = p;
    return 1;
}

static void run_command(const char *text) {
    int x, y;

    if (text[0] == 's' && text[1] == '\0') {
        scanning = !scanning;
        if (scanning) gimbal_scan_start();
        printf("scan %s\r\n", scanning ? "on" : "off");
        return;
    }
    if (read_int(&text, &x) && read_int(&text, &y) && *text == '\0'
            && x >= GIMBAL_X_MIN_DEG && x <= GIMBAL_X_MAX_DEG
            && y >= GIMBAL_Y_MIN_DEG && y <= GIMBAL_Y_MAX_DEG) {
        scanning = 0;
        gimbal_set_angle(x, y);
        printf("X=%d Y=%d\r\n", x, y);
    } else {
        printf("ERR: type X,Y in degrees, or s\r\n");
    }
}

static void poll_uart(void) {
    if (RCSTAbits.OERR) {       /* an overrun stops reception until cleared */
        RCSTAbits.CREN = 0;
        RCSTAbits.CREN = 1;
    }
    if (!PIR1bits.RCIF) return;

    char c = RCREG;
    if (c == '\r' || c == '\n') {
        if (line_length > 0) {
            line[line_length] = '\0';
            line_length = 0;
            printf("\r\n");
            run_command(line);
        }
        printf(PROMPT);
    } else if (line_length < sizeof(line) - 1) {
        line[line_length++] = c;
        putch(c);
    }
}

void main(void) {
    uint8_t elapsed_ms = 0;
    uint16_t idle_ms = 0;

    OSCCONbits.IRCF = 0b111;    /* 8 MHz */

    uart_init();
    gimbal_init();
    INTCONbits.GIEH = 1;
    printf("\r\ngimbal ready, X=0 Y=0\r\n" PROMPT);

    while (1) {
        poll_uart();
        __delay_ms(1);
        if (scanning && ++elapsed_ms >= SCAN_STEP_MS) {
            elapsed_ms = 0;
            gimbal_scan_step();
        }
        if (scanning || line_length > 0) {
            idle_ms = 0;
        } else if (++idle_ms >= PROMPT_REPEAT_MS) {
            idle_ms = 0;
            printf(PROMPT);
        }
    }
}
