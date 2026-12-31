"""Command line of PoliSight.

Every command that reads a data directory prints aggregates only: counts,
shapes, pass or fail. No row, name or free text is ever printed.
"""

from __future__ import annotations

import argparse
import getpass
import json
import os
import sys
from pathlib import Path
from typing import Any

from polisight import __version__
from polisight.advisor.advise import write_advice
from polisight.analysis.pipeline import AnalysisError, analyse
from polisight.cli_texts import add_text_commands
from polisight.core.migrate import upgrade_pack
from polisight.core.pack import PackError, load_pack
from polisight.core.registry import library_versions
from polisight.disclosure.export import DisclosureError
from polisight.disclosure.scan import scan_exports
from polisight.evaluation.answers import answers_of
from polisight.evaluation.matrix import unanswerable, without_method
from polisight.evaluation.plan import (
    PlanError,
    check_plan,
    diff_plans,
    draft_plan,
    load_plan,
    lock_plan,
    pack_entries,
    read_lock,
    run_lock,
    write_lock,
)
from polisight.library.extract import DocumentError
from polisight.llm.assist import explain_advice, extract_intake
from polisight.llm.client import Client, LLMConfig, LLMError
from polisight.llm.doctor import diagnose
from polisight.llm.egress import EgressError
from polisight.llm.eval import EvalError, evaluate, load_yaml
from polisight.llm.eval import format_table as format_eval_table
from polisight.llm.eval_texts import evaluate_texts
from polisight.llm.evidence import EvidenceError
from polisight.llm.generate import DraftError, draft_tasks, load_drafts, review
from polisight.llm.readings import draft_readings
from polisight.llm.schema import TASKS
from polisight.methods.context import MethodError
from polisight.methods.registry import RegistryError, applicable, load_registry
from polisight.methods.runner import run_methods
from polisight.prep.datasets import DatasetError
from polisight.prep.ingest import SourceError
from polisight.prep.linkage import LinkageError
from polisight.prep.pipeline import PipelineError, prepare
from polisight.prep.privacy import VaultError
from polisight.qualitative.corpus import QualitativeError
from polisight.replicate import format_table, mask, replication_rows
from polisight.reports import FORMATS, ReportError, write_reports
from polisight.reports.strings import LANGUAGES
from polisight.shipped import packs_dir
from polisight.synth import demonstration_size, generators, registry_packs
from polisight.synth import generate as generate_synthetic
from polisight.validation.checklist import CHECKLIST
from polisight.validation.review import DECISIONS, ReviewError, record_review, reviewed_findings


def _versions() -> str:
    libraries = "  ".join(f"{name} {version}" for name, version in library_versions().items())
    return f"polisight {__version__}  python {sys.version.split()[0]}  {libraries}"


def _cmd_synth(args: argparse.Namespace) -> int:
    study = generate_synthetic(args.pack, Path(args.out), n_units=args.units, seed=args.seed)
    print(f"synthetic study `{args.pack}` written: {len(study.files)} files, "
          f"{len(study.truth)} units, seed {args.seed}")
    return 0


def _cmd_prepare(args: argparse.Namespace) -> int:
    pack = load_pack(args.pack)
    result = prepare(pack, Path(args.data), Path(args.out), Path(args.vault) if args.vault else None,
                     mode=args.mode, seed=args.seed, overwrite=args.overwrite)
    summary = result.summary
    print(f"run {summary['run_id']}  pack {pack.id} {pack.version}  mode {summary['mode']}")
    for name, item in summary.get("datasets", {}).items():
        if not item["prepared"]:
            print(f"dataset `{name}`: {item['shape']}, {item['files']} files located, not read at this stage")
            continue
        if item["shape"] == "document_corpus":
            print(f"dataset `{name}`: {item['documents']} documents in the evidence library, "
                  f"{item['passages']} passages, pages without a text layer {item['unread_pages']}")
            continue
        if item["shape"] == "qualitative_corpus":
            least = pack.privacy.min_cell
            print(f"dataset `{name}`: {mask(item['contributions'], least)} contributions, empty "
                  f"{mask(item['empty'], least)}, contact details removed "
                  f"{mask(item['contact_details_removed'], least)}, names removed "
                  f"{mask(item['names_removed'], least)}")
            continue
        # Places of a public aggregate are not units: their count is not a protected cell.
        public = item["disclosure"] == "public_aggregate"
        treated = item["treated_places"] if public else mask(item["treated_places"], pack.privacy.min_cell)
        entity = item.get("entity", "place")
        print(f"dataset `{name}`: {item['shape']}, {item['disclosure']}, {item['rows']} rows, "
              f"{item['places']} {entity}s, {item['periods']} periods "
              f"({item['first_period']} to {item['last_period']}), "
              f"missing periods {item['missing_periods']}, treated {entity}s {treated}")
    if not pack.has_registry:
        units = any(item.get("entity") == "unit" for item in summary.get("datasets", {}).values())
        print("no unit registry in this study: no study table"
              + ("; unit identifiers are pseudonymised, their correspondence is in the vault" if units
                 else ", no vault"))
        print(f"journal entries: {summary['journal_entries']}   audit checkpoints: "
              f"{summary['audit_checkpoints']}")
        return 0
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


def _cmd_analyse(args: argparse.Namespace) -> int:
    pack = load_pack(args.pack)
    summary = analyse(Path(args.run), pack, with_umap=args.umap).summary
    min_cell = pack.privacy.min_cell
    print(f"run {summary['run_id']}  mode {summary['mode']}  space `{summary['space']}`  "
          f"units {summary['units']}")
    print(f"retained k: {summary['k']}   mean silhouette: {summary['silhouette']}")
    for k, (mean, sd) in summary["stability"].items():
        print(f"  stability k={k}: ARI {mean:.3f} ± {sd:.3f}")
    print("segment sizes: " + ", ".join(mask(v, min_cell) for v in summary["segment_sizes"]))
    band = ", ".join(f"{rate}: {mask(v, min_cell)}" for rate, v in summary["sensitivity"].items())
    print(f"atypical cases (two of three detectors): {mask(summary['atypical_cases'], min_cell)}"
          f"   sensitivity {band}")
    for name, value in summary["extra_spaces"].items():
        print(f"atypical cases in space `{name}`: {mask(value, min_cell)}")
    if summary["topics"]:
        t = summary["topics"]
        print(f"topic model: {t['in_shares']} documents, {t['vocabulary']} terms")
    print("findings: " + ", ".join(f"{status} {count}" for status, count in
                                  sorted(summary["findings"].items()))
          + f"   limits: {summary['limits']}")
    return 0


