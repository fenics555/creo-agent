# plm_reader - PLM Reader - данные изделий ИЗ ФАЙЛОВ (без Creo)

## Назначение и принцип работы движка
Читает Creo-файлы по `#UGC_TOC` (plm_scanner.py), пишет в базу db\plm_reader.db; связи/граф достраивает plm_build_links.py/plm_graph_build.py; показывает plm_toolwin.py/plm_reader.py/plm_graph.py. Без CREOSON (:7). API в окне (:5762-5763): api\in->api\out.

## Состав файлов
- plm_scanner.py читатель Creo; plm_scan.py скан; creo_read.py CREO; plm_parse.py парсер; plm_asm_parse.py .asm.
- plm_database.py DATABASE; engine.py ядро; plm_queries.py чтение; plm_links.py связи; plm_build_links.py дострой; plm_graph_build.py граф-стр.
- plm_toolwin.py окно; plm_history.py история; plm_paths_window.py пути; plm_db_admin_win.py аудит; plm_dbview.py снимки; plm_graph.py+plm_graph_page.html HTML.
- plm_settings.py настройки; plm_api.py каркас; plm_api_adapter.py ручки A-E; plm_reader.py вход.
- make_version_json.py манифест; fix_plm.py/fix_scanner.py патч.; plm_reader.bat CLI; plm_reader_gui.bat GUI; SHARE_copy.bat копир; sync_check.ps1/sync_to_share.ps1 (§2); tool.json паспорт; version.json манифест; папки settings\ db\ api\ tests\ debug\ log\ _diag\.
- docs(.md): AGENTS.md правила, STATE.md сост., PLM_OPERATIONS.md опер., CONCEPT_PLM.md концепция, STRATEGY_PLM.md стр., README_API_SECTION.md API.

## Ключи settings\settings.json (57)
inputs tool.json пуст (:14); типы из SETTINGS_SPEC (:140-234).

|ключ|тип|дефолт|file:line|
|---|---|---|---|
|max_size_mb|int|24|plm_scanner.py:73|
|recurse|bool|true|engine.py:1869|
|latest_only|bool|true|engine.py:1871|
|depth|int|0|plm_toolwin.py:657|
|purge_keep|int|5|plm_toolwin.py:668|
|purge_backup_dir|text|-|plm_toolwin.py:2069|
|auto_refresh|bool|true|plm_toolwin.py:685|
|full|bool|false|plm_toolwin.py:5365|
|scan_verify_hash|bool|false|engine.py:2216|
|columns|list|15|plm_toolwin.py:523|
|history_columns|list|9|plm_history.py:542|
|param_designation/name/material|list|5/6/3|plm_scan.py:86|
|param_layout|choice|col|plm_toolwin.py:2653|
|param_glue|text|·|plm_toolwin.py:2660|
|param_max|param_pick|int|0/[]|plm_toolwin.py:2649,2646|
|folders|list|2|engine.py:58|
|exclude|list|4|plm_toolwin.py:607|
|db_dir|special|-|engine.py:1157|
|db_mirror|list|[]|engine.py:92|
|template_folders|list|[]|engine.py:3646|
|config_pro|special|-|engine.py:3558|
|service_models|list|[]|engine.py:3655|
|mirror_keep/full_only|int/bool|3/true|engine.py:103,110|
|show_limit|int|50000|plm_toolwin.py:627|
|backup_keep|int|3|engine.py:687|
|graph_depth|int|5|plm_toolwin.py:2465|
|graph_nodes_max|int|1000|plm_toolwin.py:3904|
|graph_children_max|int|200|plm_toolwin.py:3908|
|graph_list_max/links_max|int|800/120|plm_graph.py:775,776|
|graph_card_h/thumb|int|230/40|plm_toolwin.py:4080,4084|
|graph_media|bool|true|plm_graph.py:1119|
|graph_image_mode|choice|auto|plm_graph.py:1108|
|graph_page_nodes|int|120000|plm_graph.py:576|
|graph_media_limit|graph_scan_budget|int|0/600|plm_graph.py:1109,1110|
|post_scan_build_links/graph|bool|true/true|engine.py:1994,2003|
|write_mentions|bool|true|engine.py:2548|
|graph_open_browser|bool|true|plm_graph.py:1153|
|lazy_first_chunk|int|1500|plm_toolwin.py:4910|
|graph_chunk_nodes|int|1200|plm_graph.py:818|
|graph_card_layout|choice|row|plm_graph_page.html:181|
|graph_graph_layout|choice|row|plm_toolwin.py:4075|
|graph_show_loose|bool|true|plm_graph.py:602|
|river_step/periods/top/new|choice/int/bool|неделя/0/10/false|plm_toolwin.py:1376,1385,1401,1392|
|settings_version|int|3|plm_settings.py:520|
|dump_raw_dir/limit|text/int|-/10|plm_scanner.py:178,180|

## Команды API и CLI (группы A-E)
build_api plm_api_adapter.py:454-496 - 23 ручки; write: `"apply": true` (:172-174).
- A: ping (:166), schema (:163); status (:459).
- B: settings_get :461, settings_spec :462, settings_set [W] :463, settings_reset [W] :465; settings_view/export - нет.
- C: db_info :468, db_stats :469, db_tables :470, db_query :471, db_view :473, db_export [W] :475, db_doctor [W] :477, db_backup [W] :479, db_repair [W] :481.
- D: log_list :484, log_tail :485, window_state :487; логи: adapter:329-331.
- E: op_where :489, op_tree :490, op_changes :491, op_check :492, scan_start [W] :493, scan_status :495; run/preview/execute нет.
CLI: plm_reader.py --folder/--csv/--history (:5-8); tool.json cli: [] (:13).

## Живые примеры через ctl.py
```
python D:\AI\tools\agent\ctl.py sub settings plm_reader
python D:\AI\tools\agent\ctl.py sub db plm_reader
python D:\AI\tools\agent\ctl.py sub logs plm_reader
```
Честно: гейт apply (:345-346); `sub run` пишет cmd "run" (:350), ручки нет -> "нет команды" (:170-171); write-E: api\in `{"cmd":"scan_start","apply":true}`.