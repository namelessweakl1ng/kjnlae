# Overhaul verification record (30 November 2026)

Starting commit: `fedc31567e090d206c66258e52e9d5fa803ffce8`.

This branch is a verified security and reliability increment, not a completed production-readiness overhaul. The reviewed model artifact could not be downloaded in this cloud instance: the current network policy returned HTTP 403 for `huggingface.co`. No new model was trained or promoted, and no model-quality or real-weight throughput claim is made.

## Reproduced defects and changes

- An approval token worked under a different trusted task. Approvals and optional task-scoped grants now check the task; configured file grants use the file's task by default.
- A proposed action's mutable parameter dictionary could change after authorization and alter the callback input. Guarded execution now uses a deep snapshot.
- A resource version could roll back and make an old grant current again. In-memory and SQLite catalogs now require increasing versions.
- The synthetic chatbot could release an answer from a scanner result that said `ALLOW` but was incomplete. It now requires a complete scan.
- Unquoted HTML link/form destinations escaped output URL checks. Those attributes are now checked.
- The dashboard lockfile used Vite 6.4.4 with an advisory; it now uses 6.4.6. The Docker image inherited pip 25.0.1; it now installs patched pip 26.3 during the verified build.

Additional work adds a host-owned custom tool registry, a local SQLite resource and one-use approval reference store, a bounded inference waiting queue, normalized training deduplication, direct-fit/evaluation leakage checks, configurable CPU fit controls, and an optional calibration false-positive budget. Resource catalog identity is now `(tenant, id)` in both implementations, with a transactional SQLite upgrade for the earlier single-ID schema; ambiguous unscoped reads fail closed. The fit controls and optional budget have not been applied to published model weights.

## Checks executed

| Check | Baseline | Current branch |
| --- | --- | --- |
| Python tests | 107 passed, 11 skipped | 140 passed, 11 skipped |
| Dashboard tests | 7 passed | 8 passed |
| Lint, formatting, mypy, dashboard build, wheel build | Passed | Passed |
| Python and npm dependency audits | Python pip advisories before local pip upgrade; npm reported Vite advisory | No known vulnerabilities reported in installed sets |
| Docker build and HTTP smoke | Not run | Passed with a trusted proxy CA build secret; missing-model readiness remained 503 |
| Default CPU dependency resolution | Not run | 26 packages, no Torch or CUDA |
| Real model inference and before/after benchmark | Not run | Not run: model host blocked |

The Python suite emitted one Starlette/httpx deprecation warning. The 11 skipped tests require a verified local ONNX model.

## Remaining work

The request's model improvement, controlled ablations, broad dataset acquisition, real-weight evaluation, distributed deployment design, production integration, and frontend/operational expansion remain incomplete. The SQLite store is a local reference; the default API still uses in-memory approval state. Do not merge this branch as a completed overhaul or claim production readiness. Once model-host access is enabled, download and verify the pinned artifact, run `kjnlae doctor`, execute real-weight tests, then establish a measured baseline before any retraining or threshold change.

The manual `real-model.yml` workflow has been added with pinned actions and a pinned model download, verification, actual-weight tests, a benchmark, and an HTTP smoke check. Its YAML and action pins were checked locally, but the workflow has not been run: this environment still cannot download the model and GitHub API access is unavailable. A successful hosted run is required before treating that gate as verified.
