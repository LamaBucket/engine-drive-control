#include "metrics.h"

void measure(Metrics *metrics, Sample sample) {
    if (sample.y > metrics->peak) {
        metrics->peak = sample.y;
    }

    const float error = sample.r - sample.y;
    metrics->end_error = error < 0 ? -error : error;

    /* Each later excursion invalidates the previous settling-time estimate. */
    if (metrics->end_error > 0.02f * sample.r) {
        metrics->outside_plus_one = sample.tick + 1;
    }
}
