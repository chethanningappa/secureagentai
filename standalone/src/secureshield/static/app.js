const byId = (id) => document.getElementById(id);
const tenantInput = byId("tenantId");
const fileInput = byId("fileInput");
let currentSource = "";
let currentLabels = {};
let currentResult = null;
let selectedFinding = null;
let detectorRuntimeStatus = "unknown";

function codePointSlice(text, start, end) {
  return Array.from(text).slice(start, end).join("");
}

function codePointLength(text) {
  return Array.from(text).length;
}

function updateTrainingReadiness() {
  const name = byId("labelName").value.trim().toLowerCase();
  const description = byId("labelDescription").value.trim();
  const sample = byId("sampleText").value;
  const value = byId("entityValue").value;
  const exactQuote = Boolean(value && sample.includes(value));
  const validName = /^[a-z][a-z0-9_]{0,47}$/.test(name);
  byId("submitLabel").disabled = !(validName && description.length >= 3 && sample.trim() && exactQuote);
  byId("selectionPreview").textContent = exactQuote
    ? `Exact quote confirmed: ${value}`
    : value
      ? "The exact value must appear in the sample text."
      : "Enter the exact value to label. It must appear in the sample text.";
}

function requestHeaders(training = false) {
  const headers = {};
  const inferenceKey = byId("inferenceKey").value.trim();
  const trainingKey = byId("trainingKey").value.trim();
  if (inferenceKey) headers["X-API-Key"] = inferenceKey;
  if (trainingKey) headers["X-Training-Key"] = trainingKey;
  if (training && trainingKey) headers["X-Training-Key"] = trainingKey;
  return headers;
}

function setMessage(id, text, isError = false) {
  const element = byId(id);
  element.textContent = text;
  element.classList.toggle("error-message", isError);
}

function resetNodes() {
  document.querySelectorAll(".node").forEach((node) => {
    node.classList.remove("running", "complete", "failed");
    node.querySelector(".node-status").textContent = "Waiting";
  });
  byId("traceState").textContent = "RUNNING";
  byId("traceState").className = "trace-state running";
  document.querySelector('.node[data-node="detect"]').classList.add("running");
  byId("traceSummary").textContent = "Node state is visible here; document content is not written to the audit trail.";
}

function handleEvent(event) {
  if (event.status === "failed") {
    const node = document.querySelector(`.node[data-node="${event.node}"]`);
    if (node) {
      node.classList.remove("running");
      node.classList.add("failed");
      node.querySelector(".node-status").textContent = "Unavailable";
    }
    return;
  }
  if (event.node === "complete" && event.result) {
    currentResult = event.result;
    renderResult(event.result);
    refreshDashboard();
    byId("traceState").textContent = "COMPLETE";
    byId("traceState").className = "trace-state done";
    byId("traceSummary").textContent = `${event.result.entities.length} reconciled finding(s) · model ${event.result.model_version} · risk ${event.result.risk_score.toFixed(2)}`;
    return;
  }
  const node = document.querySelector(`.node[data-node="${event.node}"]`);
  if (node) {
    node.classList.remove("running");
    node.classList.add("complete");
    const status = node.querySelector(".node-status");
    if (event.entity_count !== undefined) status.textContent = `${event.entity_count} finding(s)`;
    else if (event.risk_score !== undefined) status.textContent = `Score ${event.risk_score.toFixed(2)}`;
    else if (event.decision) status.textContent = event.decision;
    else status.textContent = "Complete";
  }
  const upcoming = [...document.querySelectorAll(".node")].find((item) => !item.classList.contains("complete"));
  if (upcoming) upcoming.classList.add("running");
}

async function consumeEvents(response) {
  if (!response.ok) {
    let detail = `Request failed (${response.status})`;
    try { detail = (await response.json()).detail || detail; } catch { /* Response may be plain text. */ }
    throw new Error(detail);
  }
  if (!response.body) throw new Error("This browser cannot read the live event stream");
  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  while (true) {
    const { value, done } = await reader.read();
    buffer += decoder.decode(value || new Uint8Array(), { stream: !done });
    let boundary;
    while ((boundary = buffer.indexOf("\n\n")) >= 0) {
      const block = buffer.slice(0, boundary);
      buffer = buffer.slice(boundary + 2);
      const data = block.split("\n").find((line) => line.startsWith("data: "));
      if (data) {
        const event = JSON.parse(data.slice(6));
        handleEvent(event);
        if (event.status === "failed") {
          throw new Error(event.message || "Protection is unavailable. The request was blocked.");
        }
      }
    }
    if (done) break;
  }
}