def _cmd_methods(args: argparse.Namespace) -> int:
    registry = load_registry()
    pack = load_pack(args.pack) if args.pack else None
    for spec in registry.specs():
        line = (f"{spec.id}  {spec.version}  {spec.family}  provider {registry.provider(spec.id)}  "
                f"plan {'required' if spec.needs_locked_plan else 'not required'}")
        if pack is not None:
            usable, reason, datasets = applicable(spec, pack)
            line += f"  applicable: {'yes (' + ', '.join(datasets) + ')' if usable else 'no: ' + reason}"
        print(line)
        print(f"    answers: {', '.join(sorted(spec.answers))}")
    return 0


def _cmd_planned(args: argparse.Namespace) -> int:
    """Run the methods of one family that the locked plan holds."""
    lock = read_lock(Path(args.plan_lock)) if args.plan_lock else run_lock(Path(args.run))
    if lock is None:
        raise PlanError("the run holds no locked plan: pass it with --plan-lock")
    planned = {entry.method for entry in lock.plan.entries}
    args.method = [name for name in args.method if name in planned]
    if not args.method:
        raise PlanError(f"the locked plan holds no analysis for `{args.command}`")
    return _cmd_run(args)


def _cmd_run(args: argparse.Namespace) -> int:
    pack = load_pack(args.pack)
    lock = read_lock(Path(args.plan_lock)) if args.plan_lock else None
    records = run_methods(Path(args.run), pack, args.method, lock=lock, deviation_reason=args.deviation,
                          by=args.by, data_dir=Path(args.data) if args.data else None)
    for record in records:
        if record["status"] == "run":
            print(f"{record['id']} {record['version']}: run on {', '.join(record['datasets'])}; "
                  f"findings {record['findings']}; plan {record['plan']}")
        else:
            state = "waiting" if record["status"] == "waiting" else "not applicable"
            print(f"{record['id']} {record['version']}: {state} ({record['reason']})")
    path = Path(args.run) / "findings.json"
    if path.exists():
        # Statements hold aggregates, or the words of a policy document; never those of a person.
        for finding in json.loads(path.read_text(encoding="utf-8"))["findings"]:
            block = next((finding[k] for k in ("impact", "simulation", "cost", "document", "qualitative")
                          if finding.get(k)), None)
            if block and (finding.get("method") or {}).get("id") in args.method:
                print(f"{finding['id']}  {finding['status']}  {finding['statement']['text'][args.lang]}")
                for d in block.get("diagnostics", []):
                    note = " (notice)" if d["verdict"] == "fail" and d["on_fail"] == "warning" else ""
                    value = "" if d["value"] is None else f" = {d['value']:g}"
                    print(f"      {d['id']}{value}: {d['verdict'].replace('_', ' ')}{note}")
    matrix = Path(args.run) / "evaluation" / "matrix.json"
    if matrix.exists():
        doc = json.loads(matrix.read_text(encoding="utf-8"))
        print(f"evaluation matrix: {len(doc['rows'])} rows")
        print(f"questions that cannot be answered with the data declared: "
              f"{', '.join(doc['unanswerable']) or 'none'}")
        print(f"questions that no method available in this version answers: "
              f"{', '.join(doc['without_method']) or 'none'}")
    return 0


def _cmd_plan(args: argparse.Namespace) -> int:
    if args.plan_command == "draft":
        import yaml

        pack, out = load_pack(args.pack), Path(args.out)
        if out.exists():
            raise PlanError("the plan file exists already; it is not overwritten")
        entries = pack_entries(pack)
        check_plan(draft_plan(pack, entries), pack, load_registry())
        out.write_text(yaml.safe_dump({"entries": entries}, sort_keys=False, allow_unicode=True),
                       encoding="utf-8")
        print(f"draft plan written: {len(entries)} entries proposed by the pack; edit it, then lock it")
        return 0
    if args.plan_command == "lock":
        pack = load_pack(args.pack)
        plan = load_plan(Path(args.plan), pack)
        check_plan(plan, pack, load_registry())
        locked = lock_plan(plan, args.by)
        write_lock(locked, Path(args.out))
        print(f"plan locked: {len(plan.entries)} entries  hash {locked.lock.hash}  at {locked.lock.at}  "
              f"by {locked.lock.by}" + (f"  amends {plan.parent[:16]}" if plan.parent else ""))
        return 0
    if args.plan_command == "show":
        locked = read_lock(Path(args.lock))
        print(f"hash {locked.lock.hash}  locked at {locked.lock.at} by {locked.lock.by}  "
              f"pack {locked.plan.pack['id']} {locked.plan.pack['version']}")
        if locked.plan.parent:
            print(f"amends {locked.plan.parent}: {locked.plan.reason}")
        for entry in locked.plan.entries:
            print(f"  {entry.question}  {entry.method}  dataset {entry.dataset}  primary "
                  f"{entry.primary_outcome or '-'}  secondary {', '.join(entry.secondary_outcomes) or '-'}  "
                  f"subgroups {', '.join(entry.subgroups) or '-'}  alpha {entry.alpha}  {entry.multiplicity}")
        return 0
    old, new = read_lock(Path(args.old)), read_lock(Path(args.new))
    lines = diff_plans(old.plan, new.plan)
    print(f"{old.lock.hash[:16]} -> {new.lock.hash[:16]}: {len(lines)} differences")
    for line in lines:
        print(f"  {line}")
    return 0


def _cmd_intake(args: argparse.Namespace) -> int:
    pack = load_pack(args.pack)
    policy, evaluation = pack.policy, pack.evaluation
    print(f"pack {pack.id} {pack.version}  schema version of the file {pack.file_schema_version}")
    print(f"policy: kind {policy.kind}; assignment {policy.assignment.mechanism}; "
          f"start {policy.timing.start or 'undeclared'}; objectives {len(policy.objectives)}; "
          f"intended outcomes {len(policy.intended_outcomes)}; cost items "
          f"{len(policy.costs.items) if policy.costs else 0}; concurrent events "
          f"{len(policy.concurrent_events)}")
    missing = policy.undeclared()
    print(f"intake fields left undeclared: {', '.join(missing) or 'none'}")
    for name, dataset in pack.datasets.items():
        print(f"dataset `{name}`: {dataset.shape}, {dataset.disclosure}"
              + (", unit registry" if dataset.registry else "")
              + f"; roles {', '.join(sorted(dataset.roles)) or 'none'}")
    print(f"evaluation: {len(evaluation.theory_of_change.nodes)} nodes, {len(evaluation.indicators)} "
          f"indicators, {len(evaluation.questions)} questions")
    if evaluation.questions:
        from polisight.evaluation.matrix import build_matrix

        rows = build_matrix(pack, load_registry())
        print(f"questions that cannot be answered with the data declared: "
              f"{', '.join(unanswerable(rows)) or 'none'}")
        print(f"questions that no method available in this version answers: "
              f"{', '.join(without_method(rows)) or 'none'}")
    return 0


