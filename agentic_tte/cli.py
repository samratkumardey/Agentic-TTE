"""Command line entry point: ``agentic-tte --help``."""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

import typer

from agentic_tte.config import get_settings

app = typer.Typer(no_args_is_help=True, help="Agentic Target Trial Emulation.")

# Registry text contains symbols such as "≥"; Windows consoles default to cp1252.
for _stream in (sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        _stream.reconfigure(encoding="utf-8")


def _ctgov():
    from agentic_tte.sources.ctgov import CTGovClient

    s = get_settings()
    return CTGovClient(s.ctgov_base_url, cache_dir=s.cache_dir, timeout_s=s.ctgov_timeout_s)


@app.command()
def fetch(nct_id: str, refresh: bool = typer.Option(False, help="Ignore the local cache.")):
    """Fetch a ClinicalTrials.gov record and print the extracted TTE sections."""
    from agentic_tte.sources.ctgov import extract_sections

    sections = extract_sections(_ctgov().get_study(nct_id, refresh=refresh))
    typer.echo(sections.model_dump_json(indent=2))


@app.command()
def draft(
    nct_id: str,
    out: Path = typer.Option(None, "--out", "-o", help="Write the protocol JSON here."),
    model: str = typer.Option(None, help="Override ATTE_MODEL."),
    no_cache: bool = typer.Option(False, help="Bypass the LLM response cache."),
):
    """Draft a target trial protocol from a registered trial (Replay mode)."""
    from agentic_tte.agents import Trialist
    from agentic_tte.llm import make_client

    s = get_settings()
    if model:
        s.model = model
    llm = make_client(s, use_cache=not no_cache)

    def log(kind: str, payload: dict) -> None:
        typer.echo(f"[trialist] {kind}: {json.dumps(payload, default=str)}", err=True)

    protocol = Trialist(llm, _ctgov(), on_event=log).draft(nct_id)
    text = protocol.model_dump_json(indent=2)
    if out:
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(text, encoding="utf-8")
        typer.echo(f"wrote {out}", err=True)
    else:
        typer.echo(text)
    u = llm.usage
    typer.echo(
        f"[llm] calls={u.calls} cache_hits={u.cache_hits} prompt_tokens={u.prompt_tokens} "
        f"completion_tokens={u.completion_tokens} failures={u.failures}",
        err=True,
    )
    status = protocol.element_status()
    counts: dict[str, int] = {}
    for v in status.values():
        counts[v] = counts.get(v, 0) + 1
    summary = ", ".join(f"{n} {k}" for k, n in sorted(counts.items()))
    typer.echo(f"[protocol] TTE elements by origin: {summary}", err=True)
    unspecified = [k for k, ok in protocol.completeness().items() if not ok]
    if unspecified:
        typer.echo(f"[protocol] default or missing: {', '.join(unspecified)}", err=True)


@app.command()
def literature(
    nct_id: str,
    protocol: Path = typer.Option(..., help="The trial's protocol (e.g. the Trialist draft): "
                                            "its conditions and treatments make the queries."),
    out: Path = typer.Option(..., "--out", "-o", help="Write the literature JSON here."),
    per_query: int = typer.Option(80, help="PubMed results per query."),
):
    """Build the Clinician's result-blind PubMed literature for a trial (public abstracts;
    cached under the cache directory, kept out of git)."""
    from agentic_tte.agents.clinician import build_literature
    from agentic_tte.protocol import TargetTrialProtocol
    from agentic_tte.sources.pubmed import PubMedClient

    p = TargetTrialProtocol.model_validate_json(protocol.read_text(encoding="utf-8"))
    lit = build_literature(_ctgov().get_study(nct_id), p,
                           PubMedClient(get_settings().cache_dir), per_query=per_query)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(lit.model_dump_json(indent=1), encoding="utf-8")
    typer.echo(f"wrote {out}: {len(lit.articles)} abstracts, {len(lit.excluded)} left out "
               f"(result-revealing), cutoff {lit.cutoff or 'none'}", err=True)  # fmt: skip


@app.command()
def clinician(
    protocol: Path = typer.Argument(..., help="Protocol JSON (e.g. a Trialist draft)."),
    literature: Path = typer.Option(..., help="Its literature (`agentic-tte literature`)."),
    out: Path = typer.Option(..., "--out", "-o", help="Sheet path; writes <out>.json and "
                                                      "<out>.md."),
    model: str = typer.Option(None, help="Override ATTE_MODEL."),
    no_cache: bool = typer.Option(False, help="Bypass the LLM response cache."),
):
    """Propose a protocol's baseline confounders with the Clinician agent (a draft for
    review; the protocol file is not changed)."""
    from agentic_tte.agents import Clinician
    from agentic_tte.agents.clinician import Literature
    from agentic_tte.llm import make_client
    from agentic_tte.protocol import TargetTrialProtocol

    s = get_settings()
    if model:
        s.model = model
    llm = make_client(s, use_cache=not no_cache)
    p = TargetTrialProtocol.model_validate_json(protocol.read_text(encoding="utf-8"))
    lit = Literature.model_validate_json(literature.read_text(encoding="utf-8"))
    sheet = Clinician(llm).propose(p, lit)
    out.parent.mkdir(parents=True, exist_ok=True)
    # Appended, not with_suffix: "<NCT>.clinician" would lose ".clinician" (rep1, 2026-11-01).
    js, md = Path(f"{out}.json"), Path(f"{out}.md")
    js.write_text(sheet.model_dump_json(indent=2), encoding="utf-8")
    md.write_text(sheet.to_markdown(), encoding="utf-8")
    u = llm.usage
    cited = sum(i.status == "cited" for i in sheet.items)
    typer.echo(f"[clinician] {len(sheet.items)} confounders ({cited} cited), "
               f"{len(sheet.dropped)} dropped; wrote {js}", err=True)
    typer.echo(f"[llm] calls={u.calls} cache_hits={u.cache_hits} prompt_tokens={u.prompt_tokens} "
               f"completion_tokens={u.completion_tokens} failures={u.failures}", err=True)


@app.command("clinician-probe")
def clinician_probe(
    protocol: Path = typer.Argument(..., help="Protocol JSON (e.g. a Trialist draft)."),
    literature: Path = typer.Option(..., help="Its literature (`agentic-tte literature`)."),
    seconds: float = typer.Option(120, help="Stop streaming after this long."),
    schema: bool = typer.Option(True, help="Constrain to the answer schema, as the agent does."),
):
    """Diagnose a slow Clinician call: send the agent's exact request, streamed, and print the
    prompt size, time to the first token, the token rate and what the model writes. Writes no
    files and uses no cache."""
    import time

    import httpx

    from agentic_tte.agents.clinician import ClinicianAnswer, Literature, request
    from agentic_tte.llm.base import inline_refs
    from agentic_tte.protocol import TargetTrialProtocol

    st = get_settings()
    p = TargetTrialProtocol.model_validate_json(protocol.read_text(encoding="utf-8"))
    lit = Literature.model_validate_json(literature.read_text(encoding="utf-8"))
    msgs, shown = request(p, lit)
    chars = sum(len(m.content) for m in msgs)
    typer.echo(f"[probe] {st.model} at {st.ollama_host}; {len(shown)} passages, {chars} prompt "
               f"characters; schema={'on' if schema else 'off'}; think={st.think}", err=True)
    body = {"model": st.model, "messages": [m.model_dump() for m in msgs], "stream": True,
            "options": {"temperature": 0.0, "seed": 42, "num_ctx": st.num_ctx,
                        "num_predict": st.num_predict}}  # fmt: skip
    if schema:
        body["format"] = inline_refs(ClinicianAnswer.model_json_schema())
    if st.think is not None:
        body["think"] = st.think
    t0, first, n, text, last = time.monotonic(), None, 0, "", 0.0
    with httpx.stream("POST", f"{st.ollama_host.rstrip('/')}/api/chat", json=body,
                      timeout=httpx.Timeout(10, read=seconds + 30)) as r:  # fmt: skip
        for line in r.iter_lines():
            if not line:
                continue
            d = json.loads(line)
            msg = d.get("message", {})
            piece = msg.get("content", "") or msg.get("thinking", "")
            now = time.monotonic() - t0
            if piece:
                first = now if first is None else first
                n += 1
                text += piece
            if d.get("done"):
                typer.echo(f"[probe] done at {now:.0f}s: prompt_eval_count="
                           f"{d.get('prompt_eval_count')} eval_count={d.get('eval_count')} "
                           f"done_reason={d.get('done_reason')}", err=True)
                break
            if now - last >= 10:
                last = now
                ft = "-" if first is None else f"{first:.0f}s"
                typer.echo(f"[probe] {now:5.0f}s first_token={ft} chunks={n} "
                           f"tail={text[-120:]!r}", err=True)
            if now > seconds:
                typer.echo(f"[probe] stopped after {seconds:.0f}s", err=True)
                break
    typer.echo(f"[probe] {n} chunks; output starts {text[:300]!r}", err=True)
    typer.echo(f"[probe] output ends {text[-300:]!r}", err=True)


@app.command("llm-check")
def llm_check():
    """Check that the configured Ollama server is reachable and the model is pulled."""
    from agentic_tte.llm import OllamaClient

    s = get_settings()
    client = OllamaClient(s.model, host=s.ollama_host, timeout_s=10)
    version = client.server_version()
    if version is None:
        typer.echo(f"Ollama not reachable at {s.ollama_host}", err=True)
        raise typer.Exit(1)
    names = [m.get("name") for m in client.list_models()]
    typer.echo(f"Ollama {version} at {s.ollama_host}")
    typer.echo(f"model {s.model}: {'present' if client.model_digest() else 'NOT PULLED'}")
    typer.echo("available: " + ", ".join(n for n in names if n))
    if not client.model_digest():
        raise typer.Exit(1)


concepts_app = typer.Typer(no_args_is_help=True,
                           help="OMOP concept sets: propose from the vocabulary, then review.")
app.add_typer(concepts_app, name="concepts")


def _open_db(db: Path, vocab: Path | None):
    """Open an OMOP database read-only. With ``vocab``, the clinical tables are exposed as views
    and the vocabulary tables come from the Athena download instead of the database."""
    import duckdb

    from agentic_tte.omop.vocab import ATHENA_FILES, load_athena

    if vocab is None:
        return duckdb.connect(str(db), read_only=True)
    con = duckdb.connect(":memory:")
    con.execute(f"ATTACH '{db.as_posix()}' AS cdm (READ_ONLY)")
    vocab_tables = {f.lower() for f in ATHENA_FILES}
    for (t,) in con.execute("SELECT table_name FROM information_schema.tables "
                            "WHERE table_catalog = 'cdm'").fetchall():  # fmt: skip
        if t.lower() not in vocab_tables:
            con.execute(f"CREATE VIEW {t} AS SELECT * FROM cdm.{t}")
    load_athena(con, vocab)
    return con


def _abbreviations(path):
    from agentic_tte.omop.abbreviations import AbbreviationList

    if path is None:
        return None
    lst = AbbreviationList.load(path)
    n, k = len(lst.entries), len(lst.approved())
    typer.echo(f"abbreviations: {k} of {n} entries approved in {path}"
               + ("; unapproved entries are not used" if k < n else ""), err=True)
    return lst


cohort_app = typer.Typer(no_args_is_help=True, help="Checks on compiled cohorts (E2).")
app.add_typer(cohort_app, name="cohort")


@cohort_app.command("check")
def cohort_check(
    db: Path = typer.Option(..., help="OMOP CDM database (DuckDB file); opened read-only."),
    protocol: Path = typer.Option(..., help="Reviewed protocol (JSON)."),
    spec: Path = typer.Option(..., help="Compile spec with the reviewed concept sets (JSON)."),
    out: Path = typer.Option(..., "--out", "-o", help="Directory for the report."),
):
    """Metamorphic relations and the differential test for one design (eval/SCORING.md,
    Phase 3 changelog item 16). Counts only, small cells suppressed in the JSON."""
    import duckdb

    from agentic_tte.omop.cohort_checks import check_cohort
    from agentic_tte.omop.compiler import CompileSpec
    from agentic_tte.protocol import TargetTrialProtocol

    p = TargetTrialProtocol.model_validate_json(protocol.read_text(encoding="utf-8"))
    s = CompileSpec.model_validate_json(spec.read_text(encoding="utf-8"))
    con = duckdb.connect(str(db), read_only=True)
    try:
        rep = check_cohort(con, p, s, db_path=db)
    finally:
        con.close()
    out.mkdir(parents=True, exist_ok=True)
    (out / "cohort_checks.md").write_text(rep.to_markdown(), encoding="utf-8")
    (out / "cohort_checks.json").write_text(json.dumps(rep.public(), indent=2), "utf-8")
    held = sum(r.held for r in rep.relations)
    bad = sum(d.disagree > 0 for d in rep.differential)
    typer.echo(f"{held} of {len(rep.relations)} relations held; {bad} criteria disagree with "
               f"the reference evaluator -> {out}/cohort_checks.md", err=True)


etl_app = typer.Typer(no_args_is_help=True, help="Convert source data to OMOP CDM 5.4.")
app.add_typer(etl_app, name="etl")


@etl_app.command("mimic")
def etl_mimic(
    source: Path = typer.Option(..., help="MIMIC-IV 3.1 directory (hosp/, icu/)."),
    vocab: Path = typer.Option(..., help="Athena vocabulary download (CSV files)."),
    out: Path = typer.Option(..., help="DuckDB file to create (never overwritten)."),
    sample_percent: float = typer.Option(None, help="Pilot: keep this % of subjects."),
    diagnosis_time: str = typer.Option("admission", help="admission or discharge"),
    death_followup_days: int = typer.Option(365, help="Observation after the last discharge."),
    threads: int = typer.Option(None),
    memory_limit: str = typer.Option(None, help="DuckDB memory limit, e.g. 100GB."),
    temp_directory: str = typer.Option(None, help="Node-local scratch for spills."),
    concept_map: Path = typer.Option(None, help="mimic-code mimic-iv/concepts/concept_map: "
                                                "curated chartevents and procedureevents maps."),
    ohdsi_mimic: Path = typer.Option(None, help="OHDSI/MIMIC checkout: the curated "
                                                "labevents-to-LOINC map."),
    item_map: list[Path] = typer.Option(None, help="Reviewed item map (labevents, inputevents, "
                                                   "chartevents, procedureevents); repeat."),
):
    """MIMIC-IV -> OMOP CDM 5.4. Writes the CDM, a manifest and a suppressed report next to
    it; only the report and manifest may leave the cluster."""
    import os
    import platform
    import subprocess

    from agentic_tte.etl.mimic_omop import EtlConfig, build, sha256sums_digest

    try:
        commit = subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True,
                                text=True, check=True).stdout.strip()  # fmt: skip
    except Exception:  # noqa: BLE001 - outside a checkout
        commit = None
    cfg = EtlConfig(source=source, vocab=vocab, out=out, sample_percent=sample_percent,
                    diagnosis_time=diagnosis_time, death_followup_days=death_followup_days,
                    threads=threads, memory_limit=memory_limit,
                    temp_directory=temp_directory, concept_map=concept_map,
                    ohdsi_mimic=ohdsi_mimic, item_maps=item_map or [])  # fmt: skip

    def checkout_commit(path):
        if path is None:
            return None
        try:
            return subprocess.run(["git", "-C", str(path), "rev-parse", "HEAD"],
                                  capture_output=True, text=True, check=True).stdout.strip()
        except Exception:  # noqa: BLE001 - not a git checkout
            return "unknown"

    rep = build(cfg, git_commit=commit)
    stem = out.with_suffix("")
    Path(f"{stem}.report.md").write_text(rep.to_markdown(), encoding="utf-8")
    Path(f"{stem}.report.json").write_text(json.dumps(rep.public(), indent=2), "utf-8")
    manifest = {
        "job": os.environ.get("SLURM_JOB_ID", "interactive"), "node": platform.node(),
        "git_commit": commit, "source": str(source),
        "source_sha256sums_digest": sha256sums_digest(source),
        "vocabulary": str(vocab), "vocabulary_version": rep.vocabulary_version,
        "concept_map": str(concept_map) if concept_map else None,
        "concept_map_commit": checkout_commit(concept_map),
        "ohdsi_mimic": str(ohdsi_mimic) if ohdsi_mimic else None,
        "ohdsi_mimic_commit": checkout_commit(ohdsi_mimic),
        "item_maps": ",".join(str(x) for x in item_map or []) or None,
        "duckdb": rep.duckdb_version, "options": cfg.model_dump_json(),
        "started": rep.started_at.isoformat(), "finished": rep.finished_at.isoformat(),
    }  # fmt: skip
    Path(f"{stem}.manifest.txt").write_text(
        "\n".join(f"{k}={v}" for k, v in manifest.items()) + "\n", encoding="utf-8")
    typer.echo(f"wrote {out}; report {stem}.report.md; manifest {stem}.manifest.txt", err=True)


