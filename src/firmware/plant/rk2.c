#include "loop.h"
void plant_advance(Loop *s, float u) {
    const Plant old = s->x;
    const float h = s->h;
    float m1 = old.x1 + (h/2)*(100*(u-old.x1));
    float m2 = old.x2 + (h/2)*(25*(old.x1-old.x2));
    /* RHS is independent of the midpoint angle. */
    s->x = (Plant){old.x1 + h*100*(u-m1), old.x2 + h*25*(m1-m2),
                   old.y + h*0.65f*m2};
}
