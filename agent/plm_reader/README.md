# plm_reader — данные изделий ИЗ ФАЙЛОВ Creo (без CREO)

Факты — свежие цитаты из кода (09.12.2026). Исправлено: «57 ключей» (в реестре 44), ссылки на несуществующие
`fix_plm.py`/`fix_scanner.py`, строка `settings_version` (это `CURRENT_SETTINGS_VERSION = 3`, plm_settings.py:27).
Бэкап: `data\backup\pre_plm_e3_README.md`.

## 1. Назначение
- `plm_scanner.py` — «ЕДИНСТВЕННЫЙ, кто читает файлы Creo» (стр. 2), по КАРТЕ `#UGC_TOC`,
  «ОДИН раз в RAM (дисковый кеш ЗАПРЕЩЁН)» (стр. 4–5); Creo не запускается, CREOSON не нужен.
- Данные — SQLite-база `db\plm_reader.db`; показ — HTML-витрина `plm_graph.py` + `plm_graph_page.html`
  и Tk-окно. `engine.py` читает базу, публикует черновик скана, файлы Creo НЕ читает (стр. 7–8).

## 2. Архитектура
Сканер пишет только свои таблицы (стр. 6–10); связи — `plm_build_links.py`; показ — `plm_graph.py`.
Закон скана:
- «ПИШЕМ ВСЁ, что вернул сканер (закон: ничего не отбрасывать)» (стр. 1514);
- «НЕ изменился (размер+время[+хэш]) — НЕ читаем и не трогаем» (engine.py:2402), `_skip = (not full) and
  _scan_unchanged(...)` (engine.py:2391); при `scan_verify_hash` — SHA-256 против `meta` (`sha:<путь>`);
- перед записью файл чистится по `path` во всех своих таблицах — перескан ЗАМЕНЯЕТ, не накапливает (стр. 1532–1546);
- V225: буфер строк на таблицу, затем `executemany` (стр. 1523, 1736–1739); `except: pass` на DELETE
  заменён счётчиком `_del_err` (стр. 1529).

БД: `plm_schema.py` — единый источник схемы, 32 таблицы (счётчик `CREATE TABLE`), `media` (BLOB превью,
`sha UNIQUE`) — стр. 172; тест `tests/test_schema_parity.py` (32/32). Журнал — `journal_mode=WAL` +
`busy_timeout=5000` (plm_database.py:206–207, «Единый журнал — WAL», владелец 09.12.2026).

HTTP: `plm_http.py` — `/preview/<id>` из `media.preview_blob`; порт 8767 на 127.0.0.1, аргумент или
`PLM_PREVIEW_PORT` (стр. 5, 92–97); fallback без BLOB — `media_cache.json` + папка `media`; порт 8765 и
витрину `ui\*`, `web\*` не трогает (стр. 4).

Витрина: карточки узлов; фильтры `fm` (материал), `fd` (обозначение), `fr` (ревизия), `fdate` (дата)
(plm_graph_page.html:479–484); «показано N из M» при обрезке (стр. 579, 782–784); каналы `db`, `inherit`,
`dwg`, `mfg` (plm_graph.py:288–303; plm_build_links.py:86–94).

## 3. Настройки — 44 записи `SETTINGS_SPEC` (plm_settings.py:140–234)
Дефолты — из `DEFAULT_SETTINGS` (стр. 28–132).

