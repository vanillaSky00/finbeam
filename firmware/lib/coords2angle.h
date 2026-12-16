#ifndef FINBEAM_COORDS2ANGLE_H
#define FINBEAM_COORDS2ANGLE_H

#include <math.h>
#include <stdbool.h>
#include <stdint.h>

typedef struct {
    float distance_cm;  /* Perpendicular distance to the front glass. */
    float x_cm;         /* Right from the left edge. */
    float y_cm;         /* Up from the bottom edge. */
} CameraPosition;

typedef struct {
    float width_cm;
    float height_cm;
    CameraPosition fixed;     /* Optical center of the fixed camera. */
    CameraPosition tracking;  /* Rotation center of the tracking camera. */
    float fish_depth_cm;      /* Estimated distance behind the front glass. */
} TankGeometry;

typedef struct {
    int16_t pan_deg;
    int16_t tilt_deg;
} CameraAngles;

static inline bool coords2angle_valid_camera(const CameraPosition *camera) {
    return camera->distance_cm > 0 && isfinite(camera->distance_cm) &&
           isfinite(camera->x_cm) && isfinite(camera->y_cm);
}

/**
 * Both cameras face the front glass squarely at neutral, with no roll.
 * Model a straight viewing ray, ignoring refraction through glass and water.
 * A single image cannot determine fish_depth_cm; use 0 for the glass plane.
 * Normalize against the tank rectangle in a fixed, front-facing image:
 * x = (pixel_x - left) / width_px, y = (pixel_y - top) / height_px.
 * Both axes use [0, 1], with (0, 0) at the top left.
 * Output absolute pan-then-tilt angles, not changes from the current pose.
 * Straight ahead is (90, 90) degrees; right and up increase the angles.
 * Return false without changing out for invalid geometry or coordinates.
 */
static inline bool coords2angle(const TankGeometry *tank, float x, float y,
                                CameraAngles *out) {
    if (!tank || !out || !(x >= 0 && x <= 1 && y >= 0 && y <= 1) ||
        !(tank->width_cm > 0 && tank->height_cm > 0 && tank->fish_depth_cm >= 0) ||
        !isfinite(tank->width_cm) || !isfinite(tank->height_cm) ||
        !isfinite(tank->fish_depth_cm) ||
        !coords2angle_valid_camera(&tank->fixed) ||
        !coords2angle_valid_camera(&tank->tracking)) {
        return false;
    }

    /* Extend the fixed camera's ray beyond its intersection with the glass. */
    float fish_x = x * tank->width_cm;
    float fish_y = (1.0f - y) * tank->height_cm;
    if (tank->fish_depth_cm > 0) {
        const float ratio = tank->fish_depth_cm / tank->fixed.distance_cm;
        fish_x += (fish_x - tank->fixed.x_cm) * ratio;
        fish_y += (fish_y - tank->fixed.y_cm) * ratio;
    }

    const float dx = fish_x - tank->tracking.x_cm;
    const float dy = fish_y - tank->tracking.y_cm;
    const float dz = tank->tracking.distance_cm + tank->fish_depth_cm;
    const float horizontal = hypotf(dx, dz);
    if (!isfinite(horizontal) || !isfinite(dy)) {
        return false;
    }
    const float degrees = 57.2957795f; /* 180 / pi */
    out->pan_deg = (int16_t)(90.5f + atan2f(dx, dz) * degrees);
    out->tilt_deg = (int16_t)(90.5f + atan2f(dy, horizontal) * degrees);
    return true;
}

#endif /* FINBEAM_COORDS2ANGLE_H */
