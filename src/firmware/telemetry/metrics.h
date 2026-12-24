#pragma once
#include "loop.h"
typedef struct {
    float peak, end_error;
    uint32_t outside_plus_one;
} Metrics;
void measure(Metrics *metrics, Sample sample);
