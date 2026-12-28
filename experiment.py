import sqlite3
from contextlib import closing

import numpy as np
from sklearn.linear_model import LogisticRegression

TOOLS = ("config", "cache", "index")
# Synthetic telemetry distributions. Labels indicate the useful diagnostic probe.
PROFILES = {
    "config": [0.92, 0.15, 0.18],
    "cache": [0.14, 0.89, 0.27],
    "index": [0.24, 0.24, 0.90],
}


def signals(fault: str, seed: int, noise: float):
    return np.clip(np.random.default_rng(seed).normal(PROFILES[fault], noise), 0, 1)


def train():
    y = list(TOOLS) * 90
    return LogisticRegression().fit([signals(f, i, 0.25) for i, f in enumerate(y)], y)


policy = train()


def setup(db, fault):
    db.executescript("""CREATE TABLE cfg(enabled INT);
    INSERT INTO cfg VALUES(1);
    CREATE TABLE items(k INT, v TEXT);
    INSERT INTO items VALUES(1,'current');
    CREATE INDEX lookup ON items(k);
    CREATE TABLE cache(v TEXT);
    INSERT INTO cache VALUES('current');""")
    if fault in ("config", "compound"):
        db.execute("UPDATE cfg SET enabled=0")
    if fault in ("cache", "compound"):
        db.execute("UPDATE cache SET v='old'")
    if fault == "index":
        db.execute("DROP INDEX lookup")


def broken(db, tool: str):
    if tool == "config":
        return db.execute("SELECT enabled FROM cfg").fetchone()[0] != 1
    if tool == "cache":
        return (
            db.execute("SELECT v FROM cache").fetchone()
            != db.execute("SELECT v FROM items WHERE k=1").fetchone()
        )
    if tool == "index":
        return (
            "SCAN"
            in db.execute(
                "EXPLAIN QUERY PLAN SELECT v FROM items WHERE k=1"
            ).fetchone()[-1]
        )
    raise ValueError("Unknown probe")


def repair(db, tool: str, allowed: bool):
    if not allowed:
        raise PermissionError("Review only")
    if not broken(db, tool):
        return
    if tool == "config":
        db.execute("UPDATE cfg SET enabled=1")
    elif tool == "cache":
        db.execute("UPDATE cache SET v=(SELECT v FROM items WHERE k=1)")
    elif tool == "index":
        db.execute("CREATE INDEX IF NOT EXISTS lookup ON items(k)")


def run(
    fault: str = "cache",
    seed: int = 421,
    blocked: str = "none",
    mode: str = "repair",
    strategy: str = "learned",
):
    if (
        fault not in (*TOOLS, "compound")
        or blocked not in (*TOOLS, "none")
        or mode not in ("repair", "review")
        or strategy not in ("learned", "fixed")
        or not 0 <= seed < 100000
    ):
        raise ValueError("Unsupported scenario")
    symptoms = signals("config" if fault == "compound" else fault, seed, 0.42)
    scores = dict(zip(policy.classes_, policy.predict_proba([symptoms])[0]))
    order = (
        sorted(TOOLS, key=scores.get, reverse=True)
        if strategy == "learned"
        else list(TOOLS)
    )
    trace = []
    found = []
    with closing(sqlite3.connect(":memory:")) as db:
        setup(db, fault)

        def healthy():
            return not any(broken(db, k) for k in TOOLS)

        if healthy():
            raise RuntimeError("Fixture did not fail")
        trace.append(["health", "degraded", "Aggregate check failed"])
        probes = 0
        while order:
            tool = order.pop(0)
            probes += 1
            if tool == blocked:
                trace.append([tool, "unavailable", "Skipped by fault injector"])
                continue
            if not broken(db, tool):
                trace.append([tool, "clear", "No action needed"])
                continue
            found.append(tool)
            trace.append(
                [
                    tool,
                    "confirmed",
                    {
                        "config": "Disabled flag",
                        "cache": "Stale cached value",
                        "index": "Table scan",
                    }[tool],
                ]
            )
            if mode == "review":
                trace.append(["policy", "denied", "Writes require repair mode"])
                break
            with db:
                repair(db, tool, mode == "repair")
            trace.append(["repair", tool, "Committed to isolated database"])
            if healthy():
                break
            trace.append(["verify", "degraded", "Continue with remaining probes"])
            if strategy == "learned" and order:
                # Generate a fresh noisy observation from the residual fixture fault.
                residual = next(k for k in TOOLS if broken(db, k))
                observed = signals(residual, seed + 100000, 0.42)
                revised = dict(
                    zip(policy.classes_, policy.predict_proba([observed])[0])
                )
                order.sort(key=revised.get, reverse=True)
                trace.append(
                    ["replan", "updated", "Remaining probes · " + ", ".join(order)]
                )
        ok = healthy()
        trace.append(
            ["verify", "healthy" if ok else "unresolved", "Fresh aggregate check"]
        )
        return {
            "trace": trace,
            "probes": probes,
            "ok": ok,
            "found": found,
            "signals": symptoms.round(3).tolist(),
            "scores": {k: round(float(v), 3) for k, v in scores.items()},
        }


def evaluate():
    report = {}
    for key, strategy, blocked in [
        ("fixed", "fixed", False),
        ("learned", "learned", False),
        ("blocked", "learned", True),
    ]:
        rows = [
            run(k, s, k if blocked else "none", strategy=strategy)
            for k in TOOLS
            for s in range(400, 440)
        ]
        report[key] = {
            "success": sum(r["ok"] for r in rows) / len(rows),
            "mean_probes": float(np.mean([r["probes"] for r in rows])),
            "raw": rows,
        }
    return report
