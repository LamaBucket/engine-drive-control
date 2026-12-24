# STM32 drive control

STM32F103C8T6, ПИД-регулятор электропривода с ЭМУ. Дискретизация Тастина, модель объекта интегрируется методом средней точки RK2. Основная частота — 1000 Гц.

## Код

- `src/firmware/control/` — состояния контура и ПИД.
- `src/firmware/plant/` — шаг RK2.
- `src/firmware/board/` — запуск периферии и обработчик TIM2.
- `src/firmware/ui/` — числовой экран, график OLED и переключение SW1.
- `src/firmware/telemetry/` — метрики и выгрузка журнала через SWD.
- `src/firmware/host/run.c` — выполнение того же алгоритма на компьютере.
- `src/python/` — эталонный расчёт, проверки C, ELF и OLED, чтение дампов SRAM.
- `src/firmware/vendor/` — STM32 HAL, CMSIS и драйвер SSD1306.

Каждый такт TIM2 читает уставку, вычисляет ошибку и управление, сохраняет текущий выход и обновляет состояния объекта. Отрисовка OLED выполняется в основном цикле. В фиксированных опытах расчёт заканчивается через 12 с. Время установления определяется по последнему выходу из полосы ±2 % за весь опыт.

## Сборка

Нужны Arm GNU Toolchain и GNU Make. Из корня проекта:

```sh
make MODE=1 FREQUENCY=1000
```

BIN и ELF появляются в `src/firmware/build/`. Режимы — `MODE=0` для непрерывного задания от АЦП, `MODE=1` для единичной ступени, `MODE=2` для фиксации уровня АЦП при старте. Частоты — 100, 500, 1000 и 5000 Гц.

## Проверки

```sh
python3 -m pip install -r src/python/requirements.txt
make profiles
make verify PYTHON=python3
python3 src/python/check_elf.py
python3 src/python/check_oled.py
```

Цель `profiles` собирает все варианты для проверки. Расчётные CSV и рисунки создаются в `build/`. На macOS с Apple Silicon проверки Unicorn выполняются в Python x86_64 через Rosetta.

## Измерения

В `artifacts/firmware/` лежат шесть образов, загруженных на стенд. В `artifacts/experiments/` сохранены дампы SRAM, отсчёты и кадры OLED шести опытов. Кадры OLED восстановлены из буфера контроллера, графики построены по журналам SWD.

[Таблица измерений](artifacts/experiments/measurements.csv)

Чтобы выгрузить CSV и метрики из сохранённого дампа:

```sh
python3 src/python/read_capture.py artifacts/firmware/pmsu_1000_m1.elf artifacts/experiments/01_1000Hz_MODE1/sram.bin build/capture
```
