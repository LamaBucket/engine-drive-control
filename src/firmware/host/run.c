#include <stdio.h>
#include <stdlib.h>
#include <math.h>
#include "metrics.h"

int main(int argc, char **argv) {
    if (argc != 2) {
        return 2;
    }
    unsigned frequency = (unsigned)atoi(argv[1]);
    if (frequency != 100 && frequency != 500 && frequency != 1000 && frequency != 5000) {
        return 2;
    }
    Loop loop;
    loop_reset(&loop, frequency);
    Metrics metrics = {0};
    puts("tick,t_s,r,y,u");
    for (unsigned tick = 0; tick <= 12 * frequency; tick++) {
        Sample sample = control_sample(&loop, tick, 1);
        if (!isfinite(loop.x.x1) || !isfinite(loop.x.x2) || !isfinite(sample.y) ||
            !isfinite(sample.u) || !isfinite(loop.integral) || !isfinite(loop.derivative)) {
            return 3;
        }
        printf("%u,%.17g,1,%.17g,%.17g\n", tick, (double)tick / frequency, sample.y, sample.u);
        measure(&metrics, sample);
        if (tick < 12 * frequency) {
            plant_advance(&loop, sample.u);
        }
    }
    fprintf(stderr, "%.17g %u %.17g\n", metrics.peak, metrics.outside_plus_one, metrics.end_error);
}
