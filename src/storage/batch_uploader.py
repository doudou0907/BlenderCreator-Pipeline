#!/usr/bin/env python3
"""Continuous batch uploader & verified cleaner. Configure config/pipeline_config.json first.

Rules:
- Watches the explicitly configured upload_directory for completed 5-digit set directories.
- Triggers a batch upload whenever >= BATCH_SIZE (50) stable sets are ready
  (or earlier ONLY if free space on the upload volume falls below EMERGENCY_FREE_GB).
- Uploads to s3://<bucket>/<upload_prefix>/<fid5>/<file>.
- NEVER deletes any local set unless ALL 5 safety gates pass for EVERY file in the set:
    1) Stable on disk: all 4 Cam01..04.blend present (>=100KB) and every file mtime >= 30s old.
    2) Pre-upload fingerprint frozen: exact (size, mtime_ns, md5) recorded for every file.
    3) All files uploaded (or verified already on remote with exact size + MD5).
    4) Independent post-upload remote verification:
       - head_object HTTP 200 on every single file
       - ContentLength == local_size
       - ETag == local_md5 (for all single-part PUTs; multipart fallback checks ContentLength)
       - list_objects_v2 under the set prefix confirms every expected key is listed
       - local file size & mtime_ns unchanged since pre-upload fingerprint
    5) High-water mark & receipt persisted to uploader_state/uploaded_sets.jsonl BEFORE rmtree.
- Emits `BATCH_UPLOAD_EVENT {...}` to stdout after each batch (or alert) for live agent monitoring.
"""

from __future__ import annotations

import argparse
import concurrent.futures
import csv
import hashlib
import json
import os
import pathlib
import re
import shutil
import sys
import threading
import time
from datetime import datetime
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from pathlib import Path
from src.config import remote_config as remote

# Do not interpret an empty upload directory as the current working directory.
WATCH_DIR = None
BLOB_KEY_PREFIX = remote.STORAGE["upload_prefix"].strip(" /")
BUCKET_NAME = remote.STORAGE["bucket"]
OVERWRITE_REMOTE = False  # 不覆盖远端同名对象

# === Batch & reliability tuning ===
BATCH_SIZE = 50
POLL_INTERVAL_SEC = 15
STABLE_AGE_SEC = 30.0
MIN_CAM_BYTES = 100_000
MAX_THREADS = 6
CONNECT_TIMEOUT = 15
READ_TIMEOUT = 300
MAX_RETRIES = 4
SINGLE_PUT_LIMIT_BYTES = 4_500_000_000  # 4.5 GB (all current files <= 1.52 GB -> single PUT with exact MD5 ETag)
EMERGENCY_FREE_GB = 70.0  # Flush ready sets early if the upload volume runs low.

# Store upload receipts and high-water marks under local uploader_state/.
STATE_DIR = pathlib.Path(__file__).resolve().parent / "uploader_state"
HIGHWATER_FILE = STATE_DIR / "max_allocated_id.txt"
UPLOADED_LOG = STATE_DIR / "uploaded_sets.jsonl"
FAILED_CSV = STATE_DIR / "failed_uploads.csv"
RUN_LOG = STATE_DIR / "uploader.log"
STATUS_JSON = STATE_DIR / "status.json"
STOP_FILE = STATE_DIR / "STOP"
PID_FILE = STATE_DIR / "uploader.pid"

REQUIRED_CAMS = ("Cam01.blend", "Cam02.blend", "Cam03.blend", "Cam04.blend")
_HEX32_RE = re.compile(r"^[0-9a-f]{32}$")
_LOG_LOCK = threading.Lock()


def now_str() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def log(msg: str) -> None:
    line = f"{now_str()} {msg}"
    with _LOG_LOCK:
        STATE_DIR.mkdir(parents=True, exist_ok=True)
        with RUN_LOG.open("a", encoding="utf-8") as f:
            f.write(line + "\n")
        print(line, flush=True)


def emit_event(payload: dict[str, Any]) -> None:
    line = "BATCH_UPLOAD_EVENT " + json.dumps(payload, ensure_ascii=False)
    with _LOG_LOCK:
        STATE_DIR.mkdir(parents=True, exist_ok=True)
        with RUN_LOG.open("a", encoding="utf-8") as f:
            f.write(f"{now_str()} {line}\n")
        print(line, flush=True)


