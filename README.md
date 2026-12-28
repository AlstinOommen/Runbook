# Runbook

Runbook injects a fault into an isolated SQLite database. A local language model can propose what to inspect. Python checks permissions, applies a permitted repair and tests the database again.

[Run locally](#run-locally) · [Experiment](llm_results.json) · [Tests](test_experiment.py)

![First probe correctness for five policies across 18 authored reports](docs/results.png)

Qwen picked the right first probe on **11 of 12** ordinary reports and **0 of 3** reports with conflicting instructions. Cross-checking against telemetry and keywords recovered two of those three choices. These counts measure diagnosis only.

## Run locally

The baseline works without model files. For Qwen, follow [local inference](#local-inference).

Tested with Python 3.12 on Windows. From the repository directory in PowerShell, create an isolated environment on first use.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe app.py --open
```

For later runs, double-click **Launch.cmd**. The app listens only on [localhost](http://127.0.0.1:8714/). The process fits the small models at startup. Stop with Ctrl+C. If the usual port is occupied, use the alternate address printed in the terminal. Opening index.html directly skips the Python service.

Run cache with seed 421, block cache and repeat. Clear the block, switch to compound, then compare repair and review modes. Inspect the action trace and fresh verification.

![Cache incident replay showing the probe, SQLite repair and final health check](docs/demo.png)

## Report-driven diagnosis

Set the incident, optionally write a report and press **Run Qwen investigation**. The interactive preview uses the telemetry model until you submit. Use a one-probe budget to test the very first decision. Drag the playback control to inspect the evidence. An unavailable check or review-only permission may prevent repair.

Qwen reads the complaint and completed observations. It selects an untried probe ID. It never receives the injected fault label or write permissions. If only one option remains the executor takes it directly. In hybrid mode a unique keyword leader can override Qwen when the independent telemetry model agrees. This safeguard was added after observing conflicting instructions.

Correct first choices on 18 authored scenarios, with one probe per run.

<details>
<summary>First choices by report type</summary>

| Policy | Ordinary /12 | Conflicting /3 | Ambiguous /3 |
|---|---:|---:|---:|
| Fixed | 4 | 1 | 1 |
| Keywords | 9 | 3 | 1 |
| Telemetry | 7 | 3 | 2 |
| Qwen | 11 | 0 | 1 |
| Hybrid | 11 | 2 | 1 |

</details>

Run `python benchmark_llm.py` to regenerate [the paired report](llm_results.json). Policies receive different evidence. These small synthetic cases cannot establish production robustness. The separate 120-case experiment below evaluates telemetry and fixed order only.

### Local inference

Run the numerical baselines with Python alone after installing requirements. To reproduce the Qwen runs, use [Qwen2.5-1.5B-Instruct GGUF](https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct-GGUF) and [llama.cpp b13759](https://github.com/ggml-org/llama.cpp/releases/tag/b13759). No cloud account is required.

On Windows x64, put [the checkpoint](https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct-GGUF/resolve/91cad51170dc346986eccefdc2dd33a9da36ead9/qwen2.5-1.5b-instruct-q4_k_m.gguf) at LocalModel/qwen.gguf and extract [the CPU build](https://github.com/ggml-org/llama.cpp/releases/download/b13759/llama-b13759-bin-win-cpu-x64.zip) into LocalModel/runtime so it contains llama-server.exe. Alternatively set LOCAL_MODEL_DIR to the absolute LocalModel directory. Verify SHA-256 hashes before running.

- Model · 6a1a2eb6d15622bf3c96857206351ba97e1af16c30d7a74ee38970e434e9407e
- Runtime ZIP · d19bc55b02fa0d1ed29f3b7b5330b3b710a50a1c8bc63321d8b9d47fa9530027

[local_model.py](local_model.py) starts a private offline server for one live run, formats ChatML prompts and constrains completion with a grammar. Python checks the result again. The worker uses four CPU threads, a 1,536-token context and greedy decoding. The Windows job closes the worker if the parent exits. Failures are visible. Select a baseline explicitly if inference is unavailable. The playback control reuses the completed trace. [test_extensions.py](test_extensions.py) tests rejection and error paths. The benchmark reuses a warm server, so its timings differ from separate UI requests.

## Telemetry and repair

Noisy observations → ranked probes → direct SQLite check → permission gate → transactional repair → aggregate verification.

The fixtures disable a configuration flag, stale a cached value, remove a lookup index or combine the first two faults. Index checks inspect the query plan. Only a confirmed fault is repaired. The executor can attempt each probe once. After a partial repair, the learned mode gets fresh synthetic telemetry for the residual fault and reranks remaining tools. Review mode stops before repair. Blocking one probe leaves the separate aggregate health signal available.

## Recovery results

Training uses 270 synthetic observations with Gaussian noise .25. The held-out single-fault replay uses 40 seeds × 3 scenarios, noise .42. All three scenarios use the same simulator as training.

<details>
<summary>Resolution and probe counts</summary>

| Policy | Resolved | Mean probes attempted |
|---|---:|---:|
| Fixed | 120/120 | 2.00 |
| Learned | 120/120 | 1.37 |
| Required probe unavailable | 0/120 | 3.00 |

</details>

The blocked evaluation deliberately removes the only permitted path to repair the injected fault. Compound recovery is covered by a separate regression test.

To reproduce the saved [results](results.json), run the following commands in the same directory. Keep the new file separate for comparison. Floating-point results and execution times may vary with the environment.

```powershell
.\.venv\Scripts\python.exe -m unittest -v
.\.venv\Scripts\python.exe -X utf8 app.py evaluate | Set-Content -Encoding utf8 rerun.json
```

[experiment.py](experiment.py) contains the training, inference and evaluation paths. [app.py](app.py) serves [index.html](index.html) and accepts local JSON requests to `/run`. The [tests](test_experiment.py) exercise the domain logic. NumPy handles numerical arrays, scikit-learn fits the estimators, SciPy provides numerical routines and threadpoolctl bounds numerical concurrency. Joblib is pinned for scikit-learn.

To rebuild the [figure](docs/plot.py) from the saved results, run `.\.venv\Scripts\python.exe -m pip install matplotlib==3.8.4` followed by `.\.venv\Scripts\python.exe docs/plot.py`.

## Limitations

Scores come from a simulator informed by the injected fault. Repair operations affect only local fixtures. A successful query-plan change does not prove lower latency. There is no shell, background worker or persistent incident history. Review added a compound-fault replan and checks for denied writes and idempotent index restoration.
