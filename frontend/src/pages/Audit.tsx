import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { CheckCircle2, ShieldAlert } from "lucide-react";
import { api } from "../api";
import { Badge, Empty, ErrorBox, PageHeader, Section, Simulated, Spinner, when, words } from "../ui";

const TONE: any = { CASE_CREATED: "neutral", CASE_UPDATED: "neutral", DOCUMENT_UPLOADED: "neutral", EVIDENCE_SUBMITTED: "blue", INVESTIGATION_RUN: "blue", RECOMMENDATION_CHANGED: "amber", SIMULATION_RUN: "violet", HUMAN_REVIEW: "green", REPORT_GENERATED: "neutral" };

function Summary({ e }: { e: any }) {
  const p = e.payload;
  switch (e.event_type) {
    case "CASE_CREATED": return <>Case created from {p.source}. Order {p.order_id}.</>;
    case "CASE_UPDATED": return <>Fields changed: {p.changed_fields.join(", ") || "none"}.</>;
    case "DOCUMENT_UPLOADED": return <>{p.filename} ({words(p.kind)}), {p.size} bytes, SHA-256 <span className="font-mono">{p.sha256.slice(0, 16)}…</span>{p.warnings?.length ? <span className="text-amber-700"> · {p.warnings[0]}</span> : null}</>;
    case "EVIDENCE_SUBMITTED": return <>{words(p.type)} from {p.source || "unknown"}: {p.description}</>;
    case "INVESTIGATION_RUN": return <>Trigger: {p.trigger}. Outcome <b>{words(p.outcome)}</b>, sufficiency {p.sufficiency}. {p.contradictions.length} contradiction(s), {p.evidence_requests.length} request(s). Agents re-run: {Object.entries(p.agents).filter(([, a]: any) => !a.reused).map(([k]) => k).join(", ")}. Result hash <span className="font-mono">{p.result_sha256.slice(0, 12)}…</span></>;
    case "RECOMMENDATION_CHANGED": return <><b>{words(p.before)}</b> → <b>{words(p.after)}</b> after {p.trigger}.</>;
    case "SIMULATION_RUN": return <><Simulated /> {p.hypothetical_evidence.map((h: any) => h.description).join("; ")}: {words(p.before)} → {words(p.after)}. {p.note}</>;
    case "HUMAN_REVIEW": return <>{words(p.action)}{p.note ? `: “${p.note}”` : ""} (recommendation at review: {words(p.recommendation_at_review)})</>;
    case "REPORT_GENERATED": return <>PDF report generated ({p.bytes} bytes).</>;
    default: return <>{JSON.stringify(p)}</>;
  }
}

export default function Audit() {
  const { id } = useParams(); const [d, setD] = useState<any>(null); const [runs, setRuns] = useState<any[]>([]); const [err, setErr] = useState(""); const [open, setOpen] = useState<number | null>(null);
  const load = () => Promise.all([api.audit(id!), api.runs(id!)]).then(([a, r]) => { setD(a); setRuns(r); }).catch((e) => setErr(e.message));
  useEffect(() => { load(); }, [id]);
  if (err) return <ErrorBox error={err} retry={() => { setErr(""); load(); }} />;
  if (!d) return <Spinner />;
  const v = d.verification, bad = new Map(v.details.map((x: any) => [x.seq, x]));
  return (
    <>
      <PageHeader title="Audit history" sub={<>Case <Link className="text-brand hover:underline" to={`/cases/${id}`}>{id}</Link></>} actions={<button onClick={load} className="text-sm text-brand hover:underline">Re-verify now</button>} />
      <div className={`mb-5 flex items-start gap-3 rounded-lg border p-4 ${v.valid ? "border-emerald-200 bg-emerald-50" : "border-red-300 bg-red-50"}`}>
        {v.valid ? <CheckCircle2 className="mt-0.5 h-5 w-5 text-emerald-600" /> : <ShieldAlert className="mt-0.5 h-5 w-5 text-red-600" />}
        <div className="text-sm"><div className="font-semibold">{v.valid ? "Hash chain intact" : "Integrity check failed"}</div>
          <div className="text-slate-700">{v.events} events recomputed from SHA-256(previous hash + event). Head: <span className="font-mono text-xs">{v.head.slice(0, 24)}…</span></div>
          <div className="mt-1 text-xs text-slate-600">{v.scope}</div></div></div>
      <div className="grid gap-5 lg:grid-cols-[2fr_1fr]">
        <Section title="Event log">{d.events.length === 0 ? <Empty title="No events" /> :
          <ol className="-my-4 divide-y divide-line">{[...d.events].reverse().map((e: any) => { const st: any = bad.get(e.seq); return <li key={e.seq} className="py-3 text-sm">
            <div className="flex flex-wrap items-center gap-2"><span className="font-mono text-xs text-slate-400">#{e.seq}</span><Badge tone={TONE[e.event_type]}>{words(e.event_type)}</Badge><span className="text-xs text-slate-500">{when(e.ts)} · {e.actor}</span>{st && !st.ok && <Badge tone="red">tampered</Badge>}</div>
            <div className="mt-1 text-slate-700"><Summary e={e} /></div>
            {st && !st.ok && <ul className="mt-1 text-xs text-red-700">{st.problems.map((p: string) => <li key={p}>{p}</li>)}</ul>}
            <button className="mt-1 text-xs text-slate-500 hover:text-brand" onClick={() => setOpen(open === e.seq ? null : e.seq)}>{open === e.seq ? "Hide" : "Show"} hashes and payload</button>
            {open === e.seq && <div className="mt-2 space-y-1 rounded bg-slate-50 p-2 font-mono text-[11px] text-slate-600"><div>prev {e.prev_hash}</div><div>hash {e.hash}</div><pre className="max-h-48 overflow-auto whitespace-pre-wrap">{JSON.stringify(e.payload, null, 2)}</pre></div>}</li>; })}</ol>}</Section>
        <Section title="Investigation runs"><ul className="space-y-3 text-sm">{runs.length === 0 && <li className="text-slate-500">None yet.</li>}{[...runs].reverse().map((r) => <li key={r.id}><div className="flex flex-wrap items-center gap-2">{r.simulated ? <Simulated /> : <Badge tone="blue">Recorded</Badge>}<span className="text-xs text-slate-500">{when(r.created_at)}</span></div><div className="mt-0.5 font-medium">{words(r.outcome)}</div><div className="text-xs text-slate-500">{r.trigger}{r.label ? ` · ${r.label}` : ""} · {r.sufficiency}</div></li>)}</ul></Section>
      </div>
    </>
  );
}
