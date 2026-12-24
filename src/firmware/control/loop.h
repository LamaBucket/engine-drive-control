#pragma once

#include <stdint.h>

typedef struct {
    float x1; /* Scaled EMU output. */
    float x2; /* Scaled motor speed. */
    float y;  /* Output angle. */
} Plant;

typedef struct {
    float h; /* Sampling period, seconds. */
    float a; /* Derivative feedback coefficient. */
    float b; /* Derivative error coefficient. */
    float c; /* Trapezoidal integral coefficient. */
    float integral;
    float derivative;
    float previous_error;
    Plant x;
} Loop;

/* Binary SWD record: uint32 tick followed by three IEEE 754 floats. */
typedef struct {
    uint32_t tick;
    float r;
    float y;
    float u;
} Sample;

void loop_reset(Loop *loop, unsigned frequency);
Sample control_sample(Loop *loop, uint32_t tick, float reference);
void plant_advance(Loop *loop, float control);