async function inspectDocument() {
  const file = fileInput.files[0];
  const text = byId("textInput").value.trim();
  if (!file && !text) {
    setMessage("formMessage", "Choose a file or paste text first.", true);
    return;
  }
  if (file && text) {
    setMessage("formMessage", "Choose either a file or pasted text, not both.", true);
    return;
  }
  selectedFinding = null;
  currentSource = file ? "" : text;
  byId("findings").replaceChildren();
  byId("decisionBadge").textContent = "Processing";
  byId("decisionBadge").className = "decision-badge idle";
  byId("sanitizedOutput").textContent = "Waiting for the decision node…";
  resetNodes();
  setMessage("formMessage", "");
  byId("runButton").disabled = true;

  const hasTrainingKey = Boolean(byId("trainingKey").value.trim());
  const returnSource = hasTrainingKey;
  try {
    let response;
    if (file) {
      const body = new FormData();
      body.append("tenant_id", tenantInput.value.trim());
      body.append("file", file);
      body.append("policy", byId("policy").value);
      body.append("return_source", String(returnSource));
      body.append("include_values", String(hasTrainingKey));
      response = await fetch("/v1/protect/upload/stream", {
        method: "POST",
        headers: requestHeaders(true),
        body,
      });
    } else {
      currentSource = text;
      response = await fetch("/v1/protect/stream", {
        method: "POST",
        headers: { "Content-Type": "application/json", ...requestHeaders(true) },
        body: JSON.stringify({
          tenant_id: tenantInput.value.trim(),
          text,
          policy: byId("policy").value,
          include_values: hasTrainingKey,
          return_source: returnSource,
        }),
      });
    }
    await consumeEvents(response);
    if (!currentResult) throw new Error("The inference stream ended without a final decision");
  } catch (error) {
    byId("traceState").textContent = "BLOCKED";
    byId("traceState").className = "trace-state";
    if (!document.querySelector(".node.failed")) {
      const failedNode = document.querySelector(".node.running") || document.querySelector(".node:not(.complete)");
      if (failedNode) {
        failedNode.classList.remove("running");
        failedNode.classList.add("failed");
        failedNode.querySelector(".node-status").textContent = "Blocked";
      }
    }
    byId("decisionBadge").textContent = "BLOCKED";
    byId("decisionBadge").className = "decision-badge block";
    byId("sanitizedOutput").textContent = "No text returned. Treat this request as blocked.";
    setMessage("formMessage", error.message, true);
    refreshDashboard();
  } finally {
    byId("runButton").disabled = false;
  }
}

function renderResult(result) {
  const decision = result.decision.toLowerCase();
  byId("decisionBadge").textContent = result.decision;
  byId("decisionBadge").className = `decision-badge ${decision}`;
  byId("riskScore").textContent = result.risk_score.toFixed(2);
  byId("findingCount").textContent = String(result.entities.length);
  byId("sanitizedOutput").textContent = result.sanitized_text ?? "No text returned. Review or block decisions must not be forwarded.";
  if (result.source_text) currentSource = result.source_text;
  byId("sourceDetails").hidden = !result.source_text;
  byId("sourcePreview").textContent = result.source_text || "";
  const list = byId("findings");
  list.replaceChildren();
  if (!result.entities.length) {
    const empty = document.createElement("p");
    empty.className = "empty-state";
    empty.textContent = "No sensitive entities detected.";
    list.append(empty);
  }
  result.entities.forEach((entity, index) => {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "finding";
    button.setAttribute("aria-pressed", "false");
    const main = document.createElement("span");
    main.className = "finding-main";
    const label = document.createElement("span");
    label.className = "finding-label";
    label.textContent = entity.label;
    const value = document.createElement("span");
    value.className = "finding-value";
    value.textContent = entity.text || codePointSlice(currentSource, entity.start, entity.end) || `Characters ${entity.start}–${entity.end}`;
    const score = document.createElement("span");
    score.className = "finding-score";
    score.textContent = `${Math.round(entity.confidence * 100)}% confidence`;
    const action = document.createElement("span");
    action.className = "finding-action";
    action.textContent = "Select for review →";
    main.append(label, value, score);
    button.append(main, action);
    button.addEventListener("click", () => selectFinding(button, entity, index));
    list.append(button);
  });
  updateTrainingReadiness();
}

