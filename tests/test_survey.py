"""Тесты механики анализа анкеты. Здесь нет и не должно быть «ответов респондентов»:
таблицы ниже — минимальные искусственные входы для проверки формул и разбора столбцов."""
import numpy as np
import pandas as pd
import pytest

from analysis import survey as A
from analysis import survey_items as S


def test_cronbach_alpha_textbook():
    # Пример с известным ответом: при идеально согласованных пунктах α = 1.
    x = pd.DataFrame({"a": [1, 2, 3, 4, 5], "b": [1, 2, 3, 4, 5], "c": [1, 2, 3, 4, 5]})
    assert A.cronbach_alpha(x) == pytest.approx(1.0)
    # Формула по определению: k/(k-1) * (1 - Σσ²_i / σ²_total).
    y = pd.DataFrame({"a": [2, 4, 3, 5, 1, 4], "b": [3, 4, 2, 5, 2, 3], "c": [2, 5, 3, 4, 1, 5]})
    v = y.to_numpy(float)
    ref = 3 / 2 * (1 - v.var(axis=0, ddof=1).sum() / v.sum(axis=1).var(ddof=1))
    assert A.cronbach_alpha(y) == pytest.approx(ref)


def test_to_score_and_holm():
    assert A.to_score("5 — полностью согласен") == 5
    assert A.to_score("2") == 2
    assert np.isnan(A.to_score(S.GAME_NA))
    assert np.isnan(A.to_score(np.nan))
    assert A.holm([0.01, 0.04, 0.03]) == pytest.approx([0.03, 0.06, 0.06])


def test_load_maps_google_forms_columns_and_reverses(tmp_path):
    cols = {"Отметка времени": ["t1", "t2"], S.CONSENT_Q: [S.CONSENT_YES, S.CONSENT_NO]}
    for i in S.ITEMS:
        cols[f"{S.GRID_LIKERT_TITLE} [{i['text']}]"] = [S.LIKERT[3], S.LIKERT[0]]  # «4», «1»
    for g in S.GAME_ROWS:
        cols[f"{S.GAME_TITLE} [{g['text']}]"] = [S.GAME_NA, "3"]
    p = tmp_path / "f.csv"
    pd.DataFrame(cols).to_csv(p, index=False)
    df = A.load(p)
    assert df["consent"].tolist() == [True, False]
    assert df.loc[0, "U1"] == 4 and df.loc[0, "U2"] == 2  # обратный пункт: 6 − 4
    assert np.isnan(df.loc[0, "G1"])
    res = A.analyse(df)
    assert res["responses_total"] == 2 and res["included"] == 1


def test_generated_form_matches_definition():
    gs = S.build_apps_script()
    assert "DO_NOT_COLLECT" in gs and "setLimitOneResponsePerUser(false)" in gs
    for i in S.ITEMS:
        assert i["text"] in gs
    assert len(S.ITEMS) == 12 and {i["scale"] for i in S.ITEMS} == set(S.SCALES)
