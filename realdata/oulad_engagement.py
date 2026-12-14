"""Проверка индекса вовлечённости (глава 2.1) на открытом датасете OULAD.

OULAD (Open University, 2013–2014): 32 593 записи студентов на 7 курсах, 10,6 млн строк
кликов в системе обучения, 173 912 сданных заданий, итог курса (Pass/Distinction/Fail/
Withdrawn). Лицензия CC BY 4.0, см. DATASETS.md.

По первым W неделям курса для каждого студента считаются три составляющие индекса так же,
как в gamification.metrics:
  * активность — кликов в день (нормировка min–max по 1-му и 99-му процентилю обучающей части);
  * результативность — доля заданий со сроком в окне, сданных на ≥ 40 баллов;
  * устойчивость — доля дней окна, в которые студент заходил в систему.
Цель — успешное завершение курса (Pass или Distinction).

Сравниваются: индекс с весами платформы (0,4/0,4/0,2, без обучения), логистическая
регрессия на тех же трёх составляющих (обученные веса) и градиентный бустинг на более
подробных признаках поведения (клики по типам материалов и по неделям).
Обучение — на презентациях 2013B, 2013J, 2014B; проверка — на 2014J (будущий семестр).

Запуск: python -m realdata.oulad_engagement --data data/raw --out bench/results/realdata
"""
from __future__ import annotations

import argparse
import json
import pathlib

import numpy as np
import pandas as pd
import pyreadr
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import brier_score_loss, roc_auc_score

from gamification.metrics import DEFAULT_WEIGHTS

TEST_PRESENTATION = "2014J"
WINDOWS_WEEKS = (2, 4, 8, 12)
KEY = ["code_module", "code_presentation", "id_student"]


def load(data: pathlib.Path) -> dict[str, pd.DataFrame]:
    out = {}
    for name in ("student", "student_vle", "vle", "assessment", "student_assessment", "student_registration"):
        out[name] = next(iter(pyreadr.read_r(data / "oulad" / f"{name}.rda").values()))
    return out


def features(t: dict[str, pd.DataFrame], weeks: int) -> pd.DataFrame:
    end = 7 * weeks  # дни 0 … end−1 от начала курса
    st = t["student"].merge(t["student_registration"], on=KEY)
    # исключаем тех, кто отписался до конца окна: их исход уже известен
    st = st[~(st.date_unregistration.notna() & (st.date_unregistration < end))].copy()
    st["y"] = st.final_result.isin(["Pass", "Distinction"]).astype(int)

    vle = t["student_vle"]
    vle = vle[(vle.date >= 0) & (vle.date < end)]
    clicks = vle.groupby(KEY).agg(clicks=("sum_click", "sum"), active_days=("date", "nunique"))
    vle_t = vle.merge(t["vle"][["id_site", "activity_type"]], on="id_site")
    by_type = vle_t.pivot_table(index=KEY, columns="activity_type", values="sum_click",
                                aggfunc="sum", fill_value=0).add_prefix("type_")
    vle["week"] = vle.date // 7
    by_week = vle.pivot_table(index=KEY, columns="week", values="sum_click",
                              aggfunc="sum", fill_value=0)
    by_week.columns = [f"week_{int(c)}" for c in by_week.columns]

    a = t["assessment"]
    a = a[(a.assessment_type != "Exam") & a.date.notna() & (a.date < end)]
    due = a.groupby(["code_module", "code_presentation"]).size().rename("due")
    sa = t["student_assessment"].merge(a[["id_assessment", "code_module", "code_presentation"]],
                                       on="id_assessment")
    sa = sa[sa.date_submitted < end]
    sa["passed"] = pd.to_numeric(sa.score, errors="coerce").fillna(0) >= 40
    passed = sa.groupby(KEY).passed.sum().rename("passed")

    df = (st[KEY + ["y"]]
          .join(clicks, on=KEY).join(by_type, on=KEY).join(by_week, on=KEY)
          .join(due, on=["code_module", "code_presentation"]).join(passed, on=KEY))
    df = df.fillna({c: 0 for c in df.columns if c not in ("due",)})
    df["activity_raw"] = df.clicks / end
    df["stability"] = df.active_days / end
    df["completion"] = np.where(df.due.fillna(0) > 0, df.passed / df.due.where(df.due > 0, 1), np.nan)
    return df