items_app = typer.Typer(no_args_is_help=True,
                        help="Reviewed item maps for labevents and inputevents.")
etl_app.add_typer(items_app, name="items")


@items_app.command("propose")
def items_propose(
    source: Path = typer.Option(..., help="MIMIC-IV 3.1 directory (hosp/, icu/)."),
    vocab: Path = typer.Option(..., help="Athena vocabulary download."),
    kind: str = typer.Option(..., help="labevents, inputevents, chartevents or "
                                       "procedureevents"),
    out: Path = typer.Option(..., "--out", "-o", help="Directory for the review files."),
    min_rows: int = typer.Option(11, help="Leave out items with fewer events."),
    top: int = typer.Option(None, help="Keep only the N most frequent items (rejected curated "
                                       "items are always kept); e.g. 200 for chartevents."),
    concept_map: Path = typer.Option(None, help="chartevents/procedureevents: the curated "
                                                "maps, so working ones are skipped and "
                                                "rejected ones listed."),
    ohdsi_mimic: Path = typer.Option(None, help="labevents: the OHDSI/MIMIC checkout (curated "
                                                "lab-to-LOINC map), used the same way."),
):
    """Propose a standard concept per item from the vocabulary search on its label. Writes
    map.json, review.md and decisions.json; keep them on the cluster."""
    import duckdb

    from agentic_tte.etl.item_maps import (
        CURATED,
        curated_status,
        decisions_template,
        item_counts,
        propose_items,
        review_sheet,
        with_curated,
    )
    from agentic_tte.omop.vocab import load_athena

    if kind not in ("labevents", "inputevents", *CURATED):
        typer.echo("kind must be labevents, inputevents, chartevents or procedureevents",
                   err=True)  # fmt: skip
        raise typer.Exit(2)
    curated_root, flag = ((ohdsi_mimic, "--ohdsi-mimic") if kind == "labevents"
                          else (concept_map, "--concept-map"))  # fmt: skip
    if kind in CURATED and curated_root is None:
        typer.echo(f"note: without {flag} every frequent item is listed, including those "
                   "the curated map already maps", err=True)  # fmt: skip
    module, dictionary = ("hosp", "d_labitems") if kind == "labevents" else ("icu", "d_items")
    for f in (source / module / f"{kind}.csv.gz", source / module / f"{dictionary}.csv.gz"):
        if not f.exists():  # check before the slow vocabulary load
            typer.echo(f"missing {f.resolve()}" + (" (is ATTE_MIMIC_SOURCE set? `source "
                       "hpc/env.sh`)" if str(source) == "." else ""), err=True)  # fmt: skip
            raise typer.Exit(2)
    con = duckdb.connect()
    try:
        load_athena(con, vocab)
    except FileNotFoundError as e:
        typer.echo(str(e), err=True)
        raise typer.Exit(2) from e

    def csv(module_, table):
        path = (source / module_ / f"{table}.csv.gz").as_posix()
        return f"read_csv('{path}', header = true, all_varchar = true)"

    events = csv(module, kind)
    every, total = item_counts(con, kind, events, csv(module, dictionary), min_rows=1)
    items = [it for it in every if it["rows"] >= min_rows]
    if kind in CURATED and curated_root is not None:
        items = with_curated(items, {it["itemid"]: it["rows"] for it in every},
                             {it["itemid"]: it["label"] for it in every},
                             curated_status(con, curated_root, kind))  # fmt: skip
    if top is not None:
        rest = sorted((it for it in items if not it.get("curated")),
                      key=lambda it: (-it["rows"], it["itemid"]))  # fmt: skip
        items = [it for it in items if it.get("curated")] + rest[:top]
    m = propose_items(con, kind, items, total_rows=total)
    out.mkdir(parents=True, exist_ok=True)
    (out / "map.json").write_text(m.model_dump_json(indent=2), encoding="utf-8")
    (out / "review.md").write_text(review_sheet(m), encoding="utf-8")
    (out / "decisions.json").write_text(json.dumps(decisions_template(m), indent=2), "utf-8")
    typer.echo(f"{len(m.entries)} items ({m.summary()}) -> {out}/review.md; fill in "
               f"{out}/decisions.json, then `agentic-tte etl items apply`", err=True)


