"""Remote S3 storage & OpenAI-compatible VLM configuration loader with strict safety guards.

Configure via `config/pipeline_config.json` (copied from `config/pipeline_config.example.json`)
or override path with `BLENDERCREATOR_CONFIG`.
API keys are strictly read from environment variable `BLENDERCREATOR_REVIEW_API_KEY`.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
from urllib.parse import urlsplit

REPO_ROOT = Path(__file__).resolve().parents[2]


def _resolve_config_file() -> Path:
    env_path = os.environ.get("BLENDERCREATOR_CONFIG", "").strip()
    if env_path:
        return Path(env_path)
    local_cfg = REPO_ROOT / "config" / "pipeline_config.json"
    if local_cfg.is_file():
        return local_cfg
    return REPO_ROOT / "config" / "pipeline_config.example.json"


CONFIG = _resolve_config_file()
with CONFIG.open(encoding="utf-8-sig") as stream:
    settings = json.load(stream)
STORAGE = settings["storage"]
REVIEW = settings["review_api"]


def endpoint(value: str, field: str) -> str:
    url = value.strip().rstrip("/")
    parsed = urlsplit(url)
    host = (parsed.hostname or "").rstrip(".")
    local = host in {"localhost", "127.0.0.1", "::1"}
    if (
        not host
        or host.endswith(".invalid")
        or parsed.username is not None
        or parsed.query
        or parsed.fragment
        or not (parsed.scheme == "https" or (local and parsed.scheme == "http"))
    ):
        raise ValueError(
            f"Invalid {field} in pipeline_config.json: remote endpoints must use HTTPS and cannot use .invalid placeholders."
        )
    return url


def check_storage() -> str:
    url = endpoint(STORAGE["endpoint"], "storage.endpoint")
    if STORAGE["bucket"].strip() in {"", "your-bucket"}:
        raise ValueError("Please set storage.bucket in config/pipeline_config.json.")
    return url


def upload_directory() -> Path:
    check_storage()
    if STORAGE["upload_prefix"].strip(" /") in {"", "your-project/uploads"}:
        raise ValueError("Please set storage.upload_prefix in config/pipeline_config.json.")
    path = Path(STORAGE["upload_directory"].strip())
    if not path.is_absolute() or not path.is_dir() or path.resolve().parent == path.resolve():
        raise ValueError(
            "Please set storage.upload_directory to an existing dedicated absolute directory (not a drive root)."
        )
    return path


def storage_client(max_pool_connections: int, connect_timeout: int, read_timeout: int, retries: int):
    url = check_storage()
    import boto3
    from botocore import UNSIGNED
    from botocore.config import Config

    profile = STORAGE["profile"].strip()
    config = Config(
        region_name=STORAGE["region"],
        signature_version="s3v4" if profile else UNSIGNED,
        s3={"addressing_style": "path"},
        max_pool_connections=max_pool_connections,
        connect_timeout=connect_timeout,
        read_timeout=read_timeout,
        retries={"max_attempts": retries, "mode": "standard"},
    )
    session = boto3.Session(profile_name=profile or None)
    return session.client("s3", endpoint_url=url, config=config)


def review_config() -> tuple[str, str]:
    url = endpoint(REVIEW["base_url"], "review_api.base_url")
    key = os.environ.get("BLENDERCREATOR_REVIEW_API_KEY", "").strip()
    if not key:
        raise ValueError(
            "Please set the BLENDERCREATOR_REVIEW_API_KEY environment variable; never store secrets in config files."
        )
    return url, key


if __name__ == "__main__":
    try:
        check_storage()
    except ValueError as exc:
        raise SystemExit(str(exc))