def evaluate(df: pd.DataFrame) -> dict:
    train = df[df.code_presentation != TEST_PRESENTATION].copy()
    test = df[df.code_presentation == TEST_PRESENTATION].copy()
    lo, hi = np.percentile(train.activity_raw, [1, 99])
    comp_fill = train.completion.mean()
    for d in (train, test):
        d["activity"] = ((d.activity_raw - lo) / (hi - lo)).clip(0, 1)
        d["completion_f"] = d.completion.fillna(comp_fill)
    comps = ["activity", "completion_f", "stability"]
    w = np.array([DEFAULT_WEIGHTS["activity"], DEFAULT_WEIGHTS["completion"], DEFAULT_WEIGHTS["stability"]])
    out = {"n_train": len(train), "n_test": len(test),
           "pass_rate_test": float(test.y.mean()), "share_with_due": float(test.completion.notna().mean())}

    ei = test[comps].values @ w
    out["ei_default_auc"] = float(roc_auc_score(test.y, ei))
    for name, c in zip(("activity", "completion", "stability"), comps):
        out[f"auc_{name}_only"] = float(roc_auc_score(test.y, test[c]))

    lr = LogisticRegression(max_iter=1000).fit(train[comps], train.y)
    p_lr = lr.predict_proba(test[comps])[:, 1]
    out["logreg_auc"] = float(roc_auc_score(test.y, p_lr))
    out["logreg_brier"] = float(brier_score_loss(test.y, p_lr))
    coef = np.clip(lr.coef_[0], 0, None)
    out["learned_weights"] = dict(zip(("activity", "completion", "stability"),
                                      (coef / coef.sum()).round(3).tolist())) if coef.sum() else None

    rich = [c for c in train.columns if c.startswith(("type_", "week_"))] + comps
    for c in rich:
        if c not in test:
            test[c] = 0
    gb = HistGradientBoostingClassifier(max_iter=300, learning_rate=0.05, random_state=42)
    gb.fit(train[rich], train.y)
    p_gb = gb.predict_proba(test[rich])[:, 1]
    out["gboost_auc"] = float(roc_auc_score(test.y, p_gb))
    out["gboost_brier"] = float(brier_score_loss(test.y, p_gb))
    out["gboost_n_features"] = len(rich)

    q = pd.qcut(pd.Series(ei, index=test.index).rank(method="first"), 5, labels=False)
    out["pass_rate_by_ei_quintile"] = test.y.groupby(q).mean().round(3).tolist()
    out["ei_range_by_quintile"] = [[round(float(ei[q.values == k].min()), 3), round(float(ei[q.values == k].max()), 3)]
                                   for k in range(5)]
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", type=pathlib.Path, default=pathlib.Path("data/raw"))
    ap.add_argument("--out", type=pathlib.Path, default=pathlib.Path("bench/results/realdata"))
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    t = load(args.data)
    sizes = {k: list(v.shape) for k, v in t.items()}
    print("таблицы OULAD:", sizes)
    res = {"tables": sizes, "windows": {}}
    rows = []
    for wk in WINDOWS_WEEKS:
        r = evaluate(features(t, wk))
        res["windows"][wk] = r
        rows.append({"weeks": wk, **{k: v for k, v in r.items() if not isinstance(v, (list, dict))}})
        print(f"\n--- первые {wk} нед.\n" + json.dumps(r, ensure_ascii=False))
    pd.DataFrame(rows).to_csv(args.out / "oulad_engagement.csv", index=False)
    (args.out / "oulad_summary.json").write_text(json.dumps(res, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
