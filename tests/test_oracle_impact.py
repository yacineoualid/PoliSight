"""The impact estimators of the engine against published packages, on synthetic data.

The packages are not dependencies of PoliSight: rdrobust and rddensity are under the GPL, and
pyfixest would bring some thirty packages into the image. They are installed only for this file,
from `requirements-oracle.lock` (docs/DEPENDENCIES.md):

    python -m venv .oracle && .oracle/bin/pip install --require-hashes -r requirements-oracle.lock
    .oracle/bin/pip install --no-deps -e . && .oracle/bin/python -m pytest tests/test_oracle_impact.py

Skipped where they are absent, unless POLISIGHT_REQUIRE_ORACLE=1 (set by the CI job).
"""

from __future__ import annotations

import os
import re
import warnings
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import pytest
import statsmodels.api as sm

from polisight.impact.local_linear import bandwidth, density_test, fuzzy, jump
from polisight.impact.panel import codes_of, group_time, two_stage, two_way, wild_bootstrap
from polisight.impact.synthetic import best_match, simplex_weights

REPO = Path(__file__).resolve().parents[1]
NAMES = ("pyfixest", "pysyncon", "rdrobust", "rddensity", "wildboottest")
pytestmark = pytest.mark.oracle_impact


def _package(name: str) -> Any:
    if os.environ.get("POLISIGHT_REQUIRE_ORACLE") == "1":
        return __import__(name)
    return pytest.importorskip(name)


def _staggered(seed: int, units: int = 300, clusters: int = 32, periods: int = 10) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    wave = np.array([2019, 2021, 2023, 0])[rng.permutation(np.arange(clusters) % 4)]
    of = rng.integers(0, clusters, units)
    frame = pd.DataFrame({"id": np.repeat(np.arange(units), periods),
                          "year": np.tile(np.arange(2015, 2015 + periods), units)})
    frame["g"], frame["wave"] = of[frame.id], wave[of[frame.id]]
    since = np.where(frame.wave > 0, frame.year - frame.wave, -1)
    frame["treat"] = (since >= 0).astype(int)
    common = np.cumsum(rng.normal(0.15, 0.3, periods))
    frame["y"] = (rng.normal(0, 2, units)[frame.id] + common[frame.year - 2015]
                  + rng.normal(0, 0.4, (clusters, periods))[frame.g, frame.year - 2015]
                  + frame.treat * (1 + 0.4 * since) + rng.normal(0, 0.8, len(frame)))
    return frame


def _codes(frame: pd.DataFrame) -> tuple[Any, ...]:
    entry = np.where(frame.wave > 0, frame.wave, np.inf).astype(float)
    return (frame.y.to_numpy(), frame.treat.to_numpy(dtype=float), codes_of(frame.id), codes_of(frame.year),
            codes_of(frame.g), entry)


def test_two_way_fixed_effects_equal_pyfixest() -> None:
    pf = _package("pyfixest")
    frame = _staggered(4)
    one = frame[frame.wave.isin([0, 2019])]
    y, d, unit, period, cluster, _ = _codes(one)
    ours = two_way(y, d[:, None], unit, period, cluster).effect(np.ones(1), 0.05)
    theirs = pf.feols("y ~ treat | id + year", one, vcov={"CRV1": "g"})
    assert ours.value == pytest.approx(float(theirs.coef().iloc[0]), abs=1e-8)
    assert ours.se == pytest.approx(float(theirs.se().iloc[0]), rel=1e-6)
    assert ours.p_value == pytest.approx(float(theirs.pvalue().iloc[0]), abs=1e-6)


def test_two_stages_equal_did2s() -> None:
    pf = _package("pyfixest")
    frame = _staggered(4)
    y, d, unit, period, cluster, entry = _codes(frame)
    ours = two_stage(y, d, unit, period, cluster, entry)
    theirs = pf.did2s(frame, yname="y", first_stage="~0|id+year", second_stage="~treat", treatment="treat",
                      cluster="g")
    assert ours.value[0] == pytest.approx(float(theirs.coef().iloc[0]), abs=1e-5)
    # The engine corrects each entry cohort for its number of clusters: wider, by a known amount.
    ratio = float(np.sqrt(ours.cov[0, 0])) / float(theirs.se().iloc[0])
    assert 1.0 < ratio < 1.12


def test_cohort_by_period_equals_the_saturated_regression() -> None:
    pf = _package("pyfixest")
    frame = _staggered(4)
    table = frame.pivot(index="id", columns="year", values="y").to_numpy()
    first = frame.groupby("id")[["wave", "g"]].first()
    entry = np.where(first.wave > 0, first.wave - 2015.0, np.inf)
    ours = group_time(table, entry, codes_of(first.g))
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        theirs = pf.event_study(frame, yname="y", idname="id", tname="year", gname="wave", cluster="g",
                                estimator="saturated").aggregate()
    shared = [k for k in ours.relative if float(k) in theirs.index]
    assert len(shared) >= 8
    for k in shared:
        assert ours.by_period.value[ours.relative.index(k)] == pytest.approx(
            float(theirs.loc[float(k)].iloc[0]), abs=1e-4), k


