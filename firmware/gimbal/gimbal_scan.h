/*
 * Zigzag search pattern for the gimbal: X sweeps side to side while Y drifts
 * slowly, both without stopping. Uses no hardware of its own.
 */
#ifndef GIMBAL_SCAN_H
#define GIMBAL_SCAN_H

#define SCAN_X_DEG         50   /* -50 .. +50 */
#define SCAN_Y_DEG         30   /* -30 .. +30 */
#define SCAN_X_STEP_DEG    1
#define SCAN_Y_DEG_PER_ROW 10   /* Y travel during one X sweep */
#define SCAN_STEP_MS       20   /* call gimbal_scan_step() this often */

/* Moves to the bottom-left corner. */
void gimbal_scan_start(void);

/* Moves one step along the pattern. To stop scanning, stop calling it. */
void gimbal_scan_step(void);

#endif
