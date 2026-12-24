#include "board.h"
#include "display.h"

#define BUTTON_DEBOUNCE_MS 30u
#define SCREEN_SWITCH_MS 3000u

#if MODE == MODE_UNIT_STEP
unsigned graph_selected(uint32_t now) {
    static unsigned show_graph = 1;
    static uint32_t last_change_ms;
#if USE_SW1
    static unsigned candidate_pressed, stable_pressed;
    unsigned pressed = board_button_pressed();
    if (pressed != candidate_pressed) {
        candidate_pressed = pressed;
        last_change_ms = now;
    }
    if (candidate_pressed != stable_pressed && now - last_change_ms >= BUTTON_DEBOUNCE_MS) {
        stable_pressed = candidate_pressed;
        if (stable_pressed) {
            show_graph = !show_graph;
        }
    }
#else
    if (now - last_change_ms >= SCREEN_SWITCH_MS) {
        last_change_ms = now;
        show_graph = !show_graph;
    }
#endif
    return show_graph;
}
#endif
