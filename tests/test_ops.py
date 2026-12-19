"""Cleaning and derivation operations (SPEC rows DP-3 to DP-7, DP-11)."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from polisight.prep.ops import Context, apply_operations, normalise_name, operation_names


def run(df: pd.DataFrame, ctx: Context, **step: object) -> pd.DataFrame:
    return apply_operations(df, [dict(step)], ctx)


def test_coded_values_normalised(ctx: Context) -> None:
    df = pd.DataFrame({"w": ["16\tAlger", " oran ", "Algiers", "19  Sétif", None]})
    out = run(df, ctx, op="normalise_label", column="w", to="label", strip_leading_digits=True,
              aliases={"ALGIERS": "ALGER"}, count_pattern="\t")
    assert out["label"].tolist()[:4] == ["ALGER", "ORAN", "ALGER", "SETIF"]
    assert pd.isna(out["label"][4])
    assert ctx.journal.checkpoints["t.w.pattern_count"] == 1


def test_gender_spellings_recoded(ctx: Context) -> None:
    rules = [
        {"value": "mixte", "any_contains": ["mixte", "/"], "all_contain": ["homme", "femme"]},
        {"value": "femme", "startswith": "femme"},
        {"value": "homme", "startswith": "homme"},
    ]
    df = pd.DataFrame({"g": ["Homme", "HOMME ", "femme", "Homme et Femme", "Mixte", "autre", None]})
    out = run(df, ctx, op="recode_rules", column="g", to="genre", rules=rules)
    assert out["genre"].tolist()[:5] == ["homme", "homme", "femme", "mixte", "mixte"]
    assert out["genre"][5:].isna().all()


def test_mapping_versioned_and_unmapped_reported(ctx: Context) -> None:
    df = pd.DataFrame({"w": ["ALGER", "ORAN", "NOWHERE", None]})
    out = run(df, ctx, op="map_values", column="w", to="region", table="mappings/regions.yaml",
              default="Sud")
    assert out["region"].tolist()[:3] == ["Alger", "Nord-Ouest", "Sud"]
    assert pd.isna(out["region"][3])  # a missing value is not given the default
    entry = ctx.journal.entries[-1]
    assert entry.counts["unmapped"] == 1
    assert "version 1.0" in entry.message


def test_shifted_columns_flagged(ctx: Context) -> None:
    df = pd.DataFrame({"stage": ["Produit prêt", "Prototype prét", "www.example.dz", None, " SARL"]})
    out = run(df, ctx, op="closed_list", column="stage", to="ord",
              list="reference_lists/stage.yaml", flag="shifted")
    assert out["ord"].tolist()[:2] == [4.0, 3.0]
    assert out["ord"][2:].isna().all()
    assert out["shifted"].tolist() == [False, False, True, False, True]
    assert ctx.journal.checkpoints["t.stage.out_of_list"] == 2


def test_validity_bounds(ctx: Context) -> None:
    df = pd.DataFrame({"age": [0.0, 8.0, 9.0, -1.0, np.nan]})
    out = run(df, ctx, op="bounds", column="age", min=0, max=8)
    assert out["age"].tolist()[:2] == [0.0, 8.0]
    assert out["age"][2:].isna().all()  # set to missing, never clipped
    assert ctx.journal.checkpoints["t.age.out_of_bounds"] == 2


def test_duplicate_keys_flagged(ctx: Context) -> None:
    df = pd.DataFrame({"k": [1, 2, 1, None, None]})
    out = run(df, ctx, op="flag_duplicates", key="k", flag="dup")
    assert len(out) == 5  # nothing is removed
    assert out["dup"].tolist() == [False, False, True, False, False]


def test_ambiguous_zeros_never_imputed(ctx: Context) -> None:
    df = pd.DataFrame({"new": [200.0, 0.0, 50.0, np.nan, 0.0], "old": [100.0, 100.0, 0.0, 10.0, 0.0]})
    out = run(df, ctx, op="relative_change", new="new", old="old", to="growth", checkpoint=True)
    assert out["growth"][0] == pytest.approx(1.0)
    assert out["growth"][1:].isna().all()
    assert out[["new", "old"]].equals(df[["new", "old"]])  # zeros stay zeros
    assert ctx.journal.checkpoints["t.growth.computable"] == 1


def test_name_normalisation() -> None:
    tokens = ["SARL", "EURL"]
    assert normalise_name("  Sarl Novéa-Tech ", tokens) == "NOVEATECH"
    assert normalise_name("NOVEA TECH", tokens) == "NOVEATECH"
    assert pd.isna(normalise_name("SARL", tokens))
    assert pd.isna(normalise_name(None, tokens))


def test_canonical_key_modes(ctx: Context) -> None:
    df = pd.DataFrame({"k": [12.0, np.nan, 7.5]})
    product = run(df.copy(), ctx, op="canonical_key", column="k", to="key")
    assert product["key"].tolist()[0] == "12" and pd.isna(product["key"][1])
    ctx.mode = "replication"
    legacy = run(df.copy(), ctx, op="canonical_key", column="k", to="key")
    assert legacy["key"].tolist()[0] == "12.0" and pd.isna(legacy["key"][1])


def test_deduplicate_keeps_last_year_and_is_stable(ctx: Context) -> None:
    df = pd.DataFrame({"k": ["a", "a", "b", "b", "b"], "year": [2022, 2023, np.nan, np.nan, np.nan],
                       "v": [1, 2, 3, 4, 5]})
    out = run(df, ctx, op="deduplicate", key="k", order_by="year")
    assert dict(zip(out["k"], out["v"], strict=True)) == {"a": 2, "b": 5}
    assert ctx.journal.checkpoints["t.deduplicated"] == 3


def test_unknown_operation_rejected(ctx: Context) -> None:
    with pytest.raises(ValueError, match="unknown operation"):
        run(pd.DataFrame({"a": [1]}), ctx, op="run_python", code="1")
    assert "run_python" not in operation_names()


def test_operation_parameters_are_closed(ctx: Context) -> None:
    with pytest.raises(ValueError):
        run(pd.DataFrame({"a": [1]}), ctx, op="copy", column="a", to="b", extra=1)