@items_app.command("apply")
def items_apply(
    map_file: Path,
    decisions: Path,
    out: Path = typer.Option(..., "--out", "-o", help="Reviewed item map (JSON)."),
):
    """Apply a reviewer's decisions to an item map."""
    from agentic_tte.etl.item_maps import DecisionError, ItemMap, apply_decisions

    m = ItemMap.model_validate_json(map_file.read_text(encoding="utf-8"))
    try:
        reviewed = apply_decisions(m, json.loads(decisions.read_text(encoding="utf-8")))
    except DecisionError as e:
        typer.echo(str(e), err=True)
        raise typer.Exit(2) from e
    out.write_text(reviewed.model_dump_json(indent=2), encoding="utf-8")
    undecided = sum(e.status in ("proposed", "no_match") for e in reviewed.entries)
    typer.echo(f"{reviewed.summary()}; {undecided} items undecided (not converted) -> {out}",
               err=True)


abbr_app = typer.Typer(no_args_is_help=True,
                       help="Abbreviation list for concept search; entries need approval.")
app.add_typer(abbr_app, name="abbreviations")


@abbr_app.command("init")
def abbreviations_init(out: Path):
    """Copy the seed list (all entries unapproved) to a file you own and review."""
    from agentic_tte.omop.abbreviations import AbbreviationList

    if out.exists():
        typer.echo(f"{out} exists; not overwritten", err=True)
        raise typer.Exit(2)
    AbbreviationList.seed().save(out)
    typer.echo(f"wrote {out}: review each expansion, then `agentic-tte abbreviations approve "
               f"{out} --reviewer NAME`", err=True)  # fmt: skip


@abbr_app.command("show")
def abbreviations_show(path: Path = typer.Argument(None, help="List file; default: the seed.")):
    """Print the list with each entry's approval."""
    from agentic_tte.omop.abbreviations import AbbreviationList

    lst = AbbreviationList.load(path) if path else AbbreviationList.seed()
    typer.echo("| Abbreviation | Expansions | Domain | Approved by |")
    typer.echo("|---|---|---|---|")
    for e in lst.entries:
        typer.echo(f"| {e.abbr} | {' / '.join(e.expansions)} | {e.domain or 'any'} | "
                   f"{e.approved_by or 'NOT APPROVED'} |")


@abbr_app.command("approve")
def abbreviations_approve(
    path: Path,
    reviewer: str = typer.Option(..., help="Who reviewed the expansions."),
    only: str = typer.Option(None, help="Comma-separated abbreviations; default: all."),
):
    """Record a reviewer's approval in the list file."""
    from agentic_tte.omop.abbreviations import AbbreviationList

    lst = AbbreviationList.load(path)
    try:
        n = lst.approve(reviewer, {a.strip() for a in only.split(",")} if only else None)
    except ValueError as e:
        typer.echo(str(e), err=True)
        raise typer.Exit(2) from e
    lst.save(path)
    typer.echo(f"{n} entries approved by {reviewer}; {len(lst.approved())} of "
               f"{len(lst.entries)} approved in {path}", err=True)


