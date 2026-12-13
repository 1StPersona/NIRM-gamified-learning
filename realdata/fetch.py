"""Скачивание открытых датасетов по закреплённым коммитам с проверкой SHA-256.

Запуск: python -m realdata.fetch [--dest data/raw]

Источники (подробно — DATASETS.md):
  * ASSISTments 2009–2010 Skill Builder и подвыборка KDD Cup 2010 (Cognitive Tutor):
    копии в репозитории CAHLR/pyBKT-examples (лаборатория З. Пардоса, UC Berkeley).
  * CodeWorkout (CSEDM, весна 2019, Java, вводный курс программирования): обработанные логи
    из репозитория umass-ml4ed/tiktoc (Duan et al., LAK 2025).
  * OULAD: R-пакет авторов датасета jakubkuzilek/oulad (лицензия CC BY 4.0),
    те же 7 таблиц, что и на analyse.kmi.open.ac.uk.
"""
from __future__ import annotations

import argparse
import hashlib
import pathlib
import urllib.request

FILES = {
    # имя файла: (URL, sha256)
    "assistments2009_skill_builder.csv": (
        "https://raw.githubusercontent.com/CAHLR/pyBKT-examples/"
        "fc592907f41dfa0e71742ed1d24f1f6df08e1ad1/data/as.csv",
        "f22e3fb7872c1784ce93b0f9ebabbe0cbcac4f896fd8b4a11667b9715d77dbdc",
    ),
    "kddcup2010_cognitive_tutor_sample.csv": (
        "https://raw.githubusercontent.com/CAHLR/pyBKT-examples/"
        "fc592907f41dfa0e71742ed1d24f1f6df08e1ad1/data/ct.csv",
        "161e598a609ecdf829938f8453c15da445ca0c65558367e95ac9f412929b9e55",
    ),
}
_TIKTOC = "https://raw.githubusercontent.com/umass-ml4ed/tiktoc/8d5b8747a06bb5af3974818b6c2711a7fffddc5a/data/"
FILES["codeworkout/dataset_granular_1st.zip"] = (_TIKTOC + "dataset_granular_1st.zip", "a286b316b2398f2ca2071636082ebf89c4f814c44db48cad087cf9d65178dc22")
FILES["codeworkout/dataset_granular_all.zip"] = (_TIKTOC + "dataset_granular_all.zip", "9010bfc28d5e3366e4c458f799358ace96f959a1c7836cf188b34a911fb68257")
_OULAD = "https://raw.githubusercontent.com/jakubkuzilek/oulad/b51016442e8987c47edd4fe0f8dac791cc1406da/data/"
for _name, _sha in {
    "assessment": "21e7385afb2d488411d0cf4e14300f218e68ae63c958c395b7d92a7b42bc8212",
    "course": "0b8748bea354e990f1c4e0939fcb7bc8b4e2c2610c18b7568d4503dfd0f8d8bd",
    "student": "235843f6c660e0de46d937a2edf16a96cb350cba7f473f697d6202d214b68d41",
    "student_assessment": "fb979fb6e30350e0ea179c634d44c85ba7847f747520411c8e4a81c5fa05bd6d",
    "student_registration": "8391da186b161a3208f4ec8c01c4dba1a0ea10738268138c8127cd1f79084d78",
    "student_vle": "2a7e83af477f347e4f46156fc8e81c4b1cda88c5f0c49e6f3bf13363354bbe3a",
    "vle": "040d0f2969edffaccf2b17dcdb34c84be8357e08fd9ba73cffe206c8630d91e5",
}.items():
    FILES[f"oulad/{_name}.rda"] = (_OULAD + f"{_name}.rda", _sha)

DEFAULT_DEST = pathlib.Path("data/raw")


def sha256(path: pathlib.Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def fetch(dest: pathlib.Path = DEFAULT_DEST) -> None:
    for name, (url, digest) in FILES.items():
        path = dest / name
        path.parent.mkdir(parents=True, exist_ok=True)
        if not (path.exists() and sha256(path) == digest):
            print(f"скачиваю {name} …")
            urllib.request.urlretrieve(url, path)
        got = sha256(path)
        if got != digest:
            raise SystemExit(f"{name}: SHA-256 не совпал ({got})")
        print(f"ok  {name}  {path.stat().st_size / 1e6:.1f} МБ")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--dest", type=pathlib.Path, default=DEFAULT_DEST)
    fetch(ap.parse_args().dest)