@pytest.mark.parametrize("groups", [32, 14])
def test_wild_bootstrap_agrees_with_wildboottest(groups: int) -> None:
    _package("wildboottest")
    from wildboottest.wildboottest import wildboottest

    frame = _staggered(4)
    frame = frame[frame.wave.isin([0, 2019])]
    frame = frame[frame.g.isin(sorted(frame.g.unique())[:groups])]
    y, d, unit, period, cluster, _ = _codes(frame)
    fit = two_way(y, d[:, None], unit, period, cluster)
    # Test a value near the edge of the interval, where the p-value says something.
    e = fit.effect(np.ones(1), 0.05)
    shifted = two_way(y - (e.value - 1.9 * float(e.se or 0)) * d, d[:, None], unit, period, cluster)
    ours = wild_bootstrap(shifted, seed=1)
    theirs = wildboottest(sm.OLS(shifted.y, np.column_stack([shifted.d, shifted.p])), param="x1",
                          cluster=pd.Series(cluster), B=9999, weights_type="rademacher", impose_null=True,
                          seed=3)
    assert ours.p_value == pytest.approx(float(theirs["p-value"].iloc[0]), abs=0.02)


def _scores(seed: int) -> tuple[Any, ...]:
    rng = np.random.default_rng(seed)
    n = (600, 1500, 3000)[seed % 3]
    s = rng.uniform(-1, 1, n) if seed % 4 < 2 else 2 * rng.beta(2, 4, n) - 1
    mean = 0.5 * s + 0.8 * s**2 if seed % 2 == 0 else np.sin(3 * s)
    y = mean + 0.6 * (s >= 0) + rng.normal(0, 0.3 + 0.2 * (s > 0), n)
    d = (rng.random(n) < np.where(s >= 0, 0.8, 0.15)).astype(float)
    return s, y, d, mean + 0.6 * d + rng.normal(0, 0.4, n)


def test_discontinuities_equal_rdrobust() -> None:
    package = _package("rdrobust")
    ratios = []
    for seed in range(12):
        s, y, d, partial = _scores(seed)
        h = float(package.rdbwselect(y, s).bws.iloc[0, 0])
        ratios.append(bandwidth(s, y) / h)
        ours, theirs = jump(s, y, h), package.rdrobust(y, s, h=h, b=h)
        assert ours.value == pytest.approx(float(theirs.coef.iloc[0, 0]), abs=1e-3), seed
        assert ours.corrected == pytest.approx(float(theirs.coef.iloc[2, 0]), abs=1e-3), seed
        assert ours.se == pytest.approx(float(theirs.se.iloc[2, 0]), rel=1e-2), seed
        ours, _ = fuzzy(s, partial, d, h)
        theirs = package.rdrobust(partial, s, fuzzy=d, h=h, b=h)
        assert ours.value == pytest.approx(float(theirs.coef.iloc[0, 0]), abs=1e-3), seed
        assert ours.se == pytest.approx(float(theirs.se.iloc[2, 0]), rel=1e-2), seed
    # The bandwidth follows the same plug-in rule with small differences in its preliminary steps.
    assert 0.85 < min(ratios) and max(ratios) < 1.2 and 0.97 < float(np.median(ratios)) < 1.03


def test_density_test_and_rddensity_reach_the_same_verdicts() -> None:
    package = _package("rddensity")
    rng = np.random.default_rng(0)
    for bunched in (False, True):
        s = rng.normal(0.2, 1, 3000)
        if bunched:
            s = np.where((s < 0) & (s > -0.15) & (rng.random(3000) < 0.6), -s, s)
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            theirs = float(package.rddensity(s).test["p_jk"])
        assert (theirs < 0.01) == (density_test(s)[1] < 0.01) == bunched


def test_synthetic_controls_equal_pysyncon() -> None:
    package = _package("pysyncon")
    for seed in range(4):
        rng = np.random.default_rng(seed)
        shock, follows = np.cumsum(rng.normal(size=12)), rng.normal(1, 0.3, 21)
        z = pd.DataFrame(rng.normal(size=21) + np.outer(shock, follows) + rng.normal(size=(12, 21)) * 0.3)
        donors, target = z.iloc[:, 1:], z.iloc[:, 0]

        def error(w: Any, donors: Any = donors, target: Any = target) -> float:
            return float(((target.to_numpy() - donors.to_numpy() @ np.asarray(w)) ** 2).mean())

        # Every earlier outcome with the same importance: one problem, with one best error. The package
        # divides each row by its spread first; the weights passed here undo that.
        theirs = package.Synth()
        theirs.fit(X0=donors, X1=target, Z0=donors, Z1=target,
                   custom_V=z.var(axis=1).to_numpy())
        ours = simplex_weights(donors.to_numpy(), target.to_numpy())
        assert error(ours) == pytest.approx(error(theirs.W), rel=1e-3), seed
        assert ours == pytest.approx(np.asarray(theirs.W), abs=0.01), seed
        # Characteristics whose importance is searched for: at least as good a fit of the outcome.
        x = pd.DataFrame(np.vstack([follows + rng.normal(0, 0.1, 21), z.iloc[[0, 6, 11]].to_numpy()]))
        theirs = package.Synth()
        theirs.fit(X0=x.iloc[:, 1:], X1=x.iloc[:, 0], Z0=donors, Z1=target, optim_initial="equal")
        pool = np.arange(1, 21)
        found = best_match(x.to_numpy(), z.to_numpy(), 0, pool).weights(z.to_numpy(), 0, pool)
        assert error(found) <= error(theirs.W) * 1.05, seed


def test_reference_packages_are_not_in_what_is_installed_or_shipped() -> None:
    for name in ("requirements.lock", "requirements-runtime.lock", "pyproject.toml"):
        text = (REPO / name).read_text(encoding="utf-8").lower()
        assert not [p for p in NAMES if re.search(rf"^\W*{p}\b", text, re.MULTILINE)], name
    assert "oracle" not in (REPO / "Dockerfile").read_text(encoding="utf-8")
