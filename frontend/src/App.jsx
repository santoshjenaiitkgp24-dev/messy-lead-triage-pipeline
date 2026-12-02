import { useCallback, useEffect, useState } from "react";
import { Download, RefreshCw } from "lucide-react";
import { fetchLeads, fetchStats, getExportCsvUrl } from "./api";
import IntakePanel from "./components/IntakePanel";
import LeadDetailDrawer from "./components/LeadDetailDrawer";
import StatusBadge from "./components/StatusBadge";
import WebhookSettingsBar from "./components/WebhookSettingsBar";

const FILTER_TABS = [
  { key: "ALL", label: "All" },
  { key: "AUTO_QUALIFIED", label: "Auto-Qualified" },
  { key: "NEEDS_REVIEW", label: "Needs Review" },
  { key: "APPROVED", label: "Approved" },
  { key: "REJECTED", label: "Rejected" },
];

export default function App() {
  const [activeFilter, setActiveFilter] = useState("ALL");
  const [leads, setLeads] = useState([]);
  const [stats, setStats] = useState({ total: 0, AUTO_QUALIFIED: 0, NEEDS_REVIEW: 0, APPROVED: 0, REJECTED: 0 });
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [selectedLead, setSelectedLead] = useState(null);

  const loadDashboard = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const [leadsData, statsData] = await Promise.all([fetchLeads(activeFilter), fetchStats()]);
      setLeads(leadsData);
      setStats(statsData);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }, [activeFilter]);

  useEffect(() => {
    loadDashboard();
  }, [loadDashboard]);

  function handleLeadUpdated(updated) {
    setSelectedLead(updated);
    loadDashboard();
  }

  return (
    <div className="min-h-screen bg-slate-50 text-slate-900">
      <header className="bg-white border-b border-slate-200">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 py-4 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2">
          <div>
            <h1 className="text-xl font-bold tracking-tight text-slate-900">Lead Intake & Triage Pipeline</h1>
            <p className="text-xs text-slate-500">
              Open-access B2B lead extraction, live DNS/HTTP enrichment & deterministic routing
            </p>
          </div>
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={loadDashboard}
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50 cursor-pointer"
            >
              <RefreshCw className={`w-3.5 h-3.5 ${loading ? "animate-spin" : ""}`} />
              Refresh
            </button>
            <a
              href={getExportCsvUrl(activeFilter)}
              className="inline-flex items-center gap-1.5 rounded-lg bg-slate-900 px-3 py-1.5 text-xs font-medium text-white hover:bg-slate-800"
            >
              <Download className="w-3.5 h-3.5" />
              Export CSV
            </a>
          </div>
        </div>
      </header>

      <main className="max-w-7xl mx-auto px-4 sm:px-6 py-6 space-y-6">
        <WebhookSettingsBar />

        <section className="grid grid-cols-2 sm:grid-cols-5 gap-3">
          {[
            ["Total Leads", stats.total, "text-slate-900"],
            ["Auto-Qualified", stats.AUTO_QUALIFIED, "text-emerald-700"],
            ["Needs Review", stats.NEEDS_REVIEW, "text-amber-700"],
            ["Approved", stats.APPROVED, "text-blue-700"],
            ["Rejected", stats.REJECTED, "text-rose-700"],
          ].map(([label, val, color]) => (
            <div key={label} className="bg-white border border-slate-200 rounded-xl p-4 shadow-xs">
              <div className="text-xs font-medium text-slate-500">{label}</div>
              <div className={`text-2xl font-bold mt-1 ${color}`}>{val ?? 0}</div>
            </div>
          ))}
        </section>

        <IntakePanel onIngestComplete={loadDashboard} />

        <section className="bg-white border border-slate-200 rounded-xl shadow-xs overflow-hidden">
          <div className="px-5 py-3.5 border-b border-slate-200 flex flex-wrap items-center justify-between gap-3">
            <div className="flex flex-wrap gap-1.5">
              {FILTER_TABS.map((tab) => (
                <button
                  key={tab.key}
                  type="button"
                  onClick={() => setActiveFilter(tab.key)}
                  className={`px-3 py-1.5 rounded-lg text-xs font-medium cursor-pointer ${
                    activeFilter === tab.key
                      ? "bg-indigo-600 text-white"
                      : "bg-slate-100 text-slate-700 hover:bg-slate-200"
                  }`}
                >
                  {tab.label}
                </button>
              ))}
            </div>
            <span className="text-xs text-slate-500">Click any row to inspect execution trace or review</span>
          </div>

          {error && (
            <div className="m-4 rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-700">
              Failed to load leads: {error}
            </div>
          )}

          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="bg-slate-50 text-xs text-slate-500 uppercase border-b border-slate-200">
                <tr>
                  <th className="px-4 py-3">Contact / Company</th>
                  <th className="px-4 py-3">Intent</th>
                  <th className="px-4 py-3">Status</th>
                  <th className="px-4 py-3">Enrichment</th>
                  <th className="px-4 py-3">Webhook</th>
                  <th className="px-4 py-3">Source</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {!loading && leads.length === 0 ? (
                  <tr>
                    <td colSpan={6} className="px-4 py-10 text-center text-sm text-slate-500">
                      No leads found in this view. Use the intake form above to submit a lead.
                    </td>
                  </tr>
                ) : (
                  leads.map((lead) => {
                    const ext = lead.extracted || {};
                    const enr = lead.enrichment || {};
                    return (
                      <tr
                        key={lead.lead_id}
                        onClick={() => setSelectedLead(lead)}
                        className="hover:bg-indigo-50/40 cursor-pointer transition-colors"
                      >
                        <td className="px-4 py-3">
                          <div className="font-medium text-slate-900">
                            {ext.contact_name || ext.email || "Unknown Contact"}
                          </div>
                          <div className="text-xs text-slate-500">
                            {ext.company_name || ext.company_domain || "No company"} • {ext.email || "No email"}
                          </div>
                        </td>
                        <td className="px-4 py-3 text-xs">
                          <span className="font-medium text-slate-800">{ext.intent}</span>
                          <span className="text-slate-400"> • {ext.urgency}</span>
                        </td>
                        <td className="px-4 py-3">
                          <StatusBadge status={lead.status} />
                        </td>
                        <td className="px-4 py-3 text-xs text-slate-600">
                          {enr.domain_valid ? "MX✓" : "MX✗"} • {enr.website_live ? "Web✓" : "Web✗"}
                          {enr.is_free_email ? " • FreeEmail" : ""}
                        </td>
                        <td className="px-4 py-3 text-xs">
                          {lead.webhook_status ? <StatusBadge status={lead.webhook_status} /> : "—"}
                        </td>
                        <td className="px-4 py-3 text-xs uppercase text-slate-500">{lead.source}</td>
                      </tr>
                    );
                  })
                )}
              </tbody>
            </table>
          </div>
        </section>
      </main>

      <LeadDetailDrawer
        lead={selectedLead}
        onClose={() => setSelectedLead(null)}
        onLeadUpdated={handleLeadUpdated}
      />
    </div>
  );
}
