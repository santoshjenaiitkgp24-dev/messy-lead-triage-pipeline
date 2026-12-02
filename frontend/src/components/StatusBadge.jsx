const STATUS_STYLES = {
  AUTO_QUALIFIED: "bg-emerald-50 text-emerald-700 border-emerald-200",
  APPROVED: "bg-blue-50 text-blue-700 border-blue-200",
  NEEDS_REVIEW: "bg-amber-50 text-amber-700 border-amber-200",
  REJECTED: "bg-rose-50 text-rose-700 border-rose-200",
  PROCESSED: "bg-emerald-50 text-emerald-700 border-emerald-200",
  DUPLICATE: "bg-slate-100 text-slate-700 border-slate-200",
  FAILED: "bg-rose-50 text-rose-700 border-rose-200",
  SENT: "bg-emerald-50 text-emerald-700 border-emerald-200",
  SKIPPED: "bg-slate-100 text-slate-600 border-slate-200",
};

export default function StatusBadge({ status }) {
  const key = (status || "UNKNOWN").toUpperCase();
  const cls = STATUS_STYLES[key] || "bg-slate-100 text-slate-700 border-slate-200";
  return (
    <span className={`inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-medium border ${cls}`}>
      {key.replaceAll("_", " ")}
    </span>
  );
}
