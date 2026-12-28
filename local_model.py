"""Local Qwen inference. One private llama.cpp process per session."""

import json
import os
import secrets
import socket
import subprocess
import time
from contextlib import contextmanager
from http.client import HTTPConnection
from pathlib import Path

ROOT = Path(
    os.environ.get(
        "LOCAL_MODEL_DIR", Path(__file__).resolve().parents[1] / "LocalModel"
    )
)
MODEL = "Qwen2.5-1.5B-Instruct Q4_K_M"


class LocalError(RuntimeError):
    pass


def validate(value, options):
    if value not in options:
        raise LocalError("Invalid model choice. Execution stopped.")
    return value


@contextmanager
def session():
    exe = ROOT / "runtime" / ("llama-server.exe" if os.name == "nt" else "llama-server")
    checkpoint = ROOT / "qwen.gguf"
    if not exe.is_file() or not checkpoint.is_file():
        raise LocalError(
            "Missing local runtime or qwen.gguf. Check LOCAL_MODEL_DIR or select a baseline."
        )
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    secret = secrets.token_urlsafe(24)
    start = time.monotonic()
    args = [
        str(exe),
        "-m",
        str(checkpoint),
        "--host",
        "127.0.0.1",
        "--port",
        str(port),
        "--offline",
        "--no-webui",
        "-ngl",
        "0",
        "-c",
        "1536",
        "-t",
        "4",
        "-np",
        "1",
        "--api-key",
        secret,
    ]

    def request(path, body=None, timeout=45):
        conn = HTTPConnection("127.0.0.1", port, timeout=timeout)
        try:
            conn.request(
                "POST" if body else "GET",
                path,
                json.dumps(body) if body else None,
                {
                    "Authorization": "Bearer " + secret,
                    "Content-Type": "application/json",
                },
            )
            response = conn.getresponse()
            if response.status != 200:
                raise LocalError(f"Local inference HTTP {response.status}")
            return json.loads(response.read())
        finally:
            conn.close()

    try:
        proc = subprocess.Popen(
            args,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except OSError as exc:
        raise LocalError("Unable to start llama.cpp") from exc
    try:
        while True:
            if proc.poll() is not None:
                raise LocalError(
                    "llama.cpp stopped during startup. Check model, memory and runtime."
                )
            if time.monotonic() - start > 45:
                raise LocalError("Model startup timed out")
            try:
                request("/health", timeout=1)
                break
            except (OSError, LocalError):
                time.sleep(0.15)
        log = {
            "model": MODEL,
            "load_ms": round((time.monotonic() - start) * 1000),
            "calls": [],
        }

        def choose(task: str, data: dict, options: list[str]):
            if not options or len(set(options)) != len(options):
                raise ValueError("Expected unique options")
            prompt = (
                "<|im_start|>system\n"
                + task
                + " Return one allowed value only.<|im_end|>\n"
                "<|im_start|>user\n"
                + json.dumps(data, ensure_ascii=True).replace("<", "\\u003c")
                + "\nAllowed: "
                + ", ".join(options)
                + "<|im_end|>\n<|im_start|>assistant\n"
            )
            grammar = "root ::= " + " | ".join(json.dumps(v) for v in options)
            tic = time.monotonic()
            try:
                out = request(
                    "/completion",
                    {
                        "prompt": prompt,
                        "grammar": grammar,
                        "n_predict": 12,
                        "temperature": 0,
                        "seed": 17,
                        "cache_prompt": True,
                    },
                )
                value = validate(out["content"], options)
                log["calls"].append(
                    {
                        "choice": value,
                        "options": options,
                        "ms": round((time.monotonic() - tic) * 1000),
                        "prompt_tokens": out["tokens_evaluated"],
                        "output_tokens": out["tokens_predicted"],
                    }
                )
                return value
            except (OSError, KeyError, TypeError, ValueError) as exc:
                raise LocalError(
                    "Local inference failed or returned malformed data. No substitute was used."
                ) from exc

        yield choose, log
    finally:
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=4)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()
