import { useEffect, useRef, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { AlertTriangle, CheckCircle2, CircleDashed, Download, FileText, FlaskConical, History, Info, Pencil, Play, RefreshCw, Upload, XCircle } from "lucide-react";
import { api } from "../api";
import EvidenceGraph from "../components/EvidenceGraph";
import { DocumentsAndIntegrations, Explainability } from "../components/Intelligence";
import { useAuth } from "../auth";
import { Badge, Btn, Empty, ErrorBox, PageHeader, RES_TONE, STANCE_TONE, Section, Simulated, Spinner, StatusBadge, inr, when, words } from "../ui";

const TABS = [["overview", "Overview"], ["agents", "Agents"], ["contradictions", "Claims and contradictions"], ["graph", "Evidence graph"], ["explain", "Explainability"], ["evidence", "Evidence"], ["documents", "Documents & integrations"], ["review", "Human review"]];
const AGENTS = [["payment", "Payment Verification"], ["fulfilment", "Fulfilment Verification"], ["policy", "Policy Interpretation"], ["consistency", "Evidence Consistency"], ["coordinator", "Investigation Coordinator"]];
const KIND_ICON: any = { verified: <CheckCircle2 className="h-4 w-4 text-emerald-600" />, concern: <AlertTriangle className="h-4 w-4 text-red-600" />, missing: <CircleDashed className="h-4 w-4 text-amber-600" />, info: <Info className="h-4 w-4 text-slate-400" /> };
const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms));

function Progress({ step }: { step: number }) {
  return <div className="card p-4"><div className="mb-3 text-sm font-medium">Investigation in progress</div><ul className="space-y-2">{AGENTS.map(([k, l], i) => <li key={k} className="flex items-center gap-2 text-sm">
    {i < step ? <CheckCircle2 className="h-4 w-4 text-emerald-600" /> : i === step ? <RefreshCw className="h-4 w-4 animate-spin text-brand" /> : <CircleDashed className="h-4 w-4 text-slate-300" />}
    <span className={i > step ? "text-slate-400" : ""}>{l} Agent</span></li>)}</ul></div>;
}

