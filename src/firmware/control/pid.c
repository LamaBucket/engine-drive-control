#include "loop.h"

void loop_reset(Loop *loop, unsigned frequency) {
    const double sample_period = 1.0 / frequency;
    const double filter_time = 0.52 / 1000;

    /* Tustin coefficients are calculated in double before storage as float. */
    *loop =
        (Loop){.h = (float)sample_period,
               .a = (float)((2 * filter_time - sample_period) / (2 * filter_time + sample_period)),
               .b = (float)(2 * 3.37 / (2 * filter_time + sample_period)),
               .c = (float)(51.40 * sample_period / 2)};
}

Sample control_sample(Loop *loop, uint32_t tick, float reference) {
    const float error = reference - loop->x.y;

    loop->integral += loop->c * (error + loop->previous_error);
    loop->derivative = loop->a * loop->derivative + loop->b * (error - loop->previous_error);
    loop->previous_error = error;

    return (Sample){.tick = tick,
                    .r = reference,
                    .y = loop->x.y,
                    .u = 66.20f * error + loop->integral + loop->derivative};
}
