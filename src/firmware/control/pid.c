#include "loop.h"

void loop_reset(Loop *loop, unsigned frequency) {
    const double sample_period = 1.0 / frequency;
    const double filter_time = 0.52 / 1000;

    /* Tustin coefficients are calculated in double before storage as float. */
    *loop = (Loop){.sample_period = (float)sample_period,
                   .derivative_decay = (float)((2 * filter_time - sample_period) /
                                               (2 * filter_time + sample_period)),
                   .derivative_gain = (float)(2 * 3.37 / (2 * filter_time + sample_period)),
                   .integral_gain = (float)(51.40 * sample_period / 2)};
}

Sample control_sample(Loop *loop, uint32_t tick, float reference) {
    const float error = reference - loop->plant.y;

    loop->integral += loop->integral_gain * (error + loop->previous_error);
    loop->derivative = loop->derivative_decay * loop->derivative +
                       loop->derivative_gain * (error - loop->previous_error);
    loop->previous_error = error;

    return (Sample){.tick = tick,
                    .r = reference,
                    .y = loop->plant.y,
                    .u = 66.20f * error + loop->integral + loop->derivative};
}
