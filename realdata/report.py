"""Рисунки и сводка по результатам realdata.elo_logs и realdata.oulad_engagement.

Запуск: python -m realdata.report --res bench/results/realdata
"""
from __future__ import annotations

import argparse
import json
import pathlib

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402

plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 10})
POLICY_RU = {"linear": "Линейный\n(по порядку)", "random": "Случайный",
             "adaptive": "Адаптивный\n(Эло, p*=0,7)", "adaptive+10%": "Адаптивный\n+10 % случайных"}
DS_RU = {"assistments2009": "ASSISTments 2009–2010", "kddcup2010_ct": "KDD Cup 2010 (Cognitive Tutor)"}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--res", type=pathlib.Path, default=pathlib.Path("bench/results/realdata"))
    res = ap.parse_args().res
    elo = json.loads((res / "elo_summary.json").read_text())
    oulad = json.loads((res / "oulad_summary.json").read_text())

    fig, ax = plt.subplots(1, 3, figsize=(15, 4.3))
    # (а) калибровка
    for name, r in elo.items():
        c = pd.DataFrame(r["calibration"]).dropna()
        c = c[c.n >= 30]
        ax[0].plot(c.mean_pred, c.observed, "o-", label=DS_RU[name])
    ax[0].plot([0, 1], [0, 1], "k--", lw=0.8, label="идеальная калибровка")
    ax[0].axvline(0.7, color="grey", lw=0.6)
    ax[0].set(xlabel="Предсказанная моделью Эло вероятность", ylabel="Реальная доля решений",
              title="а) Калибровка на реальных ответах")
    ax[0].legend(fontsize=8)
    # (б) правила подбора
    order = ["linear", "random", "adaptive", "adaptive+10%"]
    width = 0.38
    for j, (name, r) in enumerate(elo.items()):
        sim = pd.read_csv(res / f"{name}_policies.csv")
        g = sim.groupby("policy").share_in_zone.agg(["mean", "std"]).loc[order]
        xs = [i + (j - 0.5) * width for i in range(len(order))]
        ax[1].bar(xs, g["mean"] * 100, width, yerr=g["std"] * 100, label=DS_RU[name], capsize=3)
    ax[1].set_xticks(range(len(order)), [POLICY_RU[p] for p in order], fontsize=8)
    ax[1].set(ylabel="Попыток в зоне P 0,5–0,85, %", title="б) Подбор задач на параметрах из логов")
    ax[1].legend(fontsize=8)
    # (в) OULAD
    w = oulad["windows"]
    weeks = sorted(w, key=int)
    ax[2].plot([int(k) for k in weeks], [w[k]["ei_default_auc"] for k in weeks], "o-", label="Индекс, веса платформы")
    ax[2].plot([int(k) for k in weeks], [w[k]["logreg_auc"] for k in weeks], "s--", label="Логистическая регрессия")
    ax[2].plot([int(k) for k in weeks], [w[k]["gboost_auc"] for k in weeks], "^-", label="Градиентный бустинг")
    ax[2].set(xlabel="Недель наблюдения с начала курса", ylabel="AUC (семестр 2014J)",
              title="в) OULAD: прогноз успешного завершения")
    ax[2].legend(fontsize=8)
    fig.tight_layout()
    fig.savefig(res / "realdata_summary.png", dpi=200)

    fig2, a2 = plt.subplots(figsize=(5.5, 3.6))
    q = w["8"]["pass_rate_by_ei_quintile"]
    a2.bar(range(1, 6), [x * 100 for x in q], color="#3b7dd8")
    for i, x in enumerate(q, 1):
        a2.text(i, x * 100 + 1, f"{x * 100:.0f}%", ha="center", fontsize=9)
    a2.set(xlabel="Квинтиль индекса вовлечённости за первые 8 недель (1 — низкий)",
           ylabel="Завершили курс успешно, %", ylim=(0, 100))
    fig2.tight_layout()
    fig2.savefig(res / "oulad_ei_quintiles.png", dpi=200)
    print("рисунки сохранены в", res)


if __name__ == "__main__":
    main()
