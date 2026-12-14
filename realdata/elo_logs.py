"""Калибровка модели Эло на реальных логах ответов и сравнение правил подбора задач.

Данные: ASSISTments 2009–2010 Skill Builder и подвыборка KDD Cup 2010 (Cognitive Tutor),
см. DATASETS.md. Что делает скрипт:

1. Восстанавливает хронологию ответов и прогоняет модель Эло из gamification.adaptive
   «онлайн»: вероятность успеха предсказывается ДО того, как ответ учтён.
2. Первые 80 % событий — подбор шагов K (по log-loss), последние 20 % — отчётные метрики
   (AUC, RMSE, log-loss) против базовых моделей: средняя доля успеха, средняя
   успешность задачи («статическая метка сложности») и статическая IRT 1PL (модель Раша),
   обученная логистической регрессией на тех же 80 %.
3. Калибровка: насколько предсказанная вероятность совпадает с реальной долей решений
   (нужно для целевого p* = 0,7).
4. Доля реальных (неадаптивных) попыток, попавших в зону 0,5–0,85.
5. Сравнение правил подбора на «полусинтетической» модели: способности студентов и
   сложности задач взяты из IRT, обученной на реальных логах, ответы разыгрываются.

Запуск: python -m realdata.elo_logs --data data/raw --out bench/results/realdata
"""
from __future__ import annotations

import argparse
import json
import math
import pathlib
from collections import defaultdict

import numpy as np
import pandas as pd
from scipy import sparse
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import log_loss, roc_auc_score

from gamification import adaptive

ZONE = (0.5, 0.85)
DEV_SHARE = 0.8


# ---------------------------------------------------------------- загрузка данных
def load_assistments(path: pathlib.Path) -> pd.DataFrame:
    d = pd.read_csv(path, encoding="latin1", low_memory=False,
                    usecols=["order_id", "user_id", "problem_id", "skill_id", "correct", "original"])
    # строки дублируются по числу навыков задачи — оставляем одну на ответ (order_id)
    d = d.drop_duplicates("order_id").sort_values("order_id")
    return pd.DataFrame({
        "student": d.user_id.astype(str).values,
        "item": d.problem_id.astype(str).values,
        "skill": d.skill_id.fillna(-1).astype(int).astype(str).values,
        "correct": d.correct.astype(int).values,
    })


def load_kddcup(path: pathlib.Path) -> pd.DataFrame:
    d = pd.read_csv(path, low_memory=False)
    d = d.sort_values(["First Transaction Time", "Row"])
    return pd.DataFrame({
        "student": d["Anon Student Id"].astype(str).values,
        "item": (d["Problem Name"].astype(str) + "|" + d["Step Name"].astype(str)).values,
        "skill": d["KC(Default)"].fillna("none").astype(str).values,
        "correct": d["Correct First Attempt"].astype(int).values,
    })


def codeworkout_table(data: pathlib.Path, which: str) -> pd.DataFrame:
    """CodeWorkout (CSEDM, весна 2019): таблица попыток без кода, кэшируется в CSV.

    which = "1st" — первая попытка каждого студента по каждой задаче, "all" — все попытки.
    """
    import zipfile

    from realdata.safe_pickle import SafeUnpickler

    cache = data / "codeworkout" / f"{which}.csv"
    if not cache.exists():
        with zipfile.ZipFile(data / "codeworkout" / f"dataset_granular_{which}.zip") as z:
            name = next(n for n in z.namelist() if n.endswith(".pkl"))
            with z.open(name) as f:
                raw = SafeUnpickler(f).load()
        cols = ["SubjectID", "AssignmentID", "ProblemID", "ServerTimestamp", "Score"]
        raw[cols].to_csv(cache, index=False)
    return pd.read_csv(cache)


def load_codeworkout(data_dir: pathlib.Path) -> pd.DataFrame:
    d = codeworkout_table(data_dir, "1st").sort_values(["ServerTimestamp", "SubjectID"])
    return pd.DataFrame({
        "student": d.SubjectID.astype(str).values,
        "item": d.ProblemID.astype(str).values,
        "skill": d.AssignmentID.astype(int).astype(str).values,  # задание курса = тема
        "correct": (d.Score >= 1.0).astype(int).values,  # все тесты пройдены с первой попытки
    })


