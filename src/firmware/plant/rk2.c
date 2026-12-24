#include "loop.h"

void plant_advance(Loop *loop, float control) {
    const Plant previous = loop->x;
    const float step = loop->h;

    /* Estimate the first two states at the midpoint of the sampling interval. */
    const float midpoint_x1 = previous.x1 + (step / 2) * (100 * (control - previous.x1));
    const float midpoint_x2 = previous.x2 + (step / 2) * (25 * (previous.x1 - previous.x2));

    /* The state derivatives do not depend on the angle itself. */
    loop->x = (Plant){.x1 = previous.x1 + step * 100 * (control - midpoint_x1),
                      .x2 = previous.x2 + step * 25 * (midpoint_x1 - midpoint_x2),
                      .y = previous.y + step * 0.65f * midpoint_x2};
}
