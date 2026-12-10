import { ReactNode } from "react";
import { Loader2, AlertCircle, Inbox } from "lucide-react";

export const inr = (n: number) => "₹" + Number(n || 0).toLocaleString("en-IN", { maximumFractionDigits: 2 });
export const when = (s?: string) => (s ? new Date(s).toLocaleString("en-IN", { dateStyle: "medium", timeStyle: "short" }) : "—");
export const words = (s?: string) => (s || "").replace(/_/g, " ");

const TONES: Record<string, string> = {
  neutral: "bg-slate-100 text-slate-700 ring-slate-200", blue: "bg-brand-soft text-brand-dark ring-blue-200", green: "bg-emerald-50 text-emerald-800 ring-emerald-200",
  amber: "bg-amber-50 text-amber-800 ring-amber-200", red: "bg-red-50 text-red-800 ring-red-200", violet: "bg-violet-50 text-violet-800 ring-violet-200",
};
export function Badge({ tone = "neutral", children }: { tone?: string; children: ReactNode }) {
  return <span className={`inline-flex items-center gap-1 whitespace-nowrap rounded px-1.5 py-0.5 text-xs font-medium ring-1 ring-inset ${TONES[tone]}`}>{children}</span>;
}
export const Simulated = () => <Badge tone="violet">Simulated</Badge>;

export const STATUS: Record<string, [string, string]> = {
  new: ["Not investigated", "neutral"], awaiting_evidence: ["Awaiting evidence", "amber"], human_review: ["Needs human review", "red"],
  ready_for_review: ["Ready for reviewer", "blue"], resolved: ["Reviewed", "green"],
};
export const StatusBadge = ({ s }: { s: string }) => <Badge tone={(STATUS[s] || STATUS.new)[1]}>{(STATUS[s] || [s])[0]}</Badge>;
export const RES_TONE: Record<string, string> = { unresolved: "red", favours_customer: "blue", favours_seller: "amber" };
export const STANCE_TONE: Record<string, string> = { favours_customer: "blue", favours_seller: "amber", inconclusive: "red", neutral: "neutral" };

export function Btn({ children, variant = "primary", className = "", ...p }: any) {
  const v = { primary: "bg-brand text-white hover:bg-brand-dark disabled:bg-slate-300", secondary: "border border-slate-300 bg-white text-ink hover:bg-slate-50 disabled:text-slate-400", ghost: "text-slate-600 hover:bg-slate-100", danger: "border border-red-200 bg-white text-red-700 hover:bg-red-50" }[variant as string];
  return <button {...p} className={`inline-flex items-center justify-center gap-1.5 rounded-md px-3 py-2 text-sm font-medium transition-colors disabled:cursor-not-allowed ${v} ${className}`}>{children}</button>;
}
export const Spinner = ({ label }: { label?: string }) => <div className="flex items-center gap-2 py-10 text-sm text-slate-500"><Loader2 className="h-4 w-4 animate-spin" />{label || "Loading…"}</div>;
export function ErrorBox({ error, retry }: { error: string; retry?: () => void }) {
  return <div role="alert" className="flex items-start gap-3 rounded-lg border border-red-200 bg-red-50 p-4 text-sm text-red-800"><AlertCircle className="mt-0.5 h-4 w-4 shrink-0" /><div className="flex-1">{error}</div>{retry && <button onClick={retry} className="font-medium underline">Retry</button>}</div>;
}
export function Empty({ title, children, action }: { title: string; children?: ReactNode; action?: ReactNode }) {
  return <div className="flex flex-col items-center rounded-lg border border-dashed border-slate-300 bg-white px-6 py-12 text-center"><Inbox className="mb-3 h-6 w-6 text-slate-400" /><div className="font-medium">{title}</div>{children && <p className="mt-1 max-w-md text-sm text-slate-500">{children}</p>}{action && <div className="mt-4">{action}</div>}</div>;
}
export function PageHeader({ title, sub, actions }: { title: ReactNode; sub?: ReactNode; actions?: ReactNode }) {
  return <div className="mb-6 flex flex-wrap items-start justify-between gap-3"><div><h1 className="text-xl font-semibold">{title}</h1>{sub && <p className="mt-0.5 text-sm text-slate-500">{sub}</p>}</div>{actions && <div className="flex flex-wrap gap-2">{actions}</div>}</div>;
}
export const Section = ({ title, children, aside }: { title: ReactNode; children: ReactNode; aside?: ReactNode }) => (
  <section className="card"><div className="flex items-center justify-between border-b border-line px-4 py-3"><h2 className="text-sm font-semibold">{title}</h2>{aside}</div><div className="p-4">{children}</div></section>
);
