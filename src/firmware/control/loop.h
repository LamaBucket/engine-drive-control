#pragma once

#include <stdint.h>

typedef struct {
    float emu_output;  /* Scaled EMU output. */
    float motor_speed; /* Scaled motor speed. */
    float y;           /* Output angle. */
} Plant;

typedef struct {
    float sample_period;    /* Sampling period, seconds. */
    float derivative_decay; /* Derivative feedback coefficient. */
    float derivative_gain;  /* Derivative error coefficient. */
    float integral_gain;    /* Trapezoidal integral coefficient. */
    float integral;
    float derivative;
    float previous_error;
    Plant plant;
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