function selectFinding(button, entity, index) {
  document.querySelectorAll(".finding").forEach((item) => {
    item.classList.remove("selected");
    item.setAttribute("aria-pressed", "false");
  });
  button.classList.add("selected");
  button.setAttribute("aria-pressed", "true");
  selectedFinding = { ...entity, index };
  const value = codePointSlice(currentSource, entity.start, entity.end);
  byId("sampleText").value = currentSource;
  byId("entityValue").value = value;
  byId("labelName").value = entity.label;
  byId("labelDescription").value = currentLabels[entity.label] || "Reviewed tenant-specific sensitive value";
  updateTrainingReadiness();
  document.querySelector('[data-view="trainingView"]').classList.add("has-selection");
}

async function submitReviewedLabel() {
  const tenant = tenantInput.value.trim();
  const name = byId("labelName").value.trim().toLowerCase();
  const description = byId("labelDescription").value.trim();
  const sampleText = byId("sampleText").value;
  const value = byId("entityValue").value;
  if (!sampleText.trim() || !value || !sampleText.includes(value)) {
    setMessage("trainingMessage", "Enter sample text and an exact value that appears in it.", true);
    return;
  }
  byId("submitLabel").disabled = true;
  setMessage("trainingMessage", "Encrypting sample and queueing tenant retrain…");
  try {
    const response = await fetch(`/v1/tenants/${encodeURIComponent(tenant)}/labels`, {
      method: "POST",
      headers: { "Content-Type": "application/json", ...requestHeaders(true) },
      body: JSON.stringify({ name, description, sample: { text: sampleText, entities: { [name]: [value] } } }),
    });
    const data = await response.json();
    if (!response.ok) throw new Error(data.detail || `Request failed (${response.status})`);
    setMessage("trainingMessage", `Saved reviewed sample · job ${data.job.status}: ${data.job.detail || data.job.id}`);
    currentLabels[name] = description;
    await refreshTraining();
  } catch (error) {
    setMessage("trainingMessage", error.message, true);
  } finally {
    updateTrainingReadiness();
  }
}

async function uploadAnnotatedDataset() {
  const file = byId("annotatedFile").files[0];
  if (!file) return;
  const tenant = encodeURIComponent(tenantInput.value.trim());
  const body = new FormData();
  body.append("file", file);
  byId("uploadDataset").disabled = true;
  setMessage("bulkImportMessage", "Validating annotations and importing reviewed samples…");
  try {
    const response = await fetch(`/v1/tenants/${tenant}/samples/upload`, {
      method: "POST",
      headers: requestHeaders(true),
      body,
    });
    const data = await response.json();
    if (!response.ok) throw new Error(data.detail || `Import failed (${response.status})`);
    const newLabels = Object.keys(data.added_labels || {});
    const labelsText = newLabels.length ? ` Added labels: ${newLabels.join(", ")}.` : " No new labels were needed.";
    setMessage(
      "bulkImportMessage",
      `Imported ${data.imported_examples} examples; ${data.unique_reviewed_samples} unique reviewed samples in this tenant.${labelsText} Job ${data.job.status}: ${data.job.detail || data.job.id}`,
    );
    byId("annotatedFile").value = "";
    await refreshTraining();
  } catch (error) {
    setMessage("bulkImportMessage", error.message, true);
  } finally {
    byId("uploadDataset").disabled = !byId("annotatedFile").files.length;
  }
}

async function refreshTraining() {
  const tenant = encodeURIComponent(tenantInput.value.trim());
  const headers = requestHeaders(true);
  try {
    const [modelResponse, labelResponse, jobResponse] = await Promise.all([
      fetch(`/v1/model/${tenant}`, { headers: requestHeaders() }),
      fetch(`/v1/tenants/${tenant}/labels`, { headers }),
      fetch(`/v1/tenants/${tenant}/jobs`, { headers }),
    ]);
    if (modelResponse.ok) {
      const model = await modelResponse.json();
      currentLabels = model.labels || {};
      if (detectorRuntimeStatus !== "missing") byId("modelChip").textContent = `Model · ${model.active_version || "base"}`;
      byId("trainingModelChip").textContent = `Active · ${model.active_version || "base"}`;
      byId("activeVersion").textContent = model.active_version || "Base model";
      renderVersions(model.versions || []);
    }
    if (labelResponse.ok) currentLabels = await labelResponse.json();
    if (jobResponse.ok) renderJobs(await jobResponse.json());
  } catch {
    byId("modelChip").textContent = "Model · unavailable";
  }
}

