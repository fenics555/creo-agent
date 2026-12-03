# V1 — FENnotKVN Windows: менеджер запуска DPI-обхода (закон .clinerules, шаблон Prog\SKILL_tool_template.md)
Запуск контрольного HTTPS-ресурса; при сбое — перебор профилей strategies.json по priority:
сначала ciadpi (пользовательский SOCKS5 :1080, без админ-прав), затем winws2 (админ, WinDivert).
Если ни один профиль не сработал — в лог пишется маркер NEED_ENGINE_UPDATE.
Лог: D:\AI\log\FENnotKVN\FENnotKVN.log. Бинарники ожидаются в bin\ (ciadpi.exe, winws2.exe).
run: python fennotkvn_win.py
