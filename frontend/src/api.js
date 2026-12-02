const API_BASE = (import.meta.env.VITE_API_BASE_URL || "http://127.0.0.1:8000").replace(/\/+$/, "");

async function handleResponse(res) {
  const contentType = res.headers.get("content-type") || "";
  const data = contentType.includes("application/json") ? await res.json() : await res.text();
  if (!res.ok) {
    const msg =
      (typeof data === "object" && data !== null && (data.error || data.detail)) ||
      (typeof data === "string" && data) ||
      `HTTP ${res.status}`;
    throw new Error(msg);
  }
  return data;
}

export async function fetchStats() {
  const res = await fetch(`${API_BASE}/api/stats`);
  return handleResponse(res);
}

export async function fetchLeads(status = "ALL") {
  const query = status && status !== "ALL" ? `?status=${encodeURIComponent(status)}` : "";
  const res = await fetch(`${API_BASE}/api/leads${query}`);
  return handleResponse(res);
}

export async function fetchLeadDetail(leadId) {
  const res = await fetch(`${API_BASE}/api/leads/${encodeURIComponent(leadId)}`);
  return handleResponse(res);
}

export async function ingestSingleLead({ source, raw_text, external_id }) {
  const res = await fetch(`${API_BASE}/api/ingest`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ source, raw_text, external_id: external_id || undefined }),
  });
  return handleResponse(res);
}

export async function ingestCsvFile(file) {
  const formData = new FormData();
  formData.append("file", file);
  const res = await fetch(`${API_BASE}/api/ingest/csv`, {
    method: "POST",
    body: formData,
  });
  return handleResponse(res);
}

export async function updateLead(leadId, payload) {
  const res = await fetch(`${API_BASE}/api/leads/${encodeURIComponent(leadId)}`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  return handleResponse(res);
}

export async function retryLeadWebhook(leadId) {
  const res = await fetch(`${API_BASE}/api/leads/${encodeURIComponent(leadId)}/retry-webhook`, {
    method: "POST",
  });
  return handleResponse(res);
}

export async function fetchWebhookSetting() {
  const res = await fetch(`${API_BASE}/api/settings/webhook`);
  return handleResponse(res);
}

export async function saveWebhookSetting(webhookUrl) {
  const res = await fetch(`${API_BASE}/api/settings/webhook`, {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ webhook_url: webhookUrl }),
  });
  return handleResponse(res);
}

export function getExportCsvUrl(status = "ALL") {
  const query = status && status !== "ALL" ? `?status=${encodeURIComponent(status)}` : "";
  return `${API_BASE}/api/leads/export${query}`;
}