@concepts_app.command("propose")
def concepts_propose(
    protocol: Path,
    db: Path = typer.Option(..., help="OMOP CDM database (DuckDB file)."),
    out: Path = typer.Option(..., "--out", "-o", help="Directory for the review files."),
    vocab: Path = typer.Option(None, help="Athena vocabulary download to search instead."),
    abbreviations: Path = typer.Option(None, help="Abbreviation list; only its approved "
                                                  "entries are expanded."),
):
    """Propose concept sets for a protocol. Writes book.json, review.md (for the clinician)
    and decisions.json (to fill in)."""
    from agentic_tte.omop.concept_sets import decisions_template, propose, review_sheet
    from agentic_tte.protocol import TargetTrialProtocol

    p = TargetTrialProtocol.model_validate_json(protocol.read_text(encoding="utf-8"))
    book = propose(_open_db(db, vocab), p, abbreviations=_abbreviations(abbreviations))
    out.mkdir(parents=True, exist_ok=True)
    (out / "book.json").write_text(book.model_dump_json(indent=2), encoding="utf-8")
    (out / "review.md").write_text(review_sheet(book), encoding="utf-8")
    (out / "decisions.json").write_text(json.dumps(decisions_template(book), indent=2),
                                        encoding="utf-8")  # fmt: skip
    typer.echo(f"{book.summary()} -> {out}/review.md; fill in {out}/decisions.json", err=True)


@concepts_app.command("apply")
def concepts_apply(
    book: Path,
    decisions: Path,
    protocol: Path = typer.Option(None, help="Also write a mapped protocol version."),
    out: Path = typer.Option(..., "--out", "-o", help="Reviewed book (JSON)."),
):
    """Apply a clinician's decisions to a concept-set book."""
    from agentic_tte.omop.concept_sets import ConceptSetBook, apply_decisions, apply_to_protocol
    from agentic_tte.protocol import TargetTrialProtocol

    b = ConceptSetBook.model_validate_json(book.read_text(encoding="utf-8"))
    reviewed = apply_decisions(b, json.loads(decisions.read_text(encoding="utf-8")))
    out.write_text(reviewed.model_dump_json(indent=2), encoding="utf-8")
    typer.echo(f"{reviewed.summary()}; fully reviewed: {reviewed.fully_reviewed}", err=True)
    if protocol is not None:
        p = TargetTrialProtocol.model_validate_json(protocol.read_text(encoding="utf-8"))
        v = apply_to_protocol(p, reviewed)
        target = protocol.with_name(f"{protocol.stem}.v{v.version}.json")
        target.write_text(v.model_dump_json(indent=2), encoding="utf-8")
        typer.echo(f"wrote {target}", err=True)


@concepts_app.command("counts")
def concepts_counts(
    decisions: Path = typer.Argument(..., help="A decisions file (e.g. a Replay run's "
                                               "decisions.json); book.json next to it, if "
                                               "present, gives each set's domain."),
    db: Path = typer.Option(..., help="OMOP CDM database (DuckDB file); opened read-only."),
    search: list[str] = typer.Option(None, help="Also list the concepts in use whose name "
                                                "contains a word, as word:Domain (e.g. "
                                                "platelet:Measurement). Repeatable."),
    out: Path = typer.Option(None, help="Also write the table to this Markdown file."),
):
    """Check a concept review against the data: each kept set's vocabulary names and its
    records and persons in the CDM (whole-database counts, small cells suppressed)."""
    from agentic_tte.omop.concept_sets import ConceptSetBook
    from agentic_tte.omop.counts import concept_counts, to_markdown
    from agentic_tte.omop.counts import search as find

    book_file = decisions.with_name("book.json")
    book = (ConceptSetBook.model_validate_json(book_file.read_text(encoding="utf-8"))
            if book_file.exists() else None)  # fmt: skip
    if book is None:
        typer.echo(f"no {book_file}: each concept's vocabulary domain is used", err=True)
    con = _open_db(db, None)
    counts = concept_counts(con, json.loads(decisions.read_text(encoding="utf-8")), book)
    found = {}
    for term in search or []:
        word, _, domain = term.rpartition(":")
        if not word:
            typer.echo(f"--search {term!r}: give word:Domain", err=True)
            raise typer.Exit(2)
        found[f"'{word}' ({domain})"] = find(con, word, domain)
    md = to_markdown(counts, found)
    typer.echo(md)
    if out is not None:
        out.write_text(md, encoding="utf-8")


@concepts_app.command("decide")
def concepts_decide(
    out: Path = typer.Option(..., "--out", "-o", help="Run directory waiting for the concept "
                                                      "review (decisions.json, spec.json)."),
    reviewer: str = typer.Option(..., help="Your name, recorded with every decision."),
    approve: list[str] = typer.Option(None, help="KEY (keep the proposed IDs) or KEY=ID,ID. "
                                                 "A unique prefix of the key is enough, e.g. "
                                                 "'E11:platelet'. Repeatable."),
    replace: list[str] = typer.Option(None, help="KEY=ID,ID. Repeatable."),
    surrogate: list[str] = typer.Option(None, help="KEY=ID,ID; needs a --note. Repeatable."),
    unmappable: list[str] = typer.Option(None, help="KEY: no real-world equivalent. "
                                                    "Repeatable."),
    reject: list[str] = typer.Option(None, help="KEY: the proposal is wrong and nothing "
                                                "replaces it. Repeatable."),
    note: list[str] = typer.Option(None, help="KEY=text. Repeatable."),
    time_zero: str = typer.Option(None, help="Time zero as Domain=ID,ID, e.g. "
                                             "'Drug=1321341,1343916,1337860'."),
    t0_occurrence: str = typer.Option(None, help="first or last record (default: first)."),
    t0_note: str = typer.Option(None, help="What time zero means, in your words."),
    anchor: list[str] = typer.Option(None, help="name=Domain=ID,ID for an anchor in spec.json. "
                                                "Anchors left empty are removed: criteria "
                                                "using them are reported, not compiled."),
    lookback: str = typer.Option(None, help="Measurement lookback before time zero, e.g. "
                                            "'24 hour'."),
    dry_run: bool = typer.Option(False, help="Show the result without writing the files."),
):
    """Fill in decisions.json and spec.json for the open concept review from your decisions;
    keys you do not name keep their pre-filled decision. Then run `replay resume`."""
    from agentic_tte.graph.answers import concepts_answer, parse_duration
    from agentic_tte.omop.concept_sets import ConceptSetBook

    stage = (out / "pending.txt").read_text(encoding="utf-8").strip()
    if stage != "concepts":
        typer.echo(f"{out} is waiting for the {stage} review, not concepts", err=True)
        raise typer.Exit(2)
    decisions = json.loads((out / "decisions.json").read_text(encoding="utf-8"))
    spec = json.loads((out / "spec.json").read_text(encoding="utf-8"))
    book = (ConceptSetBook.model_validate_json((out / "book.json").read_text(encoding="utf-8"))
            if (out / "book.json").exists() else None)  # fmt: skip
    actions = [(a, s) for a, given in (("approve", approve), ("replace", replace),
                                       ("surrogate", surrogate), ("unmappable", unmappable),
                                       ("reject", reject)) for s in given or []]  # fmt: skip
    try:
        dec, sp, summary = concepts_answer(
            decisions, spec, reviewer, actions=actions, notes=note or [], time_zero=time_zero,
            t0_occurrence=t0_occurrence, t0_note=t0_note, anchors=anchor or [],
            lookback=parse_duration(lookback) if lookback else None, book=book)  # fmt: skip
    except ValueError as e:
        typer.echo(f"not written: {e}", err=True)
        raise typer.Exit(2) from e
    typer.echo("\n".join(summary))
    if dry_run:
        typer.echo("dry run: decisions.json and spec.json not changed", err=True)
        return
    (out / "decisions.json").write_text(json.dumps(dec, indent=2), encoding="utf-8")
    (out / "spec.json").write_text(json.dumps(sp, indent=2), encoding="utf-8")
    typer.echo(f"wrote {out}/decisions.json and spec.json; check them with `agentic-tte "
               f"concepts counts {out}/decisions.json --db ...`, then run: bash "
               f"hpc/replay_core.sh resume {out.name}", err=True)