def free_gb() -> float:
    if WATCH_DIR is None:
        raise ValueError("请先配置 storage.upload_directory。")
    return shutil.disk_usage(WATCH_DIR).free / (1024 ** 3)


def update_highwater(set_id_int: int) -> int:
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    cur = 0
    file_exists = HIGHWATER_FILE.is_file()
    if file_exists:
        try:
            cur = max(cur, int(HIGHWATER_FILE.read_text(encoding="utf-8").strip()))
        except Exception:
            pass
    new_val = max(cur, set_id_int)
    if file_exists and new_val <= cur:
        return cur
    tmp = STATE_DIR / f"max_allocated_id.{os.getpid()}.tmp"
    for attempt in range(10):
        try:
            tmp.write_text(f"{new_val}\n", encoding="utf-8")
            os.replace(tmp, HIGHWATER_FILE)
            return new_val
        except PermissionError:
            if attempt == 9:
                log(f"WARN: update_highwater({new_val}) contended after 10 retries; will retry next poll.")
                return new_val
            time.sleep(0.05 * (attempt + 1))
    return new_val


def append_receipt(receipt: dict[str, Any]) -> None:
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    with UPLOADED_LOG.open("a", encoding="utf-8") as f:
        f.write(json.dumps(receipt, ensure_ascii=False) + "\n")
        f.flush()
        os.fsync(f.fileno())


def append_failure(set_id: str, reason: str) -> None:
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    write_header = not FAILED_CSV.is_file()
    with FAILED_CSV.open("a", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        if write_header:
            w.writerow(["time", "set_id", "reason"])
        w.writerow([now_str(), set_id, reason])


def write_status(data: dict[str, Any]) -> None:
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    tmp = STATUS_JSON.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, STATUS_JSON)


def create_s3_client(max_pool_connections: int = MAX_THREADS + 4):
    return remote.storage_client(max_pool_connections, CONNECT_TIMEOUT, READ_TIMEOUT, MAX_RETRIES)


def compute_md5(path: pathlib.Path) -> str:
    h = hashlib.md5()
    with path.open("rb") as f:
        while True:
            chunk = f.read(4 * 1024 * 1024)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest().lower()


def s3_key_for(file_path: pathlib.Path) -> str:
    if WATCH_DIR is None:
        raise ValueError("请先配置 storage.upload_directory。")
    rel = file_path.relative_to(WATCH_DIR).as_posix()
    return f"{BLOB_KEY_PREFIX}/{rel}"


def scan_ready_sets() -> list[pathlib.Path]:
    """Return sorted list of 5-digit set directories that pass Gate 1 (complete & stable >= 30s)."""
    if WATCH_DIR is None or not WATCH_DIR.is_dir():
        return []
    now = time.time()
    ready: list[pathlib.Path] = []
    max_seen = 46

    for d in sorted(WATCH_DIR.iterdir(), key=lambda p: p.name):
        if not (d.is_dir() and re.fullmatch(r"\d{5}", d.name)):
            continue
        max_seen = max(max_seen, int(d.name))

        # Must have all 4 Cam01..04.blend with exact names & >= 100KB
        ok = True
        for cname in REQUIRED_CAMS:
            cp = d / cname
            if not cp.is_file():
                ok = False
                break
            try:
                st = cp.stat()
            except OSError:
                ok = False
                break
            if st.st_size < MIN_CAM_BYTES or (now - st.st_mtime) < STABLE_AGE_SEC:
                ok = False
                break
        if not ok:
            continue

        # Every file in the directory tree must be stable (>= 30s old) and readable
        all_files_ok = True
        try:
            for f in d.rglob("*"):
                if f.is_file():
                    st = f.stat()
                    if (now - st.st_mtime) < STABLE_AGE_SEC:
                        all_files_ok = False
                        break
        except OSError:
            all_files_ok = False

        if all_files_ok:
            ready.append(d)

    if max_seen > 46:
        update_highwater(max_seen)
    return ready


