#pragma once

#include "config.h"
#include "metrics.h"

typedef struct {
    Sample sample;
    float overshoot_pct;
    unsigned valid;
} View;

void display(const View *view);
#if MODE == MODE_UNIT_STEP
unsigned graph_selected(uint32_t now);
void display_graph(const View *view, const volatile Sample *samples, unsigned count,
                   uint32_t settling_tick);
#endif
