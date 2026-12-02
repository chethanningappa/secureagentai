# SecureShield Product and Evaluation Specification

**Status:** Prototype scope and acceptance plan

**Primary workflow:** redact Indian insurance/BFSI document identifiers before a user sends document text to an external AI service

**Regulatory note:** designed to support a DPDP Act 2023 / ISO 27001-oriented control program; this document is not legal advice or a claim of compliance or certification.

## 1. User and process owner

**Primary user:** an insurance operations analyst, claims handler, or underwriting assistant who prepares policy, claim, or service documents for summarization or decision support. They need a safe, usable copy and a short explanation of what was masked.

**Reviewer:** a trained data-protection or operations reviewer who resolves uncertain detections, confirms false positives, and labels previously unknown identifier types. Reviewers see source text only when authorized and only for cases assigned to them.

**Process owner:** the insurer's Data Protection Officer or delegated Data Governance owner, jointly accountable with Information Security and the business owner of claims/underwriting operations. They approve the detection policy, reviewers, retention, access, and release gates.

## 2. Business process and proposed change

**Process being improved:** prepare insurance documents for use with external AI-assisted summarization, search, or triage without disclosing unnecessary personal or policy identifiers.

**Baseline to measure, not assume:** an analyst receives a document, manually scans it, removes identifiers or asks another person to review it, and then copies the remaining text into an AI tool. The actual current process, average handling time, review rate, and leakage rate must be established through owner interviews and a timed baseline exercise; this prototype does not claim measured improvements yet.

**Pain points to test:** manual review is inconsistent, repeated identifiers are easy to miss, file/policy references are proprietary and context-dependent, and reviewers have little evidence about what was changed or why.

**SecureShield position:** it is a pre-send control. A caller uploads a supported document or posts text, receives `ALLOW`, `MASK`, `REVIEW`, or `BLOCK`, and may forward only the returned sanitized text when the decision permits it. The original is never forwarded by SecureShield.

## 3. Bounded trigger and prototype boundary

A protection decision is triggered only by one of these explicit events:

1. A user submits text to `POST /v1/protect` or `/v1/protect/stream`.
2. A user uploads one PDF, DOCX, or TXT document to the corresponding protection upload endpoint.

The request is tenant-scoped and synchronous for inference. The system does not monitor a file share, email inbox, endpoint, or third-party application in the background. Batch training uploads are separate from document protection: they require already annotated examples and never make an ordinary source document into training data automatically.

**Target throughput statement:** the demonstration will run a fixed set of 1,000 synthetic documents through the protection event and report counts and metrics. It does not imply a production capacity of 1,000 documents per second or persistent dashboard history.

## 4. In-scope sensitive-data categories

The first India-focused insurance model is limited to these ten categories. Exact tenant-specific formats and descriptions belong in the versioned label set.

| Label key | Definition for annotation |
|---|---|
| `file_number` | Insurer or intermediary reference that identifies a submitted/customer file |
| `policy_number` | Identifier assigned to an insurance policy or certificate |
| `claim_number` | Identifier assigned to an insurance claim or claim transaction |
| `pan` | Indian Permanent Account Number (PAN) |
| `aadhaar` | Aadhaar number; recognize only as an identifier, not arbitrary 12-digit values |
| `bank_account_number` | Customer or beneficiary bank account number |
| `ifsc_code` | Indian Financial System Code identifying a bank branch |
| `upi_id` | Unified Payments Interface address/handle |
| `phone_number` | Indian customer/beneficiary telephone number |
| `email` | Customer/beneficiary email address |

`person` may be added as a separately approved contextual label, but is not part of the initial acceptance gate because names are broad and policy-dependent. “Policy details” is source text, not one label: annotate specific values inside it, such as a `policy_number` or `file_number`.

## 5. Out of scope

- Scanned/image-only PDFs, handwriting, audio, video, OCR, and image redaction. These require a separately qualified OCR path; text extraction returning empty is an error, not `ALLOW`.
- Non-Indian identity schemes, medical records, payment-card numbers, passwords/API keys, and arbitrary free-form secrets in the first category gate. They require explicit future scope and tests.
- Automatic ingestion from email, SharePoint, S3, shared drives, or user devices; automatic forwarding to an external LLM; and external LLM calls by SecureShield.
- Automatically adding every detection or caller-selected label to the active model. New labels and training data are reviewed, evaluated, approved, and activated as separate steps.
- Treating a policy document upload as ground truth. Training imports must contain human-verified spans/values.
- Reviewer identity federation, enterprise SSO, multi-region HA, database-backed queues, and legal/compliance certification in this local prototype.