def _etag_matches(etag_raw: str | None, local_md5: str, single_part: bool) -> tuple[bool, str]:
    etag = (etag_raw or "").strip().strip('"').lower()
    if single_part:
        if _HEX32_RE.match(etag):
            return etag == local_md5, etag
        return False, etag
    # Multipart fallback: non-empty ETag required (ContentLength checked separately)
    return bool(etag), etag


def upload_single_file(client, file_info: dict[str, Any]) -> dict[str, Any]:
    path: pathlib.Path = file_info["path"]
    key: str = file_info["key"]
    local_size: int = file_info["size"]
    local_md5: str = file_info["md5"]
    single_part = local_size < SINGLE_PUT_LIMIT_BYTES

    # Check if already present on remote (respect OVERWRITE_REMOTE=False)
    remote_exists = False
    remote_head = None
    try:
        remote_head = client.head_object(Bucket=BUCKET_NAME, Key=key)
        remote_exists = True
    except client.exceptions.ClientError as e:
        code = str(e.response.get("Error", {}).get("Code", ""))
        if code not in ("404", "NoSuchKey", "NotFound"):
            raise
    except Exception:
        pass

    if remote_exists and remote_head is not None:
        if remote_head.get("ContentLength", -1) == local_size:
            ok_etag, etag = _etag_matches(remote_head.get("ETag"), local_md5, single_part)
            if ok_etag:
                return {"key": key, "status": "skipped", "etag": etag, "size": local_size}
        if not OVERWRITE_REMOTE:
            raise RuntimeError(
                f"Remote key already exists with different content and OVERWRITE_REMOTE=False: {key} "
                f"(remote_len={remote_head.get('ContentLength')}, local_len={local_size})"
            )

    last_err: Exception | None = None
    for attempt in range(1, MAX_RETRIES + 1):
        try:
            if single_part:
                with path.open("rb") as f:
                    resp = client.put_object(Bucket=BUCKET_NAME, Key=key, Body=f)
                ok_etag, etag = _etag_matches(resp.get("ETag"), local_md5, True)
                if not ok_etag:
                    raise RuntimeError(f"ETag mismatch on PUT: remote={etag} local_md5={local_md5}")
                return {"key": key, "status": "uploaded", "etag": etag, "size": local_size}
            else:
                from boto3.s3.transfer import TransferConfig

                tcfg = TransferConfig(
                    multipart_threshold=SINGLE_PUT_LIMIT_BYTES,
                    multipart_chunksize=128 * 1024 * 1024,
                    max_concurrency=2,
                    use_threads=True,
                )
                client.upload_file(str(path), BUCKET_NAME, key, Config=tcfg)
                return {"key": key, "status": "uploaded", "etag": "multipart", "size": local_size}
        except Exception as e:
            last_err = e
            if attempt < MAX_RETRIES:
                time.sleep(min(2.0 * attempt, 10.0))
    raise RuntimeError(f"Upload failed after {MAX_RETRIES} attempts for {key}: {last_err}")


def verify_single_file_remote(client, file_info: dict[str, Any]) -> str:
    """Gate 4a: Independent head_object + local immutability check."""
    path: pathlib.Path = file_info["path"]
    key: str = file_info["key"]
    local_size: int = file_info["size"]
    local_mtime_ns: int = file_info["mtime_ns"]
    local_md5: str = file_info["md5"]
    single_part = local_size < SINGLE_PUT_LIMIT_BYTES

    # Verify local file did not change during upload
    st = path.stat()
    if st.st_size != local_size or st.st_mtime_ns != local_mtime_ns:
        raise RuntimeError(f"Local file changed during upload: {path}")

    # Independent remote HEAD
    head = client.head_object(Bucket=BUCKET_NAME, Key=key)
    http_code = head.get("ResponseMetadata", {}).get("HTTPStatusCode")
    remote_len = head.get("ContentLength", -1)
    if http_code != 200 or remote_len != local_size:
        raise RuntimeError(f"Remote HEAD size/status mismatch for {key}: http={http_code} remote={remote_len} local={local_size}")

    ok_etag, etag = _etag_matches(head.get("ETag"), local_md5, single_part)
    if not ok_etag:
        raise RuntimeError(f"Remote HEAD ETag/MD5 mismatch for {key}: remote_etag={etag} local_md5={local_md5}")
    return etag