def _cmd_pack_upgrade(args: argparse.Namespace) -> int:
    import shutil

    import yaml

    source = Path(args.pack)
    source = source.parent if source.is_file() else source
    pack = load_pack(source)
    out = Path(args.out)
    if out.exists() and any(out.iterdir()):
        print("error: the output directory is not empty", file=sys.stderr)
        return 2
    shutil.copytree(source, out, dirs_exist_ok=True, ignore=shutil.ignore_patterns("__pycache__"))
    raw = yaml.safe_load((source / "pack.yaml").read_text(encoding="utf-8"))
    upgraded = upgrade_pack(raw)
    (out / "pack.yaml").write_text(yaml.safe_dump(upgraded, sort_keys=False, allow_unicode=True),
                                   encoding="utf-8")
    again = load_pack(out)
    print(f"pack {pack.id}: schema version {pack.file_schema_version} -> {again.file_schema_version}; "
          f"datasets {', '.join(again.datasets)}; the original directory is unchanged")
    print("the upgraded pack has another content hash: its runs are new runs")
    return 0


def _cmd_advise(args: argparse.Namespace) -> int:
    pack = load_pack(args.pack)
    run = Path(args.run)
    if not (run / "registry.json").exists():
        raise MethodError("not a prepared run directory")
    advice = write_advice(pack, run, Path(args.data) if args.data else None, methods=load_registry())
    lang = args.lang
    print(f"pack {pack.id} {pack.version}  advice written to evaluation/advice.json")
    if advice["intake_undeclared"]:
        print(f"intake fields left undeclared (read as unknown): {', '.join(advice['intake_undeclared'])}")
    for condition in (advice["readiness"] or {}).get("conditions", []):
        print(f"readiness  {condition['status'].replace('_', ' ')}  {condition['label'][lang]}: "
              f"{condition['detail'][lang]}")
    for entry in advice["designs"]:
        where = f" on `{entry['dataset']}`" if entry["dataset"] else ""
        pending = entry["verdict"] != "N" and not entry["method_registered"]
        print(f"{entry['verdict']}  {entry['design']}{where}  row {entry['row']}: {entry['reason'][lang]}"
              + ("  [method not yet available]" if pending else ""))
        if entry["verdict"] == "N" and entry["remedy"]:
            print(f"     would change it: {entry['remedy'][lang]}")
        for condition in entry["conditions"]:
            print(f"     {condition['row']}: {condition['text'][lang]}")
        mde = entry.get("minimum_detectable_effect")
        if mde and mde["in_standard_deviations"] is not None:
            units = mde["in_outcome_units"]
            print(f"     smallest detectable effect: {mde['in_standard_deviations']} standard deviations"
                  + (f" = {units} in the unit of the outcome" if units else "")
                  + f" (variance from: {mde['variance_from']}; {mde['note']})")
        elif mde:
            print(f"     smallest detectable effect: {mde['note']}")
    for question in advice["questions"]:
        if question["answerable"]:
            designs = ", ".join(f"{d['design']} ({d['verdict']})" for d in question["feasible"])
            print(f"question {question['question']} ({question['criterion']}): {designs}; "
                  f"preferred {question['preferred']}")
        else:
            print(f"question {question['question']} ({question['criterion']}): cannot be answered with the "
                  f"data declared")
            for blocked in question["not_feasible"]:
                extra = f" Would change it: {blocked['remedy'][lang]}" if blocked["remedy"] else ""
                print(f"     {blocked['design']} row {blocked['row']}: {blocked['reason'][lang]}{extra}")
    print(f"questions that cannot be answered with the data declared: "
          f"{', '.join(advice['unanswerable']) or 'none'}")
    print(advice["note"])
    return 0


def _cmd_replicate(args: argparse.Namespace) -> int:
    pack = load_pack(args.pack)
    rows = replication_rows(pack, Path(args.data), analysis=not args.preparation_only)
    print(format_table(rows, pack.privacy.min_cell))
    print(_versions())
    return 0 if all(r.status != "FAIL" for r in rows) else 1


def _cmd_report(args: argparse.Namespace) -> int:
    pack = load_pack(args.pack)
    run = Path(args.run)
    bundle = write_reports(run, pack, languages=args.lang, formats=args.format)
    merged = sum(item.report.merged_categories for item in bundle.tables.values())
    print(f"run {bundle.registry['run_id']}  minimum cell {bundle.min_cell}")
    print(f"tables exported: {len(bundle.tables)}   cells withheld: {bundle.withheld_cells}   "
          f"small categories merged: {merged}")
    print(f"findings exported: {len(bundle.findings)}")
    for name, digest in sorted(bundle.files.items()):
        if not name.startswith("tables/"):
            print(f"  {name}  sha256 {digest[:16]}")
    problems = scan_exports(run / "exports")
    print(f"disclosure scan of the exports: {'PASS' if not problems else 'FAIL'}"
          + (f" ({len(problems)} problems)" if problems else ""))
    for problem in problems[:20]:
        print(f"  {problem}")  # positions and column names only, never a value
    print(f"written to {run / 'exports'}")
    return 0 if not problems else 1


def _cmd_counterfactual(args: argparse.Namespace) -> int:
    print("this command was dissolved in two: `polisight advise` says what an impact evaluation needs and "
          "what the study has; `polisight plan` and `polisight run --method impact.matching | impact.did` "
          "estimate effects under a locked plan", file=sys.stderr)
    return 2


def _llm_config(args: argparse.Namespace) -> LLMConfig:
    return LLMConfig(base_url=args.base_url, model=args.model, seed=args.seed,
                     temperature=args.temperature, context_tokens=args.context_tokens,
                     timeout=args.timeout, deny_tags=tuple(args.deny_tag),
                     embedding_model=args.embedding_model)


def _cmd_llm_intake(args: argparse.Namespace) -> int:
    try:
        text = Path(args.text).read_text(encoding="utf-8")
    except OSError:
        print("error: the text file cannot be read", file=sys.stderr)
        return 2
    result = extract_intake(Client(_llm_config(args)), text, args.lang)
    # A policy text is not personal data: proposals are printed with the words that support them.
    print(f"proposals: {len(result['proposals'])}   rejected by the checks: {result['rejected']}"
          + (f"   ({result['reason']})" if result["reason"] else ""))
    for item in result["proposals"]:
        print(f"  {item['field']} = {item['value']}    supported by: \"{item['span']}\"")
    print("nothing is saved: each proposal is for the evaluator to confirm in the pack")
    return 0


