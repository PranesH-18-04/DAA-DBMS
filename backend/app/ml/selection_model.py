"""
Global Placement Selection Probability Model & Calibration Pipeline.

Trains ONE global scikit-learn LogisticRegression across all historical
placement_records using 4 features:
1. skill_fit_score
2. skill_coverage
3. cgpa_norm (cgpa / 10.0)
4. role_difficulty (computed leave-one-out during training to prevent label leakage)

Guard: Requires N >= 100 total records and both classes (0 and 1) present.
Otherwise falls back to calibrated skill_fit_score and reports
`model_mode = "fit_score_fallback"`.
"""
from __future__ import annotations

from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import brier_score_loss, roc_auc_score
from sklearn.model_selection import StratifiedKFold
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

from app.ml.features import FitBreakdown, compute_fit_and_coverage, extract_features_from_snapshot

MIN_TRAINING_RECORDS = 100
FEATURE_NAMES = ("skill_fit_score", "skill_coverage", "cgpa_norm", "role_difficulty")


@dataclass(frozen=True)
class HistoricalSample:
    role_id: int
    selected: bool
    skill_fit_score: float
    skill_coverage: float
    cgpa_norm: float
    is_sample: bool = True


def _compute_role_difficulty_loo(
    samples: Sequence[HistoricalSample],
    alpha: float = 2.0,
) -> tuple[list[float], dict[int, float], float]:
    """
    Compute leave-one-out `role_difficulty` for every training row so row i's own
    outcome y_i never leaks into its feature vector.

    Returns:
    - per_row_difficulty: list[float] aligned with `samples`
    - full_role_difficulty: {role_id: difficulty} using all rows for live serving
    - global_prior: smoothed base selection rate across `samples`
    """
    n_total = len(samples)
    if n_total == 0:
        return [], {}, 0.5

    total_wins = sum(1 for s in samples if s.selected)
    global_prior = total_wins / n_total

    role_counts: dict[int, int] = defaultdict(int)
    role_wins: dict[int, int] = defaultdict(int)
    for s in samples:
        role_counts[s.role_id] += 1
        if s.selected:
            role_wins[s.role_id] += 1

    loo_difficulties: list[float] = []
    for s in samples:
        y_i = 1 if s.selected else 0
        n_other = role_counts[s.role_id] - 1
        wins_other = role_wins[s.role_id] - y_i
        # Leave-one-out global prior when computing LOO rate
        prior_other = (total_wins - y_i) / max(1, n_total - 1)
        rate_loo = (wins_other + alpha * prior_other) / (n_other + alpha)
        loo_difficulties.append(round(1.0 - rate_loo, 4))

    full_role_difficulty: dict[int, float] = {}
    for rid, cnt in role_counts.items():
        rate = (role_wins[rid] + alpha * global_prior) / (cnt + alpha)
        full_role_difficulty[rid] = round(1.0 - rate, 4)

    return loo_difficulties, full_role_difficulty, round(global_prior, 4)


def _compute_fold_role_difficulty(
    train_samples: Sequence[HistoricalSample],
    eval_samples: Sequence[HistoricalSample],
    alpha: float = 2.0,
) -> tuple[list[float], list[float]]:
    """Compute leak-free LOO difficulties on train_samples and fold-derived difficulties on eval_samples."""
    train_loo, train_role_diff, train_prior = _compute_role_difficulty_loo(train_samples, alpha=alpha)
    default_diff = round(1.0 - train_prior, 4)
    eval_diff = [train_role_diff.get(s.role_id, default_diff) for s in eval_samples]
    return train_loo, eval_diff


