#!/usr/bin/env python3
"""Zero-dependency client for image reviews and text requests via a Chat Completions API.

Examples:
  python tools/vision_client.py models --filter gpt
  python tools/vision_client.py chat "总结这份日志的异常" --file run.log
  python tools/vision_client.py vision "检查穿模、材质、光影和构图问题" --image workspace/scenes/example/Preview.png
  python tools/vision_client.py review-preview workspace/scenes/example/Preview.png
"""

from __future__ import annotations

import argparse
import base64
import json
import mimetypes
import pathlib
from pathlib import Path
import sys
import time
import urllib.error
import urllib.request
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from src.config import remote_config as remote

REASONING_MODELS = {"o3", "o4-mini"}
DEFAULT_TEXT_MODELS = [remote.REVIEW["model"]]
DEFAULT_VISION_MODELS = [remote.REVIEW["model"]]

_NOPROXY = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def resolve_config() -> tuple[str, str]:
    """Use the configured VLM API and dedicated credential."""
    return remote.review_config()


def _http_json(
    url: str,
    api_key: str,
    payload: dict[str, Any] | None = None,
    timeout: int = 120,
) -> dict[str, Any]:
    headers = {"Authorization": f"Bearer {api_key}"}
    data = None
    if payload is not None:
        headers["Content-Type"] = "application/json"
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers=headers)
    with _NOPROXY.open(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def list_models(filter_substr: str | None = None) -> list[str]:
    base_url, api_key = resolve_config()
    res = _http_json(f"{base_url}/models", api_key, timeout=20)
    ids = [m["id"] for m in res.get("data", []) if isinstance(m, dict) and "id" in m]
    if filter_substr:
        fl = filter_substr.lower()
        ids = [m for m in ids if fl in m.lower()]
    return ids


def _encode_image_part(img_path: str) -> dict[str, Any]:
    p = pathlib.Path(img_path)
    if not p.is_file():
        raise FileNotFoundError(f"Image not found: {img_path}")
    mime, _ = mimetypes.guess_type(str(p))
    if not mime or not mime.startswith("image/"):
        mime = "image/png"
    b64 = base64.b64encode(p.read_bytes()).decode("ascii")
    return {"type": "image_url", "image_url": {"url": f"data:{mime};base64,{b64}"}}


def chat_completion(
    messages: list[dict[str, Any]],
    *,
    model: str | None = None,
    vision: bool = False,
    temperature: float = 0.0,
    max_tokens: int | None = None,
    json_mode: bool = False,
    fallback: bool = True,
    retries_per_model: int = 2,
    timeout: int = 120,
) -> dict[str, Any]:
    base_url, api_key = resolve_config()
    defaults = DEFAULT_VISION_MODELS if vision else DEFAULT_TEXT_MODELS
    if model:
        chain = [model] + ([m for m in defaults if m != model] if fallback else [])
    else:
        chain = list(defaults)

    last_err: Exception | None = None
    for idx, m in enumerate(chain):
        body: dict[str, Any] = {"model": m, "messages": messages}
        if m in REASONING_MODELS:
            # The limit includes reasoning tokens as well as the visible answer.
            body["reasoning_effort"] = "xhigh"
            body["max_completion_tokens"] = max_tokens if max_tokens is not None else 8192
        else:
            body["temperature"] = temperature
            body["max_tokens"] = max_tokens if max_tokens is not None else 1500
        if json_mode:
            body["response_format"] = {"type": "json_object"}

        for attempt in range(retries_per_model):
            try:
                out = _http_json(f"{base_url}/chat/completions", api_key, payload=body, timeout=timeout)
                content = out["choices"][0]["message"].get("content", "")
                return {
                    "model": out.get("model", m),
                    "content": content,
                    "usage": out.get("usage", {}),
                }
            except urllib.error.HTTPError as e:
                last_err = RuntimeError(f"HTTP {e.code} on {m}")
                if e.code in (429, 500, 502, 503, 504):
                    if attempt + 1 < retries_per_model:
                        time.sleep(1.5 * (attempt + 1))
                        continue
                    if idx + 1 < len(chain):
                        print(f"[vision] {m} returned HTTP {e.code}, falling back...", file=sys.stderr)
                        break
                raise last_err
            except Exception as e:
                last_err = e
                if attempt + 1 < retries_per_model:
                    time.sleep(1.5 * (attempt + 1))
                    continue
                if idx + 1 < len(chain):
                    print(f"[vision] {m} failed ({e}), falling back...", file=sys.stderr)
                    break
                raise
    raise last_err or RuntimeError("All configured models failed.")


def _build_messages(
    prompt: str,
    *,
    system: str | None = None,
    files: list[str] | None = None,
    stdin_text: str | None = None,
    images: list[str] | None = None,
    max_file_chars: int = 80000,
) -> list[dict[str, Any]]:
    messages: list[dict[str, Any]] = []
    if system:
        messages.append({"role": "system", "content": system})

    text_blocks = [prompt]
    for fp in files or []:
        p = pathlib.Path(fp)
        raw = p.read_text(encoding="utf-8", errors="replace")
        if len(raw) > max_file_chars:
            raw = raw[:max_file_chars] + f"\n...[truncated, total {len(raw)} chars]"
        text_blocks.append(f"\n--- FILE: {p.name} ({p}) ---\n{raw}")
    if stdin_text:
        st = stdin_text
        if len(st) > max_file_chars:
            st = st[:max_file_chars] + f"\n...[truncated, total {len(st)} chars]"
        text_blocks.append(f"\n--- STDIN ---\n{st}")

    combined_text = "\n".join(text_blocks)
    if images:
        parts: list[dict[str, Any]] = [{"type": "text", "text": combined_text}]
        for img in images:
            parts.append(_encode_image_part(img))
        messages.append({"role": "user", "content": parts})
    else:
        messages.append({"role": "user", "content": combined_text})
    return messages


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8")

    parser = argparse.ArgumentParser(description="Vision review and text API client")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_models = sub.add_parser("models", help="List available models")
    p_models.add_argument("--filter", default=None, help="Filter substring")

    p_chat = sub.add_parser("chat", help="Text / file / stdin chat completion")
    p_chat.add_argument("prompt", help="User prompt")
    p_chat.add_argument("--file", nargs="*", default=[], help="Attach text files")
    p_chat.add_argument("--stdin", action="store_true", help="Read additional text from stdin")
    p_chat.add_argument("--system", default=None, help="Optional system prompt")
    p_chat.add_argument("--model", default=None, help="Preferred model ID")
    p_chat.add_argument("--max-tokens", type=int, help="Completion budget (includes reasoning tokens when applicable)")
    p_chat.add_argument("--temperature", type=float, default=0.0)
    p_chat.add_argument("--json", action="store_true", help="Request JSON object output")
    p_chat.add_argument("--meta", action="store_true", help="Print model+usage JSON wrapper")
    p_chat.add_argument("--no-fallback", action="store_true")

    p_vis = sub.add_parser("vision", help="Multimodal image analysis")
    p_vis.add_argument("prompt", help="Visual inspection prompt")
    p_vis.add_argument("--image", nargs="+", required=True, help="Image file paths")
    p_vis.add_argument("--system", default=None)
    p_vis.add_argument("--model", default=None)
    p_vis.add_argument("--max-tokens", type=int, help="Completion budget (includes reasoning tokens when applicable)")
    p_vis.add_argument("--temperature", type=float, default=0.0)
    p_vis.add_argument("--json", action="store_true")
    p_vis.add_argument("--meta", action="store_true")
    p_vis.add_argument("--no-fallback", action="store_true")

    p_rev = sub.add_parser(
        "review-preview",
        help="Structured 3D/product render aesthetic QA (outputs concise JSON per image)",
    )
    p_rev.add_argument("images", nargs="+", help="Render preview image paths")
    p_rev.add_argument("--prompt", default="", help="Extra scene/QA criteria")
    p_rev.add_argument("--model", default=None)
    p_rev.add_argument("--no-fallback", action="store_true")

    args = parser.parse_args()

    # Check the destination before opening local images, files or stdin.
    try:
        resolve_config()
    except ValueError as exc:
        parser.error(str(exc))

    if args.cmd == "models":
        for m in list_models(args.filter):
            print(m)
        return 0

    if args.cmd == "chat":
        stdin_text = sys.stdin.read() if args.stdin else None
        msgs = _build_messages(args.prompt, system=args.system, files=args.file, stdin_text=stdin_text)
        res = chat_completion(
            msgs,
            model=args.model,
            vision=False,
            temperature=args.temperature,
            max_tokens=args.max_tokens,
            json_mode=args.json,
            fallback=not args.no_fallback,
        )
        print(json.dumps(res, ensure_ascii=False, indent=2) if args.meta else res["content"])
        return 0

    if args.cmd == "vision":
        msgs = _build_messages(args.prompt, system=args.system, images=args.image)
        res = chat_completion(
            msgs,
            model=args.model,
            vision=True,
            temperature=args.temperature,
            max_tokens=args.max_tokens,
            json_mode=args.json,
            fallback=not args.no_fallback,
        )
        print(json.dumps(res, ensure_ascii=False, indent=2) if args.meta else res["content"])
        return 0

    if args.cmd == "review-preview":
        sys_prompt = (
            "You are a strict 3D product & scene aesthetic QA reviewer. "
            "Inspect the rendered image(s) for geometry/clipping/floating defects, "
            "materials/textures, lighting/exposure, composition/framing, and overall commercial polish. "
            "Return ONLY valid JSON with keys: "
            '{"verdict":"PASS"|"REWORK","score":0-10,"summary":"<=60 Chinese chars",'
            '"issues":["concise issue..."],"rework_instructions":["actionable fix..."]}.'
        )
        results = []
        for img in args.images:
            user_prompt = f"请审核渲染图 `{pathlib.Path(img).name}` 的商业级审美质量。"
            if args.prompt:
                user_prompt += f"\n附加要求：{args.prompt}"
            msgs = _build_messages(user_prompt, system=sys_prompt, images=[img])
            res = chat_completion(
                msgs,
                model=args.model,
                vision=True,
                json_mode=True,
                fallback=not args.no_fallback,
            )
            try:
                parsed = json.loads(res["content"])
            except Exception:
                parsed = {"raw": res["content"]}
            results.append(
                {
                    "image": str(pathlib.Path(img).resolve()),
                    "model": res["model"],
                    "review": parsed,
                }
            )
        print(json.dumps(results if len(results) > 1 else results[0], ensure_ascii=False, indent=2))
        return 0

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
