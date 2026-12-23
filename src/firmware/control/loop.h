#pragma once
#include <stdint.h>
typedef struct { float x1, x2, y; } Plant;
typedef struct { float h, a, b, c, integral, derivative, previous_error; Plant x; } Loop;
typedef struct { uint32_t tick; float r, y, u; } Sample;
void loop_reset(Loop *loop, unsigned frequency);
Sample control_sample(Loop *loop, uint32_t tick, float reference);
void plant_advance(Loop *loop, float u);
