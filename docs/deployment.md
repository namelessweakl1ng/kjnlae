# Deployment

Install the public artifact explicitly with `kjnlae model download`, then run `kjnlae model verify` and `kjnlae doctor`. The default model directory is per-user and inference is offline. For an advanced artifact, set `KJNLAE_MODEL_DIR` and `KJNLAE_MODEL_HASH` to a local directory and its manifest SHA-256. `/health/live` means the process responds; `/health/ready` is 503 until the verified model worker is available. Missing weights still yield explicit incomplete scan results. See the [platform quickstarts](../README.md).

Set `KJNLAE_ENV=production` for deployment. In that mode, startup requires at least one API key of at least 32 characters and an explicit artifact path/hash. The default host list allows only local names and the default CORS origin list is empty; configure both for the intended deployment before exposing it behind a trusted TLS reverse proxy and identity layer. `KJNLAE_API_KEY` remains the single-key setting; `KJNLAE_API_KEYS_JSON` accepts a JSON array of additional keys for a bounded rotation overlap (at most eight total). Remove old keys after clients switch. All static keys map to the same service identity, not end users. For one service principal, a bounded, mode-0600 `KJNLAE_AUTHORITY_V2_FILE` can supply server-owned grants; a multi-user host should inject verified per-user authority. Never let prompt or model text modify that file. Human approval issuance belongs to a trusted host UI/backend and is not an HTTP route.

A base Python wheel contains the SDK and CPU inference libraries, but neither FastAPI nor compiled React assets. Install `kjnlae[api]` to serve; `kjnlae serve` reports **API only** when dashboard assets are absent. The documented source quickstart builds `frontend/dist` before serving; the Docker image includes the built UI.

For local Compose, download to a dedicated project-local directory and set a private `.env`:

```bash
kjnlae model download --directory ./var/models/reviewed-v0.2-onnx
```

```text
KJNLAE_MODEL_DIR_HOST=./var/models/reviewed-v0.2-onnx
KJNLAE_MODEL_HASH=6b69bd6a790119d4c53fe2df02447114eebcdadddec18d788bf1cf6825ecfa1c
```

Then run `docker compose up --build -d` and check `curl http://127.0.0.1:8000/health/ready`. Compose mounts that artifact read-only, binds host port to loopback, runs as non-root UID 10001 with a read-only root filesystem, and drops capabilities. The image installs ONNX Runtime CPU and no PyTorch/CUDA stack or model weights. The installed model directory is private by default; grant UID 10001 read/traverse access to **that dedicated public-artifact copy** (for example with an ACL) before expecting container readiness. Do not change permissions on private training data or backups. The default Compose service does not use the optional SQLite security store; a host choosing that store must mount private persistent storage. Structured logs omit prompts.

If the build runs behind an HTTPS inspection proxy, pass its trusted CA to the Dockerfile's existing build secret, then start the built image:

```bash
docker build --secret id=build_ca,src="$NODE_EXTRA_CA_CERTS" -t kjnlae-gateway .
docker compose up -d --no-build --wait
```

Use the actual trusted CA file path for your environment; `NODE_EXTRA_CA_CERTS` is one supported source. The build keeps npm and pip TLS verification enabled. This does not install a model. With no weights, the container smoke test expects `/health/ready` to return 503 and scans to remain incomplete.

HTTP JSON bodies are capped at 512 KiB; scan text is separately limited to 32,768 Unicode codepoints. Derived views, windows, inference time, and request rate are bounded. Rate limits run before body collection. A verified static API key or synthetic chatbot service key gets its own bounded bucket; unrecognized headers fall back to the peer bucket and cannot create unlimited identities. These process-local buckets are not a distributed rate limit or a substitute for an edge gateway. Protect reverse-proxy logs from prompt bodies and secrets. This project does not provide TLS termination or per-user sessions. The default approval store is process-local and loses pending approvals on restart. The optional SQLite reference store persists hashed approvals and consumes them atomically across local processes on one host; it is not a distributed database. Multiple sensitive-action hosts require a reviewed shared approval transaction before deployment.