@app.command("compile")
def compile_cmd(
    protocol: Path,
    out: Path = typer.Option(..., "--out", "-o", help="Directory for the SQL and the report."),
    spec: Path = typer.Option(None, help="Compile spec (time zero, anchors). Without one, a "
                                         "template is written to fill in."),
    book: Path = typer.Option(None, help="Reviewed concept-set book (approved sets are used)."),
    db: Path = typer.Option(None, help="OMOP database: check the SQL runs and count eligible."),
    vocab: Path = typer.Option(None, help="Athena vocabulary download."),
):
    """Compile a protocol's criteria and analysis frame to OMOP SQL (no LLM involved)."""
    from agentic_tte.omop.compiler import CompileSpec, compile_protocol, spec_template
    from agentic_tte.omop.concept_sets import ConceptSetBook
    from agentic_tte.omop.gate import suppress
    from agentic_tte.protocol import TargetTrialProtocol

    p = TargetTrialProtocol.model_validate_json(protocol.read_text(encoding="utf-8"))
    out.mkdir(parents=True, exist_ok=True)
    if spec is None:
        target = out / "spec.json"
        target.write_text(json.dumps(spec_template(p), indent=2), encoding="utf-8")
        typer.echo(f"no spec given: fill in {target} (time zero and anchors as concept sets), "
                   "then rerun with --spec", err=True)  # fmt: skip
        raise typer.Exit(1)
    s = CompileSpec.model_validate_json(spec.read_text(encoding="utf-8"))
    if book is not None:
        sets = ConceptSetBook.model_validate_json(book.read_text(encoding="utf-8")).gate_sets()
        s = s.model_copy(update={"concept_sets": {**sets, **s.concept_sets}})
    con = _open_db(db, vocab) if db is not None else None
    if con is not None:
        tables = {r[0].lower() for r in con.execute(
            "SELECT table_name FROM information_schema.tables").fetchall()}  # fmt: skip
        s = s.model_copy(update={"descendants": "concept_ancestor" in tables})
    cc = compile_protocol(p, s)
    (out / "cohort.sql").write_text(cc.cohort_sql + "\n", encoding="utf-8")
    if cc.frame_sql:
        (out / "frame.sql").write_text(cc.frame_sql + "\n", encoding="utf-8")
    (out / "compile.md").write_text(cc.to_markdown(), encoding="utf-8")
    (out / "compile.json").write_text(cc.model_dump_json(indent=2), encoding="utf-8")
    n = {st: sum(c.status == st for c in cc.criteria)
         for st in ("compiled", "not_compiled", "not_emulable")}  # fmt: skip
    typer.echo(f"{n} -> {out}/compile.md", err=True)
    if con is not None:
        from agentic_tte.omop.attrition import attrition

        rep = attrition(con, cc)
        (out / "attrition.md").write_text(rep.to_markdown(), encoding="utf-8")
        (out / "attrition.json").write_text(json.dumps(rep.public(), indent=2),
                                            encoding="utf-8")  # fmt: skip
        typer.echo(f"index persons {suppress(rep.steps[1].remaining)}, eligible "
                   f"{suppress(rep.eligible)} -> {out}/attrition.md", err=True)


replay_app = typer.Typer(no_args_is_help=True,
                         help="Replay a registered trial, with clinician reviews in between.")
app.add_typer(replay_app, name="replay")


def _replay_graph(run: dict, llm=None):
    import sqlite3

    from langgraph.checkpoint.sqlite import SqliteSaver

    from agentic_tte.agents.supervisor import Budget
    from agentic_tte.graph import AutoApprove, build_replay
    from agentic_tte.omop import DataContext

    out = Path(run["out"])
    saver = SqliteSaver(sqlite3.connect(str(out / "checkpoints.sqlite"), check_same_thread=False))
    con = _open_db(Path(run["db"]), Path(run["vocab"]) if run.get("vocab") else None)
    ctx = DataContext(data_classification=run["classification"], approved_by_rcss=run["approved"])
    auto = AutoApprove.model_validate(run["auto"]) if run.get("auto") else None
    sheet = None
    if run.get("clinician_sheet"):
        from agentic_tte.agents.clinician import ConfounderSheet

        sheet = ConfounderSheet.model_validate_json(
            Path(run["clinician_sheet"]).read_text(encoding="utf-8"))
    lit = None
    if run.get("literature"):
        from agentic_tte.agents.clinician import Literature

        lit = Literature.model_validate_json(Path(run["literature"]).read_text(encoding="utf-8"))
    graph = build_replay(con, llm=llm, ctgov=_ctgov() if llm else None, context=ctx,
                         design_hr=run.get("design_hr"), checkpointer=saver, auto=auto,
                         n_bootstrap=run.get("bootstrap", 0),
                         abbreviations=_abbreviations(run.get("abbreviations")),
                         literature=lit, surrogates=bool(run.get("surrogates")),
                         budget=Budget.model_validate(run.get("budget") or {}),
                         balance_advice=bool(run.get("balance_advice")),
                         s8=bool(run.get("s8")), clinician_sheet=sheet,
                         clinician_source=(f"{run['clinician_sheet']} (sha256 "
                                           f"{run['clinician_sheet_sha256'][:12]})"
                                           if sheet else None),
                         repair=bool(run.get("repair")),
                         contrast=run.get("contrast"),
                         autonomy=bool(run.get("autonomy")),
                         rulebook=bool(run.get("rulebook")),
                         pipeline=run.get("pipeline") or "v1")  # fmt: skip
    return graph, {"configurable": {"thread_id": "replay"}}


def _reference_contrast(nct: str | None) -> str | None:
    """The trial's published contrast from the reference values (an input, never an estimate)."""
    path = Path(__file__).resolve().parents[1] / "eval/reference/replay_reference_values.json"
    if not nct or not path.exists():
        return None
    for v in json.loads(path.read_text(encoding="utf-8")).get("values", []):
        if v.get("nct_id") == nct:
            return v.get("contrast")
    return None


