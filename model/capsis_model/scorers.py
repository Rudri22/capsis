"""Option scorers behind one interface: fit(frame) then score(frame) -> score in [0, 1] per option row.

* RuleBaseline: the department's written priority rules (SCRUM-10 baseline). Weights are PROVISIONAL
  until the department supplies its written rules (open question OQ13); they are fixed here, never tuned.
* GBScorer: gradient boosting classifier, one row per (request, option), label = staff chose it.
  Uses CatBoost when installed (the SCRUM-9 decision); otherwise scikit-learn's
  HistGradientBoostingClassifier with native categorical support. Probabilities are calibrated
  (Platt scaling on out-of-fold predictions grouped by student), because the optimizer adds them
  across students.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from .features import BOOLEAN, CATEGORICAL, FEATURES, GRAPH, NUMERIC, OPT_IN_CATEGORICAL

try:  # the SCRUM-9 library; absent where PyPI is not reachable
    from catboost import CatBoostClassifier  # type: ignore

    HAVE_CATBOOST = True
except Exception:  # pragma: no cover
    HAVE_CATBOOST = False


class RuleBaseline:
    """score = w_S*S + w_A*A + w_T*T, scaled to [0, 1] over the whole term (keeps cross-request priority).

    S: student priority = class level (E1..E4 -> 0..1, graduate 1) plus 0.25 if the student says they graduate.
    A: action preference: requested section 1.0, another existing section 0.6, a new section 0.3.
    T: earlier submission first: 1 - (rank of hours_since_form_open within the term).

    catalogue=True gives the rules the same catalogue information as the learned scorers, with
    weights fixed before any run (not tuned): S gains 0.25 when the course is required in the
    student's major and the student is behind the study plan, and the score is halved when the
    request breaks a catalogue rule (rule_violations > 0), so those students go last but are never
    ruled out (staff often waive standing by override).
    """

    name = "rule_baseline"
    WEIGHTS = {"S": 0.5, "A": 0.4, "T": 0.1}  # PROVISIONAL (OQ13)

    def __init__(self, catalogue: bool = False):
        self.catalogue = catalogue

    def fit(self, frame: pd.DataFrame, weights=None):
        return self

    def score(self, frame: pd.DataFrame) -> np.ndarray:
        lvl = frame["class_level"].fillna(1).clip(1, 4)
        S = (lvl - 1) / 3 + 0.25 * frame["note_graduating"].fillna(0)
        if self.catalogue:
            S = S + 0.25 * (frame["rule_plan_year_gap"].fillna(0) > 0)
        S = S.clip(0, 1)
        A = np.where(
            frame["is_requested_section"] == 1,
            1.0,
            np.where(frame["is_new_section_option"] == 1, 0.3, 0.6),
        )
        T = 1 - frame.groupby("term_code")["hours_since_form_open"].rank(pct=True).fillna(1)
        w = self.WEIGHTS
        score = (w["S"] * S + w["A"] * A + w["T"] * T) / sum(w.values())
        if self.catalogue:
            score = score.where(frame["rule_violations"].fillna(0) == 0, score / 2)
        return np.asarray(score)


class GBScorer:
    name = "gradient_boosting"

    def __init__(
        self, seed: int = 0, calibrate: bool = True, features=None, name: str | None = None
    ):
        self.seed, self.calibrate = seed, calibrate
        self.features = list(features or FEATURES)
        self.cat_cols = [c for c in CATEGORICAL + OPT_IN_CATEGORICAL if c in self.features]
        if name:
            self.name = name
        self.backend = "catboost" if HAVE_CATBOOST else "sklearn-hgb"

    # ---- backend
    def _new_model(self):
        if HAVE_CATBOOST:
            return CatBoostClassifier(
                iterations=500,
                depth=4,
                learning_rate=0.05,
                l2_leaf_reg=5,
                random_seed=self.seed,
                verbose=False,
                cat_features=self.cat_cols,
            )
        from sklearn.ensemble import HistGradientBoostingClassifier

        return HistGradientBoostingClassifier(
            max_iter=300,
            learning_rate=0.05,
            max_depth=4,
            min_samples_leaf=15,
            l2_regularization=1.0,
            categorical_features="from_dtype",
            random_state=self.seed,
        )

    def _X(self, frame: pd.DataFrame) -> pd.DataFrame:
        X = frame[self.features].copy()
        for c in self.cat_cols:
            if HAVE_CATBOOST:
                X[c] = X[c].astype(str)
            else:
                X[c] = pd.Categorical(X[c], categories=self.cats_[c])
        return X

    def fit(self, frame: pd.DataFrame, weights=None):
        self.cats_ = {c: sorted(frame[c].astype(str).unique()) for c in self.cat_cols}
        y = frame["label"].astype(int).to_numpy()
        w = np.ones(len(frame)) if weights is None else np.asarray(weights)
        X = self._X(frame)
        self.model_ = self._new_model().fit(X, y, sample_weight=w)
        self.platt_ = None
        if self.calibrate:
            from sklearn.linear_model import LogisticRegression
            from sklearn.model_selection import GroupKFold

            oof = np.zeros(len(frame))
            for tr, va in GroupKFold(n_splits=5).split(X, y, groups=frame["student"]):
                m = self._new_model().fit(X.iloc[tr], y[tr], sample_weight=w[tr])
                oof[va] = m.predict_proba(X.iloc[va])[:, 1]
            z = np.log(np.clip(oof, 1e-6, 1 - 1e-6) / (1 - np.clip(oof, 1e-6, 1 - 1e-6)))
            self.platt_ = LogisticRegression().fit(z.reshape(-1, 1), y)
        return self

    def score(self, frame: pd.DataFrame) -> np.ndarray:
        p = self.model_.predict_proba(self._X(frame))[:, 1]
        if self.platt_ is not None:
            z = np.log(np.clip(p, 1e-6, 1 - 1e-6) / (1 - np.clip(p, 1e-6, 1 - 1e-6)))
            p = self.platt_.predict_proba(z.reshape(-1, 1))[:, 1]
        return p


def outcome_class_weights(frame: pd.DataFrame, cap: float = 10.0) -> np.ndarray:
    """Weight each option row by the inverse frequency of its request's outcome class, capped at 10x (SCRUM-10)."""
    cls = frame.groupby("request_id")["outcome"].first()
    freq = cls.value_counts(normalize=True)
    w_cls = (1 / freq) / (1 / freq).min()
    w_cls = w_cls.clip(upper=cap)
    return frame["request_id"].map(cls).map(w_cls).to_numpy(dtype=float)


__all__ = [
    "RuleBaseline",
    "GBScorer",
    "outcome_class_weights",
    "HAVE_CATBOOST",
    "FEATURES",
    "GRAPH",
    "NUMERIC",
    "BOOLEAN",
    "CATEGORICAL",
]