LOADERS = {
    "assistments2009": ("assistments2009_skill_builder.csv", load_assistments),
    "kddcup2010_ct": ("kddcup2010_cognitive_tutor_sample.csv", load_kddcup),
    "codeworkout2019": (None, load_codeworkout),
}


# ---------------------------------------------------------------- модели
def elo_online(df: pd.DataFrame, k_s: float, k_d: float, per_skill: bool = False,
               decay: float | None = None) -> np.ndarray:
    """Онлайн-прогноз Эло. per_skill: θ = общий уровень + поправка по навыку (теме).

    decay: если задано, шаг уменьшается с числом попыток n: K(n) = K / (1 + decay·n)
    (функция неопределённости, Pelánek 2016).
    """
    theta = defaultdict(float)
    delta = defaultdict(float)
    diff = defaultdict(float)
    n_s = defaultdict(int)
    n_i = defaultdict(int)
    out = np.empty(len(df))
    for t, (s, i, k, y) in enumerate(zip(df.student.values, df.item.values, df.skill.values, df.correct.values)):
        sk = (s, k)
        logit = theta[s] + (delta[sk] if per_skill else 0.0) - diff[i]
        p = 1.0 / (1.0 + math.exp(-logit))
        out[t] = p
        err = y - p
        ks = k_s / (1 + decay * n_s[s]) if decay else k_s
        kd = k_d / (1 + decay * n_i[i]) if decay else k_d
        theta[s] += ks * err
        if per_skill:
            delta[sk] += ks * err
        diff[i] -= kd * err
        n_s[s] += 1
        n_i[i] += 1
    return out


def metrics(y: np.ndarray, p: np.ndarray) -> dict:
    p = np.clip(p, 1e-6, 1 - 1e-6)
    return {"auc": float(roc_auc_score(y, p)), "rmse": float(np.sqrt(np.mean((y - p) ** 2))),
            "logloss": float(log_loss(y, p)), "n": int(len(y))}


def fit_irt(df: pd.DataFrame, c: float = 1.0) -> tuple[dict, dict, float]:
    """IRT 1PL: P = σ(b + θ_s − d_i), логистическая регрессия с L2 на one-hot студентов и задач."""
    s_codes, s_index = pd.factorize(df.student)
    i_codes, i_index = pd.factorize(df.item)
    n = len(df)
    xs = sparse.csr_matrix((np.ones(n), (np.arange(n), s_codes)), shape=(n, len(s_index)))
    xi = sparse.csr_matrix((-np.ones(n), (np.arange(n), i_codes)), shape=(n, len(i_index)))
    model = LogisticRegression(alpha=1.0 / c, max_iter=2000, solver="lbfgs")
    model.fit(sparse.hstack([xs, xi]).tocsr(), df.correct.values)
    w = model.coef_[0]
    theta = dict(zip(s_index, w[: len(s_index)]))
    diff = dict(zip(i_index, w[len(s_index):]))
    return theta, diff, float(model.intercept_[0])


def irt_predict(df: pd.DataFrame, theta: dict, diff: dict, b: float) -> np.ndarray:
    z = b + df.student.map(theta).fillna(0.0).values - df.item.map(diff).fillna(0.0).values
    return 1 / (1 + np.exp(-z))


def item_mean_predict(dev: pd.DataFrame, test: pd.DataFrame, prior: float = 5.0) -> np.ndarray:
    g = dev.correct.mean()
    st = dev.groupby("item").correct.agg(["sum", "count"])
    rate = (st["sum"] + prior * g) / (st["count"] + prior)
    return test.item.map(rate).fillna(g).values


