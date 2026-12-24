#pragma once

#include "main.h"
#include "config.h"

void SystemClock_Config(void);
void MX_I2C1_Init(void);
void board_init(void);
float board_reference(void);
void board_led(float output);
unsigned board_button_pressed(void);
typedef enum { TIMER_BUS_APB1, TIMER_BUS_APB2 } TimerBus;
unsigned timer_clock(TimerBus bus);

void control_timer_start(void);
void control_timer_stop(void);
void control_timer_acknowledge(void);
void cycle_counter_start(void);
unsigned cycle_counter_read(void);
