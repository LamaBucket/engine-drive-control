#include "display.h"
#include "ssd1306.h"

static char *format_unsigned(char *out, unsigned value) {
    char reverse[10];
    unsigned count = 0;
    do {
        reverse[count++] = '0' + value % 10;
        value /= 10;
    } while (value);
    while (count) {
        *out++ = reverse[--count];
    }
    *out = 0;
    return out;
}

static void format_decimal(char *cursor, float value) {
    if (value < 0) {
        *cursor++ = '-';
        value = -value;
    }
    unsigned scaled = (unsigned)(100 * value + 0.5f);
    cursor = format_unsigned(cursor, scaled / 100);
    *cursor++ = '.';
    *cursor++ = '0' + (scaled / 10) % 10;
    *cursor++ = '0' + scaled % 10;
    *cursor = 0;
}

static void draw_value_row(unsigned y, char *label, float value) {
    char text[24];
    format_decimal(text, value);
    SSD1306_GotoXY(0, y);
    SSD1306_Puts(label, &Font_7x10, 1);
    SSD1306_Puts(text, &Font_7x10, 1);
}

void display(const View *view) {
    char text[16];
    format_unsigned(text, FREQUENCY);
    SSD1306_Fill(0);
    SSD1306_GotoXY(0, 0);
    SSD1306_Puts(text, &Font_7x10, 1);
    SSD1306_Puts(" Hz", &Font_7x10, 1);
    draw_value_row(15, "R ", view->sample.r);
    draw_value_row(30, "Y ", view->sample.y);
    if (view->valid) {
        draw_value_row(45, "OS % ", view->overshoot_pct);
    } else {
        SSD1306_GotoXY(0, 45);
        SSD1306_Puts("OS % --", &Font_7x10, 1);
    }
    SSD1306_UpdateScreen();
}

#if MODE == MODE_UNIT_STEP
enum { LEFT = 30, RIGHT = 126, TOP = 1, BOTTOM = 40, LAST_TICK = GRAPH_LAST_TICK };

static unsigned output_to_pixel(float y) {
    if (y <= 0) {
        return BOTTOM;
    }
    if (y >= 1.10f) {
        return TOP;
    }
    return BOTTOM - (unsigned)(y * ((BOTTOM - TOP) / 1.10f) + 0.5f);
}

static void draw_text(unsigned x, unsigned y, char *text) {
    SSD1306_GotoXY(x, y);
    SSD1306_Puts(text, &Font_7x10, SSD1306_COLOR_WHITE);
}

static void draw_graph_axes(void) {
    draw_text(0, 0, "1.10");
    draw_text(16, 31, "0");
    draw_text(LEFT, 42, "0");
    draw_text(84, 42, "150 ms");
    SSD1306_DrawLine(LEFT, TOP, LEFT, BOTTOM, SSD1306_COLOR_WHITE);
    SSD1306_DrawLine(LEFT, BOTTOM, RIGHT, BOTTOM, SSD1306_COLOR_WHITE);
}

static void draw_recorded_trace(const volatile Sample *samples, unsigned count) {
    if (count) {
        unsigned reference_y = output_to_pixel(samples[0].r);
        for (unsigned x = LEFT; x <= RIGHT; x += 3) {
            SSD1306_DrawPixel(x, reference_y, SSD1306_COLOR_WHITE);
        }

        unsigned previous_x = LEFT, previous_y = output_to_pixel(samples[0].y);
        SSD1306_DrawPixel(previous_x, previous_y, SSD1306_COLOR_WHITE);
        for (unsigned i = 1; i < count; ++i) {
            uint32_t tick = samples[i].tick;
            if (tick > LAST_TICK) {
                break;
            }
            unsigned x = LEFT + (tick * (RIGHT - LEFT) + LAST_TICK / 2) / LAST_TICK;
            unsigned y = output_to_pixel(samples[i].y);
            /* Draw the held output between recorded ticks. */
            SSD1306_DrawLine(previous_x, previous_y, x, previous_y, SSD1306_COLOR_WHITE);
            SSD1306_DrawLine(x, previous_y, x, y, SSD1306_COLOR_WHITE);
            previous_x = x;
            previous_y = y;
        }
    }
}

static void draw_final_metrics(const View *view, uint32_t settling_tick) {
    if (view->sample.tick == EXPERIMENT_TICKS) {
        char text[24];
        draw_text(0, 53, "OS");
        format_decimal(text, view->overshoot_pct);
        SSD1306_Puts(text, &Font_7x10, SSD1306_COLOR_WHITE);
        SSD1306_Puts("% Ts", &Font_7x10, SSD1306_COLOR_WHITE);
        if (settling_tick <= view->sample.tick) {
            /* Seconds keep even a 12 s settling time within the 128 px draw_value_row. */
            unsigned seconds = settling_tick >= FREQUENCY;
            float time = (seconds ? 1.0f : 1000.0f) * settling_tick / FREQUENCY;
            format_decimal(text, time);
            SSD1306_Puts(text, &Font_7x10, SSD1306_COLOR_WHITE);
            SSD1306_Puts(seconds ? "s" : "ms", &Font_7x10, SSD1306_COLOR_WHITE);
        } else {
            SSD1306_Puts(">12s", &Font_7x10, SSD1306_COLOR_WHITE);
        }
    } else {
        draw_text(0, 53, "OS --  Ts --");
    }
}

void display_graph(const View *view, const volatile Sample *samples, unsigned count,
                   uint32_t settling_tick) {
    SSD1306_Fill(SSD1306_COLOR_BLACK);
    draw_graph_axes();
    draw_recorded_trace(samples, count);
    draw_final_metrics(view, settling_tick);
    SSD1306_UpdateScreen();
}
#endif
