"""Unit tests for awharness umbrella stack."""

from __future__ import annotations

import json

from awharness import COGNITIVE_BRICKS, HARNESS_PARTS, probe_stack
from awharness.cli import main


def test_cognitive_bricks_include_all_core_bricks_and_microsec() -> None:
    expected = {
        "awpredict",
        "awm",
        "awgraph",
        "awrepl",
        "awrecurse",
        "awgit",
        "awrise",
        "awneuron",
        "microsec",
    }
    assert expected.issubset(set(COGNITIVE_BRICKS))
    part_names = {row[0] for row in HARNESS_PARTS}
    assert expected.issubset(part_names)
    assert {"awdk", "awsh", "awmodel", "awengine"}.issubset(part_names)


def test_cli_parts_json(capsys: object) -> None:
    rc = main(["parts", "--json"])
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)  # type: ignore[attr-defined]
    assert payload["total_parts"] == len(HARNESS_PARTS)


def test_probe_stack_no_daemons() -> None:
    report = probe_stack(check_daemons=False)
    assert len(report.parts) == len(HARNESS_PARTS)
    assert report.daemons == {}
