"""Задачи по программированию: CodeWorkout (CSEDM, весна 2019) — сложность и число попыток.

Дополняет realdata.elo_logs (там на первых попытках подбираются шаги Эло). Здесь по всем
попыткам считается, сколько отправок нужно студенту до полного решения задачи, и
проверяется, совпадает ли сложность, которую модель Эло выучила только по первым
попыткам, с этой независимой мерой трудности.

Запуск: python -m realdata.codeworkout --data data/raw --out bench/results/realdata
"""
from __future__ import annotations

import argparse
import json
import pathlib
from collections import defaultdict

import numpy as np
import pandas as pd
from scipy.stats import spearmanr

from realdata.elo_logs import codeworkout_table, load_codeworkout


def elo_difficulties(df: pd.DataFrame, k_s: float, k_d: float) -> dict[str, float]:
    theta, diff = defaultdict(float), defaultdict(float)
    for s, i, y in zip(df.student, df.item, df.correct):
        p = 1 / (1 + np.exp(-(theta[s] - diff[i])))
        theta[s] += k_s * (y - p)
        diff[i] -= k_d * (y - p)
    return dict(diff)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", type=pathlib.Path, default=pathlib.Path("data/raw"))
    ap.add_argument("--out", type=pathlib.Path, default=pathlib.Path("bench/results/realdata"))
    args = ap.parse_args()
    first = load_codeworkout(args.data)
    allx = codeworkout_table(args.data, "all").sort_values(["SubjectID", "ProblemID", "ServerTimestamp"])
    allx["full"] = allx.Score >= 1.0
    g = allx.groupby(["SubjectID", "ProblemID"])
    sp = pd.DataFrame({
        "attempts": g.size(),
        "solved": g.full.any(),
        # номер попытки, на которой задача впервые решена полностью
        "attempts_to_solve": g.full.apply(lambda x: int(np.argmax(x.values)) + 1 if x.any() else np.nan),
        "first_ok": g.full.first(),
    }).reset_index()

    summary = json.loads((args.out / "elo_summary.json").read_text())["codeworkout2019"]
    best = next(m for m in summary["models"] if m["model"] == "Эло, подобранные K")
    diff = elo_difficulties(first, best["K_student"], best["K_task"])

    per = sp.groupby("ProblemID").agg(students=("SubjectID", "nunique"), first_try=("first_ok", "mean"),
                                      solved=("solved", "mean"), mean_attempts=("attempts", "mean"),
                                      attempts_to_solve=("attempts_to_solve", "mean")).reset_index()
    per["elo_difficulty"] = per.ProblemID.astype(str).map(diff)
    per = per.sort_values("elo_difficulty")
    per.to_csv(args.out / "codeworkout_problems.csv", index=False)
    rho_att, p_att = spearmanr(per.elo_difficulty, per.attempts_to_solve)
    rho_sol, p_sol = spearmanr(per.elo_difficulty, per.solved)
    failed_first = sp[~sp.first_ok]
    res = {
        "students": int(sp.SubjectID.nunique()), "problems": int(sp.ProblemID.nunique()),
        "submissions": int(len(allx)), "student_problem_pairs": int(len(sp)),
        "first_try_success": float(sp.first_ok.mean()), "eventually_solved": float(sp.solved.mean()),
        "mean_attempts_to_solve": float(sp.attempts_to_solve.mean()),
        "solved_after_failed_first": float(failed_first.solved.mean()),
        "spearman_elo_difficulty_vs_attempts_to_solve": [float(rho_att), float(p_att)],
        "spearman_elo_difficulty_vs_solved_share": [float(rho_sol), float(p_sol)],
        "elo_K": [best["K_student"], best["K_task"]],
    }
    (args.out / "codeworkout_summary.json").write_text(json.dumps(res, ensure_ascii=False, indent=1))
    print(json.dumps(res, ensure_ascii=False, indent=1))
    print(per.round(3).to_string(index=False))


if __name__ == "__main__":
    main()
