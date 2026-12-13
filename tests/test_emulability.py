"""SCORING item 40, E-A: the labels template and its completeness check."""

import importlib.util
import sys
from pathlib import Path

_spec = importlib.util.spec_from_file_location(
    "emulability", Path(__file__).parents[1] / "eval/emulability.py")
em = importlib.util.module_from_spec(_spec)
sys.modules["emulability"] = em
_spec.loader.exec_module(em)


def test_template_holds_the_22_trials_and_no_pipeline_output():
    d = em.template()
    assert len(d["trials"]) == 22
    assert sum(t["set"] == "core" for t in d["trials"]) == 12
    assert {t["nct_id"] for t in d["trials"] if t["set"] == "breadth"} == set(em.BREADTH)
    keys = {k for t in d["trials"] for k in t}
    assert keys == {"nct_id", "acronym", "title", "set", "registry", "components", "notes"}
    assert len(em.problems(d)) == 1 + 22 * 4 * 2


def test_check_and_trial_label():
    d = em.template()
    d["rater"] = {"name": "A", "role": "ICU physician", "date": "2026-12-14"}
    for t in d["trials"]:
        for c in t["components"].values():
            c.update(label="emulable", reason="recorded")
    assert em.problems(d) == []
    t = d["trials"][0]
    assert em.trial_label(t) == "emulable"
    t["components"]["primary_outcome"]["label"] = "not_emulable"
    assert em.trial_label(t) == "not_emulable"
    t["components"]["treatment"]["label"] = "maybe"
    assert any("treatment: label" in p for p in em.problems(d))
    d["trials"].pop()
    assert any("trial missing" in p for p in em.problems(d))
