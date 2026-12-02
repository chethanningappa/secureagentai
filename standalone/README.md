# SecureShield Standalone

A separate local-first FastAPI service alongside the existing AgentMesh host. It provides document protection, a browser workbench, tenant-scoped reviewed training samples, and versioned GLiNER2 LoRA adapters. The AgentMesh app and its entrypoints remain unchanged.

See [PRODUCT_SPEC.md](PRODUCT_SPEC.md) for the target persona, process boundary, Indian insurance label scope, reviewer model, AgentMesh flow, security controls, evaluation plan, and implementation gaps.

## Run

Use Python 3.10–3.12. GLiNER2's training profile installs PyTorch and is currently tested by its upstream project through Python 3.12.

```bash
cd standalone
python3.12 -m venv .venv312
source .venv312/bin/activate
pip install -e ".[dev]"
cp .env.example .env
uvicorn secureshield.app:app --app-dir src --host 127.0.0.1 --port 8001
```

Open `http://127.0.0.1:8001/`. The first inference request loads `GLINER_BASE_MODEL` locally from Hugging Face; no document text is sent to a hosted model API. Scanned PDFs require OCR before upload; this service extracts embedded PDF text, DOCX paragraphs/tables, and UTF-8 TXT in memory.

## Office network blocks Hugging Face

Do not add model weights, tenant adapters, or training samples to Git. `standalone/models/` and `standalone/workspace/` are intentionally ignored. The default 1.23 GB base checkpoint is downloaded once; for a restricted office network, stage it through an approved internal model/artifact store:

1. On an approved connected staging machine, use the same Python 3.12/platform as the target and download the complete, reviewed model snapshot. Pin and record the Hugging Face commit SHA; keep the snapshot files together (configuration, tokenizer, and weights), and generate a SHA-256 manifest.

```bash
python3.12 -m pip install 'huggingface_hub>=0.25'
python3.12 -c 'from huggingface_hub import snapshot_download; snapshot_download(repo_id="fastino/gliner2-privacy-filter-PII-multi", revision="<approved-commit-sha>", local_dir="./gliner2-privacy-filter-PII-multi")'
```

2. Transfer the snapshot and its checksum manifest using your organization's approved artifact channel. Ask IT to mirror Python wheels as well if PyPI is blocked; build the wheelhouse on a matching OS, CPU architecture, and Python 3.12 version.
3. Mount/copy the snapshot to an access-controlled local path, then set the standalone `.env` values:

```dotenv
GLINER_BASE_MODEL=/opt/secureshield/models/gliner2-privacy-filter-PII-multi
HF_HUB_OFFLINE=1
TRANSFORMERS_OFFLINE=1
HF_HOME=/opt/secureshield/hf-cache
```

4. Start SecureShield from `.venv312` and test a synthetic request with the network disabled. The model loader calls `AutoExtractor.from_pretrained(GLINER_BASE_MODEL)`, which accepts this local snapshot path. If the files are incomplete or the path is wrong, inference fails closed; it will not substitute another model.

Treat tenant LoRA adapters as sensitive derived data: keep them in the protected `MODELS_DIR`, restrict access, encrypt backups, retain only approved versions, and never distribute them with the public base checkpoint or source code. Review model provenance and licensing before mirroring.

Development can run without API keys. If the workbench reports `GLiNER2 missing`, the active environment does not have the model package; create the Python 3.12 environment above, install the standalone extras, then restart Uvicorn from that environment. For production, set `APP_ENV=production`, separate `INFERENCE_API_KEYS` and `TRAINING_API_KEYS`, and a generated `FERNET_KEY`. The browser sends the inference key as `X-API-Key` and the training key as `X-Training-Key`; it keeps them only in memory. Configure TLS at the deployment ingress and encrypt the model volume.

## Workflows

- `POST /v1/protect` and `/v1/protect/stream` inspect text; the stream emits `detect`, `reconcile`, `risk`, and `decision` node events.
- `POST /v1/protect/upload` and `/v1/protect/upload/stream` accept PDF, DOCX, and TXT within `MAX_UPLOAD_MB`. Upload bytes and extracted text are not persisted.
- `POST /v1/tenants/{tenant}/labels` accepts a human-reviewed exact span, adds a new label when needed, encrypts the sample, and queues a tenant LoRA retrain. `POST /v1/tenants/{tenant}/samples` accepts more reviewed examples.
- `POST /v1/tenants/{tenant}/samples/upload` bulk-imports up to 10,000 reviewed rows from JSONL, JSON, CSV, or XLSX, then queues one retrain. JSONL/JSON supports GLiNER2 `input` plus `output.entities` or `text` plus `entities`. CSV/XLSX uses `text`, `input`, or `policy_details` for source text; other non-empty columns become labels (for example `file_number`). Every annotated value must be an exact quote from its row's source text. A normal PDF/DOCX policy is source material, not annotated training data, until its labels are supplied.

	Synthetic CSV template: [`examples/insurance_annotated_samples.csv`](examples/insurance_annotated_samples.csv).
- `GET /v1/tenants/{tenant}/jobs` reports queued, running, waiting, and gated jobs. Training and evaluation run in a child process with API keys and unrelated environment credentials removed.
- `POST /v1/tenants/{tenant}/models/{version}/approve` and `/activate` require a passing holdout quality gate. Older approved versions can be activated for rollback.
- `GET /v1/model/{tenant}` reports labels, versions, and the active model. `GET /healthz` is a liveness check.

Training uses deterministic content-hash splits, exact label/value scoring, and a gate defaulting to at least 10 holdout samples, micro precision 0.85, micro recall 0.90, and 0.90 recall for each critical label present in the test split. `MIN_SAMPLES_FOR_SPLIT` defaults to 50, and a job waits when either the total or deterministic split is too small. A new label triggers the pipeline; it does not bypass the data minimum, evaluation, approval, or activation gates.

## Privacy and compliance boundary

The implementation applies controls useful for a DPDP/ISO 27001-oriented design: tenant ID validation and storage isolation, separate training/inference credentials, encrypted reviewed samples, in-memory-only inference documents, metadata-only audit events, upload limits, no-store/security headers, fail-closed inference errors, and gated model promotion. Human review is explicit before a sample is retained.

These controls do **not** make the service DPDP-compliant or ISO-certified by themselves. A deployment still needs documented purpose and lawful basis, notices/consent where applicable, retention/deletion and data-subject workflows, access reviews, key rotation/recovery, encrypted backups and model storage, TLS, incident response, data-residency review, risk assessment, and an independent audit. Do not send real customer data to an unreviewed development deployment.

Run the local tests with `pytest -q`. They use a fake detector and do not download model weights or validate real GLiNER2 training. The live model/training path must be qualified on Python 3.10–3.12 with representative tenant-approved data before production use.