def verify_prefix_listing(client, set_id: str, expected_keys: set[str]) -> None:
    """Gate 4b: list_objects_v2 confirms every expected key is visible in the bucket under the set prefix."""
    prefix = f"{BLOB_KEY_PREFIX.rstrip('/')}/{set_id}/"
    found: set[str] = set()
    token = None
    while True:
        kw: dict[str, Any] = {"Bucket": BUCKET_NAME, "Prefix": prefix, "MaxKeys": 1000}
        if token:
            kw["ContinuationToken"] = token
        resp = client.list_objects_v2(**kw)
        for obj in resp.get("Contents", []):
            found.add(obj["Key"])
        if not resp.get("IsTruncated"):
            break
        token = resp.get("NextContinuationToken")
    missing = expected_keys - found
    if missing:
        raise RuntimeError(f"Bucket list_objects_v2 missing {len(missing)} keys under {prefix}: {sorted(missing)[:5]}")


def process_one_set(client, set_dir: pathlib.Path, pool: concurrent.futures.ThreadPoolExecutor) -> dict[str, Any]:
    set_id = set_dir.name
    t0 = time.time()

    # Gate 2: Freeze fingerprints for EVERY file in the set
    files = sorted([p for p in set_dir.rglob("*") if p.is_file()])
    if len(files) < 4:
        raise RuntimeError(f"Set {set_id} has fewer than 4 files ({len(files)})")

    file_infos: list[dict[str, Any]] = []
    for fp in files:
        st = fp.stat()
        file_infos.append({
            "path": fp,
            "key": s3_key_for(fp),
            "size": st.st_size,
            "mtime_ns": st.st_mtime_ns,
            "md5": compute_md5(fp),
        })

    # Gate 3: Upload all files in this set concurrently via shared pool
    futures = [pool.submit(upload_single_file, client, fi) for fi in file_infos]
    uploaded_cnt = 0
    skipped_cnt = 0
    for fut in futures:
        res = fut.result()
        if res["status"] == "uploaded":
            uploaded_cnt += 1
        else:
            skipped_cnt += 1

    # Gate 4a: Independent post-upload HEAD verification (size + MD5/ETag + local immutability)
    v_futures = [pool.submit(verify_single_file_remote, client, fi) for fi in file_infos]
    verified_etags = [vf.result() for vf in v_futures]

    # Gate 4b: Bucket prefix listing confirmation
    expected_keys = {fi["key"] for fi in file_infos}
    verify_prefix_listing(client, set_id, expected_keys)

    # Gate 5: Persist high-water & verified receipt BEFORE deleting local directory
    total_bytes = sum(fi["size"] for fi in file_infos)
    update_highwater(int(set_id))
    receipt = {
        "set_id": set_id,
        "verified_at": now_str(),
        "file_count": len(file_infos),
        "uploaded_files": uploaded_cnt,
        "skipped_files": skipped_cnt,
        "total_bytes": total_bytes,
        "elapsed_sec": round(time.time() - t0, 2),
        "files": [
            {"key": fi["key"], "size": fi["size"], "md5": fi["md5"], "etag": et}
            for fi, et in zip(file_infos, verified_etags)
        ],
    }
    append_receipt(receipt)

    # Safe deletion ONLY after all 5 gates passed
    shutil.rmtree(set_dir)

    return {
        "set_id": set_id,
        "files": len(file_infos),
        "uploaded": uploaded_cnt,
        "skipped": skipped_cnt,
        "bytes": total_bytes,
        "elapsed_sec": receipt["elapsed_sec"],
    }


