"""Безопасное чтение pickle-файлов датасета CodeWorkout (TIKTOC).

Обычный pickle.load может выполнить произвольный код, поэтому разрешены только классы
pandas/numpy и несколько встроенных типов. Объекты javalang (AST Java-кода) и тензоры
torch, которые лежат в файле, заменяются заглушками: для анализа нужны только столбцы
с идентификаторами, временем и баллом.
"""
from __future__ import annotations

import builtins
import collections
import importlib
import pickle


class _Stub:
    def __init__(self, *a, **k):
        pass

    def __setstate__(self, state):
        pass


class SafeUnpickler(pickle.Unpickler):
    def persistent_load(self, pid):  # хранилища тензоров torch
        return None

    def find_class(self, module: str, name: str):
        if module.startswith("torch"):
            return (lambda *a, **k: None) if name.startswith("_rebuild") else type(name, (_Stub,), {})
        if module.startswith("javalang"):
            return type(name, (_Stub,), {})
        if module == "collections" and name in ("OrderedDict", "defaultdict"):
            return getattr(collections, name)
        if module == "builtins" and name in ("slice", "set", "frozenset", "complex", "dict", "list", "tuple"):
            return getattr(builtins, name)
        if module in ("numpy", "pandas") or module.startswith(("numpy.", "pandas.")):
            return getattr(importlib.import_module(module), name)
        raise pickle.UnpicklingError(f"запрещённый класс {module}.{name}")


def load(path):
    with open(path, "rb") as f:
        return SafeUnpickler(f).load()