def _cmd_llm_explain(args: argparse.Namespace) -> int:
    pack = load_pack(args.pack)
    advice = write_advice(pack, Path(args.run), Path(args.data) if args.data else None,
                          methods=load_registry())
    result = explain_advice(Client(_llm_config(args)), advice, args.lang)
    print(f"source: {'local model' if result['source'] == 'model' else 'text of the decision table'}"
          + (f"   (model answer not used: {'; '.join(result['problems'])})" if result["problems"] else ""))
    for paragraph in result["paragraphs"]:
        print(f"[{', '.join(paragraph['rows'])}] {paragraph['text']}")
    return 0


def _cmd_llm_doctor(args: argparse.Namespace) -> int:
    lines, ok = diagnose(_llm_config(args))
    print("\n".join(lines))
    print(f"model server usable by PoliSight: {'YES' if ok else 'NO'}")
    return 0 if ok else 1


def _progress(done: int, total: int) -> None:
    """Requests done, on the error stream: a light model takes minutes, and the table stays clean."""
    print(f"\r{done} of {total} requests", end="\n" if done == total else "", file=sys.stderr, flush=True)


def _cmd_llm_draft(args: argparse.Namespace) -> int:
    pack = load_pack(args.pack)
    generations = draft_tasks(Path(args.run), pack, Client(_llm_config(args)), args.task,
                              args.lang, include_candidates=args.include_candidates,
                              question=args.question, progress=_progress)
    if not generations:
        print("no evidence pack: no finding is validated. Text can be drafted for review before "
              "expert validation with --include-candidates.")
        return 0
    # Counts only: generated text is read in the review step, never printed here.
    print(f"{'task':<18} {'evidence':<18} {'outcome':<9} {'kept':>4} {'rejected':>8}")
    for g in generations:
        model = sum(d["source"] == "model" for d in g.drafts)
        print(f"{g.task:<18} {g.part:<18} {g.outcome:<9} {len(g.drafts):>4} {g.proposed - model:>8}")
    states = [d["review"]["state"] for d in load_drafts(Path(args.run))]
    print(f"drafts in the run: {len(states)}   awaiting review: {states.count('draft')}   "
          f"released: {sum(s in ('accepted', 'edited') for s in states)}")
    print(f"written to {Path(args.run) / 'llm'}; nothing is shown as a result before a reviewer accepts it")
    return 0


def _cmd_llm_readings(args: argparse.Namespace) -> int:
    """Draft the texts by question. Counts only: they are read in the review step, never printed here."""
    pack, run = load_pack(args.pack), Path(args.run)
    min_cell = int(json.loads((run / "exports" / "manifest.json").read_text(encoding="utf-8"))["min_cell"])
    done = draft_readings(run, pack, Client(_llm_config(args)), answers_of(pack, run)[0], min_cell, args.lang,
                          args.question, may_wait=args.include_candidates, progress=_progress)
    if not done:
        print("no question has an accepted result to write from; the reports hold PoliSight's own sentences")
        return 0
    print(f"{'question':<10} {'sentences':>9} {'refused':>8} {'sections kept':>14} {'seconds':>8}")
    for d in done:
        print(f"{d['question']:<10} {d['proposed']:>9} {d['refused_first']:>8} "
              f"{len(d['drafts']):>10} of 3 {d['seconds']:>8.0f}" + (f"  {d['error']}" if d["error"] else ""))
    print("a section that keeps no sentence is written by PoliSight; the others await a reviewer")
    return 0


def _cmd_review(args: argparse.Namespace) -> int:
    """List the findings that a run has released, or record a reviewer's decision on one."""
    run = Path(args.run)
    if args.finding:
        answers = dict(item.split("=", 1) for item in args.answer if "=" in item)
        record_review(run, args.finding, args.decision or "", args.reviewer, comment=args.comment,
                      checklist={k: {"answer": v} for k, v in answers.items()})
    for finding in reviewed_findings(run)["findings"]:
        print(f"{finding['id']}  {finding['kind']:<20} {finding['status']}")
    return 0


def _cmd_llm_review(args: argparse.Namespace) -> int:
    run = Path(args.run)
    if args.accept or args.reject:
        pack = load_pack(args.pack)
        for draft_id in args.accept:
            review(run, pack, draft_id, "accepted", args.reviewer)
        for draft_id in args.reject:
            review(run, pack, draft_id, "rejected", args.reviewer)
    for draft in load_drafts(run):
        print(f"{draft['id']}  {draft['kind']:<17} {draft['source']:<8} {draft['review']['state']}")
    return 0


def _cmd_llm_eval(args: argparse.Namespace) -> int:
    pack = load_pack(args.pack)
    gold_path = Path(args.gold)
    evidence_path = Path(args.evidence) if args.evidence else \
        gold_path.with_name(gold_path.name.replace(".gold.", ".evidence."))
    result = evaluate(Client(_llm_config(args)), pack, load_yaml(gold_path), load_yaml(evidence_path),
                      language=args.lang, progress=_progress)
    print(f"model {args.model}   language {args.lang}   seed {args.seed}   temperature {args.temperature}")
    print(format_eval_table(result))
    if args.out:
        out = Path(args.out)
        out.mkdir(parents=True, exist_ok=True)
        (out / "eval_texts.md").write_text(result.texts + "\n", encoding="utf-8")
        print(f"generated texts written to {out / 'eval_texts.md'}")
    if args.show_text:
        print(result.texts)
    print(_versions())
    return 0 if result.passed else 1


def _cmd_llm_eval_texts(args: argparse.Namespace) -> int:
    result = evaluate_texts(Client(_llm_config(args)), load_yaml(Path(args.gold)), _progress)
    print(f"model {args.model}   embedding model {args.embedding_model or 'none'}   seed {args.seed}")
    print(format_eval_table(result))
    if args.out:
        out = Path(args.out)
        out.mkdir(parents=True, exist_ok=True)
        (out / "eval_texts_tasks.md").write_text(result.texts + "\n", encoding="utf-8")
        print(f"questions, answers and codes written to {out / 'eval_texts_tasks.md'}")
    print(_versions())
    return 0 if result.passed else 1


def _cmd_llm_stub(args: argparse.Namespace) -> int:
    from polisight.llm.stub import StubServer

    recorded = load_yaml(Path(args.recorded)) if args.recorded else None
    with StubServer(args.port, ollama=True, recorded=recorded) as stub:
        print(f"stub model server on {stub.base_url} (no model, loopback only); Ctrl-C to stop")
        try:
            while True:
                input()
        except (KeyboardInterrupt, EOFError):
            return 0