# ---------------------------------------------------------------- анализ одного датасета
def analyse(name: str, df: pd.DataFrame) -> dict:
    y = df.correct.values
    cut = int(len(df) * DEV_SHARE)
    dev, test = df.iloc[:cut], df.iloc[cut:]
    res: dict = {"dataset": name, "events": len(df), "students": df.student.nunique(),
                 "items": df.item.nunique(), "skills": df.skill.nunique(),
                 "success_rate": float(y.mean()), "models": [], "grid": []}

    def add(label, p_all=None, p_test=None, **params):
        if p_test is None:
            p_test = p_all[cut:]
        row = {"model": label, **params, **metrics(test.correct.values, p_test)}
        res["models"].append(row)
        return row

    add("Средняя доля успеха", p_test=np.full(len(test), dev.correct.mean()))
    add("Статическая сложность задачи", p_test=item_mean_predict(dev, test))
    th, di, b = fit_irt(dev)
    add("IRT 1PL (Раш), обучена на 80 %", p_test=irt_predict(test, th, di, b))

    # подбор шагов по log-loss на первых 80 %
    preds = {}
    for per_skill in (False, True):
        for k_s in (0.1, 0.2, 0.4, 0.8, 1.6):
            for k_d in (0.1, 0.2, 0.4, 0.8, 1.6):
                p = elo_online(df, k_s, k_d, per_skill)
                dev_ll = log_loss(y[:cut], np.clip(p[:cut], 1e-6, 1 - 1e-6))
                res["grid"].append({"per_skill": per_skill, "K_student": k_s, "K_task": k_d,
                                    "dev_logloss": float(dev_ll)})
                preds[(per_skill, k_s, k_d)] = (dev_ll, p)
    p_default = preds[(False, adaptive.K_STUDENT, adaptive.K_TASK)][1]
    add("Эло, шаги платформы (K=0,2/0,1)", p_default, K_student=adaptive.K_STUDENT, K_task=adaptive.K_TASK)
    best = {}
    for per_skill in (False, True):
        key = min((k for k in preds if k[0] == per_skill), key=lambda k: preds[k][0])
        best[per_skill] = key
        label = "Эло по темам, подобранные K" if per_skill else "Эло, подобранные K"
        add(label, preds[key][1], K_student=key[1], K_task=key[2])
    # функция неопределённости (шаг убывает с числом попыток)
    unc = min(((a, elo_online(df, a, a, True, decay=0.05)) for a in (0.4, 0.8, 1.6)),
              key=lambda t: log_loss(y[:cut], np.clip(t[1][:cut], 1e-6, 1 - 1e-6)))
    add("Эло по темам + убывающий шаг", unc[1], K_student=unc[0], K_task=unc[0], decay=0.05)

    # калибровка лучшей модели Эло и зона на реальной (неадаптивной) последовательности
    p_best = preds[best[True]][1][cut:]
    yt = test.correct.values
    bins = np.linspace(0, 1, 11)
    idx = np.clip(np.digitize(p_best, bins) - 1, 0, 9)
    res["calibration"] = [
        {"bin": f"{bins[j]:.1f}–{bins[j + 1]:.1f}", "n": int((idx == j).sum()),
         "mean_pred": float(p_best[idx == j].mean()) if (idx == j).any() else None,
         "observed": float(yt[idx == j].mean()) if (idx == j).any() else None}
        for j in range(10)]
    in_zone = (p_best >= ZONE[0]) & (p_best <= ZONE[1])
    near_target = np.abs(p_best - adaptive.TARGET_P) <= 0.05
    res["real_sequence"] = {
        "share_in_zone": float(in_zone.mean()),
        "share_too_easy": float((p_best > ZONE[1]).mean()),
        "share_too_hard": float((p_best < ZONE[0]).mean()),
        "observed_success_near_p07": float(yt[near_target].mean()) if near_target.any() else None,
        "n_near_p07": int(near_target.sum()),
    }
    res["_irt_full"] = fit_irt(df)  # для полусинтетической симуляции (не сериализуется)
    res["_best"] = best
    return res


