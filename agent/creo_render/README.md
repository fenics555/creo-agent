# creo_render — прозрачные PNG-рендеры каталога (J-Link)

Модуль по правилу `Creo\API\SKILL_creo_jlink_raster_render.md` §7.

## Что делает
1. `creo_render.bat <MODEL> <outDir> [base|exploded|both] [W_in] [H_in]` — из ЖИВОГО графического Creo
   (J-Link, `-i:rpc_input`, НЕ `-g:no_graphics`) рендерит окно модели в TIFF @600 DPI:
   `base` → `<base>-jpeg1.tif` (собранное), `exploded` → `<base>-jpeg2.tif` (разнесёнка).
2. `render_post.py IN.tif OUT.png` — Pillow: белый фон → `A=0` (RGB белый сохраняется),
   объект центрируется на холсте `940×940` RGBA с защитным полем ≥32 px, `pHYs=39370`.
3. `render_post.py --compare REF.png GOT.png` — сверка полей/объекта/заливки с эталоном.

## Требования
- Один живой GUI-сеанс Creo на лицензию; `Display()` обязателен (без него `XToolkitNotDisplayed`).
- Пути (CREO_COMMON, JAVA_BIN) — из `..\creo_pdf\creo_pdf_env.py --dump` (как у `creo_export`).
- PNG/альфы в J-Link нет: только BMP/TIFF/EPS/JPEG; α собирается Pillow.

## Паспорт приёмки (эталон `23-1017gri-jpeg1/2.png`)
`940×940`, RGBA, фон `255,255,255,0`; собранный — объект 808×840, поля 50/50/66/66;
разнесённый — 876×670, поля 135/135/32/32. Сверка — `render_post.py --compare`.

## Эксперименты
Только `D:\AI\tmp\`; `Z:` — чтение (`.clinerules` §4.2).