def _server(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--base-url", required=True,
                        help="OpenAI-compatible endpoint inside the network, "
                             "e.g. http://localhost:11434/v1")
    parser.add_argument("--model", required=True, help="tag of a model stored on that server")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--temperature", type=float, default=0.1)
    parser.add_argument("--context-tokens", type=int, default=8192,
                        help="context window the server uses; evidence packs are sized to fit")
    parser.add_argument("--timeout", type=float, default=600.0)
    parser.add_argument("--deny-tag", action="append", default=[],
                        help="additional pattern of model tags to refuse (repeatable)")
    parser.add_argument("--embedding-model", default="",
                        help="model of the same server that turns passages into vectors (optional)")


def _add_llm_commands(commands: Any) -> None:
    llm = commands.add_parser("llm", help="local language-model layer (optional)")
    actions = llm.add_subparsers(dest="llm_command", required=True)

    doctor = actions.add_parser("doctor", help="check the model server (run on its machine)")
    _server(doctor)
    doctor.set_defaults(run_command=_cmd_llm_doctor)

    draft = actions.add_parser("draft", help="draft texts from the released findings of a run")
    _server(draft)
    draft.add_argument("--pack", required=True)
    draft.add_argument("--run", required=True, help="run directory after `polisight report`")
    draft.add_argument("--task", nargs="+", choices=TASKS, default=None)
    draft.add_argument("--lang", choices=LANGUAGES, default="en")
    draft.add_argument("--question", default=None, help="question of the `qa` task")
    draft.add_argument("--include-candidates", action="store_true",
                       help="also draft from findings not yet validated by an expert (for review)")
    draft.set_defaults(run_command=_cmd_llm_draft)

    short = actions.add_parser("test", help="short test of a model, on invented texts, with a verdict by use")
    _server(short)
    short.add_argument("--out", default=None, help="file for the invented texts that the model wrote")
    short.set_defaults(run_command=_cmd_llm_test)

    words = actions.add_parser("readings", help="draft the texts of the evaluation questions")
    _server(words)
    words.add_argument("--pack", required=True)
    words.add_argument("--run", required=True, help="run directory after `polisight report`")
    words.add_argument("--question", nargs="+", default=None, help="questions to write, all by default")
    words.add_argument("--lang", choices=LANGUAGES, default="en")
    words.add_argument("--include-candidates", action="store_true",
                       help="also draft from descriptive results that no reviewer accepted yet")
    words.set_defaults(run_command=_cmd_llm_readings)

    rev = actions.add_parser("review", help="list drafts, accept or reject them (identifiers only)")
    rev.add_argument("--pack", required=True)
    rev.add_argument("--run", required=True)
    rev.add_argument("--accept", nargs="+", default=[])
    rev.add_argument("--reject", nargs="+", default=[])
    rev.add_argument("--reviewer", default="")
    rev.set_defaults(run_command=_cmd_llm_review)

    ev = actions.add_parser("eval", help="score the model against a gold file (aggregates only)")
    _server(ev)
    ev.add_argument("--pack", required=True)
    ev.add_argument("--gold", required=True)
    ev.add_argument("--evidence", default=None,
                    help="evidence file; default: the `.evidence.yaml` next to the gold file")
    ev.add_argument("--lang", choices=LANGUAGES, default="en")
    ev.add_argument("--out", default=None, help="directory for the generated texts (outside the repository)")
    ev.add_argument("--show-text", action="store_true", help="also print the generated texts")
    ev.set_defaults(run_command=_cmd_llm_eval)

    texts = actions.add_parser(
        "eval-texts", help="score the model on documents and contributions (invented texts; aggregates only)")
    _server(texts)
    texts.add_argument("--gold", default="reference/gold/texts.gold.yaml")
    texts.add_argument("--out", default=None, help="directory for the answers, to read them")
    texts.set_defaults(run_command=_cmd_llm_eval_texts)

    intake = actions.add_parser(
        "intake", help="propose intake fields from a policy text (nothing is saved)")
    _server(intake)
    intake.add_argument("--text", required=True, help="file that holds the policy text")
    intake.add_argument("--lang", choices=LANGUAGES, default="en")
    intake.set_defaults(run_command=_cmd_llm_intake)

    explain = actions.add_parser(
        "explain", help="explain the advisor's verdicts in plain language (the verdicts do not change)")
    _server(explain)
    explain.add_argument("--pack", required=True)
    explain.add_argument("--run", required=True)
    explain.add_argument("--data", help="data directory that holds a declared comparison pool, if any")
    explain.add_argument("--lang", choices=LANGUAGES, default="en")
    explain.set_defaults(run_command=_cmd_llm_explain)

    stub = actions.add_parser("stub", help="run the stub model server (no model; for trying the layer)")
    stub.add_argument("--port", type=int, default=11435)
    stub.add_argument("--recorded", default=None, help="YAML or JSON map of request hash to answer")
    stub.set_defaults(run_command=_cmd_llm_stub)


def _web_missing() -> int:
    print("error: the web application needs the `web` extra: pip install 'polisight[web]'",
          file=sys.stderr)
    return 2


def _database_url(args: argparse.Namespace) -> str:
    """Address of the database. A password never comes from an argument.

    `POLISIGHT_DATABASE_URL` may hold the placeholder `{password}`; it is then replaced by
    the content of the file named by `POLISIGHT_DATABASE_PASSWORD_FILE` (a container secret).
    """
    url = os.environ.get("POLISIGHT_DATABASE_URL") or f"sqlite:///{Path(args.home) / 'polisight.db'}"
    secret = os.environ.get("POLISIGHT_DATABASE_PASSWORD_FILE")
    if "{password}" in url:
        if not secret:
            raise PackError("POLISIGHT_DATABASE_URL has a {password} placeholder: set "
                            "POLISIGHT_DATABASE_PASSWORD_FILE to the file that holds it")
        password = Path(secret).read_text(encoding="utf-8").strip()
        # Percent-encoded by hand: no network module is imported outside the guarded client.
        unreserved = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-._~"
        encoded = "".join(chr(b) if chr(b) in unreserved else f"%{b:02X}" for b in password.encode("utf-8"))
        url = url.replace("{password}", encoded)
    return url


DEMO_ACCOUNTS = (("admin", "administrator"), ("analyst", "analyst"), ("reviewer", "reviewer"),
                 ("decider", "decision_maker"))