async function refreshDashboard() {
  const tenant = encodeURIComponent(tenantInput.value.trim());
  try {
    const response = await fetch(`/v1/dashboard/${tenant}`, { headers: requestHeaders() });
    if (!response.ok) throw new Error("Dashboard metrics unavailable");
    const metrics = await response.json();
    byId("documentsInspected").textContent = String(metrics.documents_inspected ?? 0);
    byId("sensitiveFindings").textContent = String(metrics.sensitive_findings ?? 0);
    byId("pendingReview").textContent = String(metrics.pending_review ?? 0);
    byId("blockedExposures").textContent = String(metrics.blocked_exposures ?? 0);
    byId("failedRequests").textContent = String(metrics.failed_requests ?? 0);
    byId("allowCount").textContent = String(metrics.decisions?.ALLOW ?? 0);
    byId("maskCount").textContent = String(metrics.decisions?.MASK ?? 0);
    byId("reviewCount").textContent = String(metrics.decisions?.REVIEW ?? 0);
    byId("blockCount").textContent = String(metrics.decisions?.BLOCK ?? 0);
    renderRecentActivity(metrics.recent || []);
  } catch {
    renderRecentActivity([]);
  }
}

function renderRecentActivity(events) {
  const body = byId("recentActivity");
  body.replaceChildren();
  if (!events.length) {
    const row = document.createElement("tr");
    const cell = document.createElement("td");
    cell.colSpan = 6;
    cell.className = "activity-empty";
    cell.textContent = "No protection activity recorded for this tenant.";
    row.append(cell);
    body.append(row);
    return;
  }
  events.slice(0, 10).forEach((event) => {
    const row = document.createElement("tr");
    const cells = [
      new Date(event.at).toLocaleString(),
      String(event.source || "request").toUpperCase(),
      event.decision,
      String(event.finding_count ?? 0),
      Number(event.risk_score ?? 0).toFixed(2),
      event.model_version || "unknown",
    ];
    cells.forEach((value, index) => {
      const cell = document.createElement("td");
      if (index === 2) {
        const badge = document.createElement("span");
        badge.className = `activity-decision ${String(value).toLowerCase()}`;
        badge.textContent = String(value);
        cell.append(badge);
      } else {
        cell.textContent = value;
      }
      row.append(cell);
    });
    body.append(row);
  });
}

function renderJobs(jobs) {
  const list = byId("jobsList");
  list.replaceChildren();
  if (!jobs.length) {
    const empty = document.createElement("p");
    empty.className = "empty-state";
    empty.textContent = "No training jobs yet.";
    list.append(empty);
    return;
  }
  jobs.slice().reverse().forEach((job) => {
    const row = document.createElement("div");
    row.className = "job-row";
    const name = document.createElement("strong");
    name.textContent = `Job ${job.id.slice(0, 8)}`;
    const state = document.createElement("span");
    state.className = "job-state";
    state.textContent = job.status.replaceAll("_", " ");
    const detail = document.createElement("small");
    detail.textContent = job.detail || job.kind;
    row.append(name, state, detail);
    list.append(row);
  });
}

function renderVersions(versions) {
  const list = byId("versionList");
  list.replaceChildren();
  versions.slice().reverse().forEach((version) => {
    const row = document.createElement("div");
    row.className = "version-row";
    const title = document.createElement("strong");
    title.textContent = `${version.version} · ${version.status.replaceAll("_", " ")}`;
    row.append(title);
    if (version.metrics) {
      const metrics = document.createElement("small");
      metrics.textContent = `Precision ${version.metrics.precision} · Recall ${version.metrics.recall} · Gate ${version.gate_passed ? "passed" : "not passed"}`;
      row.append(metrics);
    }
    const actions = document.createElement("div");
    actions.className = "version-actions";
    if (version.status === "evaluated" && version.gate_passed) addVersionAction(actions, version.version, "Approve", "approve");
    if (version.status === "approved") addVersionAction(actions, version.version, "Activate", "activate");
    if (actions.childElementCount) row.append(actions);
    list.append(row);
  });
}

function addVersionAction(parent, version, title, action) {
  const button = document.createElement("button");
  button.type = "button";
  button.textContent = title;
  button.addEventListener("click", async () => {
    const tenant = encodeURIComponent(tenantInput.value.trim());
    const response = await fetch(`/v1/tenants/${tenant}/models/${encodeURIComponent(version)}/${action}`, {
      method: "POST", headers: requestHeaders(true),
    });
    if (!response.ok) {
      const data = await response.json();
      setMessage("trainingMessage", data.detail || "Model action failed", true);
      return;
    }
    setMessage("trainingMessage", `${version} ${action}d.`);
    await refreshTraining();
  });
  parent.append(button);
}

