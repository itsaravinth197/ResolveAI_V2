import { useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { Bar, BarChart, CartesianGrid, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { FilePlus2, Play, RotateCcw } from "lucide-react";
import { api } from "../api";
import { useAuth } from "../auth";
import { Badge, Btn, Empty, ErrorBox, PageHeader, Section, Spinner, inr, words } from "../ui";

const CATS = [["", "All categories"], ["not_delivered", "Non-delivery"], ["duplicate_payment", "Duplicate payment"], ["not_dispatched", "Non-dispatch"], ["damaged", "Damaged item"], ["refund_rejected", "Refund rejected"], ["unclassified", "Unclassified"]];
const STATUSES = [["", "All statuses"], ["new", "Not investigated"], ["awaiting_evidence", "Awaiting evidence"], ["human_review", "Needs human review"], ["ready_for_review", "Ready for reviewer"], ["resolved", "Reviewed"]];
const AX = { fontSize: 11, fill: "currentColor" };

function Tile({ label, value, sub, title }: { label: string; value: any; sub?: string; title?: string }) {
  return <div className="card p-4" title={title}><div className="text-xs text-slate-500">{label}</div><div className="mt-1 text-2xl font-semibold tabular-nums">{value ?? "—"}</div>{sub && <div className="mt-0.5 text-xs text-slate-400">{sub}</div>}</div>;
}
const pct = (r: number | null) => (r === null || r === undefined ? "—" : `${Math.round(r * 100)}%`);
const num = (v: number | null, d = 1) => (v === null || v === undefined ? "—" : v.toFixed(d));

export default function Dashboard() {
  const { can } = useAuth(); const nav = useNavigate();
  const blank = { date_from: "", date_to: "", status: "", category: "", include_demo: true };
  const [f, setF] = useState<any>(blank); const [d, setD] = useState<any>(null); const [samples, setSamples] = useState<any[]>([]);
  const [err, setErr] = useState(""); const [busy, setBusy] = useState("");
  const load = () => { setErr(""); api.analytics(f).then(setD).catch((e) => setErr(e.message)); };
  useEffect(load, [f]);
  useEffect(() => { api.samples().then(setSamples).catch(() => {}); }, []);
  const open = async (id: string) => { setBusy(id); try { const c = await api.loadSample(id, false); nav(`/cases/${c.id}`); } catch (e: any) { setErr(e.message); setBusy(""); } };
  const set = (k: string) => (e: any) => setF({ ...f, [k]: e.target.type === "checkbox" ? e.target.checked : e.target.value });
  if (err && !d) return <ErrorBox error={err} retry={load} />;
  const t = d?.totals; const defs = d?.definitions || {};
  return (
    <>
      <PageHeader title="Operations dashboard" sub="Every figure is computed from stored cases at request time." actions={can("case:create") && <Link to="/new"><Btn><FilePlus2 className="h-4 w-4" />New dispute</Btn></Link>} />
      <div className="card mb-5 flex flex-wrap items-end gap-3 p-3" role="search" aria-label="Dashboard filters">
        <label><span className="label">Opened from</span><input type="date" className="input" value={f.date_from} onChange={set("date_from")} /></label>
        <label><span className="label">to</span><input type="date" className="input" value={f.date_to} onChange={set("date_to")} /></label>
        <label><span className="label">Status</span><select className="input" value={f.status} onChange={set("status")}>{STATUSES.map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select></label>
        <label><span className="label">Category</span><select className="input" value={f.category} onChange={set("category")}>{CATS.map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select></label>
        <label className="flex items-center gap-2 pb-2 text-sm"><input type="checkbox" checked={f.include_demo} onChange={set("include_demo")} />Include demo cases</label>
        <Btn variant="ghost" onClick={() => setF(blank)}><RotateCcw className="h-3.5 w-3.5" />Reset</Btn>
      </div>
      {!d ? <Spinner /> : <>
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <Tile label="Total disputes" value={t.total} sub={`${t.open} open · ${t.resolved} reviewed`} />
          <Tile label="Awaiting evidence" value={t.awaiting_evidence} sub={`${t.human_review} need human review`} />
          <Tile label="Unresolved contradictions" value={t.unresolved_contradictions} sub="in latest investigations" title={defs.unresolved_contradictions} />
          <Tile label="Amount in dispute" value={inr(t.amount_in_dispute)} sub="cases not yet reviewed" />
          <Tile label="Median time to decision" value={d.time_to_decision_hours.median === null ? "—" : `${num(d.time_to_decision_hours.median)} h`} sub={`${d.time_to_decision_hours.count} decided case(s)`} title={defs.time_to_decision_hours} />
          <Tile label="Evidence requirement coverage" value={pct(d.requirement_coverage.rate)} sub={`${d.requirement_coverage.satisfied}/${d.requirement_coverage.total} requirements met`} title={defs.requirement_coverage} />
          <Tile label="Documents read cleanly" value={pct(d.document_read_rate.rate)} sub={`${d.document_read_rate.read}/${d.document_read_rate.total} uploads`} title={defs.document_read_rate} />
          <Tile label="Median engine time" value={d.engine_ms.median === null ? "—" : `${num(d.engine_ms.median, 2)} ms`} sub={`${d.engine_ms.count} real runs · ${t.simulations} simulations`} title={defs.engine_ms} />
        </div>
        {t.total === 0 ? <div className="mt-6"><Empty title="No cases match these filters">Load a sample dispute below, create a case, or widen the filters.</Empty></div> : <>
          <div className="mt-6 grid gap-5 lg:grid-cols-2">
            <Section title="Dispute trend by month"><div className="h-56 text-slate-500"><ResponsiveContainer><LineChart data={d.monthly}><CartesianGrid stroke="#E3E8EF" strokeOpacity={0.5} /><XAxis dataKey="month" tick={AX} /><YAxis allowDecimals={false} tick={AX} /><Tooltip /><Legend />
              <Line type="monotone" dataKey="opened" name="Opened" stroke="#2563EB" strokeWidth={2} /><Line type="monotone" dataKey="decided" name="Decided" stroke="#0F766E" strokeWidth={2} /></LineChart></ResponsiveContainer></div></Section>
            <Section title="Disputes by category"><div className="h-56 text-slate-500"><ResponsiveContainer><BarChart data={d.categories} layout="vertical" margin={{ left: 10 }}><CartesianGrid horizontal={false} stroke="#E3E8EF" strokeOpacity={0.5} /><XAxis type="number" allowDecimals={false} tick={AX} /><YAxis type="category" dataKey="label" width={115} tick={AX} /><Tooltip /><Bar dataKey="count" fill="#2563EB" radius={[0, 3, 3, 0]} barSize={14} /></BarChart></ResponsiveContainer></div></Section>
            <Section title="Recommended outcomes"><div className="h-56 text-slate-500"><ResponsiveContainer><BarChart data={d.outcomes.map((o: any) => ({ ...o, label: words(o.outcome).toLowerCase() }))} layout="vertical" margin={{ left: 10 }}><CartesianGrid horizontal={false} stroke="#E3E8EF" strokeOpacity={0.5} /><XAxis type="number" allowDecimals={false} tick={AX} /><YAxis type="category" dataKey="label" width={170} tick={{ ...AX, fontSize: 10 }} /><Tooltip /><Bar dataKey="count" fill="#6D28D9" radius={[0, 3, 3, 0]} barSize={14} /></BarChart></ResponsiveContainer></div></Section>
            <Section title="Time to human decision"><div className="h-56 text-slate-500"><ResponsiveContainer><BarChart data={d.decision_time_distribution}><CartesianGrid vertical={false} stroke="#E3E8EF" strokeOpacity={0.5} /><XAxis dataKey="bucket" tick={AX} /><YAxis allowDecimals={false} tick={AX} /><Tooltip /><Bar dataKey="count" fill="#0F766E" radius={[3, 3, 0, 0]} barSize={28} /></BarChart></ResponsiveContainer></div></Section>
            <Section title="Evidence sources"><div className="h-56 text-slate-500"><ResponsiveContainer><BarChart data={d.evidence_sources} layout="vertical" margin={{ left: 10 }}><CartesianGrid horizontal={false} stroke="#E3E8EF" strokeOpacity={0.5} /><XAxis type="number" allowDecimals={false} tick={AX} /><YAxis type="category" dataKey="source" width={150} tick={{ ...AX, fontSize: 10 }} /><Tooltip /><Bar dataKey="count" fill="#B45309" radius={[0, 3, 3, 0]} barSize={12} /></BarChart></ResponsiveContainer></div></Section>
            <Section title="Open workload"><table className="w-full text-sm"><thead><tr className="border-b border-line"><th className="th">Owner / assignee</th><th className="th text-right">Open cases</th></tr></thead>
              <tbody className="divide-y divide-line">{d.workload.map((w: any) => <tr key={w.user_id}><td className="td">{w.name}</td><td className="td text-right tabular-nums">{w.open_cases}</td></tr>)}</tbody></table></Section>
          </div>
          <div className="mt-5"><Section title="Agent performance" aside={<span className="text-xs text-slate-500">Real runs only; reused = skipped because new evidence did not affect the agent</span>}>
            <div className="-m-4 overflow-x-auto"><table className="w-full text-sm"><thead className="border-b border-line"><tr><th className="th">Agent</th><th className="th text-right">Runs</th><th className="th text-right">Reused</th><th className="th text-right">Avg ms</th><th className="th text-right">Findings / run</th><th className="th">Stances</th></tr></thead>
              <tbody className="divide-y divide-line">{d.agents.map((a: any) => <tr key={a.agent}><td className="td font-medium capitalize">{a.agent}</td><td className="td text-right tabular-nums">{a.runs}</td><td className="td text-right tabular-nums">{a.reused}</td><td className="td text-right tabular-nums">{num(a.avg_ms, 3)}</td><td className="td text-right tabular-nums">{num(a.findings_per_run, 2)}</td>
                <td className="td"><div className="flex flex-wrap gap-1">{Object.entries(a.stances).map(([s, n]: any) => <Badge key={s}>{words(s)}: {n}</Badge>)}</div></td></tr>)}</tbody></table></div></Section></div>
        </>}
      </>}
      {can("case:create") && <div className="mt-6"><Section title="Sample disputes" aside={<span className="text-xs text-slate-500">Synthetic data, marked as demo. Each opens as a new case.</span>}>
        <div className="-m-4 divide-y divide-line">{samples.map((s) => <div key={s.id} className="flex flex-wrap items-center justify-between gap-3 p-4">
          <div className="min-w-0 max-w-2xl"><div className="font-medium">{s.name} <Badge>{s.category}</Badge></div><div className="text-sm text-slate-500">{s.summary}</div></div>
          <Btn variant="secondary" disabled={!!busy} onClick={() => open(s.id)}><Play className="h-3.5 w-3.5" />{busy === s.id ? "Loading…" : "Load case"}</Btn></div>)}</div>
      </Section></div>}
    </>
  );
}
