#include "loop.h"

void plant_advance(Loop *loop, float control) {
    const Plant previous = loop->plant;
    const float step = loop->sample_period;

    /* Estimate the first two states at the midpoint of the sampling interval. */
    const float midpoint_x1 =
        previous.emu_output + (step / 2) * (100 * (control - previous.emu_output));
    const float midpoint_x2 =
        previous.motor_speed + (step / 2) * (25 * (previous.emu_output - previous.motor_speed));

    /* The state derivatives do not depend on the angle itself. */
    loop->plant =
        (Plant){.emu_output = previous.emu_output + step * 100 * (control - midpoint_x1),
                .motor_speed = previous.motor_speed + step * 25 * (midpoint_x1 - midpoint_x2),
                .y = previous.y + step * 0.65f * midpoint_x2};
}