class GlobalSelectionModel:
    """Trained global LogisticRegression with calibrated fallback when data is thin."""

    def __init__(
        self,
        *,
        model_mode: str,
        pipeline: Pipeline | None,
        role_difficulty_map: dict[int, float],
        default_role_difficulty: float,
        total_records: int,
        selected_count: int,
        unselected_count: int,
        cv_roc_auc: float | None,
        cv_brier_score: float | None,
        coefficients: dict[str, float],
        contains_sample_data: bool,
    ) -> None:
        self.model_mode = model_mode
        self.pipeline = pipeline
        self.role_difficulty_map = role_difficulty_map
        self.default_role_difficulty = default_role_difficulty
        self.total_records = total_records
        self.selected_count = selected_count
        self.unselected_count = unselected_count
        self.cv_roc_auc = cv_roc_auc
        self.cv_brier_score = cv_brier_score
        self.coefficients = coefficients
        self.contains_sample_data = contains_sample_data

    @classmethod
    def train_from_samples(cls, samples: Sequence[HistoricalSample]) -> GlobalSelectionModel:
        total = len(samples)
        selected_count = sum(1 for s in samples if s.selected)
        unselected_count = total - selected_count
        contains_sample = any(s.is_sample for s in samples)

        loo_diffs, role_diff_map, global_prior = _compute_role_difficulty_loo(samples)
        default_diff = round(1.0 - global_prior, 4)

        y = np.array([1 if s.selected else 0 for s in samples], dtype=int)
        has_both_classes = len(set(y.tolist())) == 2

        if total < MIN_TRAINING_RECORDS or not has_both_classes:
            return cls(
                model_mode="fit_score_fallback",
                pipeline=None,
                role_difficulty_map=role_diff_map,
                default_role_difficulty=default_diff,
                total_records=total,
                selected_count=selected_count,
                unselected_count=unselected_count,
                cv_roc_auc=None,
                cv_brier_score=None,
                coefficients={},
                contains_sample_data=contains_sample,
            )

        X_full = np.array(
            [
                [s.skill_fit_score, s.skill_coverage, s.cgpa_norm, diff]
                for s, diff in zip(samples, loo_diffs, strict=True)
            ],
            dtype=float,
        )

        # Leak-free Stratified K-Fold CV for honest AUC & Brier quality metrics
        min_class_count = min(selected_count, unselected_count)
        cv_auc: float | None = None
        cv_brier: float | None = None
        if min_class_count >= 2:
            n_splits = min(5, min_class_count)
            skf = StratifiedKFold(n_splits=n_splits, shuffle=True, random_state=42)
            oof_probs = np.zeros(total, dtype=float)
            for train_idx, val_idx in skf.split(X_full, y):
                tr_samples = [samples[i] for i in train_idx]
                va_samples = [samples[i] for i in val_idx]
                tr_diffs, va_diffs = _compute_fold_role_difficulty(tr_samples, va_samples)
                X_tr = np.array(
                    [
                        [s.skill_fit_score, s.skill_coverage, s.cgpa_norm, d]
                        for s, d in zip(tr_samples, tr_diffs, strict=True)
                    ],
                    dtype=float,
                )
                X_va = np.array(
                    [
                        [s.skill_fit_score, s.skill_coverage, s.cgpa_norm, d]
                        for s, d in zip(va_samples, va_diffs, strict=True)
                    ],
                    dtype=float,
                )
                y_tr = y[train_idx]
                fold_pipe = Pipeline(
                    [
                        ("scaler", StandardScaler()),
                        ("lr", LogisticRegression(max_iter=1000, random_state=42)),
                    ]
                )
                fold_pipe.fit(X_tr, y_tr)
                oof_probs[val_idx] = fold_pipe.predict_proba(X_va)[:, 1]

            cv_auc = round(float(roc_auc_score(y, oof_probs)), 4)
            cv_brier = round(float(brier_score_loss(y, oof_probs)), 4)

        global_pipe = Pipeline(
            [
                ("scaler", StandardScaler()),
                ("lr", LogisticRegression(max_iter=1000, random_state=42)),
            ]
        )
        global_pipe.fit(X_full, y)
        lr_step = global_pipe.named_steps["lr"]
        coefs = {
            name: round(float(val), 4)
            for name, val in zip(FEATURE_NAMES, lr_step.coef_[0], strict=True)
        }

        return cls(
            model_mode="global_logistic_regression",
            pipeline=global_pipe,
            role_difficulty_map=role_diff_map,
            default_role_difficulty=default_diff,
            total_records=total,
            selected_count=selected_count,
            unselected_count=unselected_count,
            cv_roc_auc=cv_auc,
            cv_brier_score=cv_brier,
            coefficients=coefs,
            contains_sample_data=contains_sample,
        )

    def role_difficulty_for(self, role_id: int) -> float:
        return self.role_difficulty_map.get(role_id, self.default_role_difficulty)

    def predict_probability(
        self,
        *,
        eligible: bool,
        role_id: int,
        breakdown: FitBreakdown,
    ) -> float:
        """
        Return calibrated selection probability in [0, 1].
        Ineligible candidates ALWAYS receive 0.0.
        """
        if not eligible:
            return 0.0

        role_diff = self.role_difficulty_for(role_id)
        if self.model_mode == "global_logistic_regression" and self.pipeline is not None:
            vec = np.array(
                [
                    [
                        breakdown.skill_fit_score,
                        breakdown.skill_coverage,
                        breakdown.cgpa_norm,
                        role_diff,
                    ]
                ],
                dtype=float,
            )
            prob = float(self.pipeline.predict_proba(vec)[0, 1])
            return round(max(0.01, min(0.99, prob)), 4)

        # Calibrated skill_fit_score fallback when N < 100 or single-class data
        fallback_prob = 0.10 + 0.80 * breakdown.skill_fit_score
        return round(max(0.05, min(0.95, fallback_prob)), 4)

    def metrics_summary(self) -> dict[str, Any]:
        return {
            "model_mode": self.model_mode,
            "min_records_required": MIN_TRAINING_RECORDS,
            "total_records": self.total_records,
            "selected_count": self.selected_count,
            "unselected_count": self.unselected_count,
            "cv_roc_auc": self.cv_roc_auc,
            "cv_brier_score": self.cv_brier_score,
            "coefficients": self.coefficients,
            "contains_sample_data": self.contains_sample_data,
            "illustrative_notice": (
                "SAMPLE data outcomes come from seed.py, so these metrics and probabilities are illustrative only."
                if self.contains_sample_data
                else "Metrics computed via leak-free Stratified K-Fold CV with leave-one-out role_difficulty."
            ),
        }


