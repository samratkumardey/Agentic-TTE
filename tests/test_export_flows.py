"""eval/export_flows.py: routes, reviews and case reports from run checkpoints."""

import json
import sys
from pathlib import Path

from typer.testing import CliRunner

from agentic_tte.cli import app
from agentic_tte.graph import AutoApprove
from agentic_tte.synth import omop as so
from agentic_tte.synth.dgp import Scenario, generate
from tests.test_replay_graph import CONFOUNDERS, SPEC

sys.path.insert(0, str(Path(__file__).parents[1] / "eval"))
import export_flows  # noqa: E402

PROTO = Path(__file__).parent / "fixtures" / "protocols" / "NCT04134403.final-H100.qwen3-32b.json"


def test_export_flows(tmp_path):
    db = tmp_path / "synth.duckdb"
    so.write_duckdb(so.to_omop(generate(Scenario(n=600, horizon_days=90.0),
                                        with_truth=False)), db).close()  # fmt: skip
    policy = tmp_path / "policy.json"
    policy.write_text(AutoApprove(spec=SPEC, design={"confounders": CONFOUNDERS})
                      .model_dump_json(), encoding="utf-8")  # fmt: skip
    runs = tmp_path / "runs"
    r = CliRunner().invoke(app, ["replay", "start", "-o", str(runs / "run-a" / "NCT04134403"),
                                 "--db", str(db), "--protocol", str(PROTO),
                                 "--classification", "synthetic", "--auto", str(policy),
                                 "--bootstrap", "0"])  # fmt: skip
    assert r.exit_code == 0, r.output
    res = export_flows.export(tmp_path / "flows.json", runs, runs=("run-a",),
                              cases=("NCT04134403",))
    t = res["runs"]["run-a"]["NCT04134403"]
    assert t["routes"] and {"after", "to", "reason"} <= set(t["routes"][0])
    assert t["routes"][0]["after"] == "start" and t["routes"][-1]["to"] == "end"
    assert t["status"] == "auto_approved" and "report_md" in t
    text = (tmp_path / "flows.json").read_text("utf-8")
    assert "person_id" not in text
    json.loads(text)
