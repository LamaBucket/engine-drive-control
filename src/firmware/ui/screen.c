#include "board.h"

#if MODE == 1
unsigned graph_selected(uint32_t now) {
    static unsigned graph = 1;
    static uint32_t changed_at;
#if USE_SW1
    static unsigned candidate, stable;
    unsigned pressed = (GPIOA->IDR & GPIO_PIN_9) == 0;
    if (pressed != candidate) {
        candidate = pressed;
        changed_at = now;
    }
    if (candidate != stable && now - changed_at >= 30) {
        stable = candidate;
        if (stable) {
            graph = !graph;
        }
    }
#else
    if (now - changed_at >= 3000) {
        changed_at = now;
        graph = !graph;
    }
#endif
    return graph;
}
#endif
