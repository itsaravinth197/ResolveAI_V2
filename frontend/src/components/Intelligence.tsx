import { useEffect, useMemo, useState } from "react";
import { Download, FileSearch, ShieldAlert } from "lucide-react";
import { api } from "../api";
import { useAuth } from "../auth";
import { useToast } from "../toast";
import { Badge, Btn, Empty, Section, words } from "../ui";

const CONF: Record<string, string> = { high: "green", medium: "amber", low: "red" };
const RESULT: Record<string, string> = { pass: "green", fail: "red", flag: "amber" };

export function Explainability({ inv }: { inv: any }) {
  const ex = inv.explainability;
  if (!ex) return <Empty title="Explainability not available">This investigation was recorded before explainability was added. Re-run it to generate the trace.</Empty>;
  const order = ["payment", "fulfilment", "policy", "consistency", "coordinator"].filter((k) => ex[k]);
  return (
    <div className="space-y-4">
      <p className="text-sm text-slate-600">For each agent: what it read, which rules it applied, what it found and what is still missing. Confidence is a <b>rule-derived label</b> (not a probability). Every recommendation requires a human decision.</p>
      {order.map((k) => { const a = ex[k]; return (
        <Section key={k} title={<span className="flex flex-wrap items-center gap-2">{a.agent}<Badge tone={CONF[a.confidence] || "neutral"}>confidence: {a.confidence}</Badge>{a.reused ? <Badge>reused (unaffected by new evidence)</Badge> : <Badge tone="blue">executed · {a.duration_ms} ms</Badge>}{a.human_review_required && <Badge tone="violet">human review required</Badge>}</span>}>
          <dl className="grid gap-x-6 gap-y-3 text-sm md:grid-cols-2">
            {a.inputs && <div><dt className="label">Inputs considered</dt><dd>{a.inputs}</dd></div>}
            <div><dt className="label">Reasoning</dt><dd>{a.reasoning || "—"}{a.stance && <> <Badge>{words(a.stance)}</Badge></>}</dd></div>
            <div><dt className="label">Evidence examined</dt><dd className="flex flex-wrap gap-1">{a.evidence_examined?.length ? a.evidence_examined.map((r: string) => <code key={r} className="rounded bg-slate-100 px-1 text-xs">{r}</code>) : <span className="text-slate-400">No specific record cited</span>}</dd></div>
            <div><dt className="label">Confidence basis</dt><dd className="text-slate-600">{a.confidence_basis}</dd></div>
          </dl>
          {a.rules_applied?.length > 0 && <div className="mt-3"><div className="label">Rules applied</div><ul className="space-y-1 text-sm">{a.rules_applied.map((r: any, i: number) => <li key={i} className="flex flex-wrap items-center gap-2"><Badge tone={RESULT[r.result] || "neutral"}>{r.result}</Badge>{r.rule}<span className="text-slate-500">— {r.detail}</span></li>)}</ul></div>}
          {a.discoveries?.length > 0 && <div className="mt-3"><div className="label">Findings</div><ul className="space-y-1 text-sm">{a.discoveries.map((d: any, i: number) => <li key={i} className="flex flex-wrap items-center gap-2"><Badge tone={d.kind === "verified" ? "green" : d.kind === "missing" ? "amber" : d.kind === "concern" ? "red" : "neutral"}>{d.kind}</Badge>{d.title}</li>)}</ul></div>}
          {a.missing?.length > 0 && <div className="mt-3"><div className="label">Missing information</div><ul className="list-inside list-disc text-sm text-slate-700">{a.missing.map((m: any, i: number) => <li key={i}><b>{words(m.code)}</b>: {m.why}</li>)}</ul></div>}
          {a.unresolved_questions?.length > 0 && <div className="mt-3"><div className="label">Unresolved questions</div><ul className="list-inside list-disc text-sm text-slate-700">{a.unresolved_questions.map((q: string, i: number) => <li key={i}>{q}</li>)}</ul></div>}
        </Section>); })}
    </div>
  );
}

