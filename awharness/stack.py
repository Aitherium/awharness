"""Super agent harness stack discovery, daemon probes, and bring-up."""

from __future__ import annotations

import importlib.metadata
import importlib.util
import json
import logging
import shutil
import subprocess
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from typing import Any

logger = logging.getLogger("awharness.stack")

COGNITIVE_BRICKS: tuple[str, ...] = (
    "awpredict",
    "awm",
    "awgraph",
    "awrepl",
    "awrecurse",
    "awgit",
    "awrise",
    "awneuron",
    "microsec",
)

# (id, python_module, cli_candidates, category, install_hint)
HARNESS_PARTS: tuple[tuple[str, str, tuple[str, ...], str, str], ...] = (
    ("awdk", "adk", ("adk",), "core", "pip install awdk"),
    ("awsh", "hermes_cli", ("awsh",), "core", "uv tool install awsh-tui"),
    ("awpredict", "awpredict", ("awpredict",), "cognitive", "pip install awpredict>=0.3.0"),
    ("awm", "awm", ("awm",), "cognitive", "pip install awm"),
    ("awgraph", "awgraph", ("awgraph",), "cognitive", "pip install awgraph"),
    ("awrepl", "awrepl", ("awrepl",), "cognitive", "pip install awrepl"),
    ("awrecurse", "awrecurse", ("awrecurse",), "cognitive", "pip install awrecurse"),
    ("awgit", "awgit", ("awgit",), "cognitive", "pip install awgit"),
    ("awrise", "awrise", ("awrise",), "cognitive", "pip install awrise"),
    ("awneuron", "awneuron", ("awneuron",), "cognitive", "pip install awneuron"),
    (
        "microsec",
        "awpatch",
        ("awzeal-microsec", "awnix-microsec-verify", "awpatch"),
        "security",
        "pip install awpatch",
    ),
    ("awmodel", "awmodel", ("awmodel",), "umbrella", "pip install awmodel"),
    ("awengine", "awengine", ("awengine",), "umbrella", "pip install awengine"),
    ("awpermit", "awpermit", ("awpermit",), "governance", "pip install awpermit"),
    ("awrelay", "awrelay", ("awrelay",), "governance", "pip install awrelay"),
    ("awrun", "awrun", ("awrun",), "governance", "pip install awrun"),
    ("awnode", "awnode", ("awnode",), "runtime", "pip install awnode"),
    ("awskills", "awskills", ("awskills",), "context", "pip install awskills"),
)


@dataclass
class PartStatus:
    """Installed / reachable status of one harness part."""

    name: str
    category: str
    installed: bool
    version: str = ""
    cli_path: str = ""
    install_hint: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "category": self.category,
            "installed": self.installed,
            "version": self.version,
            "cli_path": self.cli_path,
            "install_hint": self.install_hint,
        }


@dataclass
class StackReport:
    """Complete awharness readiness report across bricks and local daemons."""

    parts: list[PartStatus] = field(default_factory=list)
    daemons: dict[str, dict[str, Any]] = field(default_factory=dict)

    @property
    def installed_count(self) -> int:
        return sum(1 for p in self.parts if p.installed)

    def to_dict(self) -> dict[str, Any]:
        return {
            "ok": self.installed_count > 0,
            "installed_count": self.installed_count,
            "total_parts": len(self.parts),
            "parts": [p.to_dict() for p in self.parts],
            "daemons": self.daemons,
        }


def _pkg_version(module_name: str, dist_name: str) -> str:
    for candidate in (dist_name, module_name):
        try:
            return importlib.metadata.version(candidate)
        except importlib.metadata.PackageNotFoundError:
            continue
    return ""


def _probe_http(url: str, timeout: float = 0.8) -> dict[str, Any]:
    try:
        req = urllib.request.Request(url, headers={"Accept": "application/json"})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
            try:
                body = json.loads(raw)
            except ValueError:
                body = {"raw": raw[:120]}
            return {"ok": resp.status == 200, "url": url, "body": body}
    except (OSError, urllib.error.URLError) as exc:
        logger.debug("Daemon probe failed (%s): %s", url, exc)
        return {"ok": False, "url": url, "error": str(exc)}


def probe_stack(*, check_daemons: bool = True) -> StackReport:
    """Inspect every composed brick and local harness/world-model daemon."""
    parts: list[PartStatus] = []
    for name, mod, clis, category, hint in HARNESS_PARTS:
        cli_path = ""
        for exe in clis:
            found = shutil.which(exe)
            if found:
                cli_path = found
                break
        mod_ok = importlib.util.find_spec(mod) is not None
        ver = _pkg_version(mod, name) if mod_ok else ""
        parts.append(
            PartStatus(
                name=name,
                category=category,
                installed=bool(mod_ok or cli_path),
                version=ver,
                cli_path=cli_path,
                install_hint=hint,
            )
        )

    daemons: dict[str, dict[str, Any]] = {}
    if check_daemons:
        daemons = {
            "awsh_daemon": _probe_http("http://127.0.0.1:8362/health"),
            "awwm_v2_fast": _probe_http("http://127.0.0.1:8129/health"),
            "router": _probe_http("http://127.0.0.1:8150/health"),
        }
    return StackReport(parts=parts, daemons=daemons)


def bring_up(*, dry_run: bool = False) -> dict[str, Any]:
    """Delegate harness bring-up to ``adk harness up`` when installed."""
    adk_bin = shutil.which("adk")
    cmd = [adk_bin, "harness", "up"] if adk_bin else ["adk", "harness", "up"]
    if dry_run or not adk_bin:
        return {
            "ok": bool(adk_bin),
            "dry_run": dry_run,
            "command": cmd,
            "installed": bool(adk_bin),
            "hint": "pip install awdk" if not adk_bin else "ready",
        }
    try:
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=30,
            check=False,
        )
        return {
            "ok": proc.returncode == 0,
            "returncode": proc.returncode,
            "stdout": proc.stdout.strip()[:1200],
            "stderr": proc.stderr.strip()[:600],
        }
    except (OSError, subprocess.SubprocessError) as exc:
        logger.debug("awharness bring_up failed: %s", exc)
        return {"ok": False, "error": str(exc)}