def samples_from_placement_records(records: Sequence[Any], roles_by_id: dict[int, Any]) -> list[HistoricalSample]:
    """Convert ORM PlacementRecord rows into HistoricalSample instances using shared feature extraction."""
    out: list[HistoricalSample] = []
    for rec in records:
        role = roles_by_id.get(rec.role_id)
        role_domain = role.domain if role else ""
        role_reqs = (
            [(req.skill_id, req.skill.name, req.min_level, req.weight) for req in role.required_skills]
            if role
            else ()
        )
        fit, cov, cgpa_norm = extract_features_from_snapshot(
            rec.feature_snapshot or {},
            role_domain=role_domain,
            role_requirements=role_reqs,
        )
        out.append(
            HistoricalSample(
                role_id=rec.role_id,
                selected=bool(rec.selected),
                skill_fit_score=fit,
                skill_coverage=cov,
                cgpa_norm=cgpa_norm,
                is_sample=bool(getattr(rec, "is_sample", False)),
            )
        )
    return out


def compute_live_fit_breakdown(
    *,
    cgpa: float,
    interests: Sequence[str],
    student_skill_map: dict[int, int],
    courses_by_skill: dict[int, list[float]],
    project_tech_tags: Sequence[str],
    role: Any,
) -> FitBreakdown:
    role_reqs = [
        (req.skill_id, req.skill.name, req.min_level, req.weight)
        for req in role.required_skills
    ]
    return compute_fit_and_coverage(
        cgpa=cgpa,
        interests=interests,
        student_skill_map=student_skill_map,
        courses_by_skill=courses_by_skill,
        project_tech_tags=project_tech_tags,
        role_domain=role.domain,
        role_requirements=role_reqs,
    )
