import { useEffect, useState } from "react";
import { AlertTriangle, CheckCircle2, Globe, Loader2, RefreshCw, X, XCircle } from "lucide-react";
import { retryLeadWebhook, updateLead } from "../api";
import StatusBadge from "./StatusBadge";

export default function LeadDetailDrawer({ lead, onClose, onLeadUpdated }) {
  const [form, setForm] = useState(null);
  const [saving, setSaving] = useState(false);
  const [retrying, setRetrying] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    if (lead?.extracted) {
      setForm({ ...lead.extracted });
      setError("");
    }
  }, [lead]);

  if (!lead || !form) return null;

  function handleFieldChange(key, value) {
    setForm((prev) => ({ ...prev, [key]: value === "" ? null : value }));
  }

  async function handleAction(action) {
    setSaving(true);
    setError("");
    try {
      const updated = await updateLead(lead.lead_id, {
        extracted: {
          ...form,
          confidence_score: Number(form.confidence_score) || 0,
        },
        action,
      });
      onLeadUpdated?.(updated);
    } catch (err) {
      setError(err.message);
    } finally {
      setSaving(false);
    }
  }

  async function handleRetryWebhook() {
    setRetrying(true);
    setError("");
    try {
      const updated = await retryLeadWebhook(lead.lead_id);
      onLeadUpdated?.(updated);
    } catch (err) {
      setError(err.message);
    } finally {
      setRetrying(false);
    }
  }

  const enr = lead.enrichment || {};

  return (
    <div className="fixed inset-0 z-50 flex justify-end bg-slate-900/40 backdrop-blur-[1px]">
      <div className="w-full max-w-2xl bg-white h-full overflow-y-auto shadow-2xl border-l border-slate-200 flex flex-col">
        <div className="sticky top-0 z-10 bg-white border-b border-slate-200 px-6 py-4 flex items-center justify-between">
          <div>
            <div className="flex items-center gap-2">
              <h3 className="text-base font-semibold text-slate-900">Lead Execution Trace</h3>
              <StatusBadge status={lead.status} />
            </div>
            <p className="text-xs text-slate-500 font-mono mt-0.5">{lead.lead_id}</p>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="p-1.5 rounded-lg text-slate-500 hover:bg-slate-100 hover:text-slate-800 cursor-pointer"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        <div className="p-6 space-y-6 flex-1">
          {error && (
            <div className="rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-700">
              {error}
            </div>
          )}

          <section className="rounded-lg bg-slate-50 border border-slate-200 p-4 space-y-2">
            <div className="flex items-center justify-between text-xs text-slate-500">
              <span>
                Source: <strong className="text-slate-800 uppercase">{lead.source}</strong>
                {lead.external_id ? ` • External ID: ${lead.external_id}` : ""}
              </span>
              <span>{new Date(lead.created_at).toLocaleString()}</span>
            </div>
            <p className="text-sm text-slate-800 whitespace-pre-wrap">{lead.raw_text}</p>
            <p className="text-xs text-slate-600 pt-1 border-t border-slate-200">
              <strong>Routing Reason:</strong> {lead.routing_reason}
            </p>
          </section>

          <section className="space-y-3">
            <div className="flex items-center justify-between">
              <h4 className="text-sm font-semibold text-slate-900">Extracted Fields (Editable for Review)</h4>
              <span className="text-xs text-slate-500">
                Confidence: <strong>{Math.round((form.confidence_score || 0) * 100)}%</strong>
              </span>
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-xs">
              {[
                ["contact_name", "Contact Name"],
                ["email", "Email"],
                ["company_name", "Company Name"],
                ["company_domain", "Company Domain"],
                ["budget", "Budget"],
              ].map(([key, label]) => (
                <div key={key}>
                  <label className="block font-medium text-slate-600 mb-1">{label}</label>
                  <input
                    type="text"
                    value={form[key] ?? ""}
                    onChange={(e) => handleFieldChange(key, e.target.value)}
                    placeholder="null"
                    className="w-full rounded-lg border border-slate-300 px-2.5 py-1.5 text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500"
                  />
                </div>
              ))}
              <div>
                <label className="block font-medium text-slate-600 mb-1">Intent</label>
                <select
                  value={form.intent || "UNKNOWN"}
                  onChange={(e) => handleFieldChange("intent", e.target.value)}
                  className="w-full rounded-lg border border-slate-300 px-2.5 py-1.5 text-sm bg-white focus:outline-none focus:ring-2 focus:ring-indigo-500"
                >
                  {["SALES", "PARTNERSHIP", "SUPPORT", "SPAM", "UNKNOWN"].map((opt) => (
                    <option key={opt} value={opt}>
                      {opt}
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label className="block font-medium text-slate-600 mb-1">Urgency</label>
                <select
                  value={form.urgency || "LOW"}
                  onChange={(e) => handleFieldChange("urgency", e.target.value)}
                  className="w-full rounded-lg border border-slate-300 px-2.5 py-1.5 text-sm bg-white focus:outline-none focus:ring-2 focus:ring-indigo-500"
                >
                  {["HIGH", "MEDIUM", "LOW"].map((opt) => (
                    <option key={opt} value={opt}>
                      {opt}
                    </option>
                  ))}
                </select>
              </div>
              <div className="sm:col-span-2">
                <label className="block font-medium text-slate-600 mb-1">Summary</label>
                <textarea
                  rows={2}
                  value={form.summary ?? ""}
                  onChange={(e) => handleFieldChange("summary", e.target.value)}
                  className="w-full rounded-lg border border-slate-300 px-2.5 py-1.5 text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500"
                />
              </div>
            </div>

            <div className="flex flex-wrap gap-2 pt-1">
              <button
                type="button"
                disabled={saving}
                onClick={() => handleAction("APPROVE")}
                className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-600 px-3.5 py-2 text-xs font-medium text-white hover:bg-emerald-700 disabled:opacity-50 cursor-pointer"
              >
                {saving ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <CheckCircle2 className="w-3.5 h-3.5" />}
                Approve & Send Webhook
              </button>
              <button
                type="button"
                disabled={saving}
                onClick={() => handleAction("REJECT")}
                className="inline-flex items-center gap-1.5 rounded-lg bg-rose-600 px-3.5 py-2 text-xs font-medium text-white hover:bg-rose-700 disabled:opacity-50 cursor-pointer"
              >
                <XCircle className="w-3.5 h-3.5" />
                Reject Lead
              </button>
              <button
                type="button"
                disabled={saving}
                onClick={() => handleAction(null)}
                className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3.5 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50 cursor-pointer"
              >
                Save Edits Only
              </button>
            </div>
          </section>

          <section className="space-y-2 border-t border-slate-200 pt-4">
            <h4 className="text-sm font-semibold text-slate-900 flex items-center gap-1.5">
              <Globe className="w-4 h-4 text-indigo-600" /> Live Enrichment Results
            </h4>
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-2 text-xs">
              <div className="rounded-lg border border-slate-200 p-2.5">
                <div className="text-slate-500">MX Valid</div>
                <div className="font-semibold text-slate-900 mt-0.5">{enr.domain_valid ? "Yes" : "No"}</div>
              </div>
              <div className="rounded-lg border border-slate-200 p-2.5">
                <div className="text-slate-500">Free Email</div>
                <div className="font-semibold text-slate-900 mt-0.5">{enr.is_free_email ? "Yes" : "No"}</div>
              </div>
              <div className="rounded-lg border border-slate-200 p-2.5">
                <div className="text-slate-500">Website Live</div>
                <div className="font-semibold text-slate-900 mt-0.5">
                  {enr.website_live ? `Yes (${enr.website_status_code})` : "No"}
                </div>
              </div>
              <div className="rounded-lg border border-slate-200 p-2.5">
                <div className="text-slate-500">Page Title</div>
                <div className="font-semibold text-slate-900 mt-0.5 truncate" title={enr.website_title || ""}>
                  {enr.website_title || "—"}
                </div>
              </div>
            </div>
            {enr.enrichment_errors?.length > 0 && (
              <div className="rounded-lg border border-amber-200 bg-amber-50 p-2.5 text-xs text-amber-800 space-y-1">
                <div className="font-medium flex items-center gap-1">
                  <AlertTriangle className="w-3.5 h-3.5" /> Enrichment Errors
                </div>
                {enr.enrichment_errors.map((errMsg, idx) => (
                  <div key={idx} className="font-mono">
                    • {errMsg}
                  </div>
                ))}
              </div>
            )}
          </section>

          <section className="space-y-2 border-t border-slate-200 pt-4">
            <div className="flex items-center justify-between">
              <h4 className="text-sm font-semibold text-slate-900">Outbound Webhook Delivery</h4>
              <button
                type="button"
                disabled={retrying}
                onClick={handleRetryWebhook}
                className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50 cursor-pointer"
              >
                <RefreshCw className={`w-3.5 h-3.5 ${retrying ? "animate-spin" : ""}`} />
                Retry Webhook
              </button>
            </div>
            <div className="rounded-lg border border-slate-200 p-3 text-xs space-y-1 bg-slate-50">
              <div className="flex items-center gap-2">
                <span className="text-slate-500">Status:</span>
                {lead.webhook_status ? <StatusBadge status={lead.webhook_status} /> : <span>Not triggered</span>}
                {lead.webhook_status_code && (
                  <span className="font-mono text-slate-600">HTTP {lead.webhook_status_code}</span>
                )}
                <span className="text-slate-500 ml-auto">Attempts: {lead.webhook_attempts || 0}</span>
              </div>
              {lead.webhook_url && (
                <div className="text-slate-600 truncate">
                  <span className="text-slate-500">URL:</span> {lead.webhook_url}
                </div>
              )}
              {lead.webhook_error && <div className="text-rose-600 font-mono">{lead.webhook_error}</div>}
            </div>
          </section>

          {lead.pipeline_errors?.length > 0 && (
            <section className="space-y-1 border-t border-slate-200 pt-4">
              <h4 className="text-sm font-semibold text-rose-700">Pipeline Errors</h4>
              <div className="rounded-lg border border-rose-200 bg-rose-50 p-3 text-xs font-mono text-rose-800 space-y-1">
                {lead.pipeline_errors.map((e, i) => (
                  <div key={i}>• {e}</div>
                ))}
              </div>
            </section>
          )}

          <section className="border-t border-slate-200 pt-4">
            <details className="text-xs">
              <summary className="cursor-pointer font-medium text-slate-600 hover:text-slate-900">
                View Full Raw Audit JSON
              </summary>
              <pre className="mt-2 rounded-lg bg-slate-900 text-slate-100 p-3 overflow-x-auto text-[11px]">
                {JSON.stringify(lead, null, 2)}
              </pre>
            </details>
          </section>
        </div>
      </div>
    </div>
  );
}
