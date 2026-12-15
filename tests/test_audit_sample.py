"""eval/audit_sample.py: the clinician-audit export and workbook (SCORING item 46)."""

import json
import sys
from pathlib import Path

from openpyxl import load_workbook
from typer.testing import CliRunner

from agentic_tte.cli import app
from agentic_tte.graph import AutoApprove
from agentic_tte.synth import omop as so
from agentic_tte.synth.dgp import Scenario, generate
from tests.test_replay_graph import CONFOUNDERS, SPEC

sys.path.insert(0, str(Path(__file__).parents[1] / "eval"))
import audit_sample  # noqa: E402

PROTO = Path(__file__).parent / "fixtures" / "protocols" / "NCT04134403.final-H100.qwen3-32b.json"


def test_export_and_workbook(tmp_path):
    db = tmp_path / "synth.duckdb"
    so.write_duckdb(so.to_omop(generate(Scenario(n=600, horizon_days=90.0),
                                        with_truth=False)), db).close()  # fmt: skip
    policy = tmp_path / "policy.json"
    policy.write_text(AutoApprove(spec=SPEC, design={"confounders": CONFOUNDERS})
                      .model_dump_json(), encoding="utf-8")  # fmt: skip
    runs = tmp_path / "runs"
    for run in audit_sample.RUNS.values():
        r = CliRunner().invoke(app, ["replay", "start", "-o", str(runs / run / "NCT04134403"),
                                     "--db", str(db), "--protocol", str(PROTO),
                                     "--classification", "synthetic", "--auto", str(policy),
                                     "--bootstrap", "0"])  # fmt: skip
        assert r.exit_code == 0, r.output
    res = audit_sample.export(tmp_path / "export.json", runs)
    assert res["sample"] == ["NCT04134403"] and len(res["trials"]) == 2
    t = res["trials"][0]
    assert t["criteria"] and t["concepts"] and t["design"]["confounders"] != "(none)"
    assert t["design"]["treatment"] and "nct_id" not in t["design"]
    text = (tmp_path / "export.json").read_text("utf-8")
    assert "person_id" not in text and '"hr"' not in text  # no rows, no estimate
    json.loads(text)
    wb = load_workbook(audit_sample.build(tmp_path / "export.json", tmp_path / "audit.xlsx"))
    assert {"Instructions", "Auditor", "Design", "Criteria", "Concepts",
            "Flagged reviews", "Agent notes"} <= set(wb.sheetnames)
    ws = wb["Concepts"]
    assert ws.cell(1, ws.max_column - 1).value == "Audit rating" and ws.max_row > 1
