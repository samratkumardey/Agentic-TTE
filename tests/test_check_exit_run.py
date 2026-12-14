import importlib.util
import json
from pathlib import Path

spec = importlib.util.spec_from_file_location(
    "check_exit_run", Path(__file__).resolve().parents[1] / "eval" / "check_exit_run.py"
)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)

LOG = (
    "[trialist] criterion_parsed: {}\n[trialist] dropped: {\"element\": \"grace_period\"}\n"
    "[llm] calls=15 cache_hits={hits} prompt_tokens=100 completion_tokens=20\n"
)


def _run(root, model, rep, *, gpu="NVIDIA H100 80GB HBM3, 81559 MiB", commit="f9f7185",
         hits=0, restart=0, schema=2, trials=("NCT1", "NCT2"), finished=True):  # fmt: skip
    run = root / model / f"rep{rep}"
    run.mkdir(parents=True)
    lines = [f"model={model}", f"replicate={rep}", f"gpu={gpu}", f"git_commit={commit}",
             "ollama_version={\"version\":\"0.40.3\"}", f"restart_count={restart}",
             f"trials={' '.join(trials)}", "started=2026-10-24T10:00:00"]  # fmt: skip
    if finished:
        lines.append("finished=2026-10-24T11:00:00 failed=0")
    (run / "manifest.txt").write_text("\n".join(lines) + "\n")
    for t in trials:
        p = {"schema_version": schema, "provenance": {"prompt_version": "trialist-v2"}}
        (run / f"{t}.protocol.json").write_text(json.dumps(p))
        (run / f"{t}.log").write_text(LOG.replace("{hits}", str(hits)))


def test_clean_run_passes(tmp_path):
    for rep in (1, 2):
        _run(tmp_path, "qwen3_32b", rep)
        _run(tmp_path, "gpt-oss_20b", rep)
    rows, problems = mod.check(tmp_path)
    assert problems == []
    assert len(rows) == 4
    assert rows[0]["calls"] == 30 and rows[0]["dropped"] == 2 and rows[0]["protocols"] == 2


def test_detects_mixed_gpu_cache_hits_v1_and_dirty(tmp_path):
    _run(tmp_path, "qwen3_32b", 1)
    _run(tmp_path, "qwen3_32b", 2, gpu="NVIDIA A100-SXM4-80GB, 81920 MiB", hits=3)
    _run(tmp_path, "medgemma", 1, schema=1, commit="f9f7185-dirty", finished=False)
    _, problems = mod.check(tmp_path)
    text = "\n".join(problems)
    assert "runs differ in gpu" in text
    assert "has 3 cache hits, 0 explained" in text
    assert "schema_version 1" in text
    assert "uncommitted changes" in text
    assert "no 'finished' line" in text


def _study(nct, exclusions):
    return {"protocolSection": {
        "identificationModule": {"nctId": nct, "briefTitle": nct},
        "eligibilityModule": {"eligibilityCriteria":
                              "Inclusion Criteria:\n\n* Septic shock\n\nExclusion Criteria:\n\n"
                              + "\n".join(f"* {e}" for e in exclusions)}}}  # fmt: skip


def test_repeated_requests_within_a_run_explain_cache_hits(tmp_path):
    """Exit run: NCT03592693 repeats "Age < 18 years" and "Pregnant" from earlier trials, so a
    fresh cache answers them; that is not a stale cache."""
    ctgov = tmp_path / "ctgov"
    ctgov.mkdir()
    (ctgov / "NCT1.json").write_text(json.dumps(_study("NCT1", ["Pregnant"])))
    (ctgov / "NCT2.json").write_text(json.dumps(_study("NCT2", ["Pregnant", "Prisoners"])))
    runs = tmp_path / "runs"
    _run(runs, "qwen3_32b", 1)  # NCT2's log reports 0 hits: fine
    rows, problems = mod.check(runs, ctgov)
    assert problems == [] and rows[0]["expected_repeats"] == 2  # inclusion + "Pregnant"
    assert mod.expected_repeats(["NCT1", "NCT2"], ctgov) == {"NCT1": 0, "NCT2": 2}
    _run(runs, "medgemma", 1, hits=3)  # 3 hits per trial: NCT1 can explain none
    _, problems = mod.check(runs, ctgov)
    assert any("NCT1 has 3 cache hits, 0 explained" in p for p in problems)
    assert any("NCT2 has 3 cache hits, 2 explained" in p for p in problems)


def test_missing_protocol_reports_the_cause(tmp_path):
    _run(tmp_path, "gpt-oss_20b", 1)
    run = tmp_path / "gpt-oss_20b" / "rep1"
    (run / "NCT2.protocol.json").unlink()
    (run / "NCT2.log").write_text("Traceback ...\nReadTimeout: timed out\n")
    rows, problems = mod.check(tmp_path)
    assert rows[0]["missing"] == {"NCT2": "ReadTimeout"}
    assert any("missing NCT2.protocol.json (ReadTimeout)" in p for p in problems)


def test_cache_hits_allowed_after_preemption(tmp_path):
    _run(tmp_path, "qwen3_32b", 1, hits=5, restart=1)
    _, problems = mod.check(tmp_path)
    assert problems == []


def test_clinician_runs_are_checked_for_sheets(tmp_path):
    for rep in (1, 2):
        run = tmp_path / "qwen3_32b" / f"rep{rep}"
        run.mkdir(parents=True)
        (run / "manifest.txt").write_text(
            "task=clinician\nmodel=qwen3:32b\nreplicate=1\ngpu=A100\ngit_commit=96f7fdf\n"
            "restart_count=0\ntrials=NCT1 NCT2\nstarted=x\nfinished=y\n")
        for t in ("NCT1", "NCT2"):
            sheet = {"items": [{"name": "age"}], "cutoff": "2017-10-22"} if t == "NCT1" else {}
            (run / f"{t}.clinician.json").write_text(json.dumps(sheet))
            (run / f"{t}.log").write_text("[llm] calls=1 cache_hits=0 prompt_tokens=5 "
                                          "completion_tokens=2\n")
    rows, problems = mod.check(tmp_path)
    assert rows[0]["protocols"] == 2 and not any("protocol.json" in p for p in problems)
    assert sum("NCT2.clinician.json: no confounders" in p for p in problems) == 2
    assert sum("no literature cutoff" in p for p in problems) == 2
