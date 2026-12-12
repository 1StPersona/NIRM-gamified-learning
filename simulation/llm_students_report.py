"""Сводный рисунок для отчёта: прогон ИИ-студентов по синтетической когорте (по CSV, без API).

Запуск: python -m simulation.llm_students_report  →  bench/plots/llm_students_summary.png
"""
from __future__ import annotations

import csv
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

SRC = Path("bench/results/llm_students_cohort/llm_students.csv")
POL = (("linear", "СГ (линейный)", "#bfbfbf"), ("adaptive", "АГ (Эло)", "#4f81bd"),
       ("mixed", "АГ + 10 % случайных", "#9bbb59"))
EDU = (("school", "Школьники"), ("master_switch", "Магистранты\n(смена профиля)"), ("bachelor1", "Бакалавры\n1 курса"),
       ("college", "Колледж"), ("bachelor3", "Бакалавры\n3 курса"))


def main() -> None:
    rows = list(csv.DictReader(SRC.open(encoding="utf-8")))
    val = {(r["policy"], r["edu"]): r for r in rows if r["edu"]}
    fig, axes = plt.subplots(1, 2, figsize=(11, 4))
    for ax, metric, title, scale in ((axes[0], "zone_share", "Доля попыток в зоне посильной сложности, %", 100),
                                     (axes[1], "new_topics", "Новых тем освоено за 30 попыток", 1)):
        w = 0.26
        for i, (pol, label, color) in enumerate(POL):
            xs = [j + (i - 1) * w for j in range(len(EDU))]
            ys = [float(val[pol, e][metric]) * scale for e, _ in EDU]
            ax.bar(xs, ys, w, color=color, label=label, edgecolor="white")
            for x, y in zip(xs, ys):
                ax.text(x, y + max(ys) * 0.02, f"{y:.0f}" if scale == 100 else f"{y:.1f}", ha="center",
                        va="bottom", fontsize=7)
        ax.set_xticks(range(len(EDU)), [n for _, n in EDU], fontsize=8)
        ax.set_title(title, fontsize=10)
        ax.spines[["top", "right"]].set_visible(False)
    h, lab = axes[0].get_legend_handles_labels()
    fig.legend(h, lab, loc="lower center", ncol=3, frameon=False, fontsize=9)
    fig.tight_layout(rect=(0, 0.07, 1, 1))
    out = Path("bench/plots/llm_students_summary.png")
    fig.savefig(out, dpi=200)
    print(out)


if __name__ == "__main__":
    main()
