import { useEffect, useState } from "react";
import { Check, Link2, Loader2 } from "lucide-react";
import { fetchWebhookSetting, saveWebhookSetting } from "../api";

export default function WebhookSettingsBar() {
  const [url, setUrl] = useState("");
  const [saving, setSaving] = useState(false);
  const [savedMsg, setSavedMsg] = useState("");
  const [error, setError] = useState("");

  useEffect(() => {
    fetchWebhookSetting()
      .then((data) => setUrl(data.webhook_url || ""))
      .catch(() => {});
  }, []);

  async function handleSave(e) {
    e.preventDefault();
    setSaving(true);
    setError("");
    setSavedMsg("");
    try {
      const res = await saveWebhookSetting(url.trim());
      setUrl(res.webhook_url || "");
      setSavedMsg(res.webhook_url ? "Webhook URL saved" : "Webhook cleared");
      setTimeout(() => setSavedMsg(""), 3000);
    } catch (err) {
      setError(err.message);
    } finally {
      setSaving(false);
    }
  }

  return (
    <form onSubmit={handleSave} className="bg-white border border-slate-200 rounded-xl p-4 shadow-xs">
      <div className="flex flex-col sm:flex-row sm:items-center gap-3">
        <div className="flex items-center gap-2 text-sm font-medium text-slate-700 shrink-0">
          <Link2 className="w-4 h-4 text-indigo-600" />
          <span>Outbound Webhook URL</span>
        </div>
        <input
          type="text"
          value={url}
          onChange={(e) => setUrl(e.target.value)}
          placeholder="https://webhook.site/your-id (auto-POSTs AUTO_QUALIFIED & APPROVED leads)"
          className="flex-1 rounded-lg border border-slate-300 px-3 py-1.5 text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500"
        />
        <button
          type="submit"
          disabled={saving}
          className="inline-flex items-center justify-center gap-1.5 rounded-lg bg-slate-900 px-4 py-1.5 text-sm font-medium text-white hover:bg-slate-800 disabled:opacity-50 cursor-pointer"
        >
          {saving ? <Loader2 className="w-4 h-4 animate-spin" /> : <Check className="w-4 h-4" />}
          Save
        </button>
      </div>
      {error && <p className="mt-2 text-xs text-rose-600">{error}</p>}
      {savedMsg && <p className="mt-2 text-xs text-emerald-600">{savedMsg}</p>}
    </form>
  );
}