async function checkService() {
  try {
    const response = await fetch("/healthz");
    const health = await response.json();
    detectorRuntimeStatus = health.detector_runtime || "unknown";
    const missing = response.ok && detectorRuntimeStatus === "missing";
    byId("serviceStatus").textContent = response.ok
      ? missing ? "API online · GLiNER2 missing" : "Service online"
      : "Service unavailable";
    byId("serviceStatus").parentElement.classList.toggle("warning", missing);
    byId("serviceStatus").title = missing
      ? "Use Python 3.10-3.12 and install standalone dependencies with pip install -e '.[dev]'."
      : "";
    if (missing) byId("modelChip").textContent = "GLiNER2 · not installed";
  } catch {
    byId("serviceStatus").textContent = "Service unavailable";
  }
}

document.querySelectorAll(".nav-item").forEach((button) => {
  button.addEventListener("click", () => {
    document.querySelectorAll(".nav-item").forEach((item) => item.classList.toggle("active", item === button));
    document.querySelectorAll(".view").forEach((view) => {
      const active = view.id === button.dataset.view;
      view.classList.toggle("active-view", active);
      view.hidden = !active;
    });
    if (button.dataset.view === "trainingView") refreshTraining();
    if (button.dataset.view === "dashboardView") refreshDashboard();
  });
});

document.querySelectorAll(".module-tile[data-open-view]").forEach((button) => {
  button.addEventListener("click", () => {
    document.querySelector(`[data-view="${button.dataset.openView}"]`).click();
  });
});

fileInput.addEventListener("change", () => {
  const file = fileInput.files[0];
  byId("fileName").textContent = file ? `${file.name} · ${(file.size / (1024 * 1024)).toFixed(2)} MB` : "Choose a document or drop it here";
  if (file) byId("textInput").value = "";
});
byId("textInput").addEventListener("input", () => {
  if (byId("textInput").value) {
    fileInput.value = "";
    byId("fileName").textContent = "Choose a document or drop it here";
  }
});
byId("dropZone").addEventListener("dragover", (event) => { event.preventDefault(); byId("dropZone").classList.add("drag-over"); });
byId("dropZone").addEventListener("dragleave", () => byId("dropZone").classList.remove("drag-over"));
byId("dropZone").addEventListener("drop", (event) => {
  event.preventDefault();
  byId("dropZone").classList.remove("drag-over");
  if (event.dataTransfer.files.length) {
    fileInput.files = event.dataTransfer.files;
    fileInput.dispatchEvent(new Event("change"));
  }
});
byId("runButton").addEventListener("click", inspectDocument);
byId("submitLabel").addEventListener("click", submitReviewedLabel);
byId("refreshModels").addEventListener("click", refreshTraining);
byId("annotatedFile").addEventListener("change", () => {
  byId("uploadDataset").disabled = !byId("annotatedFile").files.length;
  setMessage("bulkImportMessage", "");
});
byId("uploadDataset").addEventListener("click", uploadAnnotatedDataset);
byId("labelName").addEventListener("input", updateTrainingReadiness);
byId("labelDescription").addEventListener("input", updateTrainingReadiness);
byId("sampleText").addEventListener("input", updateTrainingReadiness);
byId("entityValue").addEventListener("input", updateTrainingReadiness);
tenantInput.addEventListener("change", () => {
  refreshTraining();
  refreshDashboard();
});
byId("trainingKey").addEventListener("change", refreshTraining);
document.addEventListener("selectionchange", () => {
  const selection = window.getSelection();
  const selectedText = selection?.toString();
  if (selectedText?.trim() && selection.rangeCount && byId("sourcePreview").contains(selection.anchorNode)) {
    const range = selection.getRangeAt(0);
    const prefix = document.createRange();
    prefix.selectNodeContents(byId("sourcePreview"));
    prefix.setEnd(range.startContainer, range.startOffset);
    const start = codePointLength(prefix.toString());
    const end = start + codePointLength(selectedText);
    if (codePointSlice(currentSource, start, end) !== selectedText) return;
    byId("sampleText").value = currentSource;
    byId("entityValue").value = selectedText;
    selectedFinding = { start, end, label: "" };
    byId("labelName").value = "";
    byId("labelDescription").value = "";
    updateTrainingReadiness();
  }
});

checkService();
refreshTraining();
updateTrainingReadiness();
refreshDashboard();