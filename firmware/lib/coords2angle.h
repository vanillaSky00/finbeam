#ifndef FINBEAM_COORDS2ANGLE_H
#define FINBEAM_COORDS2ANGLE_H

#include <math.h>
#include <stdbool.h>
#include <stdint.h>

typedef struct {
    float distance_cm;  /* Perpendicular distance from pivot to front glass. */
    float width_cm;
    float height_cm;
    float camera_x_cm;  /* Pivot projection measured right from the left edge. */
    float camera_y_cm;  /* Pivot projection measured up from the bottom edge. */
} TankGeometry;

typedef struct {
    int16_t pan_deg;
    int16_t tilt_deg;
} CameraAngles;

/**
 * Map a fish box center on the front glass to a pan-then-tilt camera mount.
 * Normalize against the tank rectangle in a fixed, front-facing image:
 * x = (pixel_x - left) / width_px, y = (pixel_y - top) / height_px.
 * Both axes use [0, 1], with (0, 0) at the top left.
 * Straight ahead is (90, 90) degrees; right and up increase the angles.
 * Return false without changing out for invalid geometry or coordinates.
 */
static inline bool coords2angle(const TankGeometry *tank, float x, float y,
                                CameraAngles *out) {
    if (!tank || !out || !(x >= 0 && x <= 1 && y >= 0 && y <= 1) ||
        !(tank->distance_cm > 0 && tank->width_cm > 0 && tank->height_cm > 0) ||
        !isfinite(tank->distance_cm) || !isfinite(tank->width_cm) ||
        !isfinite(tank->height_cm) || !isfinite(tank->camera_x_cm) ||
        !isfinite(tank->camera_y_cm)) {
        return false;
    }

    const float dx = x * tank->width_cm - tank->camera_x_cm;
    const float dy = (1.0f - y) * tank->height_cm - tank->camera_y_cm;
    const float dz = tank->distance_cm;
    const float horizontal = sqrtf(dx * dx + dz * dz);
    const float degrees = 57.2957795f; /* 180 / pi */
    out->pan_deg = (int16_t)(90.5f + atan2f(dx, dz) * degrees);
    out->tilt_deg = (int16_t)(90.5f + atan2f(dy, horizontal) * degrees);
    return true;
}

#endif /* FINBEAM_COORDS2ANGLE_H */
