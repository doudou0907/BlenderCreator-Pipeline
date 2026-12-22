"""Centralized runtime path resolver (env vars > config JSON > repo-relative defaults)."""
from __future__ import annotations

import json
import os
import shutil
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CONFIG_PATH = REPO_ROOT / "config" / "pipeline_config.json"
EXAMPLE_CONFIG_PATH = REPO_ROOT / "config" / "pipeline_config.example.json"


def _load_runtime_cfg() -> dict:
    cfg_env = os.environ.get("BLENDERCREATOR_CONFIG", "").strip()
    candidates = [Path(cfg_env)] if cfg_env else [DEFAULT_CONFIG_PATH, EXAMPLE_CONFIG_PATH]
    for path in candidates:
        if path.is_file():
            try:
                data = json.loads(path.read_text(encoding="utf-8-sig"))
                return data.get("runtime", {}) if isinstance(data, dict) else {}
            except Exception:
                pass
    return {}


_RT = _load_runtime_cfg()


def resolve_path(env_var: str, cfg_key: str, default_rel: str) -> Path:
    raw = os.environ.get(env_var, "").strip() or str(_RT.get(cfg_key, "")).strip() or default_rel
    p = Path(raw)
    return p if p.is_absolute() else (REPO_ROOT / p).resolve()


def get_workspace_root() -> Path:
    return resolve_path("BLENDERCREATOR_WORKSPACE", "workspace_dir", "workspace")


def get_deliver_root() -> Path:
    return resolve_path("BLENDERCREATOR_DELIVER_DIR", "deliver_dir", "workspace/deliveries")


def get_stylized_root() -> Path:
    return get_workspace_root() / "stylized_anim"


def get_blender_exe() -> Path:
    raw = (
        os.environ.get("BLENDER_EXECUTABLE", "").strip()
        or str(_RT.get("blender_executable", "")).strip()
        or "blender"
    )
    found = shutil.which(raw)
    return Path(found) if found else Path(raw)


def get_python_exe() -> str:
    raw = (
        os.environ.get("BLENDERCREATOR_PYTHON", "").strip()
        or str(_RT.get("python_executable", "")).strip()
    )
    return raw or sys.executable


def get_disk_free_gb(target: Path | str | None = None) -> float:
    path = Path(target) if target else get_workspace_root()
    probe = path if path.exists() else REPO_ROOT
    return shutil.disk_usage(probe).free / (1024 ** 3)