def run_batch(client, batch_dirs: list[pathlib.Path], batch_num: int, reason: str) -> dict[str, Any]:
    t0 = time.time()
    first_id = batch_dirs[0].name
    last_id = batch_dirs[-1].name
    log(f"=== BATCH #{batch_num} START ({reason}): {len(batch_dirs)} sets ({first_id}..{last_id}), volume_free={free_gb():.1f}GB ===")

    ok_sets: list[str] = []
    fail_sets: list[tuple[str, str]] = []
    total_bytes = 0
    total_files = 0

    with concurrent.futures.ThreadPoolExecutor(max_workers=MAX_THREADS) as pool:
        for idx, d in enumerate(batch_dirs, 1):
            if STOP_FILE.exists():
                log(f"STOP file detected during batch #{batch_num} before {d.name}; stopping gracefully.")
                break
            try:
                res = process_one_set(client, d, pool)
                ok_sets.append(res["set_id"])
                total_bytes += res["bytes"]
                total_files += res["files"]
                if idx % 10 == 0 or idx == len(batch_dirs):
                    mb_s = (total_bytes / 1024**2) / max(time.time() - t0, 0.1)
                    log(
                        f"  [BATCH #{batch_num}] {idx}/{len(batch_dirs)} verified+deleted "
                        f"(last={res['set_id']}, batch_GB={total_bytes/1024**3:.2f}, avg={mb_s:.1f}MB/s, volume_free={free_gb():.1f}GB)"
                    )
            except Exception as e:
                err_msg = f"{type(e).__name__}: {e}"
                fail_sets.append((d.name, err_msg))
                append_failure(d.name, err_msg)
                log(f"  [BATCH #{batch_num} KEEP-LOCAL FAIL] set={d.name} NOT DELETED -> {err_msg}")

    elapsed = round(time.time() - t0, 1)
    summary = {
        "batch_num": batch_num,
        "reason": reason,
        "range": f"{first_id}..{last_id}",
        "attempted_sets": len(ok_sets) + len(fail_sets),
        "verified_and_deleted_sets": len(ok_sets),
        "failed_kept_local_sets": len(fail_sets),
        "failed_ids": [x[0] for x in fail_sets[:10]],
        "total_files": total_files,
        "total_gb": round(total_bytes / 1024**3, 2),
        "elapsed_sec": elapsed,
        "avg_mb_s": round((total_bytes / 1024**2) / max(elapsed, 0.1), 1),
        "c_free_gb": round(free_gb(), 1),
        "remaining_local_sets": len(scan_ready_sets()),
        "time": now_str(),
    }
    write_status(summary)
    emit_event(summary)
    return summary


def main() -> int:
    global WATCH_DIR
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8")

    ap = argparse.ArgumentParser(description="Continuous 50-set batch S3 uploader + verified cleaner")
    ap.add_argument("--batch-size", type=int, default=BATCH_SIZE)
    ap.add_argument("--once", action="store_true", help="Run at most one batch and exit")
    args = ap.parse_args()

    try:
        WATCH_DIR = remote.upload_directory()
    except ValueError as exc:
        ap.error(str(exc))
    client = create_s3_client(max_pool_connections=MAX_THREADS + 4)
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    PID_FILE.write_text(f"{os.getpid()}\n", encoding="utf-8")

    batch_num = 0
    if STATUS_JSON.is_file():
        try:
            batch_num = int(json.loads(STATUS_JSON.read_text(encoding="utf-8")).get("batch_num", 0))
        except Exception:
            batch_num = 0

    log(
        f"UPLOADER_DAEMON_STARTED pid={os.getpid()} watch={WATCH_DIR} "
        f"bucket=s3://{BUCKET_NAME}/{BLOB_KEY_PREFIX}/ batch_size={args.batch_size} "
        f"threads={MAX_THREADS} emergency_free_gb={EMERGENCY_FREE_GB}"
    )

    last_idle_log = 0.0
    while True:
        if STOP_FILE.exists():
            log("STOP file present; uploader daemon exiting cleanly.")
            return 0

        ready = scan_ready_sets()
        fgb = free_gb()

        if len(ready) >= args.batch_size:
            batch_num += 1
            run_batch(client, ready[: args.batch_size], batch_num, reason=f"batch_{args.batch_size}")
            if args.once:
                return 0
            continue

        if len(ready) > 0 and fgb < EMERGENCY_FREE_GB:
            batch_num += 1
            run_batch(client, ready, batch_num, reason=f"emergency_disk_{fgb:.1f}GB")
            if args.once:
                return 0
            continue

        now = time.time()
        if now - last_idle_log >= 120:
            log(f"WAITING ready_sets={len(ready)}/{args.batch_size} volume_free_gb={fgb:.1f}")
            last_idle_log = now

        if args.once:
            return 0
        time.sleep(POLL_INTERVAL_SEC)


if __name__ == "__main__":
    raise SystemExit(main())