def _cmd_demo(args: argparse.Namespace) -> int:
    """Single-machine demonstration: synthetic data, four accounts, one finished run."""
    try:
        import uvicorn
        from sqlalchemy import select

        from polisight.api.app import Settings, create_app
        from polisight.jobs.queue import enqueue, run_next
        from polisight.store.db import Database, Run, Study, User, create_user
    except ImportError:
        return _web_missing()
    import secrets as random_source

    home = Path(args.home).expanduser().resolve()
    packs = Path(args.packs).resolve()
    data = home / "demo-data"
    home.mkdir(parents=True, exist_ok=True)
    db = Database(_database_url(argparse.Namespace(home=str(home))))
    with db.session() as session:
        first_time = session.scalar(select(User).limit(1)) is None
    if first_time:
        password = os.environ.get("POLISIGHT_PASSWORD") or random_source.token_urlsafe(12)
        for name, role in DEMO_ACCOUNTS:
            create_user(db, name, role, password)
        db.audit("command line", "system", "demo_accounts_created", accounts=len(DEMO_ACCOUNTS))
        for pack_id in sorted(generators()):
            units = demonstration_size(pack_id, args.units)
            generate_synthetic(pack_id, data / pack_id, n_units=units, seed=42)
        with db.session() as session:
            study = Study(title="Demonstration (synthetic data)", pack_path=str(packs / args.pack),
                          pack_id=args.pack, data_dir=str(data / args.pack), created_by="analyst")
            session.add(study)
            session.flush()
            run = Run(study_id=study.id, directory="", vault="", created_by="analyst")
            session.add(run)
            session.flush()
            run.directory = str(home / "runs" / f"study-{study.id}" / f"run-{run.id}")
            run.vault = str(home / "vaults" / f"study-{study.id}" / f"run-{run.id}")
            run_pk = run.id
        print(f"demonstration set up in {home}: synthetic data for {len(generators())} packs, "
              f"{len(DEMO_ACCOUNTS)} accounts")
        print("accounts: " + ", ".join(name for name, _ in DEMO_ACCOUNTS))
        if not os.environ.get("POLISIGHT_PASSWORD"):
            # Shown once, never stored in clear. These accounts are for a demonstration only.
            print(f"password of the four accounts (shown once): {password}")
        if not args.no_run:
            enqueue(db, "run", run_pk, "analyst")
            run_next(db)
            with db.session() as session:
                finished = session.get(Run, run_pk)
                assert finished is not None
                print(f"first run: {finished.status}")
    else:
        print(f"demonstration already set up in {home}: accounts and data are kept")
    db.engine.dispose()
    if args.prepare_only:
        return 0
    settings = Settings(home=home, packs_dirs=[packs], data_roots=[data],
                        database_url=_database_url(argparse.Namespace(home=str(home))))
    print(f"PoliSight {__version__}  http://{args.host}:{args.port}  (synthetic data only)")
    uvicorn.run(create_app(settings), host=args.host, port=args.port, access_log=False, log_level="warning")
    return 0


def _cmd_serve(args: argparse.Namespace) -> int:
    try:
        import uvicorn

        from polisight.api.app import Settings, create_app
    except ImportError:
        return _web_missing()
    settings = Settings(home=Path(args.home), packs_dirs=[Path(p) for p in args.packs],
                        data_roots=[Path(p) for p in args.data_root],
                        database_url=_database_url(args), secure_cookies=args.secure_cookies,
                        uploads=not args.no_upload)
    print(f"PoliSight {__version__}  http://{args.host}:{args.port}  home={args.home}")
    # No access log: request lines would repeat what the audit log already holds.
    uvicorn.run(create_app(settings), host=args.host, port=args.port, access_log=False,
                log_level="warning")
    return 0


def _cmd_personal(args: argparse.Namespace) -> int:
    """PoliSight for one person, on their own computer."""
    try:
        from polisight import personal
        from polisight.store.db import Database, User, close_logins_of, hash_password
    except ImportError:
        return _web_missing()
    home = (Path(args.home) if args.home else personal.default_home()).expanduser().resolve()
    if args.new_password:
        # Whoever holds this session of the computer holds its files: no old password is asked.
        from sqlalchemy import select

        from polisight.store.db import check_password_rules

        if not (home / "polisight.db").is_file():
            print("error: PoliSight has not been started on this computer yet", file=sys.stderr)
            return 2
        password = os.environ.get("POLISIGHT_PASSWORD") or getpass.getpass("New password (12 or more): ")
        db = Database(f"sqlite:///{home / 'polisight.db'}")
        try:
            check_password_rules(password)
        except ValueError as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 2
        with db.session() as session:
            user = session.scalar(select(User).where(User.username == args.new_password))
            if user is None:
                print("error: no such account", file=sys.stderr)
                return 2
            user.password, number = hash_password(password), user.id
        close_logins_of(db, number)
        db.audit("command line", "system", "user_changed", target=args.new_password, password_reset=True)
        print(f"password changed: {args.new_password}")
        return 0
    try:
        return personal.start(home, port=args.port, browser=not args.no_browser)
    except personal.PersonalError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


def _bytes_told(item: str, done: int, total: int) -> None:
    print(f"\r{item}: {done / 1e6:,.0f} of {total / 1e6:,.0f} MB   ", end="\n" if done >= total else "",
          file=sys.stderr, flush=True)


def _print_verdict(rows: list[dict[str, Any]], uses: dict[str, str]) -> None:
    for row in rows:
        print(f"{row['name']:<58} {row['value']:<12} {row['verdict']}")
    words = {"good": "good enough", "close": "wording only, read closely", "not": "not offered"}
    for use, verdict in uses.items():
        print(f"use of the model for {use.replace('_', ' '):<14} {words[verdict]}")


