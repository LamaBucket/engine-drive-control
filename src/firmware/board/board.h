#pragma once
#include "main.h"
#include "metrics.h"
#ifndef FREQUENCY
#define FREQUENCY 1000
#endif
#ifndef MODE
#define MODE 0
#endif
_Static_assert(FREQUENCY == 100 || FREQUENCY == 500 || FREQUENCY == 1000 || FREQUENCY == 5000,
               "unsupported frequency");
_Static_assert(MODE >= 0 && MODE <= 2, "0 live / 1 unit / 2 latched ADC");
typedef struct {
    Sample sample;
    float overshoot_pct;
    unsigned valid;
} View;
#ifndef USE_SW1
#define USE_SW1 1
#endif
_Static_assert(USE_SW1 == 0 || USE_SW1 == 1, "SW1 must be 0 or 1");
#if MODE == 1
unsigned graph_selected(uint32_t now);
void display_graph(const View *view, const volatile Sample *samples, unsigned count,
                   uint32_t settling_tick);
#endif
void SystemClock_Config(void);
void MX_I2C1_Init(void);
void board_init(void);
float board_reference(void);
void board_led(float y);
unsigned timer_clock(unsigned apb2);
void display(const View *view);
