"""Command line of PoliSight.

Every command that reads a data directory prints aggregates only: counts,
shapes, pass or fail. No row, name or free text is ever printed.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from polisight import __version__
from polisight.core.pack import PackError, load_pack
from polisight.core.registry import library_versions
from polisight.prep.ingest import SourceError
from polisight.prep.linkage import LinkageError
from polisight.prep.pipeline import PipelineError, prepare
from polisight.prep.privacy import VaultError
from polisight.replicate import format_table, mask, replication_rows
from polisight.synth import generate as generate_synthetic
from polisight.synth import generators


def _versions() -> str:
    libraries = "  ".join(f"{name} {version}" for name, version in library_versions().items())
    return f"polisight {__version__}  python {sys.version.split()[0]}  {libraries}"


def _cmd_synth(args: argparse.Namespace) -> int:
    study = generate_synthetic(args.pack, Path(args.out), n_units=args.units, seed=args.seed)
    print(f"synthetic study `{args.pack}` written: {len(study.files)} workbooks, "
          f"{len(study.truth)} units, seed {args.seed}")
    return 0


def _cmd_prepare(args: argparse.Namespace) -> int:
    pack = load_pack(args.pack)
    result = prepare(pack, Path(args.data), Path(args.out), Path(args.vault), mode=args.mode,
                     seed=args.seed, overwrite=args.overwrite)
    summary = result.summary
    print(f"run {summary['run_id']}  pack {pack.id} {pack.version}  mode {summary['mode']}")
    print(f"units: {summary['units']}   study table columns: {summary['study_table_columns']}")
    for name, shape in summary["spaces"].items():
        print(f"space `{name}`: {shape[0]} x {shape[1]}")
    print(f"cells set to the neutral value: {summary['neutralised_cells']}")
    print(f"documents in the corpus: {summary['documents']}")
    print(f"records sent to the manual review queue: {mask(summary['review_queue'], pack.privacy.min_cell)}")
    print(f"journal entries: {summary['journal_entries']}   audit checkpoints: "
          f"{summary['audit_checkpoints']}")
    if args.audit:
        print("audit checkpoints")
        for name, value in result.journal.checkpoints.items():
            print(f"  {name}: {mask(value, pack.privacy.min_cell)}")
    return 0


def _cmd_replicate(args: argparse.Namespace) -> int:
    pack = load_pack(args.pack)
    rows = replication_rows(pack, Path(args.data))
    print(format_table(rows, pack.privacy.min_cell))
    print(_versions())
    return 0 if all(r.status != "FAIL" for r in rows) else 1


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="polisight", description=__doc__)
    parser.add_argument("--version", action="version", version=_versions())
    commands = parser.add_subparsers(dest="command", required=True)

    synth = commands.add_parser("synth", help="write a synthetic dataset for a shipped study pack")
    synth.add_argument("--pack", choices=sorted(generators()), required=True)
    synth.add_argument("--out", required=True, help="directory to write the synthetic files to")
    synth.add_argument("--units", type=int, default=1138)
    synth.add_argument("--seed", type=int, default=42)
    synth.set_defaults(run=_cmd_synth)

    prep = commands.add_parser("prepare", help="prepare the data of a study (chapter 5)")
    prep.add_argument("--pack", required=True, help="study pack directory")
    prep.add_argument("--data", required=True, help="directory of the source files (read-only)")
    prep.add_argument("--out", required=True, help="run directory to create")
    prep.add_argument("--vault", required=True,
                      help="vault directory (key and encrypted correspondence table), kept apart")
    prep.add_argument("--mode", choices=("product", "replication"), default="product")
    prep.add_argument("--seed", type=int, default=None)
    prep.add_argument("--overwrite", action="store_true")
    prep.add_argument("--audit", action="store_true", help="also print the audit checkpoints")
    prep.set_defaults(run=_cmd_prepare)

    rep = commands.add_parser(
        "replicate", help="compare published values with those obtained on the data (aggregates only)"
    )
    rep.add_argument("--pack", required=True)
    rep.add_argument("--data", required=True)
    rep.set_defaults(run=_cmd_replicate)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return int(args.run(args))
    except (PackError, PipelineError, SourceError, LinkageError, VaultError) as exc:
        # Messages of these errors never contain values taken from a data row.
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
