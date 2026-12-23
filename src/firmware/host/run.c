#include <stdio.h>
#include <stdlib.h>
#include <math.h>
#include "metrics.h"
int main(int argc, char **argv) {
    if (argc != 2) return 2;
    unsigned hz = (unsigned)atoi(argv[1]);
    if (hz!=100 && hz!=500 && hz!=1000 && hz!=5000) return 2;
    Loop loop;
    loop_reset(&loop,hz);
    Metrics m = {0};
    puts("tick,t_s,r,y,u");
    for (unsigned k=0; k<=12*hz; k++) {
        Sample s = control_sample(&loop,k,1);
        if (!isfinite(loop.x.x1) || !isfinite(loop.x.x2) || !isfinite(s.y) ||
            !isfinite(s.u) || !isfinite(loop.integral) || !isfinite(loop.derivative)) return 3;
        printf("%u,%.17g,1,%.17g,%.17g\n",k,(double)k/hz,s.y,s.u);
        measure(&m,s);
        if (k < 12*hz) plant_advance(&loop,s.u);
    }
    fprintf(stderr,"%.17g %u %.17g\n",m.peak,m.outside_plus_one,m.end_error);
}
