"""Record linkage (§5.2.3).

Links are applied in the order of the pack: exact key first, normalised name
next. What does not match on a normalised name goes to a manual review queue.
A missing key never matches anything.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import pandas as pd

from polisight.core.pack import LinkSpec
from polisight.prep.ops import Context


class LinkageError(ValueError):
    """A link violates its declared cardinality."""


@dataclass
class LinkResult:
    link_id: str
    matched: int
    residual_right_keys: list[str] = field(default_factory=list)


def apply_link(
    left: pd.DataFrame, right: pd.DataFrame, link: LinkSpec, ctx: Context,
    decided: dict[str, str] | None = None,
) -> tuple[pd.DataFrame, LinkResult]:
    """Enrich the population table from one source. Rows of `left` are never added or removed.

    `decided` gives, for keys of the right source that matched nothing, the key of the population that a
    person recognised. An empty one means that the person looked and found no unit.
    """
    rows = len(left)
    right = right[right[link.right_key].notna()]
    decided = decided or {}
    if decided:
        known = {k: v for k, v in decided.items() if v}
        right = right.assign(**{link.right_key: right[link.right_key].map(lambda key: known.get(key, key))})
        ctx.log("link", "review", f"link {link.id}: keys decided by a person", decided=len(decided),
                attached=int(sum(bool(v) for v in decided.values())))
    duplicated = int(right.duplicated(link.right_key).sum())
    if duplicated and link.on_multiple_right == "error":
        raise LinkageError(f"link `{link.id}`: {duplicated} duplicated keys in the right source")
    right = right.drop_duplicates(link.right_key, keep="first").set_index(link.right_key)

    left_keys = left[link.left_key]
    key_matched = left_keys.notna() & left_keys.isin(right.index)
    for column in link.take:
        if column in left.columns:
            raise LinkageError(f"link `{link.id}`: column `{column}` already exists")
        left[column] = left_keys.map(right[column])
    if link.matched_when is not None:
        matched = left[link.matched_when].notna()
    else:
        matched = key_matched
    if link.indicator is not None:
        present = left[link.indicator.requires].notna() if link.indicator.requires else key_matched
        left[link.indicator.name] = present.astype(int)
    if len(left) != rows:
        raise LinkageError(f"link `{link.id}` changed the number of rows")

    residual = sorted(set(right.index) - set(left_keys.dropna()) - set(decided))
    ctx.journal.audit(f"link.{link.id}.matched", int(matched.sum()))
    ctx.journal.log(
        "link",
        link.right,
        link.method,
        f"link {link.id}: population enriched from {link.right}",
        counts={
            "population_rows": rows,
            "matched": int(matched.sum()),
            "key_matched": int(key_matched.sum()),
            "left_keys_missing": int(left_keys.isna().sum()),
            "right_keys": len(right),
            "right_duplicated_keys_first_kept": duplicated,
            "right_unmatched": len(residual),
            "sent_to_review_queue": len(residual) if link.residual_review else 0,
        },
        params={"type": link.type, "method": link.method},
    )
    result = LinkResult(link.id, int(matched.sum()), residual if link.residual_review else [])
    return left, result
