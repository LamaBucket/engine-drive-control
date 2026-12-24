#include "board.h"
#include "ssd1306.h"

/* Stable RAM layout for a subsequent SWD dump. First 150 ms sampled at
 * max 1000 Hz, thereafter 50 Hz. Metrics always use the full sample rate. */
#define CAPACITY 768u
volatile Sample trace[CAPACITY];
volatile uint32_t trace_count, trace_overflow, missed_periods, isr_max_cycles;
volatile uint32_t trace_hz;
volatile uint32_t trace_mode;
volatile Metrics quality;
static Loop loop;
static Metrics current;
static volatile Sample latest;
static unsigned tick, last_entry, budget;
static float fixed_reference;
void TIM2_IRQHandler(void) {
    const unsigned start_cycles = DWT->CYCCNT;
    TIM2->SR = 0;
    if (tick) {
        unsigned elapsed = start_cycles - last_entry;
        unsigned periods = (elapsed + budget / 2) / budget;
        if (periods > 1) {
            missed_periods += periods - 1;
        }
    }
    last_entry = start_cycles;
    float reference = MODE == 0 ? board_reference() : fixed_reference;
    Sample sample = control_sample(&loop, tick, reference);
    latest = sample;

    /* Metrics use every tick; the SWD trace is stored at a lower rate. */
    if (MODE != 0 && reference > 0) {
        measure(&current, sample);
        quality = current;
    }
    unsigned trace_stride =
        tick <= FREQUENCY * 15 / 100 ? (FREQUENCY > 1000 ? FREQUENCY / 1000 : 1) : FREQUENCY / 50;
    if (tick <= 12 * FREQUENCY && tick % trace_stride == 0) {
        if (trace_count < CAPACITY) {
            trace[trace_count++] = sample;
        } else {
            trace_overflow++;
        }
    }
    board_led(sample.y);

    /* The displayed sample precedes the plant update for this interval. */
    if (MODE != 0 && tick == 12 * FREQUENCY) {
        TIM2->CR1 = 0;
    } else {
        plant_advance(&loop, sample.u);
    }
    tick++;
    unsigned elapsed_cycles = DWT->CYCCNT - start_cycles;
    if (elapsed_cycles > isr_max_cycles) {
        isr_max_cycles = elapsed_cycles;
    }
}

int main(void) {
    HAL_Init();
    SystemClock_Config();
    board_init();
    MX_I2C1_Init();
    unsigned oled_ready = SSD1306_Init();
    trace_hz = FREQUENCY;
    trace_mode = MODE;
    loop_reset(&loop, FREQUENCY);
    fixed_reference = MODE == 1 ? 1 : board_reference();
    CoreDebug->DEMCR |= CoreDebug_DEMCR_TRCENA_Msk;
    DWT->CYCCNT = 0;
    DWT->CTRL |= DWT_CTRL_CYCCNTENA_Msk;
    budget = HAL_RCC_GetHCLKFreq() / FREQUENCY;
    __HAL_RCC_TIM2_CLK_ENABLE();
    TIM2->PSC = timer_clock(0) / 1000000 - 1;
    TIM2->ARR = 1000000 / FREQUENCY - 1;
    TIM2->EGR = TIM_EGR_UG;
    TIM2->SR = 0;
    TIM2->DIER = TIM_DIER_UIE;
    NVIC_SetPriority(TIM2_IRQn, 1);
    NVIC_EnableIRQ(TIM2_IRQn);
    TIM2->CR1 = TIM_CR1_CEN;
    unsigned last_refresh = HAL_GetTick();
    for (;;) {
        uint32_t now = HAL_GetTick();
#if MODE == 1
        unsigned graph = graph_selected(now);
#endif
        if (oled_ready && now - last_refresh >= 200) {
            __disable_irq();
            View view = {.sample = latest};
            float peak = quality.peak;
#if MODE == 1
            /* Single producer appends to trace. These entries are now immutable. */
            unsigned count = trace_count;
            uint32_t settling_tick = quality.outside_plus_one;
#endif
            __enable_irq();
            view.valid = MODE != 0 && fixed_reference > 0;
            if (view.valid && peak > fixed_reference) {
                view.overshoot_pct = 100 * (peak - fixed_reference) / fixed_reference;
            }
#if MODE == 1
            if (graph) {
                display_graph(&view, trace, count, settling_tick);
            } else
#endif
                display(&view);
            last_refresh = HAL_GetTick();
        }
        __WFI();
    }
}