## 6. Why AI, and where rules fit

Use deterministic checks first wherever the format is predictable:

- Regex/normalization and published format/checksum rules validate PAN, IFSC, email, phone, and other stable patterns.
- Rules alone are insufficient for tenant-specific `file_number`, `policy_number`, and `claim_number`: their formats vary and identical-looking strings can be ordinary prose.
- GLiNER2 supplies contextual span proposals for those variable formats and ambiguous text. Its model version, label descriptions, and confidence are part of the decision record.
- Combine rule and model evidence. Do not let a generative LLM decide whether a value is sensitive in the initial protection path. No Qwen or hosted LLM is used at inference.
- Measure the incremental value of GLiNER2 against a rules-only baseline on the same held-out synthetic set. If it does not improve recall at an acceptable false-positive/review rate, do not ship the AI layer for that category.

The current prototype calls GLiNER2 for the configured labels and has confidence thresholds; deterministic validation/regex fusion is a next implementation step, not a feature to claim as already shipped.

## 7. Decisions, confidence, and failure policy

Thresholds are starting values and must be calibrated on the representative dataset before operational use:

- `confidence >= 0.80`: candidate for automatic masking when span integrity and any applicable deterministic validator pass.
- `0.50 <= confidence < 0.80`: `REVIEW`; return no source or sanitized text to the caller until a reviewer resolves it.
- `confidence < 0.50`: do not silently treat a possible critical identifier as clear. For a critical category or rule hit, `REVIEW`/`BLOCK`; for a non-critical candidate, log a value-free low-confidence event for evaluation.
- No findings after a successful detector run: `ALLOW` and return the input unchanged.
- Detector/model unavailable, invalid offsets, unsupported/unreadable file, timeout, or policy/configuration failure: fail closed (`BLOCK`/HTTP 503 or 4xx); never forward the original as a fallback.
- For a confirmed critical value such as Aadhaar, PAN, bank account, or policy/claim number, uncertainty is not an `ALLOW` condition.

Current prototype behavior already masks high-confidence spans, returns `REVIEW` with no text for low confidence, and fails closed on detector failure. Threshold calibration, rules fusion, structured review cases, and policy-specific critical escalation still need implementation and tests.

## 8. Human review and retraining workflow

1. **Automatic:** parse a supported text document, detect spans, reconcile overlaps, calculate risk, and mask high-confidence findings.
2. **Reviewer confirmation:** a reviewer receives a `REVIEW` case, sees the minimum necessary source excerpt, accepts/rejects/edits spans, and records a reason. Returning unmasked source requires explicit authorization and must not be the default.
3. **New label:** the reviewer proposes a normalized label key, description, and exact annotated span. The system stores the reviewed example encrypted and marks its reviewer and policy/version metadata.
4. **Batch collection:** additional annotated examples arrive through the reviewed sample endpoint or the JSONL/JSON/CSV/XLSX bulk import. Source text must contain each annotated value exactly; repeated documents merge and count once.
5. **Retrain:** a new label/sample queues a tenant-specific GLiNER2 LoRA job only when the minimum unique samples and deterministic train/validation/test splits are adequate. A label proposal does not change the active model.
6. **Evaluate and promote:** test on a held-out split; block approval unless the quality gate passes. A distinct authorized approver approves, then activates. Rollback reactivates a previously approved version.

**Reviewer model:** role-based access should support at least `analyst`, `reviewer`, `senior_reviewer`, and `model_approver`. Production promotion should require separation of duties between trainer/proposer and approver. The current prototype has separate training/inference API keys but does not yet implement user identities, assignment, multiple reviewer roles, or a persistent review queue.

## 9. Accuracy, leakage, and evaluation plan

Create a deterministic, versioned set of 1,000 wholly synthetic documents with exact character-span ground truth. Do not use customer data. Include clean documents and documents with one or more labels; vary templates, lengths, punctuation, casing, Unicode, table-like text, repeated occurrences, and label co-occurrence. Split by template family and synthetic seed so near-duplicate templates do not leak across train and test.

