#include "board.h"

unsigned timer_clock(unsigned apb2) {
    unsigned divider = RCC->CFGR & (apb2 ? RCC_CFGR_PPRE2 : RCC_CFGR_PPRE1);
    unsigned pclk = apb2 ? HAL_RCC_GetPCLK2Freq() : HAL_RCC_GetPCLK1Freq();
    return divider ? 2 * pclk : pclk;
}

void board_init(void) {
    __HAL_RCC_GPIOA_CLK_ENABLE();
#if MODE == 1 && USE_SW1
    /* JSW1 closed, J7 BTN-COMM to GND. PA9 is an input with pull-up. */
    GPIO_InitTypeDef sw1 = {.Pin = GPIO_PIN_9, .Mode = GPIO_MODE_INPUT, .Pull = GPIO_PULLUP};
    HAL_GPIO_Init(GPIOA, &sw1);
#endif
    __HAL_RCC_ADC1_CLK_ENABLE();
    __HAL_RCC_ADC_CONFIG(RCC_ADCPCLK2_DIV6);
    GPIOA->CRL &= ~GPIO_CRL_MODE0;
    GPIOA->CRL &= ~GPIO_CRL_CNF0;
    ADC1->SMPR2 = ADC_SMPR2_SMP0; /* 239.5 ADC clocks */
    ADC1->SQR3 = 0;
    ADC1->CR2 = ADC_CR2_ADON;
    /* ADC power-up stabilization before TIM2 starts. */
    HAL_Delay(1);
    ADC1->CR2 |= ADC_CR2_RSTCAL;
    while (ADC1->CR2 & ADC_CR2_RSTCAL) {
    }
    ADC1->CR2 |= ADC_CR2_CAL;
    while (ADC1->CR2 & ADC_CR2_CAL) {
    }
    ADC1->CR2 |= ADC_CR2_CONT | ADC_CR2_EXTSEL | ADC_CR2_EXTTRIG;
    ADC1->CR2 |= ADC_CR2_SWSTART;
    while (!(ADC1->SR & ADC_SR_EOC)) {
    }

    __HAL_RCC_TIM1_CLK_ENABLE();
    __HAL_RCC_GPIOB_CLK_ENABLE();
    GPIOB->CRH = (GPIOB->CRH & ~(15u << 20)) | (10u << 20); /* PB13 = TIM1_CH1N */
    TIM1->PSC = timer_clock(1) / 1000000 - 1;
    TIM1->ARR = 999;
    TIM1->CCMR1 = (7u << TIM_CCMR1_OC1M_Pos) | TIM_CCMR1_OC1PE;
    TIM1->CCER = TIM_CCER_CC1E | TIM_CCER_CC1NE; /* PWM2 complemented: high while CNT < CCR1 */
    TIM1->BDTR = TIM_BDTR_MOE;
    TIM1->EGR = TIM_EGR_UG;
    TIM1->CR1 = TIM_CR1_CEN;
}

float board_reference(void) {
    return (float)(ADC1->DR & 4095u) / 4095.00f;
}

void board_led(float y) {
    float brightness = y < 0 ? 0 : (y > 1 ? 1 : y);
    TIM1->CCR1 = (unsigned)(1000 * brightness);
}