def _replay_pause(graph, cfg, out: Path) -> None:
    """Write the open review's files, or the report when the run has finished."""
    from agentic_tte.graph import pending

    ask = pending(graph, cfg)
    if ask is None:
        from agentic_tte.graph.replay import result

        state = graph.get_state(cfg).values
        (out / "report.md").write_text(state.get("report", ""), encoding="utf-8")
        (out / "result.json").write_text(json.dumps(result(state), indent=2, default=str),
                                         encoding="utf-8")  # for the Concordance agent
        typer.echo(f"run {state.get('status')}: report in {out}/report.md", err=True)
        return
    stage = ask["stage"]
    rb = ask.get("rulebook")  # the secondary arm's rule book flagged items (item 38)
    if stage == "design":
        protocol = ask["protocol"]
        tmpl = {"reviewer": "", "confounders": None, "changes": {}}
        if rb:  # start from the rule-written answer, with its edits in protocol.json
            protocol = {**protocol, **(rb["answer"].get("changes") or {})}
            tmpl = {**tmpl, **{k: v for k, v in rb["answer"].items() if k != "changes"},
                    "reviewer": ""}  # fmt: skip
        (out / "protocol.json").write_text(json.dumps(protocol, indent=2), "utf-8")
        files = ["protocol.json", "design.json"]
        if ask.get("repair"):  # the Repair agent's rules and flags
            (out / "repair.md").write_text(ask["repair"], encoding="utf-8")
            files.insert(0, "repair.md")
        if ask.get("clinician"):  # the Clinician's confounders, with citations
            (out / "clinician.md").write_text(ask["clinician"], encoding="utf-8")
            files.insert(0, "clinician.md")
        if ask.get("audit"):  # the Protocol Auditor failed the design: fix it or override
            (out / "audit.md").write_text(ask["audit"], encoding="utf-8")
            tmpl["override_audit"] = None
            files.insert(0, "audit.md")
    elif stage == "concepts":
        (out / "review.md").write_text(ask["review_sheet"], encoding="utf-8")
        decisions = ({**rb["answer"]["decisions"], "reviewer": ""} if rb
                     else ask["decisions_template"])  # fmt: skip
        (out / "decisions.json").write_text(json.dumps(decisions, indent=2), encoding="utf-8")
        spec = rb.get("spec") if rb and rb.get("spec") else ask["spec_template"]
        (out / "spec.json").write_text(json.dumps(spec, indent=2), "utf-8")
        tmpl, files = None, ["review.md", "decisions.json", "spec.json"]
        if ask.get("book"):  # each set's domain, for `agentic-tte concepts counts`
            (out / "book.json").write_text(json.dumps(ask["book"], indent=2), encoding="utf-8")
        if ask.get("surrogates"):  # the Clinician's stand-ins, pre-filled in decisions.json
            (out / "surrogates.md").write_text(ask["surrogates"], encoding="utf-8")
            files.insert(0, "surrogates.md")
    elif stage == "gate":
        (out / "gate.md").write_text(ask["gate"] + "\n" + ask["attrition"], encoding="utf-8")
        tmpl = {"proceed": False, "reviewer": "", "note": ""}
        files = ["gate.md", "gate.json"]
    else:
        (out / "report_draft.md").write_text(ask["report"], encoding="utf-8")
        tmpl = {"approve": False, "reviewer": "", "note": ""}
        files = ["report_draft.md", "signoff.json"]
    if tmpl is not None:
        (out / f"{stage}.json").write_text(json.dumps(tmpl, indent=2), encoding="utf-8")
    if rb:
        (out / "rulebook.md").write_text(rb["md"], encoding="utf-8")
        (out / "rulebook.json").write_text(json.dumps({f["id"]: "" for f in rb["flags"]},
                                                      indent=2), encoding="utf-8")  # fmt: skip
        (out / "rulebook_flags.json").write_text(json.dumps(rb["flags"], indent=2), "utf-8")
        files = ["rulebook.md", "rulebook.json", *files]
    (out / "pending.txt").write_text(stage, encoding="utf-8")
    typer.echo(f"waiting for the {stage} review: {ask['ask']}\nfiles in {out}: "
               f"{', '.join(files)}\nthen run: agentic-tte replay resume --out {out}",
               err=True)  # fmt: skip


@replay_app.command("start")
def replay_start(
    out: Path = typer.Option(..., "--out", "-o", help="Run directory (checkpoints, reviews)."),
    db: Path = typer.Option(..., help="OMOP CDM database (DuckDB file)."),
    classification: str = typer.Option(..., help="synthetic, deidentified, limited, identified"),
    nct: str = typer.Option(None, help="Draft from ClinicalTrials.gov (needs the LLM)."),
    protocol: Path = typer.Option(None, help="Start from an existing protocol instead."),
    approved: bool = typer.Option(False, help="Storage/compute approved for this classification."),
    design_hr: float = typer.Option(None, help="Hazard ratio to power the feasibility check."),
    vocab: Path = typer.Option(None, help="Athena vocabulary download."),
    auto: Path = typer.Option(None, help="Auto-approve policy (JSON) for benchmarking: its "
                                         "stages are answered without a person, and the "
                                         "report says so."),
    abbreviations: Path = typer.Option(None, help="Abbreviation list; only its approved "
                                                  "entries are expanded in concept search."),
    bootstrap: int = typer.Option(500, help="Bootstrap resamples for the RR/OR/RD CIs "
                                            "(eval/SCORING.md R4); 0 skips them."),
    literature: Path = typer.Option(None, help="Result-blind literature (`agentic-tte "
                                               "literature`): the Clinician proposes the "
                                               "confounders (needs the LLM)."),
    surrogates: bool = typer.Option(False, help="The Clinician proposes stand-ins for "
                                                "concepts the vocabulary cannot map, for the "
                                                "concept review (needs the LLM)."),
    balance_advice: bool = typer.Option(False, help="The Clinician advises on confounders "
                                                    "the balance check flags (before any "
                                                    "outcome analysis), for design review "
                                                    "(needs the LLM)."),
    clinician_sheet: Path = typer.Option(None, help="A Clinician sheet already written for "
                                                    "this trial (e.g. a scored run's "
                                                    "<NCT>.clinician.json): its confounders go "
                                                    "to design review; no LLM call."),
    s8: bool = typer.Option(True, help="Apply the pre-registered S8 feasibility threshold "
                                       "at the gate (eval/SCORING.md R3)."),
    max_llm_calls: int = typer.Option(None, help="The Supervisor stops the run before an LLM "
                                                 "step once this many requests were made "
                                                 "(cache hits are free); default no cap."),
    repair: bool = typer.Option(False, help="The Repair agent's fixed rules fix the draft "
                                            "before design review (SCORING.md item 33)."),
    contrast: str = typer.Option(None, help="The published contrast 'A vs B' for the Repair "
                                            "agent; default: the trial's entry in "
                                            "eval/reference/replay_reference_values.json."),
    autonomy: bool = typer.Option(False, help="The autonomous arm's rules (SCORING.md item "
                                              "34): concepts chosen from record counts, and "
                                              "time zero by rule when the concept answer has "
                                              "no spec."),
    rulebook: bool = typer.Option(False, help="The secondary arm (SCORING.md item 38): the "
                                              "reviews are answered by rulebook-v1, and a "
                                              "stage pauses only for the items it flags. "
                                              "Needs --autonomy, not --auto."),
    pipeline: str = typer.Option("v1", help="v1 (items 33 to 38, the default) or v2 (SCORING "
                                            "item 39: data-v3, compiler-v2 with the severity "
                                            "set, statistician-v2's S-MI primary, "
                                            "rulebook-v2). Needs --autonomy for v2."),
):
    """Start a Replay. It stops at each clinician review; continue with `replay resume`."""
    if (nct is None) == (protocol is None):
        typer.echo("give exactly one of --nct or --protocol", err=True)
        raise typer.Exit(2)
    if literature is not None and clinician_sheet is not None:
        typer.echo("give at most one of --literature or --clinician-sheet", err=True)
        raise typer.Exit(2)
    policy = None
    if auto is not None:
        from agentic_tte.graph import AutoApprove

        policy = AutoApprove.model_validate_json(auto.read_text(encoding="utf-8"))
        typer.echo(f"AUTO-APPROVE for {', '.join(sorted(policy.stages))}: no human review of "
                   "those stages; the report will say so", err=True)  # fmt: skip
    out.mkdir(parents=True, exist_ok=True)
    if (out / "checkpoints.sqlite").exists():
        typer.echo(f"{out} already holds a run: use `replay resume` or a new directory", err=True)
        raise typer.Exit(2)
    run = {"out": str(out), "db": str(db), "vocab": str(vocab) if vocab else None,
           "classification": classification, "approved": approved, "design_hr": design_hr,
           "auto": policy.model_dump(mode="json") if policy else None,
           "abbreviations": str(abbreviations) if abbreviations else None,
           "bootstrap": bootstrap,
           "literature": str(literature) if literature else None, "surrogates": surrogates,
           "budget": {"max_llm_calls": max_llm_calls}, "balance_advice": balance_advice,
           "s8": s8, "clinician_sheet": str(clinician_sheet) if clinician_sheet else None,
           "clinician_sheet_sha256": (hashlib.sha256(clinician_sheet.read_bytes()).hexdigest()
                                      if clinician_sheet else None)}
    llm = None
    state: dict = {}
    if protocol is not None:
        state["protocol"] = json.loads(protocol.read_text(encoding="utf-8"))
    else:
        state["nct_id"] = nct
    if repair:
        trial = nct or (state["protocol"].get("source") or {}).get("nct_id")
        run |= {"repair": True, "contrast": contrast or _reference_contrast(trial)}
        typer.echo(f"Repair agent on; contrast: {run['contrast'] or 'none (arms flagged)'}",
                   err=True)  # fmt: skip
    run["autonomy"] = autonomy
    if pipeline not in ("v1", "v2") or (pipeline == "v2" and not autonomy):
        typer.echo("--pipeline is v1 or v2, and v2 needs --autonomy", err=True)
        raise typer.Exit(2)
    run["pipeline"] = pipeline
    if pipeline == "v2":
        typer.echo("PIPELINE v2 (SCORING item 39): data-v3, compiler-v2 with severity, "
                   "statistician-v2 (S-MI primary)", err=True)  # fmt: skip
    if rulebook and (not autonomy or policy is not None):
        typer.echo("--rulebook needs --autonomy and no --auto", err=True)
        raise typer.Exit(2)
    if rulebook:
        from agentic_tte.agents.rulebook import RULES_VERSION, RULES_VERSION_V2

        run["rulebook"] = RULES_VERSION_V2 if pipeline == "v2" else RULES_VERSION
        typer.echo(f"RULE BOOK {run['rulebook']}: reviews answered by rules; the run pauses "
                   "only for flagged items", err=True)  # fmt: skip
    (out / "run.json").write_text(json.dumps(run, indent=2), encoding="utf-8")
    if nct is not None or literature is not None or surrogates or balance_advice:
        from agentic_tte.llm import make_client

        llm = make_client(get_settings())
    graph, cfg = _replay_graph(run, llm)
    graph.invoke(state, cfg)
    _replay_pause(graph, cfg, out)


