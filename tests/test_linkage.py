"""Record linkage (SPEC row DP-8)."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from polisight.core.pack import LinkSpec, Pack
from polisight.prep.linkage import LinkageError, apply_link
from polisight.prep.ops import Context


def link(**kw: object) -> LinkSpec:
    base: dict[str, object] = {"id": "l", "right": "b3", "method": "normalised_name",
                               "left_key": "k", "right_key": "k"}
    return LinkSpec.model_validate(base | kw)


def test_null_keys_never_match(ctx: Context) -> None:
    left = pd.DataFrame({"k": ["a", np.nan, "c"]})
    right = pd.DataFrame({"k": ["a", np.nan], "v": [1.0, 99.0]})
    out, result = apply_link(left, right, link(take=["v"], indicator={"name": "has"}), ctx)
    assert out["v"].tolist()[0] == 1.0 and out["v"][1:].isna().all()
    assert out["has"].tolist() == [1, 0, 0]
    assert result.matched == 1


def test_linkage_cardinality(ctx: Context) -> None:
    left = pd.DataFrame({"k": ["a", "b"]})
    right = pd.DataFrame({"k": ["a", "a", "b"], "v": [1.0, 2.0, 3.0]})
    out, _ = apply_link(left.copy(), right, link(take=["v"]), ctx)
    assert len(out) == 2  # the population never gains rows
    assert out["v"].tolist() == [1.0, 3.0]  # first participation kept
    assert ctx.journal.entries[-1].counts["right_duplicated_keys_first_kept"] == 1
    with pytest.raises(LinkageError):
        apply_link(left.copy(), right, link(take=["v"], on_multiple_right="error"), ctx)


def test_residual_goes_to_review_queue(ctx: Context) -> None:
    left = pd.DataFrame({"k": ["a"]})
    right = pd.DataFrame({"k": ["a", "zz"], "v": [1.0, 2.0]})
    _, result = apply_link(left, right, link(take=["v"], residual_review=True), ctx)
    assert result.residual_right_keys == ["zz"]
    assert ctx.journal.entries[-1].counts["sent_to_review_queue"] == 1


def test_linkage_order(pack: Pack, product_run: object) -> None:
    """Exact key first, normalised names next, as declared in the pack."""
    methods = [link.method for link in pack.linkage]
    assert methods[0] == "exact_key"
    assert set(methods[1:]) == {"normalised_name"}
    journal = product_run.result.journal  # type: ignore[attr-defined]
    done = [e.message.split(":")[0] for e in journal.entries if e.step == "link" and
            e.message.startswith("link ")]
    assert done == [f"link {link.id}" for link in pack.linkage]
