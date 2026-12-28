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


def bind_worker(proc):
    """Release Windows model RAM even if the demo terminal is closed mid-call."""
    if os.name != "nt":
        return lambda: None
    import ctypes as c
    from ctypes.wintypes import DWORD, HANDLE

    class Limits(c.Structure):
        _fields_ = [
            ("process_time", c.c_int64),
            ("job_time", c.c_int64),
            ("flags", DWORD),
            ("min_ws", c.c_size_t),
            ("max_ws", c.c_size_t),
            ("active", DWORD),
            ("affinity", c.c_size_t),
            ("priority", DWORD),
            ("schedule", DWORD),
            ("io_counters", c.c_uint64 * 6),
            ("memory_limits_and_peaks", c.c_size_t * 4),
        ]

    kernel = c.WinDLL("kernel32", use_last_error=True)
    kernel.CreateJobObjectW.restype = HANDLE
    job = HANDLE(kernel.CreateJobObjectW(None, None))
    if not job:
        raise LocalError("Cannot create worker lifetime guard")

    def close():
        kernel.CloseHandle(job)

    limits = Limits()
    limits.flags = 0x2000  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
    if not kernel.SetInformationJobObject(
        job, 9, c.byref(limits), c.sizeof(limits)
    ) or not kernel.AssignProcessToJobObject(job, HANDLE(proc._handle)):
        close()
        raise LocalError("Cannot attach model worker to the Windows job")
    return close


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
    release = None
    try:
        release = bind_worker(proc)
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
        if release:
            release()
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=4)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()
