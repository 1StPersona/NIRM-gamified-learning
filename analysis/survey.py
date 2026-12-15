"""Анализ пилотной анонимной анкеты Questory по плану из docs/survey/anketa.md.

Вход: CSV-выгрузка таблицы ответов Google Формы (Файл → Скачать → CSV).
Выход (bench/results/survey/): items.csv, scales.csv, games.csv, summary.json, fig_survey_items.png,
open_answers.md (свободные ответы для тематического кодирования вручную).

Запуск: python -m analysis.survey ответы.csv [--out bench/results/survey]
"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

from analysis import survey_items as S

_NUM = re.compile(r"^\s*([1-5])")


def to_score(v) -> float:
    """'4', 4, '5 — полностью согласен' → число; пусто и «Не пробовал(а)» → NaN."""
    if v is None or (isinstance(v, float) and np.isnan(v)):
        return np.nan
    m = _NUM.match(str(v))
    return float(m.group(1)) if m else np.nan


def find_column(columns, question: str, row: str | None = None) -> str | None:
    """Ищет столбец Google Форм: «Вопрос» или «Вопрос [Строка]» для сетки."""
    want = f"{question} [{row}]" if row else question
    norm = lambda s: re.sub(r"\s+", " ", str(s)).strip()
    for c in columns:
        if norm(c) == norm(want):
            return c
    return None


def cronbach_alpha(items: pd.DataFrame) -> float:
    """α Кронбаха по полным строкам (k пунктов в столбцах)."""
    x = items.dropna().to_numpy(dtype=float)
    k = x.shape[1]
    if x.shape[0] < 3 or k < 2:
        return float("nan")
    total_var = x.sum(axis=1).var(ddof=1)
    if total_var == 0:
        return float("nan")
    return float(k / (k - 1) * (1 - x.var(axis=0, ddof=1).sum() / total_var))


def alpha_ci(items: pd.DataFrame, reps: int = 2000, seed: int = 42) -> tuple[float, float]:
    x = items.dropna().reset_index(drop=True)
    if len(x) < 5:
        return float("nan"), float("nan")
    rng = np.random.default_rng(seed)
    vals = [cronbach_alpha(x.iloc[rng.integers(0, len(x), len(x))]) for _ in range(reps)]
    vals = np.array([v for v in vals if not np.isnan(v)])
    return float(np.percentile(vals, 2.5)), float(np.percentile(vals, 97.5))


def holm(pvals: list[float]) -> list[float]:
    p = np.asarray(pvals, dtype=float)
    order = np.argsort(p)
    adj = np.empty_like(p)
    running = 0.0
    for rank, i in enumerate(order):
        running = max(running, min(1.0, (len(p) - rank) * p[i]))
        adj[i] = running
    return adj.tolist()


def wilcoxon_vs_neutral(x: pd.Series, mu: float = 3.0) -> tuple[float, float]:
    """Одновыборочный Уилкоксон против нейтральной точки; r — рангово-бисериальная корреляция."""
    d = (x.dropna() - mu)
    d = d[d != 0]
    if len(d) < 5:
        return float("nan"), float("nan")
    p = float(stats.wilcoxon(d).pvalue)
    ranks = stats.rankdata(d.abs())
    r = float((ranks[d > 0].sum() - ranks[d < 0].sum()) / ranks.sum())
    return p, r


def describe(x: pd.Series) -> dict:
    x = x.dropna()
    n = int(len(x))
    if n == 0:
        return {"n": 0}
    q1, q3 = np.percentile(x, [25, 75])
    return {"n": n, "median": float(x.median()), "iqr": [float(q1), float(q3)],
            "mean": round(float(x.mean()), 2), "sd": round(float(x.std(ddof=1)), 2) if n > 1 else None,
            "agree_4_5": round(float((x >= 4).mean()), 3), "disagree_1_2": round(float((x <= 2).mean()), 3)}


def load(path: str | Path) -> pd.DataFrame:
    raw = pd.read_csv(path, dtype=str)
    cc = find_column(raw.columns, S.CONSENT_Q)
    if cc is None:
        raise SystemExit(f"Нет столбца «{S.CONSENT_Q}» — это выгрузка другой формы?")
    out = pd.DataFrame(index=raw.index)
    out["consent"] = raw[cc].fillna("").str.strip() == S.CONSENT_YES
    for d in S.DEMOGRAPHICS:
        c = find_column(raw.columns, d["title"])
        out[d["code"]] = raw[c] if c else np.nan
    for i in S.ITEMS:
        c = find_column(raw.columns, S.GRID_LIKERT_TITLE, i["text"])
        v = raw[c].map(to_score) if c else np.nan
        out[i["code"]] = (6 - v) if i["reverse"] else v
    for g in S.GAME_ROWS:
        c = find_column(raw.columns, S.GAME_TITLE, g["text"])
        out[g["code"]] = raw[c].map(to_score) if c else np.nan
    c = find_column(raw.columns, S.LB["title"])
    out["LB"] = raw[c].map(to_score) if c else np.nan
    for o in S.OPEN:
        c = find_column(raw.columns, o["title"])
        out[o["code"]] = raw[c] if c else np.nan
    return out


def analyse(df: pd.DataFrame) -> dict:
    total = len(df)
    df = df[df["consent"]].copy()
    res: dict = {"responses_total": total, "included": int(len(df)), "items": {}, "scales": {}, "games": {}}
    for i in S.ITEMS:
        res["items"][i["code"]] = describe(df[i["code"]]) | {"reverse_coded": i["reverse"]}
    pv = []
    for key, name in S.SCALES.items():
        codes = [i["code"] for i in S.ITEMS if i["scale"] == key]
        block = df[codes]
        score = block.mean(axis=1).where(block.notna().sum(axis=1) >= 2)
        df[f"scale_{key}"] = score
        p, r = wilcoxon_vs_neutral(score)
        lo, hi = alpha_ci(block)
        res["scales"][key] = {"name": name, "items": codes, **describe(score),
                              "alpha": round(cronbach_alpha(block), 3), "alpha_ci95": [round(lo, 3), round(hi, 3)],
                              "wilcoxon_p": p, "rank_biserial_r": round(r, 3) if not np.isnan(r) else None}
        pv.append(p)
    ok = [k for k, p in zip(S.SCALES, pv) if not np.isnan(p)]
    for k, padj in zip(ok, holm([res["scales"][k]["wilcoxon_p"] for k in ok])):
        res["scales"][k]["wilcoxon_p_holm"] = padj
    for g in S.GAME_ROWS:
        res["games"][g["code"]] = {"text": g["text"], **describe(df[g["code"]])}
    res["leaderboard_LB"] = describe(df["LB"])
    for d in S.DEMOGRAPHICS:
        col = df[d["code"]].dropna().astype(str)
        if d["kind"] == "checkbox":
            counts = {o: int(col.str.contains(re.escape(o)).sum()) for o in d["options"]}
        else:
            counts = {o: int((col == o).sum()) for o in d["options"]}
        res.setdefault("demographics", {})[d["code"]] = counts
    res["_frame"] = df
    return res


def plot_items(df: pd.DataFrame, path: Path) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    colors = ["#c8553d", "#e8a07a", "#d9d8d3", "#7fb3d5", "#2a78d6"]
    codes = [i["code"] for i in S.ITEMS]
    fig, ax = plt.subplots(figsize=(9, 5.2))
    for y, code in enumerate(reversed(codes)):
        x = df[code].dropna()
        left = 0.0
        for k in range(1, 6):
            share = float((x == k).mean()) if len(x) else 0.0
            ax.barh(y, share, left=left, color=colors[k - 1], edgecolor="white", height=0.7,
                    label=str(k) if y == 0 else None)
            left += share
    labels = [f"{c}{' (обр.)' if next(i for i in S.ITEMS if i['code'] == c)['reverse'] else ''}"
              for c in reversed(codes)]
    ax.set_yticks(range(len(codes)), labels)
    ax.set_xlim(0, 1)
    ax.xaxis.set_major_formatter(matplotlib.ticker.PercentFormatter(1.0))
    ax.set_xlabel("Доля ответов (обратные пункты перекодированы: 5 = положительная оценка)")
    ax.legend(title="Ответ", ncol=5, loc="upper center", bbox_to_anchor=(0.5, -0.12), frameon=False)
    ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout()
    fig.savefig(path, dpi=200)
    plt.close(fig)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("csv")
    ap.add_argument("--out", default="bench/results/survey")
    a = ap.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    res = analyse(load(a.csv))
    df = res.pop("_frame")
    pd.DataFrame(res["items"]).T.to_csv(out / "items.csv")
    pd.DataFrame(res["scales"]).T.to_csv(out / "scales.csv")
    pd.DataFrame(res["games"]).T.to_csv(out / "games.csv")
    (out / "summary.json").write_text(json.dumps(res, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    plot_items(df, out / "fig_survey_items.png")
    lines = ["# Свободные ответы (для тематического кодирования)", ""]
    for o in S.OPEN:
        lines += [f"## {o['code']}. {o['title']}", ""]
        lines += [f"- {t.strip()}" for t in df[o["code"]].dropna() if str(t).strip()] + [""]
    (out / "open_answers.md").write_text("\n".join(lines), encoding="utf-8")
    print(f"Ответов всего: {res['responses_total']}, включено: {res['included']}")
    for k, s in res["scales"].items():
        print(f"  {s['name']}: n={s.get('n')}, медиана={s.get('median')}, α={s.get('alpha')}, "
              f"p(Холм)={s.get('wilcoxon_p_holm')}, r={s.get('rank_biserial_r')}")
    print("Файлы:", out)


if __name__ == "__main__":
    main()
