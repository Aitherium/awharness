"""Unit tests for awharness umbrella stack."""

from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from typing import Any

from awharness import (
    COGNITIVE_BRICKS,
    HARNESS_PARTS,
    bring_up,
    probe_stack,
    resolve_control_plane,
)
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
    assert {"awembed", "awswarm", "awevolve", "awgym"}.issubset(part_names)


def test_cli_parts_json(capsys: Any) -> None:
    rc = main(["parts", "--json"])
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["total_parts"] == len(HARNESS_PARTS)


def test_cli_doctor_json_includes_control_plane(capsys: Any) -> None:
    rc = main(["doctor", "--no-daemons", "--json"])
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["total_parts"] == len(HARNESS_PARTS)
    assert "control_plane" in payload
    assert payload["control_plane"]["genesis_api_base"].startswith("http")


def test_probe_stack_no_daemons() -> None:
    report = probe_stack(check_daemons=False)
    assert len(report.parts) == len(HARNESS_PARTS)
    assert report.daemons == {}


def test_probe_stack_honors_daemon_env_urls(monkeypatch: Any) -> None:
    class _HealthHandler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: Any) -> None:
            return

        def do_GET(self) -> None:
            body = json.dumps({"ok": True, "path": self.path}).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    srv = HTTPServer(("127.0.0.1", 0), _HealthHandler)
    port = srv.server_address[1]
    th = threading.Thread(target=srv.serve_forever, daemon=True)
    th.start()
    try:
        monkeypatch.setenv("AITHER_HARNESS_URL", f"http://127.0.0.1:{port}")
        monkeypatch.setenv("AITHER_WM_FAST_URL", "http://127.0.0.1:1")
        monkeypatch.setenv("AITHER_ROUTER_URL", "http://127.0.0.1:1")
        report = probe_stack(check_daemons=True)
        assert report.daemons["awsh_daemon"]["ok"] is True
        assert report.daemons["awsh_daemon"]["body"]["path"] == "/health"
        assert report.daemons["awwm_v2_fast"]["ok"] is False
    finally:
        srv.shutdown()
        srv.server_close()


def test_control_plane_resolution_guards_mcp_only_endpoints(monkeypatch: Any) -> None:
    import sys

    monkeypatch.setitem(sys.modules, "adk", None)
    monkeypatch.setitem(sys.modules, "adk.control_plane", None)
    monkeypatch.setenv("AITHER_GENESIS_URL", "https://mcp.aitherium.com")
    monkeypatch.setenv("AITHER_API_URL", "http://127.0.0.1:8182")
    monkeypatch.setenv("AITHER_GATEWAY_URL", "http://127.0.0.1:badport")
    monkeypatch.setenv("AITHER_PORTAL_URL", "https://mcp.aitherium.com")
    cp = resolve_control_plane()
    assert cp["genesis_api_base"] == "https://api.aitherium.com/api/genesis"
    assert cp["source"] == "portal_default"


def test_probe_stack_rejects_non_http_daemon_scheme(monkeypatch: Any) -> None:
    monkeypatch.setenv("AITHER_HARNESS_URL", "file:///etc/passwd")
    monkeypatch.setenv("AITHER_WM_FAST_URL", "http://127.0.0.1:1")
    monkeypatch.setenv("AITHER_ROUTER_URL", "http://127.0.0.1:1")
    report = probe_stack(check_daemons=True)
    assert report.daemons["awsh_daemon"]["ok"] is False
    assert "scheme" in report.daemons["awsh_daemon"]["error"]


def test_bring_up_dry_run_and_missing_adk(monkeypatch: Any) -> None:
    import shutil

    monkeypatch.setattr(shutil, "which", lambda _name: None)
    res = bring_up(dry_run=True)
    assert res["ok"] is False
    assert res["installed"] is False
    assert res["hint"] == "pip install awdk"