# ---------------------------------------------------------------- полусинтетическая симуляция
def policy_simulation(irt: tuple[dict, dict, float], df: pd.DataFrame, k_s: float, k_d: float,
                      seed: int = 42, n_students: int = 300, n_tasks: int = 50,
                      n_attempts: int = 60, reps: int = 5, min_count: int = 20) -> pd.DataFrame:
    """Правила подбора на параметрах, обученных по реальным логам.

    «Истинные» θ — оценки IRT для студентов с ≥ 20 ответами, «истинные» d — для задач
    с ≥ 20 ответами. Из них случайно берутся каталог из 50 задач и 300 студентов.
    Система (как в платформе) не знает d заранее и учит θ, d по Эло.
    """
    theta, diff, b = irt
    cnt_s = df.student.value_counts()
    cnt_i = df.item.value_counts()
    th_pool = np.array([theta[s] + b for s in cnt_s[cnt_s >= min_count].index])
    d_pool = np.array([diff[i] for i in cnt_i[cnt_i >= min_count].index])
    n_students = min(n_students, len(th_pool))
    n_tasks = min(n_tasks, len(d_pool))
    rows = []
    for rep in range(reps):
        rng = np.random.default_rng(seed + rep)
        true_th = rng.choice(th_pool, n_students, replace=False)
        true_d = np.sort(rng.choice(d_pool, n_tasks, replace=False))  # линейный порядок: от лёгких к трудным
        for policy in ("linear", "random", "adaptive", "adaptive+10%"):
            est_d = {q: 0.0 for q in range(n_tasks)}
            est_th = np.zeros(n_students)
            pos = np.zeros(n_students, dtype=int)
            zone, solved_all, p_true_all = [], [], []
            for _ in range(n_attempts):
                for s in rng.permutation(n_students):
                    if policy == "linear":
                        q = int(pos[s] % n_tasks)
                    elif policy == "random" or (policy == "adaptive+10%" and rng.random() < 0.1):
                        q = int(rng.integers(n_tasks))
                    else:
                        q = adaptive.select_task(est_th[s], est_d)
                    pt = 1 / (1 + math.exp(-(true_th[s] - true_d[q])))
                    ok = rng.random() < pt
                    if policy == "linear" and ok:
                        pos[s] += 1  # к следующей задаче — только после решения
                    zone.append(ZONE[0] <= pt <= ZONE[1])
                    p_true_all.append(pt)
                    solved_all.append(ok)
                    est_th[s], est_d[q] = adaptive.elo_update(est_th[s], est_d[q], ok, k_s, k_d)
            corr = float(np.corrcoef(est_th, true_th)[0, 1])
            rows.append({"rep": rep, "policy": policy, "share_in_zone": float(np.mean(zone)),
                         "success_rate": float(np.mean(solved_all)),
                         "mean_abs_gap_to_p07": float(np.mean(np.abs(np.array(p_true_all) - adaptive.TARGET_P))),
                         "corr_theta": corr})
    return pd.DataFrame(rows)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", type=pathlib.Path, default=pathlib.Path("data/raw"))
    ap.add_argument("--out", type=pathlib.Path, default=pathlib.Path("bench/results/realdata"))
    ap.add_argument("--seed", type=int, default=42)
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    summary = {}
    for name, (fname, loader) in LOADERS.items():
        df = loader(args.data / fname) if fname else loader(args.data)
        res = analyse(name, df)
        best = res.pop("_best")[False]
        irt = res.pop("_irt_full")
        # в CodeWorkout у студента не больше 17 задач — порог числа ответов ниже
        sim = policy_simulation(irt, df, best[1], best[2], seed=args.seed,
                                min_count=10 if name == "codeworkout2019" else 20)
        sim.to_csv(args.out / f"{name}_policies.csv", index=False)
        agg = sim.groupby("policy").mean(numeric_only=True).drop(columns="rep")
        res["policy_simulation"] = agg.reset_index().to_dict("records")
        pd.DataFrame(res["models"]).to_csv(args.out / f"{name}_models.csv", index=False)
        pd.DataFrame(res["grid"]).to_csv(args.out / f"{name}_elo_grid.csv", index=False)
        pd.DataFrame(res["calibration"]).to_csv(args.out / f"{name}_calibration.csv", index=False)
        summary[name] = res
        print(f"\n=== {name}: {res['events']} событий, {res['students']} студентов, {res['items']} задач")
        print(pd.DataFrame(res["models"]).to_string(index=False))
        print(json.dumps(res["real_sequence"], ensure_ascii=False))
        print(agg.to_string())
    for r in summary.values():
        r.pop("grid")
    (args.out / "elo_summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
