#include "board.h"
#include "display.h"
#include "ssd1306.h"

/* These symbols are exported through SWD and decoded with the matching ELF. */
volatile Sample trace[TRACE_CAPACITY];
volatile uint32_t trace_count, trace_overflow, missed_periods, isr_max_cycles;
volatile uint32_t trace_hz;
volatile uint32_t trace_mode;
volatile Metrics quality;

static Loop loop;
static Metrics current;
static volatile Sample latest;
static unsigned tick, last_entry, budget;
static float fixed_reference;

static void record_timer_interval(unsigned start_cycles) {
    if (tick) {
        unsigned elapsed = start_cycles - last_entry;
        unsigned periods = (elapsed + budget / 2) / budget;
        if (periods > 1) {
            missed_periods += periods - 1;
        }
    }
    last_entry = start_cycles;
}

static void record_sample(Sample sample) {
    if (MODE != MODE_LIVE_REFERENCE && sample.r > 0) {
        measure(&current, sample);
        quality = current;
    }

    /* Keep up to 1000 samples/s for the graph window, then 50 samples/s. */
    unsigned stride = FREQUENCY / 50;
    if (tick <= GRAPH_LAST_TICK) {
        stride = FREQUENCY > 1000 ? FREQUENCY / 1000 : 1;
    }
    if (tick <= EXPERIMENT_TICKS && tick % stride == 0) {
        if (trace_count < TRACE_CAPACITY) {
            trace[trace_count++] = sample;
        } else {
            trace_overflow++;
        }
    }
}

void TIM2_IRQHandler(void) {
    const unsigned start_cycles = cycle_counter_read();
    control_timer_acknowledge();
    record_timer_interval(start_cycles);

    float reference = MODE == MODE_LIVE_REFERENCE ? board_reference() : fixed_reference;
    Sample sample = control_sample(&loop, tick, reference);
    latest = sample;
    record_sample(sample);
    board_led(sample.y);

    /* u[k] advances the plant from the recorded y[k] to the next sample. */
    if (MODE != MODE_LIVE_REFERENCE && tick == EXPERIMENT_TICKS) {
        control_timer_stop();
    } else {
        plant_advance(&loop, sample.u);
    }
    tick++;

    unsigned elapsed_cycles = cycle_counter_read() - start_cycles;
    if (elapsed_cycles > isr_max_cycles) {
        isr_max_cycles = elapsed_cycles;
    }
}

static void start_experiment(void) {
    trace_hz = FREQUENCY;
    trace_mode = MODE;
    loop_reset(&loop, FREQUENCY);
    fixed_reference = MODE == MODE_UNIT_STEP ? 1 : board_reference();
    cycle_counter_start();
    budget = HAL_RCC_GetHCLKFreq() / FREQUENCY;
    control_timer_start();
}

static void refresh_display(unsigned show_graph) {
    /* Copy related ISR values together; draw after interrupts are enabled. */
    __disable_irq();
    View view = {.sample = latest};
    float peak = quality.peak;
#if MODE == MODE_UNIT_STEP
    unsigned count = trace_count;
    uint32_t settling_tick = quality.outside_plus_one;
#endif
    __enable_irq();

    view.valid = MODE != MODE_LIVE_REFERENCE && fixed_reference > 0;
    if (view.valid && peak > fixed_reference) {
        view.overshoot_pct = 100 * (peak - fixed_reference) / fixed_reference;
    }
#if MODE == MODE_UNIT_STEP
    if (show_graph) {
        display_graph(&view, trace, count, settling_tick);
        return;
    }
#else
    (void)show_graph;
#endif
    display(&view);
}

int main(void) {
    HAL_Init();
    SystemClock_Config();
    board_init();
    MX_I2C1_Init();
    unsigned oled_ready = SSD1306_Init();

    start_experiment();
    unsigned last_refresh = HAL_GetTick();
    for (;;) {
        uint32_t now = HAL_GetTick();
        unsigned show_graph = 0;
#if MODE == MODE_UNIT_STEP
        show_graph = graph_selected(now);
#endif
        if (oled_ready && now - last_refresh >= DISPLAY_REFRESH_MS) {
            refresh_display(show_graph);
            last_refresh = HAL_GetTick();
        }
        __WFI();
    }
}
