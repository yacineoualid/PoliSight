"""Scaling, encoding and analysis spaces (§5.3.2 step 6, §5.4.7).

The representation is a plug-in: an encoder turns the study table into a
numeric matrix. `robust_onehot` is the one of the thesis.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from polisight.core.pack import RepresentationSpec


@dataclass
class Encoded:
    matrix: pd.DataFrame
    neutralised_cells: int
    # Scaling parameters, stored in the run so that the matrix can be explained.
    scaling: dict[str, dict[str, float]] = field(default_factory=dict)


Encoder = Callable[[pd.DataFrame, RepresentationSpec], Encoded]
ENCODERS: dict[str, Encoder] = {}


def register_encoder(name: str) -> Callable[[Encoder], Encoder]:
    def register(encoder: Encoder) -> Encoder:
        ENCODERS[name] = encoder
        return encoder

    return register


def robust_scale(values: pd.Series) -> tuple[pd.Series, dict[str, float]]:
    """(value - median) / interquartile range, computed on observed values.

    An interquartile range of zero is replaced by one. Missing values stay missing here.
    """
    median = values.median()
    iqr = (values.quantile(0.75) - values.quantile(0.25)) or 1.0
    return (values - median) / iqr, {"median": float(median), "iqr": float(iqr)}


@register_encoder("robust_onehot")
def robust_onehot(table: pd.DataFrame, spec: RepresentationSpec) -> Encoded:
    """Robust scaling of numeric variables, log1p first where declared, one-hot categories.

    Missing cells take the neutral value 0, which is the median after scaling.
    Availability is carried by the indicators of the pack, not by the cell.
    """
    matrix = pd.DataFrame(index=table.index)
    scaling: dict[str, dict[str, float]] = {}
    for name in spec.log1p_then_robust:
        matrix[f"{name}_r"], scaling[name] = robust_scale(np.log1p(table[name]))
        scaling[name]["log1p"] = 1.0
    for name in spec.robust:
        matrix[f"{name}_r"], scaling[name] = robust_scale(table[name].astype(float))
    for name in spec.binary:
        matrix[name] = table[name].astype(float)
    if spec.one_hot:
        dummies = pd.get_dummies(table[spec.one_hot], prefix=spec.one_hot, dtype=float)
        matrix = pd.concat([matrix, dummies], axis=1)
    neutralised = int(matrix.isna().sum().sum())
    return Encoded(matrix.fillna(0.0), neutralised, scaling)


def encode(table: pd.DataFrame, spec: RepresentationSpec) -> Encoded:
    if spec.encoder not in ENCODERS:
        raise ValueError(f"unknown encoder `{spec.encoder}`; known: {sorted(ENCODERS)}")
    return ENCODERS[spec.encoder](table, spec)
