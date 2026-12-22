import os
import csv
import sys
import threading
import concurrent.futures
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from src.config import remote_config as remote

# ==============================
# ✅ Step 0：配置参数
# ==============================
# 本地下载根目录：保留桶内 key 去掉前缀后的相对层级
LOCAL_ROOT = str(Path(__file__).resolve().parents[1] / "BlenderKit_Assets")
# 桶内 key 前缀（与 UploadFiles.py 的 BLOB_KEY_PREFIX 对应）
BLOB_KEY_PREFIX = "BlenderKit"
BUCKET_NAME = remote.STORAGE["bucket"]
# 每个文件一行的完整下载清单（含成功、跳过、失败）
MANIFEST_CSV_PATH = os.path.join(LOCAL_ROOT, "download_manifest.csv")

# 只读白名单：除此之外的任何 S3 操作（上传/删除/复制/改属性）在发出请求前一律拒绝
READ_ONLY_OPERATIONS = {"HeadObject", "GetObject", "ListObjectsV2", "ListObjects"}

MAX_THREADS = 16
CONNECT_TIMEOUT = 10
READ_TIMEOUT = 60
MAX_RETRIES = 3

lock = threading.Lock()
records = []


def create_s3_client(max_pool_connections):
    client = remote.storage_client(max_pool_connections, CONNECT_TIMEOUT, READ_TIMEOUT, MAX_RETRIES)

    def _reject_non_read(model, **kwargs):
        if model.name not in READ_ONLY_OPERATIONS:
            raise PermissionError(f"只读模式禁止 S3 操作：{model.name}")

    client.meta.events.register("before-parameter-build.s3.*", _reject_non_read)
    return client


def local_path_for(key):
    relative = key[len(BLOB_KEY_PREFIX):].lstrip("/")
    return os.path.join(LOCAL_ROOT, *relative.split("/"))


def download_one(client, key):
    dst = local_path_for(key)
    try:
        remote_size = client.head_object(Bucket=BUCKET_NAME, Key=key)["ContentLength"]
        if os.path.isfile(dst) and os.path.getsize(dst) == remote_size:
            status = "skipped"
        else:
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            part = dst + ".part"
            client.download_file(BUCKET_NAME, key, part)
            if os.path.getsize(part) != remote_size:
                raise IOError(f"size mismatch: local={os.path.getsize(part)} remote={remote_size}")
            os.replace(part, dst)
            status = "downloaded"
        with lock:
            records.append((key, dst, remote_size, status, ""))
    except Exception as e:
        with lock:
            records.append((key, dst, "", "failed", str(e)))
        print(f"❌ 下载失败：{key} -> {e}")


def write_manifest():
    os.makedirs(LOCAL_ROOT, exist_ok=True)
    existing = {}
    if os.path.isfile(MANIFEST_CSV_PATH):
        with open(MANIFEST_CSV_PATH, encoding="utf-8-sig") as f:
            existing = {row["key"]: row for row in csv.DictReader(f)}
    for key, dst, size, status, reason in records:
        existing[key] = {"key": key, "local_path": dst, "size": size, "status": status, "reason": reason}
    with open(MANIFEST_CSV_PATH, "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=["key", "local_path", "size", "status", "reason"])
        writer.writeheader()
        writer.writerows(sorted(existing.values(), key=lambda r: r["key"]))


if __name__ == "__main__":
    # 用法：python DownloadFiles.py keys.txt [本地根目录] [key前缀]   （每行一个完整 key）
    remote.check_storage()
    if len(sys.argv) > 3:
        LOCAL_ROOT, BLOB_KEY_PREFIX = sys.argv[2], sys.argv[3]
        MANIFEST_CSV_PATH = os.path.join(LOCAL_ROOT, "download_manifest.csv")
    with open(sys.argv[1], encoding="utf-8-sig") as f:
        keys = [line.strip() for line in f if line.strip()]
    print(f"🚀 共 {len(keys)} 个文件，{MAX_THREADS} 线程下载到 {LOCAL_ROOT}")
    client = create_s3_client(MAX_THREADS)
    with concurrent.futures.ThreadPoolExecutor(max_workers=MAX_THREADS) as executor:
        list(executor.map(lambda k: download_one(client, k), keys))
    write_manifest()
    counts = {s: sum(1 for r in records if r[3] == s) for s in ("downloaded", "skipped", "failed")}
    print(f"📋 完成：下载 {counts['downloaded']}  跳过 {counts['skipped']}  失败 {counts['failed']}")
    print(f"📄 清单：{MANIFEST_CSV_PATH}")
