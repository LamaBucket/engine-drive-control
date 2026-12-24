#include "board.h"

#define TIMER_TICKS_PER_SECOND 1000000u

void control_timer_start(void) {
    __HAL_RCC_TIM2_CLK_ENABLE();
    TIM2->PSC = timer_clock(TIMER_BUS_APB1) / TIMER_TICKS_PER_SECOND - 1;
    TIM2->ARR = TIMER_TICKS_PER_SECOND / FREQUENCY - 1;
    TIM2->EGR = TIM_EGR_UG;
    TIM2->SR = 0;
    TIM2->DIER = TIM_DIER_UIE;
    NVIC_SetPriority(TIM2_IRQn, 1);
    NVIC_EnableIRQ(TIM2_IRQn);
    TIM2->CR1 = TIM_CR1_CEN;
}

void control_timer_stop(void) {
    TIM2->CR1 = 0;
}

void control_timer_acknowledge(void) {
    TIM2->SR = 0;
}

void cycle_counter_start(void) {
    CoreDebug->DEMCR |= CoreDebug_DEMCR_TRCENA_Msk;
    DWT->CYCCNT = 0;
    DWT->CTRL |= DWT_CTRL_CYCCNTENA_Msk;
}

unsigned cycle_counter_read(void) {
    return DWT->CYCCNT;
}
