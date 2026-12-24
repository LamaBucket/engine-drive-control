# STM32 drive control

STM32F103C8T6, ПИД-регулятор электропривода с ЭМУ. Дискретизация Тастина, модель объекта интегрируется методом средней точки RK2. Основная частота — 1000 Гц.

## Код

- `src/firmware/control/` — состояния контура и ПИД.
- `src/firmware/plant/` — шаг RK2.
- `src/firmware/board/main.c` — порядок запуска и расчёт одного такта.
- `src/firmware/board/board.c` — настройка кнопки, АЦП и ШИМ.
- `src/firmware/board/timing.c` — управление TIM2 и счётчик циклов.
- `src/firmware/board/clock_i2c.c` — тактирование 72 МГц и I²C.
- `src/firmware/config.h` — режим, частота и длительность опыта.
- `src/firmware/ui/` — числовой экран, график OLED и переключение SW1.
- `src/firmware/telemetry/` — метрики и выгрузка журнала через SWD.
- `src/python/` — эталонный расчёт и чтение дампов SRAM.
- `src/firmware/vendor/` — STM32 HAL, CMSIS и драйвер SSD1306.

В `board_init()` последовательно вызываются `configure_button()`, `start_potentiometer_adc()` и `start_led_pwm()`. Регистры периферии сосредоточены в `board/`, работа с SSD1306 — в `ui/`.

Каждый такт TIM2 читает уставку, вычисляет ошибку и управление, сохраняет текущий выход и обновляет состояния объекта. Отрисовка OLED выполняется в основном цикле. В фиксированных опытах расчёт заканчивается через 12 с. Время установления определяется по последнему выходу из полосы ±2 % за весь опыт.

## Сборка

Нужны Arm GNU Toolchain и GNU Make. Из корня проекта:

```sh
make MODE=1 FREQUENCY=1000
```

BIN и ELF появляются в `src/firmware/build/`. Режимы — `MODE=0` для непрерывного задания от АЦП, `MODE=1` для единичной ступени, `MODE=2` для фиксации уровня АЦП при старте. Частоты — 100, 500, 1000 и 5000 Гц.

В `reference_pid.py` функция `main()` вызывает расчёт, сохранение таблиц и построение трёх графиков. Формулы сосредоточены в `coefficients()`, `rk2()` и `simulate()`. В `read_capture.py` отдельно читаются символы ELF, разбирается SRAM и сохраняются CSV/JSON.

## Расчёт на Python

```sh
python3 -m pip install -r src/python/requirements.txt
python3 src/python/reference_pid.py
```

Расчётные CSV и рисунки создаются в `build/reference/`. Команда `make profiles` собирает все варианты прошивки.

## Измерения

В `artifacts/firmware/` лежат шесть образов, загруженных на стенд. Они соответствуют сохранённым дампам SRAM. Результат сборки текущих исходников находится в `src/firmware/build/`. В `artifacts/experiments/` сохранены дампы SRAM, отсчёты и кадры OLED шести опытов. Кадры OLED восстановлены из буфера контроллера, графики построены по журналам SWD.

[Таблица измерений](artifacts/experiments/measurements.csv)

Чтобы выгрузить CSV и метрики из сохранённого дампа:

```sh
python3 src/python/read_capture.py artifacts/firmware/pmsu_1000_m1.elf artifacts/experiments/01_1000Hz_MODE1/sram.bin build/capture
```