def _cmd_setup(args: argparse.Namespace) -> int:
    """The assistant of the language model. The only command of PoliSight that downloads, once told to."""
    try:
        from polisight import personal
        from polisight.engine import EngineError, model_home, read_installed
        from polisight.setup import server
        from polisight.setup.catalogue import catalogue
        from polisight.setup.computer import look, recommended
        from polisight.setup.fetch import FetchError
        from polisight.setup.install import InstallError, Setup
    except ImportError:
        return _web_missing()
    home = (Path(args.home) if args.home else personal.default_home()).expanduser().resolve()
    setup = Setup(model_home(home), engine=args.engine)
    best = recommended(look(setup.root))
    try:
        model = catalogue().model(args.model) if args.model else best or catalogue().models[-1]
        if args.prepare or args.yes:
            for item in setup.consent(model):
                print(f"{item.name}: {item.size / 1e9:.2f} GB, {item.licence}, from {item.site}", flush=True)
        if args.prepare:
            setup.prepare(Path(args.prepare).expanduser().resolve(), model, _bytes_told)
            print(f"folder ready: {args.prepare}")
            return 0
        if args.remove:
            setup.remove()
            print("the engine and the model were deleted; the studies are untouched")
            return 0
        if args.source or args.yes:
            if args.source:
                chosen = catalogue().model(args.model) if args.model else None
                done = setup.install_from(Path(args.source).expanduser().resolve(), _bytes_told, chosen)
            else:
                done = setup.download(model, _bytes_told)
            print(f"installed: {done.name}, engine {done.engine_version} ({done.origin})")
        if args.source or args.yes or args.test:
            work = server.Work(setup)
            work.test()
            found = read_installed(setup.root)
            assert found is not None
            _print_verdict(found.report, found.verdicts)
            return 0 if found.uses else 1
        return server.start(home, port=args.port, browser=not args.no_browser, engine=args.engine)
    except (InstallError, FetchError, EngineError, LLMError, ValueError, personal.PersonalError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


def _cmd_llm_test(args: argparse.Namespace) -> int:
    """The short test of a model, on invented texts: for which uses it is good enough."""
    from polisight.llm.quality import test_model

    found = test_model(Client(_llm_config(args)), _progress)
    _print_verdict([{"name": r.name, "value": r.value, "verdict": r.verdict} for r in found.rows] + [
        {"name": f"seconds by request, {use}", "value": f"{s:.0f}", "verdict": ""}
        for use, s in found.seconds.items()], found.uses)
    if args.out:
        Path(args.out).write_text("\n\n".join(found.notes) + "\n", encoding="utf-8")
    return 0 if all(v != "not" for v in found.uses.values()) else 1


def _cmd_create_user(args: argparse.Namespace) -> int:
    try:
        from polisight.store.db import Database, create_user
    except ImportError:
        return _web_missing()
    Path(args.home).mkdir(parents=True, exist_ok=True)
    # The password is never an argument: it would stay in the shell history.
    password = os.environ.get("POLISIGHT_PASSWORD") or getpass.getpass("Password (12 characters or more): ")
    db = Database(_database_url(args))
    try:
        user = create_user(db, args.username, args.role, password)
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    db.audit("command line", "system", "user_created", target=user.username, target_role=user.role)
    print(f"user created: {user.username} ({user.role})")
    return 0


def _add_web_commands(commands: Any) -> None:
    serve = commands.add_parser("serve", help="run the web application (needs the `web` extra)")
    serve.add_argument("--home", required=True,
                       help="directory of this instance: database, runs and vaults (outside the repository)")
    serve.add_argument("--packs", nargs="+", required=True, help="directories that hold study packs")
    serve.add_argument("--data-root", nargs="+", required=True,
                       help="directories under which analysts may point a study at source files")
    serve.add_argument("--host", default="127.0.0.1",
                       help="address to listen on (default: this machine only)")
    serve.add_argument("--port", type=int, default=8000)
    serve.add_argument("--secure-cookies", action="store_true",
                       help="mark the session cookie Secure (when served over HTTPS)")
    serve.add_argument("--no-upload", action="store_true",
                       help="refuse files sent from the browser: sources are read from the data roots only")
    serve.set_defaults(run_command=_cmd_serve)

    alone = commands.add_parser(
        "personal", help="PoliSight for one person, on their own computer (needs the `web` extra)")
    alone.add_argument("--home", default=None, help="folder of the studies (default: in your profile)")
    alone.add_argument("--port", type=int, default=None, help="port on this computer (default: 8790, or any "
                                                              "free one)")
    alone.add_argument("--no-browser", action="store_true", help="print the address and open nothing")
    alone.add_argument("--new-password", metavar="NAME", default=None,
                       help="set a new password for this account, and stop there")
    alone.set_defaults(run_command=_cmd_personal)

    helper = commands.add_parser(
        "setup", help="install the local language model of a personal computer (needs the `web` extra)")
    helper.add_argument("--home", default=None, help="folder of the studies (default: in your profile)")
    helper.add_argument("--port", type=int, default=None, help="port of the assistant's page")
    helper.add_argument("--no-browser", action="store_true", help="print the address and open nothing")
    helper.add_argument("--model", choices=["e4b", "e2b"], default=None,
                        help="model (default: the one that suits this computer)")
    helper.add_argument("--engine", default=None, help="path of an engine that is on this computer already")
    helper.add_argument("--yes", action="store_true",
                        help="download without the page: you agree to the sizes and licences of the guide")
    helper.add_argument("--from", dest="source", metavar="FOLDER", default=None,
                        help="install from a prepared folder, without any connection")
    helper.add_argument("--prepare", metavar="FOLDER", default=None,
                        help="write a folder for a Windows computer without internet access")
    helper.add_argument("--test", action="store_true", help="test again the model that is installed")
    helper.add_argument("--remove", action="store_true", help="delete the engine and the model")
    helper.set_defaults(run_command=_cmd_setup)

    demo = commands.add_parser(
        "demo", help="single-machine demonstration on synthetic data (needs the `web` extra)")
    demo.add_argument("--home", default="~/.polisight-demo",
                      help="directory of the demonstration (default: ~/.polisight-demo)")
    demo.add_argument("--packs", default=str(packs_dir()), help="directory that holds the study packs")
    demo.add_argument("--pack", default=registry_packs()[0], choices=sorted(generators()),
                      help="pack of the first study (default: the first shipped pack)")
    demo.add_argument("--units", type=int, default=1000, help="synthetic units per pack, at most")
    demo.add_argument("--host", default="127.0.0.1")
    demo.add_argument("--port", type=int, default=8000)
    demo.add_argument("--no-run", action="store_true", help="do not run the first study")
    demo.add_argument("--prepare-only", action="store_true", help="set up, then exit without serving")
    demo.set_defaults(run_command=_cmd_demo)

    admin = commands.add_parser("admin", help="administration of a web instance")
    actions = admin.add_subparsers(dest="admin_command", required=True)
    user = actions.add_parser("create-user", help="create an account (the password is prompted)")
    user.add_argument("--home", required=True)
    user.add_argument("--username", required=True)
    user.add_argument("--role", required=True,
                      choices=("administrator", "analyst", "reviewer", "decision_maker"))
    user.set_defaults(run_command=_cmd_create_user)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="polisight", description=__doc__)
    parser.add_argument("--version", action="version", version=_versions())
    commands = parser.add_subparsers(dest="command", required=True)

    synth = commands.add_parser("synth", help="write a synthetic dataset for a shipped study pack")
    synth.add_argument("--pack", choices=sorted(generators()), required=True)
    synth.add_argument("--out", required=True, help="directory to write the synthetic files to")
    synth.add_argument("--units", type=int, default=1138)
    synth.add_argument("--seed", type=int, default=42)
    synth.set_defaults(run_command=_cmd_synth)

    prep = commands.add_parser("prepare", help="prepare the data of a study (chapter 5)")
    prep.add_argument("--pack", required=True, help="study pack directory")
    prep.add_argument("--data", required=True, help="directory of the source files (read-only)")
    prep.add_argument("--out", required=True, help="run directory to create")
    prep.add_argument("--vault", default=None,
                      help="vault directory (key and encrypted correspondence table), kept apart; "
                           "required when the study has a unit registry")
    prep.add_argument("--mode", choices=("product", "replication"), default="product")
    prep.add_argument("--seed", type=int, default=None)
    prep.add_argument("--overwrite", action="store_true")
    prep.add_argument("--audit", action="store_true", help="also print the audit checkpoints")
    prep.set_defaults(run_command=_cmd_prepare)

    ana = commands.add_parser("analyse", help="analyse a prepared run (chapter 6)")
    ana.add_argument("--pack", required=True)
    ana.add_argument("--run", required=True, help="run directory written by `prepare`")
    ana.add_argument("--umap", action="store_true",
                     help="also compute a UMAP projection (needs umap-learn)")
    ana.set_defaults(run_command=_cmd_analyse)

    report = commands.add_parser(
        "report", help="export protected tables and write the reports of an analysed run")
    report.add_argument("--pack", required=True)
    report.add_argument("--run", required=True, help="run directory written by `analyse`")
    report.add_argument("--lang", nargs="+", choices=LANGUAGES, default=list(LANGUAGES))
    report.add_argument("--format", nargs="+", choices=FORMATS, default=["html", "docx"],
                        help="pdf needs WeasyPrint and its system libraries")
    report.set_defaults(run_command=_cmd_report)

    methods = commands.add_parser("methods", help="list the registered methods")
    methods.add_argument("action", choices=("list",))
    methods.add_argument("--pack", help="also say which methods the data of this pack allow")
    methods.set_defaults(run_command=_cmd_methods)

    run = commands.add_parser("run", help="run registered methods on a prepared run")
    run.add_argument("--pack", required=True)
    run.add_argument("--run", required=True, help="run directory written by `prepare`")
    run.add_argument("--method", nargs="+", required=True, help="method identifiers, in order")
    run.add_argument("--plan-lock",
                     help="locked analysis plan (needed by impact, simulation and cost methods)")
    run.add_argument("--data", help="data directory that holds a declared comparison pool, if any")
    run.add_argument("--lang", choices=LANGUAGES, default="en")
    run.add_argument("--deviation", help="reason for running a method that the locked plan does not hold")
    run.add_argument("--by", default="command line", help="who runs it (recorded with a deviation)")
    run.set_defaults(run_command=_cmd_run)

    for name, chosen, what in (
            ("simulate", ["simulation.rule_change"], "what another rule would do, as the locked plan states"),
            ("cost", ["economics.cost_effectiveness", "economics.cost_benefit"],
             "cost-effectiveness and cost-benefit of the locked plan; needs an accepted effect")):
        short = commands.add_parser(name, help=what)
        short.add_argument("--pack", required=True)
        short.add_argument("--run", required=True, help="run directory written by `prepare`")
        short.add_argument("--plan-lock", help="locked analysis plan; not needed when the run holds one")
        short.add_argument("--lang", choices=LANGUAGES, default="en")
        short.set_defaults(run_command=_cmd_planned, method=chosen, data=None, deviation=None,
                           by="command line")

    rev = commands.add_parser("review", help="list the released findings, or record a decision on one")
    rev.add_argument("--run", required=True)
    rev.add_argument("--finding", help="identifier of the finding to decide on")
    rev.add_argument("--decision", choices=DECISIONS)
    rev.add_argument("--reviewer", default="")
    rev.add_argument("--comment", default="")
    rev.add_argument("--answer", nargs="+", default=[], metavar="ITEM=ANSWER",
                     help=f"checklist of an effect: {', '.join(CHECKLIST)}, each yes, no or not_applicable")
    rev.set_defaults(run_command=_cmd_review)

    plan = commands.add_parser("plan", help="analysis plan: lock, show, compare")
    plan_actions = plan.add_subparsers(dest="plan_command", required=True)
    draft = plan_actions.add_parser("draft", help="write the analyses that the pack proposes as a plan file")
    draft.add_argument("--pack", required=True)
    draft.add_argument("--out", required=True)
    lock = plan_actions.add_parser("lock", help="check a plan against the pack and lock it")
    lock.add_argument("--pack", required=True)
    lock.add_argument("--plan", required=True, help="plan file (YAML)")
    lock.add_argument("--out", required=True, help="locked plan to write (never overwritten)")
    lock.add_argument("--by", required=True, help="author of the lock")
    show = plan_actions.add_parser("show", help="print a locked plan after verifying its hash")
    show.add_argument("--lock", required=True)
    diff = plan_actions.add_parser("diff", help="what changed between two locked plans")
    diff.add_argument("old")
    diff.add_argument("new")
    plan.set_defaults(run_command=_cmd_plan)

    adv = commands.add_parser(
        "advise", help="which designs the policy and the data allow, and which questions cannot be answered")
    adv.add_argument("--pack", required=True)
    adv.add_argument("--run", required=True, help="run directory written by `prepare`")
    adv.add_argument("--data", help="data directory that holds a declared comparison pool, if any")
    adv.add_argument("--lang", choices=LANGUAGES, default="en")
    adv.set_defaults(run_command=_cmd_advise)

    intake = commands.add_parser("intake", help="policy intake and evaluation framework of a pack")
    intake.add_argument("action", choices=("check",))
    intake.add_argument("--pack", required=True)
    intake.set_defaults(run_command=_cmd_intake)

    pack_cmd = commands.add_parser("pack", help="study pack tools")
    pack_cmd.add_argument("action", choices=("upgrade",))
    pack_cmd.add_argument("--pack", required=True)
    pack_cmd.add_argument("--out", required=True, help="directory to write the upgraded pack to")
    pack_cmd.set_defaults(run_command=_cmd_pack_upgrade)

    cf = commands.add_parser("counterfactual", help="replaced by `advise` and `run --method impact.*`")
    cf.add_argument("ignored", nargs="*")
    for name in ("--pack", "--run", "--data"):
        cf.add_argument(name, help=argparse.SUPPRESS)
    cf.set_defaults(run_command=_cmd_counterfactual)

    rep = commands.add_parser(
        "replicate", help="compare published values with those obtained on the data (aggregates only)"
    )
    rep.add_argument("--pack", required=True)
    rep.add_argument("--data", required=True)
    rep.add_argument("--preparation-only", action="store_true",
                     help="compare the preparation targets only (faster)")
    rep.set_defaults(run_command=_cmd_replicate)
    _add_llm_commands(commands)
    add_text_commands(commands, _server, _llm_config)
    _add_web_commands(commands)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return int(args.run_command(args))
    except (PackError, PipelineError, SourceError, LinkageError, VaultError, AnalysisError,
            DisclosureError, ReportError, ReviewError, EgressError, LLMError, DraftError, EvidenceError,
            EvalError, DatasetError, PlanError, MethodError,
            RegistryError, DocumentError, QualitativeError) as exc:
        # Messages of these errors never contain values taken from a data row.
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
