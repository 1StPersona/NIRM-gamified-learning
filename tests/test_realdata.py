"""realdata: онлайн-Эло на логах совпадает с правилом платформы (gamification.adaptive)."""
import pytest

pd = pytest.importorskip("pandas")
pytest.importorskip("sklearn")

from gamification import adaptive  # noqa: E402
from realdata.elo_logs import elo_online  # noqa: E402


def test_elo_online_matches_platform_rule():
    df = pd.DataFrame({"student": ["a", "a", "b", "a"], "item": ["x", "y", "x", "x"],
                       "skill": ["s"] * 4, "correct": [1, 0, 0, 1]})
    p = elo_online(df, adaptive.K_STUDENT, adaptive.K_TASK)
    th, d, exp = {"a": 0.0, "b": 0.0}, {"x": 0.0, "y": 0.0}, []
    for s, i, y in zip(df.student, df.item, df.correct):
        exp.append(adaptive.p_success(th[s], d[i]))
        th[s], d[i] = adaptive.elo_update(th[s], d[i], bool(y))
    assert p.tolist() == pytest.approx(exp)


def test_prediction_made_before_update():
    df = pd.DataFrame({"student": ["a"], "item": ["x"], "skill": ["s"], "correct": [1]})
    assert elo_online(df, 0.4, 0.4)[0] == pytest.approx(0.5)


def test_safe_pickle_blocks_code_execution():
    import io
    import os
    import pickle

    from realdata.safe_pickle import SafeUnpickler

    class Evil:
        def __reduce__(self):
            return (os.system, ("echo hacked",))

    with pytest.raises(pickle.UnpicklingError):
        SafeUnpickler(io.BytesIO(pickle.dumps(Evil()))).load()
    df = pd.DataFrame({"a": [1, 2]})
    assert SafeUnpickler(io.BytesIO(pickle.dumps(df))).load().equals(df)
