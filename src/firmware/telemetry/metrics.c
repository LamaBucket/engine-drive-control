#include "metrics.h"
void measure(Metrics *m, Sample s) {
    if (s.y > m->peak) m->peak = s.y;
    float error = s.r - s.y;
    m->end_error = error < 0 ? -error : error;
    if (m->end_error > 0.02f*s.r) m->outside_plus_one = s.tick + 1;
}
