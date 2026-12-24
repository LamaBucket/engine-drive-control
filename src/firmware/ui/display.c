#include "board.h"
#include "ssd1306.h"

static char *digits(char *out, unsigned value) {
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

static void decimal(char *p, float value) {
    if (value < 0) {
        *p++ = '-';
        value = -value;
    }
    unsigned scaled = (unsigned)(100 * value + 0.5f);
    p = digits(p, scaled / 100);
    *p++ = '.';
    *p++ = '0' + (scaled / 10) % 10;
    *p++ = '0' + scaled % 10;
    *p = 0;
}

static void row(unsigned y, char *label, float value) {
    char text[24];
    decimal(text, value);
    SSD1306_GotoXY(0, y);
    SSD1306_Puts(label, &Font_7x10, 1);
    SSD1306_Puts(text, &Font_7x10, 1);
}

void display(const View *v) {
    char text[16];
    digits(text, FREQUENCY);
    SSD1306_Fill(0);
    SSD1306_GotoXY(0, 0);
    SSD1306_Puts(text, &Font_7x10, 1);
    SSD1306_Puts(" Hz", &Font_7x10, 1);
    row(15, "R ", v->sample.r);
    row(30, "Y ", v->sample.y);
    if (v->valid) {
        row(45, "OS % ", v->overshoot_pct);
    } else {
        SSD1306_GotoXY(0, 45);
        SSD1306_Puts("OS % --", &Font_7x10, 1);
    }
    SSD1306_UpdateScreen();
}

#if MODE == 1
enum { LEFT = 30, RIGHT = 126, TOP = 1, BOTTOM = 40, LAST_TICK = FREQUENCY * 150 / 1000 };

static unsigned plot_y(float y) {
    if (y <= 0) {
        return BOTTOM;
    }
    if (y >= 1.10f) {
        return TOP;
    }
    return BOTTOM - (unsigned)(y * ((BOTTOM - TOP) / 1.10f) + 0.5f);
}

static void label(unsigned x, unsigned y, char *text) {
    SSD1306_GotoXY(x, y);
    SSD1306_Puts(text, &Font_7x10, SSD1306_COLOR_WHITE);
}

void display_graph(const View *v, const volatile Sample *samples, unsigned count,
                   uint32_t settling_tick) {
    SSD1306_Fill(SSD1306_COLOR_BLACK);
    label(0, 0, "1.10");
    label(16, 31, "0");
    label(LEFT, 42, "0");
    label(84, 42, "150 ms");
    SSD1306_DrawLine(LEFT, TOP, LEFT, BOTTOM, SSD1306_COLOR_WHITE);
    SSD1306_DrawLine(LEFT, BOTTOM, RIGHT, BOTTOM, SSD1306_COLOR_WHITE);

    if (count) {
        unsigned reference_y = plot_y(samples[0].r);
        for (unsigned x = LEFT; x <= RIGHT; x += 3) {
            SSD1306_DrawPixel(x, reference_y, SSD1306_COLOR_WHITE);
        }

        unsigned previous_x = LEFT, previous_y = plot_y(samples[0].y);
        SSD1306_DrawPixel(previous_x, previous_y, SSD1306_COLOR_WHITE);
        for (unsigned i = 1; i < count; ++i) {
            uint32_t tick = samples[i].tick;
            if (tick > LAST_TICK) {
                break;
            }
            unsigned x = LEFT + (tick * (RIGHT - LEFT) + LAST_TICK / 2) / LAST_TICK;
            unsigned y = plot_y(samples[i].y);
            /* Draw the held output between recorded ticks. */
            SSD1306_DrawLine(previous_x, previous_y, x, previous_y, SSD1306_COLOR_WHITE);
            SSD1306_DrawLine(x, previous_y, x, y, SSD1306_COLOR_WHITE);
            previous_x = x;
            previous_y = y;
        }
    }

    if (v->sample.tick == 12u * FREQUENCY) {
        char text[24];
        label(0, 53, "OS");
        decimal(text, v->overshoot_pct);
        SSD1306_Puts(text, &Font_7x10, SSD1306_COLOR_WHITE);
        SSD1306_Puts("% Ts", &Font_7x10, SSD1306_COLOR_WHITE);
        if (settling_tick <= v->sample.tick) {
            /* Seconds keep even a 12 s settling time within the 128 px row. */
            unsigned seconds = settling_tick >= FREQUENCY;
            float time = (seconds ? 1.0f : 1000.0f) * settling_tick / FREQUENCY;
            decimal(text, time);
            SSD1306_Puts(text, &Font_7x10, SSD1306_COLOR_WHITE);
            SSD1306_Puts(seconds ? "s" : "ms", &Font_7x10, SSD1306_COLOR_WHITE);
        } else {
            SSD1306_Puts(">12s", &Font_7x10, SSD1306_COLOR_WHITE);
        }
    } else {
        label(0, 53, "OS --  Ts --");
    }
    SSD1306_UpdateScreen();
}
#endif
