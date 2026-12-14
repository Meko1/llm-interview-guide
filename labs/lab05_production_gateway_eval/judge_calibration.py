"""Statistical LLM-as-a-Judge calibration: Rogan-Gladen, Cohen's kappa, pass@k vs pass^k."""

from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Sequence


@dataclass(frozen=True, slots=True)
class ConfusionMatrix:
    """Binary confusion matrix comparing Judge predictions against human ground truth."""

    tp: int
    fp: int
    tn: int
    fn: int

    @property
    def total(self) -> int:
        return self.tp + self.fp + self.tn + self.fn

    @property
    def tpr(self) -> float:
        """True Positive Rate (sensitivity): P(judge=1 | human=1)."""
        denom = self.tp + self.fn
        return (self.tp / denom) if denom > 0 else 0.0

    @property
    def tnr(self) -> float:
        """True Negative Rate (specificity): P(judge=0 | human=0)."""
        denom = self.tn + self.fp
        return (self.tn / denom) if denom > 0 else 0.0

    @property
    def precision(self) -> float:
        denom = self.tp + self.fp
        return (self.tp / denom) if denom > 0 else 0.0

    @property
    def f1(self) -> float:
        p, r = self.precision, self.tpr
        return (2.0 * p * r / (p + r)) if (p + r) > 0 else 0.0

    @property
    def accuracy(self) -> float:
        return ((self.tp + self.tn) / self.total) if self.total > 0 else 0.0


def confusion_from_labels(
    human_labels: Sequence[int | bool],
    judge_labels: Sequence[int | bool],
) -> ConfusionMatrix:
    """Build a `ConfusionMatrix` from paired binary human & judge labels."""
    if len(human_labels) != len(judge_labels):
        raise ValueError("human_labels and judge_labels must have equal length")
    tp = fp = tn = fn = 0
    for h_raw, j_raw in zip(human_labels, judge_labels):
        h, j = bool(h_raw), bool(j_raw)
        if h and j:
            tp += 1
        elif (not h) and j:
            fp += 1
        elif (not h) and (not j):
            tn += 1
        else:
            fn += 1
    return ConfusionMatrix(tp=tp, fp=fp, tn=tn, fn=fn)


@dataclass(frozen=True, slots=True)
class RoganGladenResult:
    """Prevalence-corrected true pass rate estimate from a noisy LLM Judge."""

    p_observed: float
    tpr: float
    tnr: float
    youden_j: float
    theta_raw: float | None
    theta_hat: float | None
    se: float | None
    ci_low: float | None
    ci_high: float | None
    degenerate: bool
    warning: str | None


