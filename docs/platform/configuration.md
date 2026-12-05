# Configuration and deployment

## Starting the server

```bash
python -m pip install -e ".[platform]"
python -m uvicorn api.main:app --app-dir platform --host 127.0.0.1 --port 8765
```

On Windows, `platform\start_local.ps1 [-Port 8765] [-KullaniciDosyasi <user file>]` starts the same
command at below-normal priority, so desktop use is not slowed down. About three seconds after start a
background warm-up loads the network, OD matrices, robustness matrices, building and road layers and
published contracts; `GET /api/v1/ext/warmup/status` reports it and `PARETIZ_WARMUP=0` turns it off.

## Locations

Leaving every variable unset keeps the default behaviour.

| Variable | Purpose | Default |
|---|---|---|
| `PARETIZ_DATA_ROOT` | Root with `03_data_repository/` (inputs) and `06_analysis_outputs/` (runs, output tables). Used by the core adapters and runner, the platform's spatial and catalogue engines and the publish step | the repository checkout |
| `PARETIZ_PUBLISHED_DIR` | Published final runs (`manifest.json` + one folder per run) | `platform/.local/published` |
| `PARETIZ_NOTES_PATH` | Plan notes store (JSON) | `platform/.local/notes.json` |
| `PARETIZ_DECISION_LOG` | Decision log (JSON, hash chain) | `platform/.local/decisions.json` |
| `PARETIZ_DECIDE_SESSIONS` | Saved decision sessions | `platform/.local/decide_sessions.json` |
| `PARETIZ_MONITOR_PATH` | Implementation monitoring event log | `platform/.local/monitor.json` |
| `PARETIZ_IMPORTER_UPLOAD_DIR` | Temporary imported layers | `platform/.local/uploads` |
| `PARKOPT_RUN_STORAGE_ROOT`, `PARKOPT_RUN_STORAGE_PATH` | Local experiment-definition registry | `platform/.local/runs.json` |
| `PARKOPT_ARTIFACT_STORAGE_ROOT`, `PARKOPT_ARTIFACT_STORAGE_PATH` | Append-only execution-evidence store | `platform/.local/experiment-artifacts.json` |

The platform's own read-only copies of the study's neighbourhood indicators and intervention
candidates are expected in `platform/data/paper01/` (with a `manifest.json` of SHA-256 hashes).
That folder, `platform/.local/` and all data folders are excluded by `.gitignore`.

For test and demonstration servers, point the writable stores at a temporary folder so real notes and
decision logs are not touched.

## Model core variables

| Variable | Purpose | Default |
|---|---|---|
| `PARETIZ_COMPUTE_POLICY` | JSON with per-machine priority class, CPU affinity, worker counts, cache budget and RAM guards (`machines` by host name, `by_system`, `default`) | built-in conservative defaults |
| `PARETIZ_EVAL_WORKERS` | Evaluation worker processes inside one NSGA-II seed | from the policy |
| `PARETIZ_CACHE_MB` | Evaluator block-cache budget per process | 512 |
| `PARETIZ_MILP_MEM_GB` | Memory cap for a MILP solved in a child process | unset |
| `PARETIZ_RAM_GUARD` | `0` disables the RAM pause guard (tests) | enabled |
| `PARETIZ_REPOSITORY_URL` | Written into contracts as `engine.repository_url` | unset |

## Publishing runs

The platform shows only runs that went through the publish step. Run it from `platform/`:

```bash
python -m etl publish <run directory> [--dry-run]   # validate, hash-check and copy one run
python -m etl publish-all                            # every run under 06_analysis_outputs/final_runs
python -m etl verify                                 # re-hash every published file against the manifest
python -m etl list
```

Publishing validates the output contract against `platform/contracts/final_run_v1.schema.json`,
verifies the SHA-256 of every file the contract lists, copies them and then swaps `manifest.json`
atomically under a lock file. Runs are immutable: publishing an existing `run_id` with different
contract bytes is refused.

## Access control

By default the server answers only loopback clients (`127.0.0.1`, `::1`); any other address receives
`403 LOCAL_ONLY`, even if the server was started with `--host 0.0.0.0`. For network use, set
`PARETIZ_AUTH_FILE` to a user file and add users with

```bash
cd platform
python -m api.access add-user <name>      # password asked twice, at least 12 characters
python -m api.access remove-user <name>
```

Each line of the file is `name:pbkdf2_sha256$iterations$salt$hash` (PBKDF2-HMAC-SHA256, 310 000
iterations). Requests without valid credentials receive `401` with a `WWW-Authenticate: Basic`
header; if the variable points to a missing file the server answers `503 AUTH_MISCONFIGURED`.
HTTP Basic sends the password unencrypted, so put the server behind a TLS-terminating reverse proxy
(IIS, nginx, Caddy) that is the only open port; the server itself keeps listening on `127.0.0.1`.
`/api/health` is open in both modes and carries no study data.

## Windows service

`platform/deploy/windows/kur_hizmet.ps1 -Kok <release folder> [-KullaniciDosyasi <user file>] [-Port 8765]`
registers a scheduled task that starts the server at boot as SYSTEM, on loopback, at below-normal
priority. It changes system settings; run it deliberately from an administrator PowerShell. Release
folders are built from committed code only with `python platform/tools/build_release.py`.

## Browser tests

`platform/tests/*.js` are Playwright checks of the web client against a running server
(`python platform/tests/run_browser_suite.py`). They need Node.js with Playwright available on
`NODE_PATH` and a server with study data; they are not part of the Python test run.
