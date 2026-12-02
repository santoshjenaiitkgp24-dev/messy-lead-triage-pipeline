import { useState } from "react";
import { FileSpreadsheet, Loader2, Send, Sparkles, Upload } from "lucide-react";
import { ingestCsvFile, ingestSingleLead } from "../api";
import StatusBadge from "./StatusBadge";

const SAMPLE_PRESETS = [
  {
    label: "Messy B2B Lead",
    source: "email",
    raw_text:
      "fwd: hi!! got your contact from a friend. we run a 40-person logistics startup called FreightPulse (freightpulse.com) and our ops team is drowning in manual whatsapp orders. can we hop on a call this week? need to fix this before Q1. - Neha, neha@freightpulse.com",
  },
  {
    label: "Incomplete / Free Email",
    source: "form",
    raw_text:
      "hey do u guys build custom ai agents? we might need one for our clinic soon, let me know pricing. reach me at doc.rahul99@gmail.com",
  },
  {
    label: "Spam Input",
    source: "dm",
    raw_text: "BUY CHEAP FOLLOWERS NOW CLICK HERE!!! 100% GUARANTEED TRAFFIC BOOST!!!",
  },
];

export default function IntakePanel({ onIngestComplete }) {
  const [mode, setMode] = useState("single");
  const [source, setSource] = useState("email");
  const [rawText, setRawText] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [singleResult, setSingleResult] = useState(null);
  const [singleError, setSingleError] = useState("");

  const [csvFile, setCsvFile] = useState(null);
  const [csvLoading, setCsvLoading] = useState(false);
  const [csvResult, setCsvResult] = useState(null);
  const [csvError, setCsvError] = useState("");

  async function handleSingleSubmit(e) {
    e.preventDefault();
    if (!rawText.trim()) {
      setSingleError("Please enter raw lead text before submitting.");
      return;
    }
    setSubmitting(true);
    setSingleError("");
    setSingleResult(null);
    try {
      const res = await ingestSingleLead({ source, raw_text: rawText });
      setSingleResult(res);
      onIngestComplete?.();
    } catch (err) {
      setSingleError(err.message);
    } finally {
      setSubmitting(false);
    }
  }

  async function handleCsvSubmit(e) {
    e.preventDefault();
    if (!csvFile) {
      setCsvError("Please select a .csv file first.");
      return;
    }
    setCsvLoading(true);
    setCsvError("");
    setCsvResult(null);
    try {
      const res = await ingestCsvFile(csvFile);
      setCsvResult(res);
      onIngestComplete?.();
    } catch (err) {
      setCsvError(err.message);
    } finally {
      setCsvLoading(false);
    }
  }

  return (
    <div className="bg-white border border-slate-200 rounded-xl p-5 shadow-xs">
      <div className="flex flex-wrap items-center justify-between gap-3 mb-4">
        <div>
          <h2 className="text-base font-semibold text-slate-900">Lead Intake</h2>
          <p className="text-xs text-slate-500">Submit a single messy inquiry or upload a bulk CSV batch.</p>
        </div>
        <div className="inline-flex rounded-lg bg-slate-100 p-1">
          <button
            type="button"
            onClick={() => setMode("single")}
            className={`px-3 py-1.5 text-xs font-medium rounded-md cursor-pointer ${
              mode === "single" ? "bg-white text-slate-900 shadow-xs" : "text-slate-600 hover:text-slate-900"
            }`}
          >
            Single Lead
          </button>
          <button
            type="button"
            onClick={() => setMode("csv")}
            className={`px-3 py-1.5 text-xs font-medium rounded-md cursor-pointer ${
              mode === "csv" ? "bg-white text-slate-900 shadow-xs" : "text-slate-600 hover:text-slate-900"
            }`}
          >
            Bulk CSV Upload
          </button>
        </div>
      </div>

      {mode === "single" ? (
        <form onSubmit={handleSingleSubmit} className="space-y-3">
          <div className="flex flex-wrap items-center gap-2">
            <span className="text-xs font-medium text-slate-500 flex items-center gap-1">
              <Sparkles className="w-3.5 h-3.5 text-indigo-500" /> Presets:
            </span>
            {SAMPLE_PRESETS.map((preset) => (
              <button
                key={preset.label}
                type="button"
                onClick={() => {
                  setSource(preset.source);
                  setRawText(preset.raw_text);
                  setSingleError("");
                  setSingleResult(null);
                }}
                className="text-xs px-2.5 py-1 rounded-full border border-slate-200 bg-slate-50 hover:bg-indigo-50 hover:border-indigo-200 text-slate-700 cursor-pointer"
              >
                {preset.label}
              </button>
            ))}
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-4 gap-3">
            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">Source</label>
              <select
                value={source}
                onChange={(e) => setSource(e.target.value)}
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm bg-white focus:outline-none focus:ring-2 focus:ring-indigo-500"
              >
                <option value="email">email</option>
                <option value="form">form</option>
                <option value="dm">dm</option>
                <option value="transcript">transcript</option>
              </select>
            </div>
            <div className="sm:col-span-3">
              <label className="block text-xs font-medium text-slate-700 mb-1">Raw Lead Text</label>
              <textarea
                rows={3}
                value={rawText}
                onChange={(e) => setRawText(e.target.value)}
                placeholder="Paste unstructured email, contact form message, DM, or call transcript..."
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500"
              />
            </div>
          </div>

          <div className="flex items-center justify-between gap-3">
            <button
              type="submit"
              disabled={submitting}
              className="inline-flex items-center gap-2 rounded-lg bg-indigo-600 px-4 py-2 text-sm font-medium text-white hover:bg-indigo-700 disabled:opacity-50 cursor-pointer"
            >
              {submitting ? <Loader2 className="w-4 h-4 animate-spin" /> : <Send className="w-4 h-4" />}
              {submitting ? "Extracting & Triaging..." : "Ingest Lead"}
            </button>
          </div>

          {singleError && (
            <div className="rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-700">
              {singleError}
            </div>
          )}

          {singleResult && (
            <div className="rounded-lg border border-slate-200 bg-slate-50 p-3 text-xs space-y-1.5">
              <div className="flex flex-wrap items-center gap-2">
                <StatusBadge status={singleResult.status} />
                {singleResult.duplicate_of && (
                  <span className="px-2 py-0.5 rounded bg-slate-200 text-slate-700 font-medium">
                    Duplicate of {singleResult.duplicate_of.slice(0, 8)}
                  </span>
                )}
                <span className="text-slate-500 font-mono">ID: {singleResult.lead_id}</span>
              </div>
              <p className="text-slate-700">{singleResult.routing_reason}</p>
            </div>
          )}
        </form>
      ) : (
        <form onSubmit={handleCsvSubmit} className="space-y-3">
          <div className="flex flex-col sm:flex-row sm:items-center gap-3 border border-dashed border-slate-300 rounded-lg p-4 bg-slate-50">
            <FileSpreadsheet className="w-6 h-6 text-indigo-600 shrink-0" />
            <div className="flex-1">
              <p className="text-sm font-medium text-slate-800">Upload CSV (`source`, `raw_text`, optional `external_id`)</p>
              <input
                type="file"
                accept=".csv,text/csv"
                onChange={(e) => {
                  setCsvFile(e.target.files?.[0] || null);
                  setCsvError("");
                  setCsvResult(null);
                }}
                className="mt-1.5 block w-full text-xs text-slate-600 file:mr-3 file:py-1.5 file:px-3 file:rounded-md file:border-0 file:text-xs file:font-medium file:bg-indigo-50 file:text-indigo-700 hover:file:bg-indigo-100 cursor-pointer"
              />
            </div>
            <button
              type="submit"
              disabled={csvLoading}
              className="inline-flex items-center justify-center gap-2 rounded-lg bg-indigo-600 px-4 py-2 text-sm font-medium text-white hover:bg-indigo-700 disabled:opacity-50 cursor-pointer shrink-0"
            >
              {csvLoading ? <Loader2 className="w-4 h-4 animate-spin" /> : <Upload className="w-4 h-4" />}
              {csvLoading ? "Processing Batch..." : "Upload & Process"}
            </button>
          </div>

          {csvError && (
            <div className="rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-700">
              {csvError}
            </div>
          )}

          {csvResult && (
            <div className="space-y-2">
              <div className="flex flex-wrap gap-3 text-xs font-medium">
                <span className="px-2.5 py-1 rounded bg-slate-100 text-slate-700">Total: {csvResult.total_rows}</span>
                <span className="px-2.5 py-1 rounded bg-emerald-50 text-emerald-700">
                  Processed: {csvResult.processed_count}
                </span>
                <span className="px-2.5 py-1 rounded bg-slate-100 text-slate-700">
                  Duplicates: {csvResult.duplicate_count}
                </span>
                <span className="px-2.5 py-1 rounded bg-rose-50 text-rose-700">Failed: {csvResult.failed_count}</span>
              </div>
              <div className="max-h-48 overflow-y-auto border border-slate-200 rounded-lg">
                <table className="w-full text-left text-xs">
                  <thead className="bg-slate-50 text-slate-600 sticky top-0">
                    <tr>
                      <th className="px-3 py-2">Row</th>
                      <th className="px-3 py-2">External ID</th>
                      <th className="px-3 py-2">Outcome</th>
                      <th className="px-3 py-2">Triage Status</th>
                      <th className="px-3 py-2">Details</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {csvResult.results.map((r) => (
                      <tr key={r.row_number}>
                        <td className="px-3 py-1.5 font-mono">{r.row_number}</td>
                        <td className="px-3 py-1.5 text-slate-600">{r.external_id || "—"}</td>
                        <td className="px-3 py-1.5">
                          <StatusBadge status={r.outcome} />
                        </td>
                        <td className="px-3 py-1.5">{r.status ? <StatusBadge status={r.status} /> : "—"}</td>
                        <td className="px-3 py-1.5 text-slate-600">{r.error || r.lead_id?.slice(0, 8) || "—"}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}
        </form>
      )}
    </div>
  );
}