Required difficult cases:

- Valid and invalid PAN/Aadhaar/IFSC/UPI/phone/email patterns, with nearby decoys and checksum/context cases.
- Tenant-specific file/policy/claim numbers in prose, headers, tables, and repeated mentions.
- Similar-looking benign numbers, dates, amounts, and public/reference numbers (false-positive controls).
- Whitespace/hyphen/Unicode obfuscation, zero-width characters, OCR-like substitutions, token boundaries, overlaps, and values repeated multiple times.
- Prompt-injection text, HTML/Markdown, long documents, malformed inputs, empty extracted text, and attempted path/tenant/key bypasses.

Report per-label and micro/macro metrics on exact `(label, value)` plus span metrics:

- `precision = TP / (TP + FP)`; `recall = TP / (TP + FN)`; also F1 and confidence calibration.
- False positives are incorrect masked values; false negatives are ground-truth values left unmasked or unreviewed.
- **Leakage rate** = documents with at least one ground-truth sensitive value present in returned `ALLOW`/`MASK` output divided by eligible documents with ground-truth sensitive values. Report critical-category leakage separately; target is zero critical leakage in the test set, not a guarantee of zero risk in production.
- Report reviewer escalation rate, false-positive review burden, API/document p50/p95 latency, extraction failures, and deterministic run/model/dataset versions.
- Compare GLiNER2 + rules to rules-only and the measured manual baseline. Do not report only aggregate accuracy; publish per-label confusion and failure examples with synthetic values.

**Initial release gate:** at least 10 held-out examples overall and sufficient support for each critical label; micro precision >= 0.85, micro recall >= 0.90, and recall >= 0.90 for every critical category present. The live defaults are provisional; require a larger, statistically reviewed set for production approval.

## 10. Security, privacy, and audit

- **Minimization:** process inference documents in memory, return only sanitized output/necessary spans, do not persist original uploads, and do not send text to a remote LLM. Training text is retained only after explicit human annotation/approval.
- **Storage/encryption:** separate tenant paths; Fernet-encrypt reviewed samples with managed, rotated production keys; restrict filesystem/model volumes and backups. Key loss/recovery must be tested.
- **RBAC:** separate inference and training credentials in the prototype. Production requires SSO, reviewer roles, least privilege, tenant-scoped authorization, approver separation, and auditable access to source spans.
- **Logging:** never log source text, entity values, raw request bodies, or keys. Keep an opaque event/document ID, tenant, timestamp, model/policy version, category, offsets or safe span reference, confidence, action, reviewer/reason, and final outcome. Review whether even offsets or category counts create sensitive metadata in the deployment context.
- **Retention/deletion:** define retention for pending cases, approved training samples, model adapters, audit records, and backups; implement deletion and subject-request workflows before production. Current prototype has no retention/deletion API.
- **Model/API handling:** load the approved local model; no hosted inference endpoint. Pin and review dependencies and model artifacts, validate model provenance, restrict network egress after download where possible, and never place credentials in training child processes.
- **Transport:** HTTPS/TLS at ingress, request size/time limits, rate limits, secure secret management, key rotation, encrypted backups, incident response, and penetration/security review are deployment requirements.

Audit events should include: opaque case ID, event time, tenant, detector/model version, policy/rule ID, entity label, confidence, decision (`ALLOW`/`MASK`/`REVIEW`/`BLOCK`), masked/reviewed action, reviewer ID/role and reason when applicable, and outcome. They must not include the raw entity value or document text. Current audit storage is metadata-only but does not yet provide this complete decision/reviewer schema.

## 11. Failure scenarios and controls

| Scenario | Prototype response / required control |
|---|---|
| Missed PII | Failures measured as FN/leakage; include adversarial and repeated-value tests; critical leakage blocks release |
| Malicious prompt embedded in document | Treat document as untrusted data; no LLM inference; do not execute content or let it alter policy |
| Obfuscated identifier | Normalize/check with bounded rules; escalate uncertain critical values; measure explicit obfuscation cases |
| Secrets/API keys in logs | Out of initial label scope; never log payloads; add dedicated secret detectors before claiming log protection |
| Scanned/image-only PDF | Extraction failure, not `ALLOW`; block and request OCR-converted/accessible text |
| Unsupported/corrupt/oversized file | Reject with safe error; no source text in error/log |
| GLiNER2 absent/model load failure | `BLOCK`/503; never fail open |
| Malformed annotations or invented spans | Validate full upload before storage; reject rows where exact quotes do not match source text |
| Tenant/path/API-key bypass | Validate identifiers, separate auth domains, tenant authorization; fuzz and security-test each endpoint |
| Reviewer unavailable or queue aging | Keep case pending and sanitized text unavailable; alert/escalate by age/SLA |
| False positive | Reviewer may reject with reason; corrected examples enter evaluation/training only after approval |

