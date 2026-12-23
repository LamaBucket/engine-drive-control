#include "loop.h"
void loop_reset(Loop *s, unsigned frequency) {
    const double h = 1.0 / frequency, tf = 0.52 / 1000;
    *s = (Loop){.h = (float)h, .a = (float)((2*tf-h)/(2*tf+h)),
                .b = (float)(2*3.37/(2*tf+h)), .c = (float)(51.40*h/2)};
}
Sample control_sample(Loop *s, uint32_t tick, float r) {
    float e = r - s->x.y;
    s->integral += s->c * (e + s->previous_error);
    s->derivative = s->a * s->derivative + s->b * (e - s->previous_error);
    s->previous_error = e;
    return (Sample){tick, r, s->x.y, 66.20f*e + s->integral + s->derivative};
}