def rogan_gladen_adjust(
    p_obs: float,
    tpr: float,
    tnr: float,
    *,
    n_prod: int | None = None,
    n_cal_pos: int | None = None,
    n_cal_neg: int | None = None,
) -> RoganGladenResult:
    """Compute the Rogan-Gladen prevalence-adjusted true pass rate:

        theta_hat = (p_obs + TNR - 1) / (TPR + TNR - 1)

    Clamps `theta_hat` to `[0, 1]`. When `TPR + TNR <= 1` (Youden's J <= 0), the
    judge is no better than random guessing and inversion is mathematically invalid,
    returning `degenerate=True` with an explicit warning.
    """
    if not (0.0 <= p_obs <= 1.0):
        raise ValueError("p_obs must be in [0, 1]")
    if not (0.0 <= tpr <= 1.0 and 0.0 <= tnr <= 1.0):
        raise ValueError("tpr and tnr must be in [0, 1]")

    denom = tpr + tnr - 1.0
    if denom <= 1e-12:
        return RoganGladenResult(
            p_observed=p_obs,
            tpr=tpr,
            tnr=tnr,
            youden_j=round(denom, 6),
            theta_raw=None,
            theta_hat=None,
            se=None,
            ci_low=None,
            ci_high=None,
            degenerate=True,
            warning=(
                f"Degenerate judge: TPR + TNR = {tpr + tnr:.3f} <= 1.0 (Youden J <= 0). "
                "Judge performs no better than random; recalibrate rubric before trusting estimates."
            ),
        )

    theta_raw = (p_obs + tnr - 1.0) / denom
    theta_clamped = max(0.0, min(1.0, theta_raw))

    warning: str | None = None
    if denom < 0.25:
        warning = (
            f"Low judge discrimination (Youden J = {denom:.3f} < 0.25); "
            "confidence interval is wide."
        )
    elif theta_raw < 0.0 or theta_raw > 1.0:
        warning = f"Unclamped estimate {theta_raw:.4f} fell outside [0, 1] and was clamped."

    se: float | None = None
    ci_low: float | None = None
    ci_high: float | None = None
    if n_prod is not None and n_prod > 0:
        # Variance propagation (delta method):
        # Var(theta) ~= [p_obs(1-p_obs)/n_prod + theta^2*tpr(1-tpr)/n_pos + (1-theta)^2*tnr(1-tnr)/n_neg] / J^2
        var_num = p_obs * (1.0 - p_obs) / n_prod
        if n_cal_pos is not None and n_cal_pos > 0:
            var_num += (theta_clamped**2) * tpr * (1.0 - tpr) / n_cal_pos
        if n_cal_neg is not None and n_cal_neg > 0:
            var_num += ((1.0 - theta_clamped) ** 2) * tnr * (1.0 - tnr) / n_cal_neg
        se = math.sqrt(max(0.0, var_num)) / denom
        ci_low = max(0.0, theta_clamped - 1.96 * se)
        ci_high = min(1.0, theta_clamped + 1.96 * se)

    return RoganGladenResult(
        p_observed=round(p_obs, 6),
        tpr=round(tpr, 6),
        tnr=round(tnr, 6),
        youden_j=round(denom, 6),
        theta_raw=round(theta_raw, 6),
        theta_hat=round(theta_clamped, 6),
        se=round(se, 6) if se is not None else None,
        ci_low=round(ci_low, 6) if ci_low is not None else None,
        ci_high=round(ci_high, 6) if ci_high is not None else None,
        degenerate=False,
        warning=warning,
    )


def cohens_kappa(labels_a: Sequence[Any], labels_b: Sequence[Any]) -> float:
    """Compute Cohen's kappa inter-rater agreement for nominal/binary labels."""
    if len(labels_a) != len(labels_b):
        raise ValueError("Label sequences must have equal length")
    n = len(labels_a)
    if n == 0:
        raise ValueError("Label sequences must be non-empty")

    p_o = sum(1 for a, b in zip(labels_a, labels_b) if a == b) / n
    categories = set(labels_a) | set(labels_b)
    p_e = 0.0
    for cat in categories:
        pa = sum(1 for a in labels_a if a == cat) / n
        pb = sum(1 for b in labels_b if b == cat) / n
        p_e += pa * pb

    if abs(1.0 - p_e) < 1e-12:
        return 1.0 if abs(p_o - 1.0) < 1e-12 else 0.0
    return round((p_o - p_e) / (1.0 - p_e), 6)


def pass_at_k_exact(n: int, c: int, k: int) -> float:
    """Unbiased combinatorial estimator `pass@k = 1 - C(n - c, k) / C(n, k)` (Chen et al.)."""
    if n <= 0 or k <= 0 or k > n or c < 0 or c > n:
        raise ValueError(f"Invalid parameters: n={n}, c={c}, k={k}")
    if n - c < k:
        return 1.0
    return round(1.0 - (math.comb(n - c, k) / math.comb(n, k)), 6)


def pass_at_k_independent(p: float, k: int) -> float:
    """Independent-trial `pass@k = 1 - (1 - p)^k` (at least one success in k trials)."""
    if not (0.0 <= p <= 1.0) or k < 1:
        raise ValueError(f"Invalid parameters: p={p}, k={k}")
    return round(1.0 - ((1.0 - p) ** k), 6)


def pass_hat_k_exact(n: int, c: int, k: int) -> float:
    """Unbiased combinatorial `pass^k = C(c, k) / C(n, k)` (all k sampled trials succeed)."""
    if n <= 0 or k <= 0 or k > n or c < 0 or c > n:
        raise ValueError(f"Invalid parameters: n={n}, c={c}, k={k}")
    if c < k:
        return 0.0
    return round(math.comb(c, k) / math.comb(n, k), 6)


def pass_hat_k_independent(p: float, k: int) -> float:
    """Independent-trial `pass^k = p^k` (consistency across all k consecutive trials)."""
    if not (0.0 <= p <= 1.0) or k < 1:
        raise ValueError(f"Invalid parameters: p={p}, k={k}")
    return round(p**k, 6)
