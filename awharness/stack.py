"""Super agent harness stack discovery, daemon probes, and bring-up."""

from __future__ import annotations

import importlib.metadata
import importlib.util
import json
import logging
import os
import shutil
import subprocess
import urllib.error
import urllib.parse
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
    ("awsh", "aither_cli", ("awsh", "aither"), "core", "uv tool install awsh-tui"),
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
    ("awembed", "awembed", ("awembed",), "ml_eval", "pip install awembed"),
    ("awswarm", "awswarm", ("awswarm",), "ml_eval", "pip install awswarm"),
    ("awevolve", "awevolve", ("awevolve",), "ml_eval", "pip install awevolve"),
    ("awgym", "awgym", ("awgym",), "ml_eval", "pip install awgym"),
    ("awpermit", "awpermit", ("awpermit",), "governance", "pip install awpermit"),
    ("awrelay", "awrelay", ("awrelay",), "governance", "pip install awrelay"),
    ("awrun", "awrun", ("awrun",), "governance", "pip install awrun"),
    ("awnode", "awnode", ("awnode",), "runtime", "pip install awnode"),
    ("awskills", "awskills", ("awskills",), "context", "pip install awskills"),
)

_MODULE_FALLBACKS: dict[str, tuple[str, ...]] = {
    "awsh": ("aither_cli", "aither_agent", "hermes_cli"),
}

_DIST_ALIASES: dict[str, tuple[str, ...]] = {
    "awsh": ("awsh-tui",),
    "awflow": ("aitherium-awflow",),
}

_MCP_ONLY_HOSTS: frozenset[str] = frozenset({"mcp.aitherium.com", "gateway.aitherium.com"})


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
    candidates = (*_DIST_ALIASES.get(dist_name, ()), dist_name, module_name)
    for candidate in candidates:
        try:
            return importlib.metadata.version(candidate)
        except importlib.metadata.PackageNotFoundError:
            continue
    return ""


def _has_module(part_name: str, module_name: str) -> bool:
    for mod in _MODULE_FALLBACKS.get(part_name, (module_name,)):
        try:
            if importlib.util.find_spec(mod) is not None:
                return True
        except (ImportError, ValueError):
            continue
    return False


def _is_mcp_gateway_url(url: str) -> bool:
    try:
        parsed = urllib.parse.urlparse(url)
        host = (parsed.hostname or "").lower()
        port = parsed.port
    except ValueError:
        return True
    if host in _MCP_ONLY_HOSTS:
        return True
    return host in ("127.0.0.1", "localhost", "::1") and port == 8182


def resolve_control_plane() -> dict[str, Any]:
    """Resolve the canonical AitherGenesis API base URL without hitting MCP-only hosts."""
    try:
        from adk import control_plane  # type: ignore[import-not-found]

        return {
            "genesis_api_base": control_plane.genesis_api_base(),
            "source": "adk.control_plane",
        }
    except Exception as exc:  # noqa: BLE001 - fall back cleanly when awdk is absent
        logger.debug("adk.control_plane unavailable, using env fallback: %s", exc)

    for env_key in ("AITHER_GENESIS_URL", "AITHER_API_URL", "AITHER_GATEWAY_URL"):
        raw = (os.environ.get(env_key) or "").strip().rstrip("/")
        if raw and not _is_mcp_gateway_url(raw):
            return {"genesis_api_base": raw, "source": f"env:{env_key}"}
    portal = (
        os.environ.get("AITHER_PORTAL_URL")
        or os.environ.get("AITHER_ELYSIUM_URL")
        or "https://api.aitherium.com"
    ).strip().rstrip("/")
    if not portal or _is_mcp_gateway_url(portal):
        portal = "https://api.aitherium.com"
    return {"genesis_api_base": f"{portal}/api/genesis", "source": "portal_default"}


def _daemon_health_url(env_var: str, default_base: str) -> str:
    base = (os.environ.get(env_var) or default_base).strip().rstrip("/")
    return base if base.endswith("/health") else f"{base}/health"


def _probe_http(url: str, timeout: float = 0.8) -> dict[str, Any]:
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        return {"ok": False, "url": url, "error": "unsupported URL scheme"}
    try:
        req = urllib.request.Request(url, headers={"Accept": "application/json"})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
            try:
                body = json.loads(raw)
            except ValueError:
                body = {"raw": raw[:120]}
            return {"ok": resp.status == 200, "url": url, "body": body}
    except (OSError, ValueError, urllib.error.URLError) as exc:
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
        mod_ok = _has_module(name, mod)
        ver = _pkg_version(mod, name) if (mod_ok or cli_path) else ""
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
            "awsh_daemon": _probe_http(
                _daemon_health_url("AITHER_HARNESS_URL", "http://127.0.0.1:8362")
            ),
            "awwm_v2_fast": _probe_http(
                _daemon_health_url("AITHER_WM_FAST_URL", "http://127.0.0.1:8129")
            ),
            "router": _probe_http(
                _daemon_health_url("AITHER_ROUTER_URL", "http://127.0.0.1:8150")
            ),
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