@replay_app.command("resume")
def replay_resume(
    out: Path = typer.Option(..., "--out", "-o", help="Run directory from `replay start`."),
    answer: Path = typer.Option(None, help="Answer file; by default the review's own files."),
):
    """Continue a Replay with the reviewer's answer to the open review."""
    from langgraph.types import Command

    run = json.loads((out / "run.json").read_text(encoding="utf-8"))
    stage = (out / "pending.txt").read_text(encoding="utf-8").strip()
    if answer is not None:
        value = json.loads(answer.read_text(encoding="utf-8"))
    elif stage == "concepts":
        value = {"decisions": json.loads((out / "decisions.json").read_text(encoding="utf-8")),
                 "spec": json.loads((out / "spec.json").read_text(encoding="utf-8"))}
    else:
        value = json.loads((out / f"{stage}.json").read_text(encoding="utf-8"))
    who = value.get("reviewer") if stage != "concepts" else value["decisions"].get("reviewer")
    if not (who or "").strip():
        typer.echo(f"the {stage} answer needs a reviewer", err=True)
        raise typer.Exit(2)
    flags_file = out / "rulebook_flags.json"
    if flags_file.exists():  # the rule book flagged items: a reason for each (item 38)
        from agentic_tte.agents.rulebook import check_reasons

        reasons = json.loads((out / "rulebook.json").read_text(encoding="utf-8"))
        missing = check_reasons(json.loads(flags_file.read_text(encoding="utf-8")), reasons)
        if missing:
            typer.echo(f"give a reason in {out}/rulebook.json for {missing}", err=True)
            raise typer.Exit(2)
        value["rulebook_reasons"] = reasons
    llm = None
    if run.get("surrogates") or run.get("balance_advice"):  # the Clinician can run again
        from agentic_tte.llm import make_client

        llm = make_client(get_settings())
    graph, cfg = _replay_graph(run, llm)
    graph.invoke(Command(resume=value), cfg)
    (out / "pending.txt").unlink()
    if flags_file.exists():  # keep the answered flags, by stage and time
        from datetime import UTC, datetime

        stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%S")
        flags_file.rename(out / f"rulebook_{stage}_{stamp}_flags.json")
        (out / "rulebook.json").rename(out / f"rulebook_{stage}_{stamp}_reasons.json")
    _replay_pause(graph, cfg, out)


@replay_app.command("stop")
def replay_stop(
    out: Path = typer.Option(..., "--out", "-o", help="Run directory waiting for a review."),
    reviewer: str = typer.Option(..., help="Your name, recorded with the stop."),
    reason: str = typer.Option(..., help="Why the run ends here, in your words."),
):
    """End a run that waits for a review as a failure (status `stopped`), with your reason:
    for example when a rule says the trial fails (SCORING.md item 38, RB-C2 and RB-C3). Writes
    result.json and report.md; the checkpoints and review files are kept. Nothing else runs."""
    from datetime import UTC, datetime

    from agentic_tte.graph.replay import result

    pending_file = out / "pending.txt"
    if not pending_file.exists():
        typer.echo(f"{out} is not waiting for a review: nothing to stop", err=True)
        raise typer.Exit(2)
    if not reviewer.strip() or not reason.strip():
        typer.echo("a stop needs a reviewer and a reason", err=True)
        raise typer.Exit(2)
    stage = pending_file.read_text(encoding="utf-8").strip()
    flags_file = out / "rulebook_flags.json"
    flags = json.loads(flags_file.read_text(encoding="utf-8")) if flags_file.exists() else []
    if flags:  # the rule book flagged items: a reason for each, as for a resume (item 38)
        from agentic_tte.agents.rulebook import check_reasons

        reasons = json.loads((out / "rulebook.json").read_text(encoding="utf-8"))
        missing = check_reasons(flags, reasons)
        if missing:
            typer.echo(f"give a reason in {out}/rulebook.json for {missing}", err=True)
            raise typer.Exit(2)
    run = json.loads((out / "run.json").read_text(encoding="utf-8"))
    graph, cfg = _replay_graph(run)
    state = graph.get_state(cfg).values
    now = datetime.now(UTC)
    why = f"stopped at the {stage} review by {reviewer}: {reason}"
    res = {**result(state), "status": "stopped", "stop_reason": why, "analysis": None}
    (out / "result.json").write_text(json.dumps(res, indent=2, default=str), encoding="utf-8")
    (out / "stop.json").write_text(json.dumps({
        "stage": stage, "reviewer": reviewer, "reason": reason, "at": now.isoformat(),
        "flags": [f["id"] for f in flags]}, indent=2), encoding="utf-8")  # fmt: skip
    (out / "report.md").write_text(
        f"# Replay stopped\n\n**Status:** stopped (a failure; SCORING.md item 33)\n\n"
        f"The run ended at the {stage} review, by {reviewer} on {now:%Y-%m-%d}: {reason}\n\n"
        + ("Flags answered: " + ", ".join(f["id"] for f in flags) + "\n\n" if flags else "")
        + "No analysis was run. The checkpoints and the review files are kept in this "
          "directory.\n", encoding="utf-8")  # fmt: skip
    pending_file.unlink()
    if flags:
        stamp = now.strftime("%Y%m%dT%H%M%S")
        flags_file.rename(out / f"rulebook_{stage}_{stamp}_flags.json")
        (out / "rulebook.json").rename(out / f"rulebook_{stage}_{stamp}_reasons.json")
    typer.echo(f"run stopped: report in {out}/report.md", err=True)


