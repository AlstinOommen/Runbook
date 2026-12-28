# Runbook

Investigate and repair deliberately injected faults in a fresh in-memory SQLite database. A logistic model orders three permitted probes using simulated telemetry.

## Run locally

Tested with Python 3.12 on Windows. From the repository directory in PowerShell, create an isolated environment on first use.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe app.py --open
```

Once dependencies are available, double-click **Launch.cmd** or run `python app.py` in the prepared environment. Visit [the local interface](http://127.0.0.1:8714/). The process fits the small models at startup. No keys, saved checkpoints or external inference services are required. Stop with Ctrl+C. If the address is in use, close the previous instance. Opening index.html directly skips the Python service.

Run cache with seed 421, block cache and repeat. Clear the block, switch to compound, then compare repair and review modes. Inspect the action trace and fresh verification.

## Method

Noisy observations → ranked probes → direct SQLite check → permission gate → transactional repair → aggregate verification.

The fixtures disable a configuration flag, stale a cached value, remove a lookup index or combine the first two faults. Index checks inspect the query plan. Only a confirmed fault is repaired. The executor can attempt each probe once. After a partial repair, the learned mode gets fresh synthetic telemetry for the residual fault and reranks remaining tools. Review mode stops before repair. Blocking one probe leaves the separate aggregate health signal available.


## Evaluation

Training uses 270 synthetic observations with Gaussian noise .25. The held-out single-fault replay uses 40 seeds × 3 scenarios, noise .42. All three scenarios use the same simulator as training.

| Policy | Resolved | Mean probes attempted |
|---|---:|---:|
| Fixed | 120/120 | 2.00 |
| Learned | 120/120 | 1.37 |
| Required probe unavailable | 0/120 | 3.00 |

The blocked evaluation deliberately removes the only permitted path to repair the injected fault. Compound recovery is covered by a separate regression test.

To reproduce the saved [results](results.json), run the following commands in the same directory. Keep the new file separate for comparison. Floating-point results and execution times may vary with the environment.

```powershell
.\.venv\Scripts\python.exe -m unittest -v
.\.venv\Scripts\python.exe -X utf8 app.py evaluate | Set-Content -Encoding utf8 rerun.json
```

[experiment.py](experiment.py) contains the training, inference and evaluation paths. [app.py](app.py) serves [index.html](index.html) and accepts local JSON requests to `/run`. The [tests](test_experiment.py) exercise the domain logic. NumPy handles numerical arrays, scikit-learn fits the estimators, SciPy provides numerical routines and threadpoolctl bounds numerical concurrency. Joblib is pinned for scikit-learn.

## Limitations and review

Scores come from a simulator informed by the injected fault. Repair operations affect only local fixtures. A successful query-plan change does not prove lower latency. There is no shell, LLM, background worker or persistent incident history. Review added a compound-fault replan and checks for denied writes and idempotent index restoration.

The development server binds to loopback. For a private remote demo use an isolated Python environment on a trusted host and forward port 8714 over an authenticated tunnel. Do not expose this single-process server directly to the internet. A public deployment would require a maintained serving layer, resource limits and a separate access review.

Developed with Codex. No public deployment or production validation is claimed.