export function DocumentsAndIntegrations({ view }: { view: any }) {
  const inv = view.investigation; const da = inv?.document_analysis; const { can } = useAuth(); const toast = useToast();
  const [docId, setDocId] = useState<string>(view.documents[0]?.id || ""); const [adapters, setAdapters] = useState<any[]>([]); const [check, setCheck] = useState<any>(null); const [busy, setBusy] = useState("");
  useEffect(() => { if (can("integrations:read")) api.integrations().then(setAdapters).catch(() => {}); }, []);
  const doc = view.documents.find((d: any) => d.id === docId);
  const facts = useMemo(() => doc?.extracted?.facts || [], [doc]);
  const provenance = (inv?.contradictions || []).filter((c: any) => c.provenance?.length);
  const runCheck = async (name: string, kind: "pay" | "track") => {
    setBusy(name + kind);
    try { setCheck(kind === "pay" ? await api.verifyPayments(view.id, name) : await api.track(view.id, name)); toast("Check recorded in the audit trail"); }
    catch (e: any) { toast(e.message, "error"); } finally { setBusy(""); }
  };
  const ready = adapters.filter((a) => a.connected && a.name !== "webhook");
  return (
    <div className="space-y-5">
      {da && <div className="grid gap-3 sm:grid-cols-4">
        {[["Documents", da.documents], ["Facts extracted", da.facts], ["Document conflicts", da.conflicts.length], ["Possible duplicates", da.duplicates.length]].map(([l, v]: any) =>
          <div key={l} className="card p-3"><div className="text-xs text-slate-500">{l}</div><div className="text-xl font-semibold tabular-nums">{v}</div></div>)}</div>}
      {da?.conflicts?.length > 0 && <Section title="Document conflicts (flagged for the reviewer)"><ul className="space-y-2 text-sm">{da.conflicts.map((c: any) => <li key={c.id}><div className="flex flex-wrap items-center gap-2"><Badge tone={c.severity === "high" ? "red" : "amber"}>{c.severity}</Badge><b>{c.title}</b></div><div className="text-slate-600">{c.detail}</div>
        <div className="mt-1 flex flex-wrap gap-1">{c.sources.map((s: any, i: number) => <code key={i} className="rounded bg-slate-100 px-1 text-xs" title={s.snippet}>{s.filename} · p.{s.page} l.{s.line}</code>)}</div></li>)}</ul></Section>}
      {provenance.length > 0 && <Section title="Where contradicted values appear"><ul className="space-y-2 text-sm">{provenance.map((c: any) => <li key={c.id}><b>{c.title}</b><div className="mt-1 space-y-0.5">{c.provenance.map((s: any, i: number) => <div key={i} className="text-xs text-slate-600"><code className="rounded bg-slate-100 px-1">{s.filename} · p.{s.page} l.{s.line}</code> “{s.snippet}”</div>)}</div></li>)}</ul></Section>}
      {da?.duplicates?.length > 0 && <Section title="Possible duplicate documents"><ul className="space-y-1 text-sm">{da.duplicates.map((d: any, i: number) => <li key={i}><Badge tone="amber">{d.kind}</Badge> {d.filenames.join(" ↔ ")} <span className="text-slate-500">— {d.detail}</span></li>)}</ul></Section>}
      {da?.missing?.length > 0 && <Section title="Documents commonly needed but not supplied"><ul className="list-inside list-disc text-sm">{da.missing.map((m: any) => <li key={m.kind}><b>{m.label}</b> <span className="text-slate-500">— {m.reason}</span></li>)}</ul></Section>}

      <Section title="Evidence explorer" aside={<FileSearch className="h-4 w-4 text-slate-400" />}>
        {view.documents.length === 0 ? <p className="text-sm text-slate-500">No documents uploaded. Use the Evidence tab to upload PDFs, images or text files.</p> : <>
          <div className="mb-3 flex flex-wrap items-end gap-2"><label><span className="label">Document</span><select className="input" value={docId} onChange={(e) => setDocId(e.target.value)}>{view.documents.map((d: any) => <option key={d.id} value={d.id}>{d.filename} ({d.kind})</option>)}</select></label>
            {doc && <Btn variant="secondary" onClick={() => api.downloadDoc(view.id, doc.id, doc.filename).catch((e) => toast(e.message, "error"))}><Download className="h-3.5 w-3.5" />Download original</Btn>}</div>
          {doc && <div className="mb-3 flex flex-wrap gap-2 text-xs text-slate-500"><span>SHA-256 <code>{doc.sha256.slice(0, 16)}…</code></span><span>{doc.extracted?.pages ?? "?"} page(s)</span><span>method: {doc.extracted?.method}</span>
            {doc.extracted?.classification && <span>suggested type: <b>{words(doc.extracted.classification.kind)}</b> ({doc.extracted.classification.strength}, {doc.extracted.classification.method})</span>}</div>}
          {doc?.warnings?.length > 0 && <div className="mb-3 flex gap-2 rounded-md border border-amber-200 bg-amber-50 p-2 text-xs text-amber-900"><ShieldAlert className="h-4 w-4 shrink-0" />{doc.warnings.join(" ")}</div>}
          {facts.length === 0 ? <p className="text-sm text-slate-500">No structured facts were found in this document. Nothing is inferred when text is absent.</p> :
            <div className="-mx-4 overflow-x-auto"><table className="w-full text-sm"><thead className="border-b border-line"><tr><th className="th">Fact</th><th className="th">Value</th><th className="th">Normalised</th><th className="th">Page / line</th><th className="th">Source text</th></tr></thead>
              <tbody className="divide-y divide-line">{facts.map((f: any, i: number) => <tr key={i}><td className="td">{f.label}</td><td className="td font-mono text-xs">{f.value}</td><td className="td font-mono text-xs">{String(f.normalized)}</td><td className="td tabular-nums">p.{f.source.page} l.{f.source.line}</td><td className="td text-xs text-slate-500">{f.source.snippet}</td></tr>)}</tbody></table></div>}
        </>}
      </Section>

      {can("integrations:run") && <Section title="External verification (read-only)">
        {ready.length === 0 ? <p className="text-sm text-slate-500">No integration is enabled and configured. An admin can enable one in Integrations.</p> :
          <div className="flex flex-wrap gap-2">{ready.map((a) => a.capabilities.includes("lookup_payment") ? <Btn key={a.name} variant="secondary" disabled={!!busy} onClick={() => runCheck(a.name, "pay")}>{busy === a.name + "pay" ? "Checking…" : `Verify payments · ${a.label}`}</Btn>
            : a.capabilities.includes("track") ? <Btn key={a.name} variant="secondary" disabled={!!busy} onClick={() => runCheck(a.name, "track")}>{busy === a.name + "track" ? "Checking…" : `Check tracking · ${a.label}`}</Btn> : null)}</div>}
        {check && <div className="mt-4 rounded-md border border-line p-3 text-sm">
          <div className="mb-2 flex flex-wrap items-center gap-2"><b>{check.integration}</b>{check.mock ? <Badge tone="amber">MOCK DATA — not a real provider</Badge> : <Badge tone="blue">{check.mode}</Badge>}</div>
          {check.rows ? <ul className="space-y-1">{check.rows.map((r: any) => <li key={r.txn_id}><Badge tone={r.result === "match" ? "green" : r.result === "mismatch" ? "red" : "amber"}>{words(r.result)}</Badge> <code className="text-xs">{r.txn_id}</code> {r.differences?.join("; ") || r.message || ""}</li>)}</ul>
            : <p><Badge tone={check.result === "match" ? "green" : check.result === "mismatch" ? "red" : "amber"}>{words(check.result)}</Badge> {check.tracking_id} {check.differences?.join("; ") || check.message || ""}</p>}
          <p className="mt-2 text-xs text-slate-500">Comparison only. Case evidence was not modified; add evidence explicitly if the result should count.</p></div>}
      </Section>}
    </div>
  );
}