@replay_app.command("sensitivity")
def replay_sensitivity(
    out: Path = typer.Option(..., "--out", "-o", help="A finished, analysed Replay run."),
    quick: bool = typer.Option(False, hidden=True, help="Tests only: tiny MI and bootstrap."),
):
    """SCORING.md item 37 on one finished run: S-P, S-W and S-MI from its own analysis frame
    and settings, written to <run>/sensitivity/. The Replay is not rerun and its result is
    unchanged. Prints no estimate: they stay in sensitivity.json for the Concordance agent."""
    import os
    import socket
    import sqlite3
    import subprocess
    from datetime import UTC, datetime

    from langgraph.checkpoint.sqlite import SqliteSaver

    from agentic_tte.agents.statistician import sensitivity
    from agentic_tte.graph.replay import _confounders, _p
    from agentic_tte.omop.compiler import CompiledCohort
    from agentic_tte.stats import sensitivity as sens

    res_file, dest = out / "result.json", out / "sensitivity"
    if not res_file.exists() or not json.loads(res_file.read_text("utf-8")).get("analysis"):
        typer.echo(f"{out}: no analysed result, nothing to do", err=True)
        raise typer.Exit(0)
    if dest.exists():
        typer.echo(f"{dest} exists: item 37 runs once per run (move it aside, with its reason, "
                   "to run it again)", err=True)  # fmt: skip
        raise typer.Exit(2)
    run = json.loads((out / "run.json").read_text(encoding="utf-8"))
    saver = SqliteSaver(sqlite3.connect(str(out / "checkpoints.sqlite"), check_same_thread=False))
    state = saver.get_tuple({"configurable": {"thread_id": "replay"}}).checkpoint[
        "channel_values"]
    cc = CompiledCohort.model_validate(state["compiled"])
    con = _open_db(Path(run["db"]), Path(run["vocab"]) if run.get("vocab") else None)
    frame = con.execute(cc.frame_sql).df()  # stays here; only aggregates are written
    started = datetime.now(UTC)
    settings = ({"sw_bootstrap": 10, "mi": {"m": 2, "iterations": 2, "n_bootstrap": 10}}
                if quick else {})  # fmt: skip
    res = sensitivity(frame, _p(state), confounders=_confounders(cc),
                      horizon_days=cc.horizon_days,
                      active_comparator=cc.design == "active_comparator", **settings)
    dest.mkdir()
    (dest / "sensitivity.json").write_text(res.model_dump_json(indent=2), encoding="utf-8")
    (dest / "sensitivity.md").write_text(res.to_markdown(), encoding="utf-8")
    try:
        commit = subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True,
                                text=True, check=False).stdout.strip() or "unknown"  # fmt: skip
    except OSError:
        commit = "unknown"
    mi = settings.get("mi") or {"m": sens.MI_IMPUTATIONS, "iterations": sens.MI_ITERATIONS,
                                "n_bootstrap": sens.MI_BOOTSTRAP}  # fmt: skip
    (dest / "manifest.txt").write_text("\n".join([
        "item=SCORING.md 37 (confirmed 2026-12-04)",
        f"job={os.environ.get('SLURM_JOB_ID', 'local')}", f"node={socket.gethostname()}",
        f"git_commit={commit}", f"run={out}", f"cdm={run['db']}",
        f"settings={'QUICK (tests only, not scored)' if quick else 'pre-registered'}",
        f"mi_imputations={mi['m']} mi_iterations={mi['iterations']} "
        f"mi_bootstrap={mi['n_bootstrap']} mi_seed={sens.MI_SEED}",
        f"sw_bootstrap={settings.get('sw_bootstrap') or sens.SW_BOOTSTRAP}",
        f"started={started.isoformat()}", f"finished={datetime.now(UTC).isoformat()}",
        ""]), encoding="utf-8")  # fmt: skip
    typer.echo(f"sensitivity done: {dest}/ (S-P, S-W, S-MI; no estimate printed)", err=True)


@replay_app.command("design-answer")
def replay_design_answer(
    out: Path = typer.Option(..., "--out", "-o", help="Run directory waiting for design review."),
    reviewer: str = typer.Option(..., help="Your name, recorded with the review."),
    treatment: str = typer.Option(None, help="Label of the treatment arm; every other kept arm "
                                             "becomes a comparator."),
    drop_arm: list[str] = typer.Option(None, help="Arm label to remove. Repeatable."),
    drop_component: list[str] = typer.Option(None, help="Remove the components whose name "
                                                        "contains this text, in every kept "
                                                        "arm. Repeatable."),
    drop_criterion: list[str] = typer.Option(None, help="Eligibility criterion ID(s) to remove, "
                                                        "e.g. E25 or E25,E26. Repeatable."),
    grace: str = typer.Option(None, help="Grace period of the treatment arm, e.g. '24 hour'."),
    no_value: list[str] = typer.Option(None, help="Remove the value constraint of ID or ID.n "
                                                  "(n-th atom). Repeatable."),
    value: list[str] = typer.Option(None, help="Set a threshold in the data's unit, e.g. "
                                               "'E11.1=< 30 K/uL'. Repeatable."),
    window: list[str] = typer.Option(None, help="Set the time window: 'I2.1=before', "
                                                "'I5.1=within 6 hour before' or 'E7=none'. "
                                                "Repeatable."),
    drop_atom: list[str] = typer.Option(None, help="Remove one atom, e.g. I5.3. Repeatable."),
    atom_logic: list[str] = typer.Option(None, help="All or any atom must hold, e.g. "
                                                    "'I5=any'. Repeatable."),
    dry_run: bool = typer.Option(False, help="Show the result without writing design.json."),
):
    """Write design.json for the open design review from your decisions, checked against the
    protocol schema; then run `replay resume`. Confounders stay the Clinician's proposal
    unless you edit "confounders" in the file."""
    from agentic_tte.graph.answers import design_answer, parse_duration

    stage = (out / "pending.txt").read_text(encoding="utf-8").strip()
    if stage != "design":
        typer.echo(f"{out} is waiting for the {stage} review, not design", err=True)
        raise typer.Exit(2)
    protocol = json.loads((out / "protocol.json").read_text(encoding="utf-8"))
    template = json.loads((out / "design.json").read_text(encoding="utf-8"))
    criteria = tuple(i.strip() for x in drop_criterion or [] for i in x.split(",") if i.strip())
    edits = tuple((op, s) for op, given in (("no-value", no_value), ("value", value),
                                            ("window", window), ("drop-atom", drop_atom),
                                            ("atom-logic", atom_logic))
                  for s in given or [])  # fmt: skip
    try:
        answer, summary = design_answer(
            protocol, template, reviewer, treatment=treatment, drop_arms=tuple(drop_arm or ()),
            drop_components=tuple(drop_component or ()), drop_criteria=criteria,
            grace=parse_duration(grace) if grace else None, criterion_edits=edits)  # fmt: skip
    except ValueError as e:
        typer.echo(f"not written: {e}", err=True)
        raise typer.Exit(2) from e
    typer.echo("\n".join(summary))
    if dry_run:
        typer.echo("dry run: design.json not changed", err=True)
        return
    (out / "design.json").write_text(json.dumps(answer, indent=2), encoding="utf-8")
    typer.echo(f"wrote {out}/design.json; then run: bash hpc/replay_core.sh resume "
               f"{out.name}", err=True)


@app.command()
def gate(
    protocol: Path,
    db: Path = typer.Option(..., help="OMOP CDM database (DuckDB file)."),
    book: Path = typer.Option(None, help="Reviewed concept-set book (approved sets are used)."),
    classification: str = typer.Option(..., help="synthetic, deidentified, limited, identified"),
    approved: bool = typer.Option(False, help="Storage/compute approved for this classification."),
    vocab: Path = typer.Option(None, help="Athena vocabulary download."),
    compiled: Path = typer.Option(None, help="compile.json from `agentic-tte compile`: runs "
                                             "the feasibility check."),
    design_hr: float = typer.Option(None, help="Hazard ratio to power the feasibility check."),
):
    """Run the Data Support Gate and print its report. Exits 1 if the run is blocked."""
    from agentic_tte.omop import DataContext, run_gate
    from agentic_tte.omop.attrition import attrition
    from agentic_tte.omop.compiler import CompiledCohort
    from agentic_tte.omop.concept_sets import ConceptSetBook
    from agentic_tte.protocol import TargetTrialProtocol

    p = TargetTrialProtocol.model_validate_json(protocol.read_text(encoding="utf-8"))
    sets = None
    if book is not None:
        sets = ConceptSetBook.model_validate_json(book.read_text(encoding="utf-8")).gate_sets()
    con = _open_db(db, vocab)
    rep = cc = None
    if compiled is not None:
        cc = CompiledCohort.model_validate_json(compiled.read_text(encoding="utf-8"))
        if cc.protocol_hash != p.content_hash():
            typer.echo("compile.json was compiled from a different protocol version", err=True)
            raise typer.Exit(2)
        rep = attrition(con, cc)
    report = run_gate(con, p, concept_sets=sets, attrition=rep, design_hr=design_hr,
                      compiled=cc, context=DataContext(data_classification=classification,
                                          approved_by_rcss=approved))  # fmt: skip
    typer.echo(report.to_markdown())
    if report.blocks_run:
        raise typer.Exit(1)


if __name__ == "__main__":
    app()