## 12. AgentMesh and information flow

The existing AgentMesh host remains a separate application. The standalone protection service must be called at the boundary immediately before text is sent to any external LLM/tool. It owns parsing, tenant policy, detection, risk decision, redaction, review routing, and audit metadata. The calling AgentMesh workflow owns source acquisition, end-user authorization, and only forwards the `sanitized_text` from `MASK` or the original text from `ALLOW`. It must stop on `REVIEW`, `BLOCK`, timeout, or any non-200 response.

```mermaid
flowchart LR
  U[Operations analyst] -->|PDF DOCX TXT or text| A[AgentMesh workflow or app]
  A -->|tenant-scoped protect request| S[SecureShield API]
  S --> P[In-memory parser]
  P --> D[Rules and GLiNER2]
  D --> R[Reconcile spans and risk]
  R -->|high confidence| M[Mask output]
  R -->|uncertain/high risk| Q[Reviewer queue]
  R -->|no detections| L[Allow output]
  M --> A
  L --> A
  Q -->|reviewed spans only| T[Encrypted annotation store]
  T --> W[Isolated LoRA worker]
  W --> E[Held-out evaluation gate]
  E -->|pass + separate approval| V[Versioned tenant registry]
  V --> D
  A -->|MASK or ALLOW only| X[External LLM/tool]
```

The current standalone service does not yet include durable multi-reviewer queue storage or a wired AgentMesh protection call. Its existing inference and AgentMesh apps remain separate until that integration is implemented and tested.

## 13. Dashboard and business outcome

The target dashboard is tenant-scoped and shows documents processed, `ALLOW`/`MASK`/`REVIEW`/`BLOCK` counts, risk-pending queue size and age, reviewer workload/decisions, top categories, model/policy versions, and batch-training/evaluation status. It must not expose raw values in aggregate views. The current dashboard now persists tenant-scoped inspection totals, outcome counts, findings, failure counts, and the last 100 metadata-only decisions. It does not yet assign cases to named reviewers, resolve/decrement pending review, or measure reviewer workload/age.

For the 1,000-document demonstration, measure before/after on the same synthetic corpus:

- analyst/reviewer median handling time and total reviewer minutes;
- fraction automatically cleared/masked versus requiring review;
- critical leakage count/rate and per-label recall;
- false-positive masks and reviewer overturn rate;
- throughput and p50/p95 processing time.

Set improvement targets only after the manual baseline is timed. Suggested pilot hypotheses are at least 30% lower median handling time, zero critical-value leaks in the fixed test set, and no increase in unresolved high-risk cases. These are targets to validate, not measured current results.

## 14. Prototype status summary

| Capability | Current prototype status |
|---|---|
| PDF/DOCX/TXT upload and in-memory extraction | Implemented; image-only OCR is out of scope |
| GLiNER2 detection, overlap reconciliation, risk, mask/review/block, live node trace | Implemented and smoke-tested with the local PII model |
| Ten default Indian/BFSI labels, including `file_number` | Partially implemented; labels exist, but rules/checksum fusion remains |
| Single reviewed sample and bulk JSONL/JSON/CSV/XLSX import | Implemented; annotations must be exact quotes |
| Encrypted tenant sample storage and isolated LoRA worker | Implemented in prototype; full production operations/security hardening remain |
| Quality gate, approval, activation, rollback | Implemented in prototype; larger representative qualification is required |
| Multiple named reviewers, assignment, persisted pending-risk dashboard, reviewer audit | Not implemented yet |
| Tenant dashboard totals and recent metadata-only decisions | Implemented; 1,000-document baseline comparison remains an evaluation task |
| Multiple named reviewers, assignment, persistent pending-review resolution | Not implemented yet |
| DPDP/ISO compliance certification | Not claimed; requires organizational controls and independent assessment |