function Overview({ inv }: { inv: any }) {
  const r = inv.recommendation, s = r.sufficiency;
  const tone = s.level === "Sufficient" ? "green" : s.level === "Insufficient" ? "red" : "amber";
  return (
    <div className="space-y-5">
      <div className="card border-l-4 border-l-brand p-5">
        <div className="flex flex-wrap items-center gap-2"><h2 className="text-lg font-semibold">{r.headline}</h2>{inv.simulated && <Simulated />}</div>
        <p className="mt-2 text-slate-700">{r.rationale}</p>
        {r.recommended_amount ? <p className="mt-2 text-sm"><span className="text-slate-500">Indicative amount:</span> <b>{inr(r.recommended_amount)}</b> <span className="text-slate-400">(subject to reviewer approval)</span></p> : null}
        <div className="mt-4 rounded-md bg-brand-soft p-3 text-sm"><b>Next action.</b> {r.next_action}</div>
        {inv.narrative && <div className="mt-4 border-t border-line pt-3 text-sm text-slate-600"><div className="text-xs text-slate-500">Plain-language summary · {inv.narrative.source}</div><p className="mt-1">{inv.narrative.text}</p><p className="mt-1 text-xs text-slate-400">{inv.narrative.note}</p></div>}
      </div>
      <div className="grid gap-5 lg:grid-cols-2">
        <Section title="Supporting evidence">{r.supporting.length ? <ul className="space-y-2 text-sm">{r.supporting.map((x: any, i: number) => <li key={i} className="flex gap-2"><CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-emerald-600" />{x.text}</li>)}</ul> : <p className="text-sm text-slate-500">Nothing recorded as supporting yet.</p>}</Section>
        <Section title="Contradicting or unresolved">{r.contradicting.length ? <ul className="space-y-2 text-sm">{r.contradicting.map((x: any, i: number) => <li key={i} className="flex gap-2"><XCircle className="mt-0.5 h-4 w-4 shrink-0 text-red-600" />{x.text}</li>)}</ul> : <p className="text-sm text-slate-500">No contradicting evidence recorded.</p>}</Section>
      </div>
      <Section title="Evidence requested" aside={<Badge tone={inv.evidence_requests.length ? "amber" : "green"}>{inv.evidence_requests.length} open</Badge>}>
        {inv.evidence_requests.length === 0 ? <p className="text-sm text-slate-500">No further evidence is needed for this dispute type.</p> :
          <ul className="divide-y divide-line">{inv.evidence_requests.map((q: any) => <li key={q.id} className="flex flex-col gap-1 py-3 first:pt-0 last:pb-0"><div className="flex flex-wrap items-center gap-2 font-medium">{q.title}<Badge>from {q.from}</Badge></div><p className="text-sm text-slate-600">{q.why}</p></li>)}</ul>}
      </Section>
      <div className="grid gap-5 lg:grid-cols-2">
        <Section title="Evidence sufficiency" aside={<Badge tone={tone}>{s.level}</Badge>}>
          <ul className="space-y-1.5 text-sm">{s.requirements.map((q: any) => <li key={q.code} className="flex items-start gap-2">{q.satisfied ? <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-emerald-600" /> : <XCircle className="mt-0.5 h-4 w-4 shrink-0 text-red-600" />}<span>{q.label}{q.critical && <span className="text-xs text-slate-400"> · critical</span>}<span className="block text-xs text-slate-500">{q.detail}</span></span></li>)}</ul>
          <details className="mt-3 text-xs text-slate-500"><summary className="cursor-pointer font-medium text-slate-600">How this is calculated, and its limits</summary><p className="mt-1">Coverage {s.coverage}. {s.method}</p><p className="mt-1">{s.limitations}</p></details>
        </Section>
        <Section title="Where the agents stand">
          <ul className="space-y-2 text-sm">{Object.entries(r.stances).map(([k, v]: any) => <li key={k} className="flex flex-wrap items-center gap-2"><span className="w-24 font-medium capitalize">{k}</span><Badge tone={STANCE_TONE[v.stance]}>{words(v.stance)}</Badge><span className="text-slate-500">{v.reason}</span></li>)}</ul>
          {r.disagreements.map((d: any, i: number) => <p key={i} className="mt-3 rounded-md bg-amber-50 p-2 text-xs text-amber-900">{d.text}</p>)}
        </Section>
      </div>
      {r.secondary?.length > 0 && <Section title="Also noted">{r.secondary.map((s: string, i: number) => <p key={i} className="text-sm">{s}</p>)}</Section>}
      {r.policy_basis.length > 0 && <Section title="Policy basis (verbatim from the supplied policy)"><ul className="space-y-3 text-sm">{r.policy_basis.map((b: any) => <li key={b.clause_id}><div className="flex items-center gap-2 font-medium">{b.label}<Badge tone={b.verdict === "met" ? "green" : b.verdict === "unmet" ? "red" : "neutral"}>{b.verdict}</Badge></div><blockquote className="mt-1 border-l-2 border-line pl-3 text-slate-600">{b.text}</blockquote>
        {b.conditions.map((c: any, i: number) => <div key={i} className="mt-1 text-xs text-slate-500">{c.status.toUpperCase()}: {c.text}. {c.basis}</div>)}</li>)}</ul></Section>}
    </div>
  );
}

function Agents({ inv }: { inv: any }) {
  return (
    <div className="space-y-5">
      <Section title="Coordinator trace">
        <ol className="space-y-1.5 text-sm">{inv.trace.map((t: any, i: number) => <li key={i} className="flex gap-3"><Badge tone={t.step === "coordinator" || t.step === "decision" || t.step === "rerun" ? "blue" : "neutral"}>{t.step}</Badge><span className="text-slate-700">{t.text}</span></li>)}</ol>
        <p className="mt-3 text-xs text-slate-500">Agents and decision logic are rule-based and deterministic. Total run time {inv.engine.total_ms} ms.</p>
      </Section>
      {["payment", "fulfilment", "policy", "consistency"].filter((k) => inv.agents[k]).map((k) => inv.agents[k]).map((a: any) => (
        <Section key={a.agent} title={<span className="flex items-center gap-2">{a.title}{a.reused && <Badge>reused, unaffected by new evidence</Badge>}</span>} aside={<span className="text-xs text-slate-400">{a.duration_ms} ms</span>}>
          <div className="mb-3 flex flex-wrap items-center gap-2 text-sm"><Badge tone={STANCE_TONE[a.stance]}>{words(a.stance)}</Badge><span className="text-slate-600">{a.stance_reason}</span></div>
          <p className="mb-3 text-sm text-slate-600">{a.summary}</p>
          <div className="mb-3 flex flex-wrap gap-2">{a.checks.map((c: any, i: number) => <span key={i} title={c[2]} className={`rounded px-2 py-0.5 text-xs ring-1 ring-inset ${c[1] === "pass" ? "bg-emerald-50 text-emerald-800 ring-emerald-200" : c[1] === "fail" || c[1] === "flag" ? "bg-red-50 text-red-800 ring-red-200" : "bg-slate-50 text-slate-600 ring-slate-200"}`}>{c[0]}: {c[2]}</span>)}</div>
          <ul className="divide-y divide-line">{a.findings.map((f: any) => <li key={f.id} className="flex gap-3 py-2.5 text-sm"><span className="mt-0.5">{KIND_ICON[f.kind]}</span><div><div className="flex flex-wrap items-center gap-2 font-medium">{f.title}{f.severity === "high" && f.kind !== "verified" && <Badge tone="red">high</Badge>}{f.simulated && <Simulated />}</div><p className="text-slate-600">{f.detail}</p></div></li>)}</ul>
        </Section>))}
    </div>
  );
}

function Claims({ inv }: { inv: any }) {
  const T: any = { supported: "green", contradicted: "red", contested: "amber", unverified: "neutral" };
  return (
    <div className="space-y-5">
      <Section title="Claims and how the evidence treats them"><div className="-m-4 overflow-x-auto"><table className="w-full text-sm"><thead className="border-b border-line"><tr><th className="th">Claim</th><th className="th">Party</th><th className="th">Status</th><th className="th">Basis</th></tr></thead><tbody className="divide-y divide-line">{inv.claims.map((c: any) => <tr key={c.id}><td className="td font-medium">{c.text}</td><td className="td capitalize">{c.party}</td><td className="td"><Badge tone={T[c.status]}>{c.status}</Badge></td><td className="td text-slate-600">{c.basis}</td></tr>)}</tbody></table></div></Section>
      <Section title={`Contradictions (${inv.contradictions.length})`}>
        {inv.contradictions.length === 0 ? <p className="text-sm text-slate-500">No contradictions were detected on the checks performed.</p> : <div className="space-y-4">{inv.contradictions.map((c: any) => <div key={c.id} className="rounded-md border border-line p-4">
          <div className="flex flex-wrap items-center gap-2"><b>{c.title}</b><Badge tone={RES_TONE[c.resolution]}>{words(c.resolution)}</Badge><Badge>{words(c.type)}</Badge>{c.simulated && <Simulated />}</div>
          <p className="mt-1 text-sm text-slate-600">{c.description}</p>
          <div className="mt-3 grid gap-2 sm:grid-cols-2">{c.between.map((b: any, i: number) => <div key={i} className="rounded bg-slate-50 p-2 text-sm"><div className="text-xs text-slate-500">{b[0]}</div>{b[1]}</div>)}</div>
          <p className="mt-2 text-sm"><b>Status.</b> {c.resolution_note}</p></div>)}</div>}
      </Section>
    </div>
  );
}

const TYPES: Record<string, { label: string; fields: { key: string; label: string; options?: string[]; fixed?: any }[] }> = {
  delivery_otp: { label: "Delivery OTP confirmation", fields: [] }, recipient_signature: { label: "Recipient signature", fields: [] }, delivery_photo: { label: "Delivery photograph", fields: [] },
  courier_report: { label: "Courier investigation report", fields: [{ key: "finding", label: "Finding", options: ["delivered_to_customer", "delivered_other_address", "not_delivered", "lost"] }, { key: "address", label: "Address delivered to (if different)" }] },
  seller_dispatch_proof: { label: "Seller dispatch proof", fields: [{ key: "dispatched_at", label: "Dispatch date and time" }] },
  customer_photo: { label: "Customer photographs", fields: [{ key: "serial_number", label: "Serial number visible" }, { key: "captured_at", label: "Captured at (ISO)" }] },
  seller_pre_dispatch_photo: { label: "Seller pre-dispatch photos", fields: [{ key: "serial_number", label: "Serial number visible" }] },
  courier_condition_note: { label: "Courier condition note", fields: [{ key: "condition", label: "Condition", options: ["damaged", "intact"] }] },
  unboxing_video: { label: "Unboxing video", fields: [{ key: "shows_damage", label: "Shows damage?", options: ["true", "false"] }] },
  serial_verification: { label: "Serial verification", fields: [{ key: "match", label: "Serial matches unit sold?", options: ["true", "false"] }] },
  bank_statement: { label: "Customer bank statement", fields: [] }, gateway_confirmation: { label: "Gateway confirmation", fields: [{ key: "txn_id", label: "Transaction ID (blank = all)" }] },
  policy_ruling: { label: "Reviewer ruling: clause does not apply", fields: [{ key: "clause", label: "Clause number" }, { key: "applies", label: "", fixed: false }] },
};

function EvidenceTab({ view, reload, setView }: any) {
  const [type, setType] = useState("delivery_otp"); const [desc, setDesc] = useState(""); const [vals, setVals] = useState<any>({}); const [busy, setBusy] = useState(false); const [err, setErr] = useState(""); const [kind, setKind] = useState("courier_report");
  const submit = async (e: React.FormEvent) => {
    e.preventDefault(); setBusy(true); setErr("");
    const data: any = {}; TYPES[type].fields.forEach((f) => { if (f.fixed !== undefined) data[f.key] = f.fixed; else if (vals[f.key]) data[f.key] = vals[f.key] === "true" ? true : vals[f.key] === "false" ? false : vals[f.key]; });
    try { setView(await api.addEvidence(view.id, { type, description: desc || TYPES[type].label, source: "reviewer", data })); setDesc(""); setVals({}); } catch (x: any) { setErr(x.message); }
    setBusy(false);
  };
  const up = async (f?: File) => { if (!f) return; try { setView(await api.upload(view.id, f, kind)); } catch (x: any) { setErr(x.message); } };
  return (
    <div className="space-y-5">{err && <ErrorBox error={err} />}
      <Section title="Submitted evidence">
        <div className="-m-4 overflow-x-auto"><table className="w-full text-sm"><thead className="border-b border-line"><tr><th className="th">Item</th><th className="th">Source</th><th className="th">Detail</th><th className="th">Submitted</th></tr></thead><tbody className="divide-y divide-line">
          {view.case.payments.map((p: any) => <tr key={p.txn_id}><td className="td">Payment record</td><td className="td">gateway</td><td className="td">{p.txn_id} · {inr(p.amount)} · {p.status}{!p.gateway_confirmation && " · unconfirmed"}</td><td className="td text-slate-400">at intake</td></tr>)}
          {view.case.delivery && <tr><td className="td">Delivery record</td><td className="td">{view.case.delivery.courier || "courier"}</td><td className="td">{view.case.delivery.tracking_id} · {view.case.delivery.status}</td><td className="td text-slate-400">at intake</td></tr>}
          {view.case.evidence.map((e: any) => <tr key={e.id}><td className="td">{words(e.type)}</td><td className="td">{e.source}</td><td className="td">{e.description}</td><td className="td text-xs text-slate-500">{when(e.submitted_at)}</td></tr>)}
          {view.documents.map((d: any) => <tr key={d.id}><td className="td">Document · {words(d.kind)}</td><td className="td">upload</td><td className="td">{d.filename}<div className="font-mono text-xs text-slate-400">SHA-256 {d.sha256.slice(0, 20)}…</div>{d.warnings.map((w: string, i: number) => <div key={i} className="text-xs text-amber-700">{w}</div>)}{Object.entries(d.extracted?.fields || {}).filter(([, v]: any) => v.length).map(([k, v]: any) => <div key={k} className="text-xs text-slate-500">{k}: {v.join(", ")}</div>)}</td><td className="td text-xs text-slate-500">{when(d.uploaded_at)}</td></tr>)}
        </tbody></table></div>
      </Section>
      <div className="grid gap-5 lg:grid-cols-2">
        <Section title="Add evidence"><form onSubmit={submit} className="space-y-3">
          <p className="text-xs text-slate-500">Real evidence. It is added to the case record, logged in the audit trail, and only the affected agents re-run.</p>
          <label className="block"><span className="label">Evidence type</span><select className="input" value={type} onChange={(e) => { setType(e.target.value); setVals({}); }}>{Object.entries(TYPES).map(([k, v]) => <option key={k} value={k}>{v.label}</option>)}</select></label>
          {TYPES[type].fields.filter((f) => f.fixed === undefined).map((f) => <label key={f.key} className="block"><span className="label">{f.label}</span>{f.options ? <select className="input" value={vals[f.key] || ""} onChange={(e) => setVals({ ...vals, [f.key]: e.target.value })}><option value="">Select…</option>{f.options.map((o) => <option key={o}>{o}</option>)}</select> : <input className="input" value={vals[f.key] || ""} onChange={(e) => setVals({ ...vals, [f.key]: e.target.value })} />}</label>)}
          <label className="block"><span className="label">Note</span><input className="input" value={desc} onChange={(e) => setDesc(e.target.value)} /></label>
          <Btn type="submit" disabled={busy}>{busy ? "Re-running agents…" : "Add evidence and re-investigate"}</Btn></form></Section>
        <Section title="Upload document"><div className="space-y-3"><p className="text-xs text-slate-500">PDF, JPG, PNG or TXT up to 10 MB. Text is extracted where possible; IDs and amounts found in it are cross-checked against the case.</p>
          <select className="input" value={kind} onChange={(e) => setKind(e.target.value)} aria-label="Document type">{[["courier_report", "Courier report"], ["delivery_proof", "Delivery proof"], ["dispatch_proof", "Dispatch proof"], ["customer_photo", "Customer photo"], ["seller_photo", "Seller photo"], ["bank_statement", "Bank statement"], ["gateway_statement", "Gateway statement"], ["invoice", "Invoice"], ["policy", "Policy document"], ["other", "Other"]].map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select>
          <label className="inline-flex cursor-pointer items-center gap-2 rounded-md border border-slate-300 bg-white px-3 py-2 text-sm font-medium hover:bg-slate-50"><Upload className="h-4 w-4" />Choose file<input type="file" className="sr-only" accept=".pdf,.jpg,.jpeg,.png,.txt" onChange={(e) => { up(e.target.files?.[0]); e.target.value = ""; }} /></label></div></Section>
      </div>
    </div>
  );
}

function Review({ view, setView }: any) {
  const rv = view.case.review || {}; const [action, setAction] = useState("approve"); const { user, can } = useAuth(); const [note, setNote] = useState(""); const [err, setErr] = useState(""); const [busy, setBusy] = useState(false);
  const go = async (e: React.FormEvent) => { e.preventDefault(); setBusy(true); setErr(""); try { setView(await api.review(view.id, { action, note })); setNote(""); } catch (x: any) { setErr(x.message); } setBusy(false); };
  return (
    <div className="grid gap-5 lg:grid-cols-2">
      <Section title="Current review state">{rv.reviewer ? <div className="space-y-1 text-sm"><Badge tone={rv.status === "approved" ? "green" : rv.status === "rejected" ? "red" : "amber"}>{rv.status}</Badge><p className="pt-1"><b>{rv.reviewer}</b> · {when(rv.at)}</p><p className="text-slate-600">Action: {words(rv.action)}. Recommendation at review: {words(rv.outcome_at_review)}.</p>{rv.note && <p className="text-slate-600">“{rv.note}”</p>}</div> : <p className="text-sm text-slate-500">No reviewer decision yet. ResolveAI recommends; a person decides.</p>}</Section>
      <Section title="Record a decision">{!can("review:record") ? <p className="text-sm text-slate-500">Only reviewers and admins record decisions. Your role: {user?.role}.</p> : <form onSubmit={go} className="space-y-3">{err && <ErrorBox error={err} />}
        <label className="block"><span className="label">Decision</span><select className="input" value={action} onChange={(e) => setAction(e.target.value)}><option value="approve">Approve the recommendation</option><option value="modify">Modify (explain in note)</option><option value="reject">Reject the recommendation</option><option value="request_evidence">Request more evidence</option></select></label>
        <p className="text-sm text-slate-600">Recording as <b>{user?.name}</b> ({user?.role}). The audit trail uses your signed-in identity.</p>
        <label className="block"><span className="label">Note</span><textarea className="input" rows={3} value={note} onChange={(e) => setNote(e.target.value)} /></label>
        <Btn type="submit" disabled={busy}>Record decision</Btn><p className="text-xs text-slate-500">The decision is written to the tamper-evident audit trail together with the recommendation it was based on.</p></form>}</Section>
    </div>
  );
}

export default function Workspace() {
  const { id } = useParams(); const [v, setV] = useState<any>(null); const [err, setErr] = useState(""); const [tab, setTab] = useState("overview"); const [step, setStep] = useState(-1);
  const timer = useRef<any>(); const { can } = useAuth();
  const load = () => api.getCase(id!).then(setV).catch((e) => setErr(e.message));
  useEffect(() => { load(); return () => clearInterval(timer.current); }, [id]);
  const run = async () => {
    setErr(""); setStep(0); let s = 0; timer.current = setInterval(() => { s = Math.min(s + 1, 4); setStep(s); }, 380);
    try { const [r] = await Promise.all([api.investigate(id!), sleep(1700)]); setV(r); setTab("overview"); } catch (e: any) { setErr(e.message); }
    clearInterval(timer.current); setStep(-1);
  };
  if (err && !v) return <ErrorBox error={err} retry={() => { setErr(""); load(); }} />;
  if (!v) return <Spinner />;
  const c = v.case, inv = v.investigation;
  return (
    <>
      <PageHeader title={c.title} sub={<span className="flex flex-wrap items-center gap-2"><span className="font-mono text-xs">{v.id}</span><span>{c.order.order_id} · {c.order.item} · {inr(c.order.amount)}</span><StatusBadge s={v.status} />{inv && <Badge>{words(v.primary_claim)}</Badge>}</span>}
        actions={<>{can("case:edit") && <Link to={`/cases/${id}/edit`}><Btn variant="secondary"><Pencil className="h-3.5 w-3.5" />Edit</Btn></Link>}
          <Link to={`/cases/${id}/whatif`}><Btn variant="secondary"><FlaskConical className="h-3.5 w-3.5" />What-if</Btn></Link>
          <Link to={`/cases/${id}/audit`}><Btn variant="secondary"><History className="h-3.5 w-3.5" />Audit</Btn></Link>
          <Btn variant="secondary" onClick={() => api.downloadExport(id!).catch((e) => setErr(e.message))}><Download className="h-3.5 w-3.5" />Export case</Btn>
          <Link to={`/cases/${id}/report`}><Btn variant="secondary"><FileText className="h-3.5 w-3.5" />Report</Btn></Link>
          {can("case:investigate") && <Btn onClick={run} disabled={step >= 0}><Play className="h-3.5 w-3.5" />{inv ? "Re-run investigation" : "Start investigation"}</Btn>}</>} />
      {err && <div className="mb-4"><ErrorBox error={err} /></div>}
      {c.stale && inv && <div className="mb-4 rounded-md border border-amber-200 bg-amber-50 p-3 text-sm text-amber-900">This case was edited after the last investigation. Re-run it so the findings reflect the changes.</div>}
      {step >= 0 ? <Progress step={step} /> : !inv ? (
        <div className="grid gap-5 lg:grid-cols-2">
          <Empty title="Not investigated yet" action={<Btn onClick={run}><Play className="h-3.5 w-3.5" />Start investigation</Btn>}>The five agents will check payment, delivery, policy and consistency, then the coordinator will recommend a next step.</Empty>
          <Section title="Complaint"><p className="text-sm">{c.customer_claim}</p>{c.seller_response && <><div className="label mt-4">Seller response</div><p className="text-sm">{c.seller_response}</p></>}</Section>
        </div>) : (
        <>
          <div className="mb-5 flex gap-1 overflow-x-auto border-b border-line" role="tablist">{TABS.map(([k, l]) => <button key={k} role="tab" aria-selected={tab === k} onClick={() => setTab(k)} className={`whitespace-nowrap border-b-2 px-3 py-2 text-sm ${tab === k ? "border-brand font-medium text-brand" : "border-transparent text-slate-500 hover:text-ink"}`}>{l}{k === "contradictions" && inv.contradictions.length > 0 && <span className="ml-1.5 rounded bg-red-50 px-1.5 text-xs text-red-700">{inv.contradictions.length}</span>}</button>)}</div>
          {tab === "overview" && <Overview inv={inv} />}{tab === "agents" && <Agents inv={inv} />}{tab === "contradictions" && <Claims inv={inv} />}
          {tab === "graph" && <EvidenceGraph graph={inv.graph} />}{tab === "evidence" && <EvidenceTab view={v} reload={load} setView={setV} />}{tab === "review" && <Review view={v} setView={setV} />}
          {tab === "explain" && <Explainability inv={inv} />}{tab === "documents" && <DocumentsAndIntegrations view={v} />}
        </>)}
    </>
  );
}
