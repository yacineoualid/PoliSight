"""Sensitivity to an unrecorded difference (Cinelli and Hazlett, 2020).

The robustness value is the share of the remaining variance of both entry and outcome
that an unrecorded characteristic would have to explain to bring the estimate to zero,
or to bring zero inside its interval. It is compared with what the strongest recorded
characteristic explains.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import statsmodels.api as sm
from numpy.typing import NDArray
from scipy.stats import t as student

Array = NDArray[np.float64]


@dataclass(frozen=True)
class Sensitivity:
    to_zero: float            # robustness value of the estimate
    to_interval: float        # robustness value of the interval
    strongest: str            # recorded characteristic that explains most
    strongest_entry: float    # its partial R2 with entry
    strongest_outcome: float  # its partial R2 with the outcome


def robustness_value(f: float) -> float:
    return 0.5 * (np.sqrt(f**4 + 4 * f**2) - f**2) if f > 0 else 0.0


def _partial_r2(fit: sm.regression.linear_model.RegressionResults, columns: list[int]) -> float:
    constraint = np.eye(len(fit.params))[columns]
    f_value = float(np.squeeze(fit.f_test(constraint).fvalue))
    return f_value * len(columns) / (f_value * len(columns) + fit.df_resid)


def sensitivity(y: Array, t: Array, x: Array, columns: dict[str, list[int]], alpha: float = 0.05
                ) -> Sensitivity:
    """`columns` gives, for each covariate, its columns in `x` (which starts with a constant)."""
    outcome = sm.OLS(y, np.column_stack([t, x])).fit()
    entry = sm.OLS(t, x).fit()
    dof = float(outcome.df_resid)
    f = abs(float(outcome.tvalues[0])) / np.sqrt(dof)
    f_interval = f - float(student.ppf(1 - alpha / 2, dof - 1)) / np.sqrt(dof - 1)
    shares = {name: (_partial_r2(entry, where), _partial_r2(outcome, [c + 1 for c in where]))
              for name, where in columns.items() if where}
    strongest = max(shares, key=lambda name: min(shares[name])) if shares else ""
    on_entry, on_outcome = shares.get(strongest, (0.0, 0.0))
    return Sensitivity(float(robustness_value(f)), float(robustness_value(f_interval)), strongest,
                       on_entry, on_outcome)