| гр | ключ | тип | дефолт | что меняет |
|---|---|---|---|---|
| СКАН | max_size_mb | int | 24 | порог размера файла |
| СКАН | recurse | bool | true | подпапки |
| СКАН | latest_only | bool | true | фильтр показа (скан берёт все итерации) |
| СКАН | depth | int | 0 | глубина (0 = все) |
| СКАН | full | bool | false | полный скан |
| СКАН | scan_verify_hash | bool | false | сверка SHA-256 |
| СКАН | auto_refresh | bool | true | автообновление при новой базе |
| СКАН | show_limit | int | 50000 | строк за раз |
| СКАН | purge_keep | int | 2 | версий оставлять (Purge) |
| СКАН | write_mentions | bool | true | mentions (39% базы) |
| ПОКАЗ | graph_graph_layout | choice | row | строй графа |
| ПОКАЗ | graph_card_layout | choice | row | строй связей |
| ПОКАЗ | graph_depth | int | 3 | уровней |
| ПОКАЗ | graph_nodes_max | int | 120 | узлов на экране |
| ПОКАЗ | graph_children_max | int | 25 | связей у узла |
| ПОКАЗ | graph_list_max | int | 800 | строк списка |
| ПОКАЗ | graph_links_max | int | 120 | связей в карточке |
| ПОКАЗ | graph_card_h | int | 230 | высота карточки, px |
| ПОКАЗ | graph_thumb | int | 40 | миниатюра, px |
| ПОКАЗ | graph_page_nodes | int | 60000 | узлов на странице |
| ПОКАЗ | graph_chunk_nodes | int | 1200 | узлов в порции |
| ПОКАЗ | lazy_first_chunk | int | 1500 | строк сразу |
| ПОКАЗ | graph_open_browser | bool | true | открывать браузер |
| ПОКАЗ | graph_show_loose | bool | true | одиночки библиотеки |
| ПОКАЗ | river_step | choice | неделя | шаг бинов |
| ПОКАЗ | river_periods | int | 0 | периодов (0 = вся) |
| ПОКАЗ | river_top | int | 10 | потоков сверху |
| ПОКАЗ | river_new | bool | false | учитывать новые |
| СБОРКА | post_scan_build_links | bool | true | links после скана |
| СБОРКА | post_scan_build_graph | bool | true | граф-связи после скана |
| ПРЕВЬЮ | graph_media | bool | true | собирать превью |
| ПРЕВЬЮ | graph_image_mode | choice | auto | auto/pict/draw/none |
| ПРЕВЬЮ | graph_media_limit | int | 0 | предел превью за прогон |
| ПРЕВЬЮ | graph_scan_budget | int | 120 | бюджет чтения, сек |
| ПАРАМ | param_layout | choice | col | в строку / под столб |
| ПАРАМ | param_glue | text | ` · ` | разделитель |
| ПАРАМ | param_max | int | 0 | не больше (0 = все) |
| ПАРАМ | param_pick | list | [] | только эти имена |

СPECIAL (тип `special` не рисуется общим циклом, plm_settings.py:239–242): `db_dir` `""` — папка базы,
пусто = автопоиск «склад → папка инструмента» (стр. 220–222); `purge_backup_dir` `""` — бэкап Purge
(пусто = `<папка>\_purge_backup\ГГГГММДД`); `config_pro` `""` — источник папок Creo; `mirror_keep` 3;
`mirror_full_only` true; `backup_keep` 3 (engine.py:714).

## 4. CLI
- `python plm_reader.py --folder --csv --max-mb --no-recurse --history ФАЙЛ[ы] --history-csv --backfill`
  (plm_reader.py:523–530); `--backfill` — добор превью в `media` без окна (стр. 532–541).
- `python plm_database.py backfill-media [--db ПУТЬ]` (стр. 33, 2652); без команды — `stats`.
- `python plm_http.py [порт]` (аргумент или `PLM_PREVIEW_PORT`).
- `python engine.py <cmd> [model] [new]` + `--roots --limit --max-mb --n --depth --max-depth --full`
  (engine.py:4169–4182): scan · check · count · where · changes · tree · rename-plan.

## 5. API
`plm_api.py` — файловый транспорт `api\in\<имя>.json` → `api\out\<имя>.json` (стр. 4–5), пути относительно
файла (стр. 10), реестр `add(cmd, fn, doc, read=True, meta)` (стр. 81); 24 ручки (`build_api`,
plm_api_adapter.py:459); handler `backfill_media` (:454) — write (:501).

## 6. Обновление / релиз
- `APP_VERSION` на диске — `V224` (plm_reader.py:37), `version.json` — V224/01.12.2026; V225 — работа
  в коде (executemany, `media`, фильтры, `plm_http.py`), релиз ещё не выкатан.
- `python make_version_json.py "<notes>"` — поля `version`, `version_num`, `date`, `notes`,
  `schema_version`, `files`; хеш `sha256` нормализованного содержимого (CRLF→LF, стр. 73–77);
  `--verify` сверяет манифест с диском, выход 1 при расхождениях (стр. 133–162).
- Релизный репозиторий — `fenics555/creo-agent` (engine.py:3808 raw-URL, :3810 API).
- Правило шары: `Z:\PTC\CREO-START\plm_reader` агент не трогает, `sync_to_share.ps1` не запускать
  (AGENTS.md §1–2) — только владелец руками.
- Гейт перед push (AGENTS.md §7): py_compile → selftest → `--verify` → тесты (`tests\` 27 файлов,
  напр. `test_schema_parity.py`). `smoke_plm_reader.py` на диске нет; самопроверка —
  `debug\_smoke_v87.py` → `SMOKE OK` (AGENTS.md §4, Tk).
