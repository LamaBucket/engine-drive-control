CROSS ?= arm-none-eabi-
FREQUENCY ?= 1000
MODE ?= 0
SW1 ?= 1

NAME = build/pmsu_$(FREQUENCY)_m$(MODE)
ifeq ($(MODE):$(SW1),1:0)
NAME := $(NAME)_auto
endif
VENDOR = vendor
DRIVERS = $(VENDOR)/Drivers
INC = -I. -Iui -Iboard \
    -Icontrol \
    -Itelemetry \
    -I$(VENDOR)/Core/Inc \
    -I$(DRIVERS)/CMSIS/Include \
    -I$(DRIVERS)/CMSIS/Device/ST/STM32F1xx/Include \
    -I$(DRIVERS)/STM32F1xx_HAL_Driver/Inc
FLAGS = -mcpu=cortex-m3 \
    -mthumb \
    -Os \
    -g \
    -ffunction-sections \
    -fdata-sections \
    -ffp-contract=off \
    -Wall \
    -Wextra
CORE = control/pid.c plant/rk2.c telemetry/metrics.c
APP = $(CORE) $(wildcard board/*.c ui/*.c)
LIB = $(wildcard $(VENDOR)/Core/Src/*.c) \
    $(wildcard $(DRIVERS)/STM32F1xx_HAL_Driver/Src/*.c) \
    $(wildcard $(VENDOR)/Core/Startup/*.s)
DEFS = -DSTM32F103xB -DUSE_HAL_DRIVER -DFREQUENCY=$(FREQUENCY) -DMODE=$(MODE) -DUSE_SW1=$(SW1)

all: $(NAME).bin

$(NAME).elf: $(APP) $(LIB) $(wildcard *.h board/*.h control/*.h telemetry/*.h ui/*.h) $(VENDOR)/STM32F103C8TX_FLASH.ld Makefile
	@mkdir -p build
	$(CROSS)gcc $(FLAGS) $(INC) $(DEFS) $(APP) $(LIB) -T$(VENDOR)/STM32F103C8TX_FLASH.ld -nostartfiles --specs=nano.specs --specs=nosys.specs  -Wl,--gc-sections,--print-memory-usage -o $@
	$(CROSS)size $@

$(NAME).bin: $(NAME).elf
	$(CROSS)objcopy -O binary $< $@

.PHONY: all
