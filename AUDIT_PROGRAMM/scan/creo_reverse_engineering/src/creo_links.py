"""Legacy-алиас: рабочий код переехал в creo_links_new.py.

Прежнее содержимое было перемешано (дубли импортов, тела циклов после __main__,
методы под class CreoEdge) и не компилировалось; здесь сохранён только реэкспорт
публичных имён для обратной совместимости. Живой модуль — `creo_links_new`.
"""
from creo_links_new import CreoEdge, CreoLinksExtractor  # noqa: F401

__all__ = ["CreoEdge", "CreoLinksExtractor"]
