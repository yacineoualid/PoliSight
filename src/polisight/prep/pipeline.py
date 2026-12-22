"""Preparation pipeline: from source files to analysis spaces (chapter 5 of the thesis).

Stages: audit and restructuring, cleaning, mapping, consistency checks, linkage,
derived variables, minimisation and pseudonymisation, encoding, spaces.

Two modes. `product` is the default. `replication` reproduces the behaviour of
the original scripts, quirks included, so that published values can be checked
(docs/SPEC.md, sections 6 and 7).
"""

from __future__ import annotations

import json
import shutil
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pandas as pd

from polisight.core.journal import Journal
from polisight.core.pack import Pack
from polisight.core.registry import build_registry, sha256_files, write_registry
from polisight.prep.datasets import corpus_inputs, prepare_datasets
from polisight.prep.encode import encode, robust_scale
from polisight.prep.ingest import Workbooks, find_source_file, read_source
from polisight.prep.linkage import apply_link
from polisight.prep.ops import Context, Mode, apply_operations, validate_operations
from polisight.prep.privacy import Vault, study_identifiers
from polisight.prep.review import decisions_digest, write_decisions
from polisight.prep.selection import attrition_report
from polisight.prep.text import strip_contact_details

ID = "study_id"


class PipelineError(RuntimeError):
    pass


@dataclass
class PrepareResult:
    run_id: str
    mode: str
    journal: Journal
    study_table: pd.DataFrame
    spaces: dict[str, pd.DataFrame]
    corpus: pd.DataFrame | None
    dictionary: pd.DataFrame
    summary: dict[str, Any] = field(default_factory=dict)


def validate_pack_operations(pack: Pack) -> None:
    for spec in pack.sources.values():
        validate_operations(spec.transforms)
    validate_operations(pack.features)


def _prepare_out_dir(out_dir: Path, overwrite: bool) -> None:
    if out_dir.exists() and any(out_dir.iterdir()):
        if not overwrite:
            raise PipelineError("the output directory is not empty (use --overwrite to replace it)")
        if not (out_dir / "registry.json").exists():
            raise PipelineError("refusing to overwrite a directory that is not a PoliSight run")
        shutil.rmtree(out_dir)
    (out_dir / "store").mkdir(parents=True, exist_ok=True)
    (out_dir / "results").mkdir(exist_ok=True)
    (out_dir / "mappings").mkdir(exist_ok=True)


