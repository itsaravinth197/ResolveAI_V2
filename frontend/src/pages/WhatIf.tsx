import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { ArrowRight, FlaskConical } from "lucide-react";
import { api } from "../api";
import EvidenceGraph from "../components/EvidenceGraph";
import { Badge, Btn, Empty, ErrorBox, PageHeader, RES_TONE, Section, Simulated, Spinner, inr, words } from "../ui";

export default function WhatIf() {
  const { id } = useParams(); const [view, setView] = useState<any>(null); const [tpl, setTpl] = useState<any[]>([]); const [sel, setSel] = useState<Record<string, any>>({});
  const [name, setName] = useState(""); const [saved, setSaved] = useState<any[]>([]); const [pick, setPick] = useState<string[]>([]); const [cmp, setCmp] = useState<any>(null);
  const loadSaved = () => api.simulations(id!).then(setSaved).catch(() => {});
  useEffect(() => { loadSaved(); }, [id]);
  const compare = async () => { setErr(""); try { setCmp(await api.compare(id!, pick)); } catch (e: any) { setErr(e.message); } };
  const [res, setRes] = useState<any>(null); const [err, setErr] = useState(""); const [busy, setBusy] = useState(false); const [all, setAll] = useState(false);
  useEffect(() => { Promise.all([api.getCase(id!), api.templates()]).then(([v, t]) => { setView(v); setTpl(t); }).catch((e) => setErr(e.message)); }, [id]);
  if (err && !view) return <ErrorBox error={err} />;
  if (!view) return <Spinner />;
  if (!view.investigation) return <><PageHeader title="What-if simulator" /><Empty title="Run an investigation first" action={<Link to={`/cases/${id}`}><Btn>Open the workspace</Btn></Link>}>The simulator compares hypothetical evidence against the current investigation.</Empty></>;
  const inv = view.investigation, pc = view.primary_claim;
  const list = tpl.filter((t) => all || t.applies.includes(pc)); const groups = [...new Set(list.map((t) => t.group))];
  const toggle = (t: any) => setSel((s) => { const n = { ...s }; if (n[t.id]) delete n[t.id]; else n[t.id] = Object.fromEntries(t.params.map((p: any) => [p.key, p.default])); return n; });
  const run = async () => { setBusy(true); setErr(""); try { setRes(await api.whatif(id!, Object.entries(sel).map(([template, params]) => ({ template, params })), name)); setName(""); loadSaved(); } catch (e: any) { setErr(e.message); } setBusy(false); };
  const d = res?.diff;
  return (
    <>
      <PageHeader title="What-if simulator" sub={<>Case <Link className="text-brand hover:underline" to={`/cases/${id}`}>{view.case.title}</Link>. Pick hypothetical evidence and see how the investigation would change.</>} />
      <div className="mb-5 flex items-start gap-3 rounded-md border border-violet-200 bg-violet-50 p-3 text-sm text-violet-900"><FlaskConical className="mt-0.5 h-4 w-4 shrink-0" /><div>Simulated evidence is hypothetical. It is never added to the case, never changes the recommendation on record, and appears in the audit trail only as a labelled simulation.</div></div>
      <div className="grid gap-5 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.3fr)]">
        <Section title="Hypothetical evidence" aside={<label className="flex items-center gap-1.5 text-xs text-slate-500"><input type="checkbox" checked={all} onChange={(e) => setAll(e.target.checked)} />Show all</label>}>
          {list.length === 0 && <p className="text-sm text-slate-500">No suggestions for this dispute type. Tick “Show all”.</p>}
          {groups.map((g) => <div key={g} className="mb-4"><div className="mb-1 text-xs font-medium text-slate-500">{g}</div><ul className="space-y-1.5">{list.filter((t) => t.group === g).map((t) => <li key={t.id} className={`rounded-md border p-2.5 ${sel[t.id] ? "border-violet-300 bg-violet-50/50" : "border-line"}`}>
            <label className="flex cursor-pointer items-start gap-2"><input type="checkbox" className="mt-1" checked={!!sel[t.id]} onChange={() => toggle(t)} /><span><span className="font-medium">{t.label}</span><span className="block text-xs text-slate-500">{t.description}</span></span></label>
            {sel[t.id] && t.params.map((p: any) => <label key={p.key} className="ml-6 mt-2 block"><span className="label">{p.label}</span><input className="input" value={sel[t.id][p.key] ?? ""} onChange={(e) => setSel((s) => ({ ...s, [t.id]: { ...s[t.id], [p.key]: e.target.value } }))} /></label>)}</li>)}</ul></div>)}
          <label className="mb-3 block"><span className="label">Scenario name (optional, saved with the result)</span><input className="input" maxLength={120} placeholder="e.g. Courier produces OTP" value={name} onChange={(e) => setName(e.target.value)} /></label>
          {err && <ErrorBox error={err} />}
          <Btn onClick={run} disabled={busy || !Object.keys(sel).length}>{busy ? "Simulating…" : `Simulate ${Object.keys(sel).length || ""} item${Object.keys(sel).length === 1 ? "" : "s"}`}</Btn>
        </Section>
        <div className="space-y-5">
          {!res ? <Empty title="No simulation yet">Choose one or more items and run the simulation. Try the courier OTP, a different delivery address, or a second gateway settlement.</Empty> : <>
            <div className="card border-violet-300 p-5">
              <div className="mb-3 flex items-center gap-2"><Simulated /><span className="text-sm text-slate-500">Hypothetical result, not on record</span></div>
              <div className="grid items-center gap-3 sm:grid-cols-[1fr_auto_1fr]">
                <div className="rounded-md bg-slate-50 p-3"><div className="text-xs text-slate-500">Current recommendation</div><div className="font-medium">{d.before.headline}</div><div className="mt-1 text-xs text-slate-500">{d.before.sufficiency} · {d.before.coverage}</div></div>
                <ArrowRight className="mx-auto h-5 w-5 text-violet-500" />
                <div className={`rounded-md p-3 ${d.outcome_changed ? "bg-violet-50 ring-1 ring-violet-300" : "bg-slate-50"}`}><div className="text-xs text-slate-500">If this evidence existed</div><div className="font-medium">{d.after.headline}</div><div className="mt-1 text-xs text-slate-500">{d.after.sufficiency} · {d.after.coverage}{d.after.amount ? ` · ${inr(d.after.amount)}` : ""}</div></div>
              </div>
              <p className="mt-4 text-sm">{d.explanation}</p>
              <p className="mt-2 text-xs text-slate-500">{res.result.recommendation.next_action}</p>
            </div>
            <Section title="What changed">{d.changes.length === 0 ? <p className="text-sm text-slate-500">No finding changed.</p> : <ul className="space-y-1.5 text-sm">{d.changes.map((c: any, i: number) => <li key={i} className="flex gap-2"><Badge tone={["contradiction_added", "request_added", "secondary_issue"].includes(c.kind) ? "red" : ["contradiction_removed", "request_resolved", "finding_removed"].includes(c.kind) ? "green" : "blue"}>{words(c.kind)}</Badge>{c.text}</li>)}</ul>}</Section>
            <Section title="Contradictions in the simulated state">{res.result.contradictions.length === 0 ? <p className="text-sm text-slate-500">None.</p> : <ul className="space-y-2 text-sm">{res.result.contradictions.map((c: any) => <li key={c.id} className="flex flex-wrap items-center gap-2"><Badge tone={RES_TONE[c.resolution]}>{words(c.resolution)}</Badge>{c.title}{c.simulated && <Simulated />}</li>)}</ul>}</Section>
            <Section title="Evidence still requested">{res.result.evidence_requests.length === 0 ? <p className="text-sm text-slate-500">Nothing further would be needed.</p> : <ul className="space-y-1.5 text-sm">{res.result.evidence_requests.map((q: any) => <li key={q.id}><b>{q.title}</b> <span className="text-slate-500">from {q.from}</span></li>)}</ul>}</Section>
            <Section title="Simulated evidence graph"><EvidenceGraph graph={res.result.graph} height={460} /></Section>
          </>}
        </div>
      </div>
      <div className="mt-6"><Section title={`Saved scenarios (${saved.length})`} aside={<Btn variant="secondary" disabled={!pick.length || pick.length > 4} onClick={compare}>Compare {pick.length || ""} with actual case</Btn>}>
        {saved.length === 0 ? <p className="text-sm text-slate-500">Every simulation you run is saved here, labelled as hypothetical. Pick up to four to compare.</p> :
          <ul className="-m-4 divide-y divide-line">{saved.map((x) => <li key={x.id} className="flex flex-wrap items-center gap-3 p-3 text-sm">
            <input type="checkbox" aria-label={`Select ${x.label}`} checked={pick.includes(x.id)} onChange={(e) => setPick((p) => e.target.checked ? [...p, x.id] : p.filter((y) => y !== x.id))} />
            <Simulated /><span className="font-medium">{x.label}</span><Badge>{words(x.outcome)}</Badge><span className="text-xs text-slate-500">{x.items.map((i: any) => i.description || words(i.type)).join("; ")}</span></li>)}</ul>}
      </Section></div>
      {cmp && <div className="mt-5"><Section title="Side-by-side comparison"><p className="mb-3 text-xs text-slate-500">{cmp.note}</p>
        <div className="-mx-4 overflow-x-auto"><table className="w-full text-sm"><thead className="border-b border-line"><tr><th className="th"></th>{cmp.columns.map((c: any) => <th key={c.id} className="th align-bottom">{c.simulated ? <Simulated /> : <Badge tone="blue">On record</Badge>}<div className="mt-1 font-medium normal-case text-ink">{c.label}</div></th>)}</tr></thead>
          <tbody className="divide-y divide-line">
            {[["Recommendation", (c: any) => <><b>{words(c.outcome)}</b>{c.simulated && c.outcome_changed && <Badge tone="violet">changed</Badge>}</>], ["Evidence sufficiency", (c: any) => `${c.sufficiency} · ${c.coverage}`],
              ["Indicative amount", (c: any) => c.amount ? inr(c.amount) : "—"], ["Contradictions", (c: any) => `${c.contradictions} (${c.unresolved} unresolved)`],
              ["Evidence still requested", (c: any) => c.requests.length ? c.requests.join("; ") : "none"],
              ["Agent stances", (c: any) => Object.entries(c.stances).map(([a, st]: any) => `${a}: ${words(st)}`).join(" · ")],
              ["Why it differs", (c: any) => c.simulated ? c.explanation : "Baseline"]].map(([label, fn]: any) =>
              <tr key={label}><td className="td whitespace-nowrap text-xs text-slate-500">{label}</td>{cmp.columns.map((c: any) => <td key={c.id} className="td align-top text-xs">{fn(c)}</td>)}</tr>)}
          </tbody></table></div></Section></div>}
    </>
  );
}
