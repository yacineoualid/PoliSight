"""Reading a declared comparison pool: units that did not enter the policy.

The pool is read in memory from the data directory and never written: only aggregates
computed from it leave the process (docs/SPEC.md, M7-6).
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from polisight.core.journal import Journal
from polisight.core.pack import Pack
from polisight.prep.ingest import SourceError, Workbooks, read_source
from polisight.prep.ops import Context, apply_operations, validate_operations


def read_comparison(pack: Pack, data_dir: Path | None) -> tuple[pd.DataFrame | None, str]:
    """The pool, or None with the reason: `not_declared`, `no_data_dir`, `file_missing`."""
    spec = pack.counterfactual.comparison
    if spec is None:
        return None, "not_declared"
    if data_dir is None:
        return None, "no_data_dir"
    validate_operations(spec.source.transforms)
    ctx = Context(pack=pack, journal=Journal(), mode="product", source="comparison")
    books = Workbooks()
    try:
        table = read_source(spec.source, data_dir, books, ctx)
    except SourceError:
        return None, "file_missing"
    finally:
        books.close()
    return apply_operations(table, spec.source.transforms, ctx).reset_index(drop=True), ""
