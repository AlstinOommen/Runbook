"""Interactive incidents for the single-threaded local console."""

import base64
import secrets
import sqlite3
from contextlib import nullcontext

import experiment as ex
import local_model


class Incident:
    def __init__(self, fault, strategy, report, seed, budget, blocked):
        self.db = sqlite3.connect(":memory:")
        ex.setup(self.db, fault)
        self.db.commit()
        self.sql = []
        self.db.set_trace_callback(self.sql.append)
        self.strategy = strategy
        self.seed, self.budget, self.blocked = seed, budget, blocked
        self.report = report.strip() or ex.REPORTS[fault]
        _, self.scores, self.order, self.votes = ex.ranking(
            fault, seed, strategy, self.report
        )
        self.trace = [["health", "degraded", "Incident created"]]
        self.calls = []
        self.phase = "ready"
        self.tool = ""

    def check(self, action):
        if action in self.order:
            tool = action
            self.order.remove(tool)
            self.trace.append(["operator", tool, "Manual check"])
        elif action == "agent":
            use_model = self.strategy in ("hybrid", "qwen")
            session = (
                local_model.session()
                if use_model and len(self.order) > 1
                else nullcontext((None, None))
            )
            with session as (choose, log):
                tool = ex.pick(
                    self.order,
                    self.scores,
                    self.votes,
                    self.strategy,
                    self.report,
                    self.trace,
                    choose,
                )
                if log:
                    self.calls.extend(log["calls"])
                if not choose:
                    self.trace.append(
                        ["policy", tool, "Last tool" if use_model else self.strategy]
                    )
        else:
            raise ValueError("Choose an unused check")
        self.tool = tool
        if tool == self.blocked:
            self.trace.append([tool, "blocked", "Unavailable"])
        elif ex.broken(self.db, tool):
            self.trace.append([tool, "confirmed", self.read()[tool]])
            self.phase = "found"
        else:
            self.trace.append([tool, "clear", self.read()[tool]])

    def read(self):
        q = self.db.execute
        return {
            "config": "On" if q("SELECT enabled FROM cfg").fetchone()[0] else "Off",
            "cache": q("SELECT v FROM cache").fetchone()[0],
            "source": q("SELECT v FROM items WHERE k=1").fetchone()[0],
            "index": "Table scan" if ex.broken(self.db, "index") else "Indexed",
        }

    def advance(self, action):
        if self.phase == "ready":
            self.check(action)
        elif self.phase == "found" and action == "deny":
            self.phase = "denied"
            self.trace.append(["operator", "read only", "No writes approved"])
        elif self.phase == "found" and action == "stage":
            self.db.execute("BEGIN")
            ex.repair(self.db, self.tool, True)
            self.phase = "pending"
            self.trace.append(["staged", self.tool, self.read()[self.tool]])
        elif self.phase == "pending" and action in ("commit", "rollback"):
            if action == "rollback" or ex.broken(self.db, self.tool):
                self.db.rollback()
                self.phase = "rolled"
                self.trace.append(["rollback", self.tool, self.read()[self.tool]])
            else:
                self.db.commit()
                self.trace.append(["commit", self.tool, self.read()[self.tool]])
                residual = next((t for t in ex.TOOLS if ex.broken(self.db, t)), None)
                self.phase = "ready" if residual else "done"
                if residual and self.strategy == "learned":
                    _, self.scores, order, _ = ex.ranking(
                        residual, self.seed + 100000, self.strategy, self.report
                    )
                    self.order.sort(key=order.index)
                    self.trace.append(
                        ["replan", "new telemetry", ", ".join(self.order)]
                    )
        else:
            raise ValueError("That action is not available now")
        if self.phase == "ready" and 3 - len(self.order) >= self.budget:
            self.phase = "exhausted"
        if (
            self.phase in ("rolled", "done", "denied", "exhausted")
            or action == "commit"
        ):
            healthy = not any(ex.broken(self.db, t) for t in ex.TOOLS)
            self.trace.append(
                [
                    "verify",
                    "healthy" if healthy else "unresolved",
                    "Fresh database check",
                ]
            )

    def view(self):
        return {
            "phase": self.phase,
            "tool": self.tool,
            "values": self.read(),
            "sql": list(self.sql),
            "pending": self.db.in_transaction,
            "database": base64.b64encode(self.db.serialize()).decode("ascii")
            if hasattr(self.db, "serialize") and not self.db.in_transaction
            else None,
            "trace": self.trace,
            "scores": self.scores,
            "remaining": self.order,
            "report": self.report,
            "calls": self.calls,
        }


# Cap abandoned in-memory databases, including transactions awaiting approval.
sessions = {}


def step(
    action: str,
    token: str = "",
    fault: str = "cache",
    strategy: str = "learned",
    report: str = "",
    seed: int = 421,
    budget: int = 3,
    blocked: str = "none",
):
    if action == "start":
        if (
            fault not in ex.REPORTS
            or strategy not in ("fixed", "keywords", "learned", "qwen", "hybrid")
            or len(report) > 400
            or not 0 <= seed <= 999
            or not 1 <= budget <= 3
            or blocked not in (*ex.TOOLS, "none")
        ):
            raise ValueError("Invalid incident settings")
        if token in sessions:
            sessions.pop(token).db.close()
        if len(sessions) >= 12:
            sessions.pop(next(iter(sessions))).db.close()
        token = secrets.token_hex(16)
        sessions[token] = Incident(fault, strategy, report, seed, budget, blocked)
    elif token in sessions:
        sessions[token].advance(action)
    else:
        raise ValueError("Session expired. Restart the incident.")
    return dict(token=token, **sessions[token].view())