def _dictionary(pack: Pack, table: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for entry in pack.dictionary:
        observed = table[entry.variable].notna() if entry.variable in table.columns else None
        rows.append({
            "variable": entry.variable,
            "block": entry.block,
            "source": entry.source,
            "transformation": entry.transformation,
            "coverage_pct": round(float(observed.mean() * 100)) if observed is not None else None,
            "note": entry.note,
        })
    return pd.DataFrame(rows)


def prepare(
    pack: Pack,
    data_dir: Path,
    out_dir: Path,
    vault_dir: Path | None,
    *,
    mode: Mode = "product",
    seed: int | None = None,
    overwrite: bool = False,
    decisions: dict[str, dict[str, str]] | None = None,
) -> PrepareResult:
    """Run the preparation and write the run directory. Returns aggregates and tables.

    `decisions` holds, by link, what a person decided on the names that matched nothing (`prep/review.py`).
    They are part of the input: another decision gives another run.
    """
    if mode == "replication" and pack.replication is None:
        raise PipelineError("this pack has no replication section")
    seed = pack.seed if seed is None else seed
    validate_pack_operations(pack)
    data_dir, out_dir = data_dir.resolve(), out_dir.resolve()
    if not data_dir.is_dir():
        raise PipelineError("the data directory does not exist")
    if not pack.has_registry:
        if mode != "product":
            raise PipelineError("replication mode needs a unit registry")
        return _prepare_without_registry(pack, data_dir, out_dir, vault_dir, seed, overwrite)
    if vault_dir is None:
        raise PipelineError("a study with a unit registry needs a vault directory")
    vault = Vault(vault_dir, out_dir)
    _prepare_out_dir(out_dir, overwrite)

    journal = Journal()
    ctx = Context(pack=pack, journal=journal, mode=mode)
    books = Workbooks()
    tables: dict[str, pd.DataFrame] = {}
    source_files: set[Path] = set()
    try:
        for source_id, spec in pack.sources.items():
            ctx.source = source_id
            source_files.add(find_source_file(spec, data_dir))
            table = read_source(spec, data_dir, books, ctx)
            if pack.corpus is not None and mode == "product":
                # Replication mode keeps the text as the original script read it (quirk T3).
                for name, column in spec.columns.items():
                    if column.role == "free_text":
                        cleaned = [strip_contact_details(v, pack.corpus.strip) for v in table[name]]
                        table[name] = [c[0] for c in cleaned]
                        ctx.log("clean", "strip_contact_details",
                                f"{name}: contact details removed from free text",
                                removed=sum(c[1] for c in cleaned))
            tables[source_id] = apply_operations(table, spec.transforms, ctx)
    finally:
        books.close()

    # Linkage, in the order of the pack.
    population = tables[pack.population].copy()
    n_units = len(population)
    review_rows: list[dict[str, str]] = []
    link_keys: list[pd.DataFrame] = []
    decisions = decisions or {}
    for link in pack.linkage:
        population, result = apply_link(population, tables[link.right], link, ctx, decisions.get(link.id))
        review_rows += [{"link": link.id, "right_key": key} for key in result.residual_right_keys]
        # The names among which a person may recognise one, or correct what was decided in an earlier run.
        if result.residual_right_keys or decisions.get(link.id):
            link_keys.append(pd.DataFrame({"link": link.id, "left_key": sorted(
                set(population[link.left_key].dropna()) - set(tables[link.right][link.right_key]))}))

    ctx.source = "study"
    population = apply_operations(population, pack.features, ctx)
    if len(population) != n_units:
        raise PipelineError("derived variables changed the number of units")

    # Minimisation and pseudonymisation.
    legacy = mode == "replication"
    id_seed = seed if legacy else vault.identifier_seed(pack.id)
    spec_id = pack.privacy.pseudonym
    population[ID] = study_identifiers(n_units, spec_id.prefix, spec_id.width, id_seed, legacy)
    vault.write_table("correspondence", population[[ID, *pack.privacy.correspondence]])
    vault.write_table("review_queue", pd.DataFrame(review_rows, columns=["link", "right_key"]))
    if link_keys:
        vault.write_table("link_keys", pd.concat(link_keys, ignore_index=True))
    if decisions:
        write_decisions(vault, decisions)
    missing = [c for c in pack.study_table.keep if c not in population.columns]
    if missing:
        raise PipelineError(f"study table columns not produced by the pack: {missing}")
    columns_before = population.shape[1]
    study = population[[ID, *pack.study_table.keep]].rename(columns=pack.study_table.rename)
    journal.log(
        "privacy", "study", "whitelist",
        "study table reduced to the whitelist; direct identifiers moved to the encrypted vault",
        counts={"columns_before": columns_before, "columns_after": int(study.shape[1]),
                "units": n_units, "review_queue": len(review_rows)},
        params={"identifiers": "seeded permutation (replication)" if legacy else "vault secret"},
    )

    # Encoding and spaces.
    indexed = study.set_index(ID)
    encoded = encode(indexed, pack.representation)
    journal.log(
        "encode", "study", pack.representation.encoder,
        "matrix built; missing cells set to the neutral value, availability carried by indicators",
        counts={"rows": int(encoded.matrix.shape[0]), "columns": int(encoded.matrix.shape[1]),
                "neutralised_cells": encoded.neutralised_cells},
    )
    spaces: dict[str, pd.DataFrame] = {}
    scaling = dict(encoded.scaling)
    for name, space in pack.spaces.items():
        keep_anyway = (
            pack.replication.keep_in_space.get(name, []) if legacy and pack.replication else []
        )
        excluded = [c for c in space.exclude if c not in keep_anyway]
        matrix = encoded.matrix.drop(columns=excluded)
        if space.filter is not None:
            rows = indexed.index[indexed[space.filter.column] == space.filter.equals]
            matrix = matrix.loc[rows].copy()
        neutralised = 0
        for variable in space.add_robust:
            scaled, scaling[f"{name}:{variable}"] = robust_scale(
                indexed.loc[matrix.index, variable].astype(float)
            )
            neutralised += int(scaled.isna().sum())
            matrix[f"{variable}_r"] = scaled.fillna(0.0)
        spaces[name] = matrix
        journal.log(
            "space", "study", "space", f"space `{name}` built",
            counts={"rows": int(matrix.shape[0]), "columns": int(matrix.shape[1]),
                    "excluded_columns": len(excluded),
                    "neutralised_cells_in_added_variables": neutralised},
        )

    corpus = None
    if pack.corpus is not None:
        corpus = study[[ID, *pack.corpus.keep, pack.corpus.text]].dropna(subset=[pack.corpus.text])
        journal.log("text", "study", "corpus", "corpus of free-text documents built",
                    counts={"documents": len(corpus), "units_without_text": n_units - len(corpus)})

    dictionary = _dictionary(pack, study)
    attrition = attrition_report(study, pack)
    journal.log("audit", "study", "attrition",
                "matched and unmatched units of each link compared on profile variables",
                counts={"rows": len(attrition)})

    # Datasets declared beside the registry (version 2 packs only).
    datasets: dict[str, Any] = {}
    if any(not spec.registry for spec in pack.datasets.values()):
        datasets = prepare_datasets(pack, tables, data_dir, out_dir, ctx, vault)
        for dataset in pack.datasets.values():
            source_files.update(corpus_inputs(dataset, data_dir))

    # Writing.
    registry = build_registry(
        pack_id=pack.id, pack_version=pack.version, pack_hash=pack.content_hash,
        data_hash=decisions_digest(sha256_files(sorted(source_files), data_dir), decisions), mode=mode,
        seed=seed,
    )
    write_registry(registry, out_dir)
    journal.write(out_dir)
    dictionary.to_csv(out_dir / "dictionary.csv", index=False)
    for path in sorted(p for p in pack.root.rglob("*.yaml") if p.parent != pack.root):
        target = out_dir / "mappings" / path.relative_to(pack.root)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(path, target)
    study.to_csv(out_dir / "store" / "study_table.csv", index=False)
    for name, matrix in spaces.items():
        matrix.to_csv(out_dir / "store" / f"space_{name}.csv")
    if corpus is not None:
        corpus.to_csv(out_dir / "store" / "corpus.csv", index=False)
    (out_dir / "store" / "scaling.json").write_text(
        json.dumps(scaling, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    attrition.to_csv(out_dir / "results" / "attrition.csv", index=False)

    summary: dict[str, Any] = {
        "run_id": registry["run_id"],
        "mode": mode,
        "units": n_units,
        "study_table_columns": int(study.shape[1]),
        "neutralised_cells": encoded.neutralised_cells,
        "spaces": {name: list(matrix.shape) for name, matrix in spaces.items()},
        "documents": len(corpus) if corpus is not None else 0,
        "review_queue": len(review_rows),
        "journal_entries": len(journal.entries),
        "audit_checkpoints": len(journal.checkpoints),
    }
    if datasets:
        summary["datasets"] = datasets
    return PrepareResult(registry["run_id"], mode, journal, study, spaces, corpus, dictionary,
                         summary)


def _prepare_without_registry(pack: Pack, data_dir: Path, out_dir: Path, vault_dir: Path | None,
                              seed: int, overwrite: bool) -> PrepareResult:
    """Preparation of a study that has no list of units: declared datasets only.

    No unit is read, so there is no vault, no pseudonym and no study table.
    """
    _prepare_out_dir(out_dir, overwrite)
    journal = Journal()
    ctx = Context(pack=pack, journal=journal, mode="product")
    books = Workbooks()
    tables: dict[str, pd.DataFrame] = {}
    source_files: set[Path] = set()
    try:
        for source_id, spec in pack.sources.items():
            ctx.source = source_id
            source_files.add(find_source_file(spec, data_dir))
            tables[source_id] = apply_operations(read_source(spec, data_dir, books, ctx),
                                                 spec.transforms, ctx)
    finally:
        books.close()
    vault = Vault(vault_dir, out_dir) if vault_dir is not None else None
    datasets = prepare_datasets(pack, tables, data_dir, out_dir, ctx, vault)
    for dataset in pack.datasets.values():
        source_files.update(corpus_inputs(dataset, data_dir))
    registry = build_registry(
        pack_id=pack.id, pack_version=pack.version, pack_hash=pack.content_hash,
        data_hash=sha256_files(sorted(source_files), data_dir), mode="product", seed=seed,
    )
    write_registry(registry, out_dir)
    journal.write(out_dir)
    summary: dict[str, Any] = {
        "run_id": registry["run_id"], "mode": "product", "units": 0, "study_table_columns": 0,
        "neutralised_cells": 0, "spaces": {}, "documents": 0, "review_queue": 0,
        "journal_entries": len(journal.entries), "audit_checkpoints": len(journal.checkpoints),
        "datasets": datasets,
    }
    return PrepareResult(registry["run_id"], "product", journal, pd.DataFrame(), {}, None,
                         pd.DataFrame(), summary)
