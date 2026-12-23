CROSS ?= arm-none-eabi-
FREQUENCY ?= 1000
MODE ?= 0
SW1 ?= 1
NAME = build/pmsu_$(FREQUENCY)_m$(MODE)
ifeq ($(MODE):$(SW1),1:0)
NAME := $(NAME)_auto
endif
V = vendor
D = $(V)/Drivers
INC = -Iboard -Icontrol -Itelemetry -I$(V)/Core/Inc -I$(D)/CMSIS/Include -I$(D)/CMSIS/Device/ST/STM32F1xx/Include -I$(D)/STM32F1xx_HAL_Driver/Inc
FLAGS = -mcpu=cortex-m3 -mthumb -Os -g -ffunction-sections -fdata-sections -ffp-contract=off -Wall -Wextra
CORE = control/pid.c plant/rk2.c telemetry/metrics.c
APP = $(CORE) $(wildcard board/*.c ui/*.c)
LIB = $(wildcard $(V)/Core/Src/*.c $(D)/STM32F1xx_HAL_Driver/Src/*.c $(V)/Core/Startup/*.s)
DEFS = -DSTM32F103xB -DUSE_HAL_DRIVER -DFREQUENCY=$(FREQUENCY) -DMODE=$(MODE) -DUSE_SW1=$(SW1)
all: $(NAME).bin
$(NAME).elf: $(APP) $(LIB) $(wildcard board/*.h control/*.h telemetry/*.h) $(V)/STM32F103C8TX_FLASH.ld Makefile
	@mkdir -p build
	$(CROSS)gcc $(FLAGS) $(INC) $(DEFS) $(APP) $(LIB) -T$(V)/STM32F103C8TX_FLASH.ld -nostartfiles --specs=nano.specs --specs=nosys.specs  -Wl,--gc-sections,--print-memory-usage -o $@
	$(CROSS)size $@
$(NAME).bin: $(NAME).elf
	$(CROSS)objcopy -O binary $< $@
build/host: force-host $(CORE) host/run.c control/loop.h telemetry/metrics.h
	@mkdir -p build
	$(CC) -std=c11 -O2 -Wall -Wextra -Werror -ffp-contract=off -Icontrol -Itelemetry $(CORE) host/run.c -o $@
PYTHON ?= python3
verify: build/host
	$(PYTHON) host/verify.py
.PHONY: all verify force-host
