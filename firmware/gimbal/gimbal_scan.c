#include "gimbal.h"
#include "gimbal_scan.h"

static int scan_x, scan_dx;         /* degrees */
static int scan_y, scan_dy;         /* hundredths of a degree */

void gimbal_scan_start(void) {
    scan_x = -SCAN_X_DEG;
    scan_dx = SCAN_X_STEP_DEG;
    scan_y = -SCAN_Y_DEG * 100;
    scan_dy = SCAN_Y_DEG_PER_ROW * 100 / (2 * SCAN_X_DEG / SCAN_X_STEP_DEG);
    gimbal_set_angle_tenths(scan_x * 10, scan_y / 10);
}

void gimbal_scan_step(void) {
    if (scan_x + scan_dx > SCAN_X_DEG || scan_x + scan_dx < -SCAN_X_DEG) {
        scan_dx = -scan_dx;
    }
    if (scan_y + scan_dy > SCAN_Y_DEG * 100 || scan_y + scan_dy < -SCAN_Y_DEG * 100) {
        scan_dy = -scan_dy;
    }
    scan_x += scan_dx;
    scan_y += scan_dy;
    gimbal_set_angle_tenths(scan_x * 10, scan_y / 10);
}
