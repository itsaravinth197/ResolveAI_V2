import { useEffect, useState } from "react";
import { RefreshCw } from "lucide-react";
import { api } from "../api";
import { useAuth } from "../auth";
import { useToast } from "../toast";
import { Badge, Btn, ErrorBox, PageHeader, Section, Spinner, when } from "../ui";

const MODE: Record<string, [string, string]> = { mock: ["Mock data", "amber"], sandbox: ["Sandbox (test keys)", "blue"], configured: ["Configured", "green"], not_configured: ["Not configured", "neutral"] };

export default function Integrations() {
  const { can } = useAuth(); const toast = useToast();
  const [list, setList] = useState<any[] | null>(null); const [logs, setLogs] = useState<any[]>([]); const [err, setErr] = useState("");
  const load = () => { setErr(""); Promise.all([api.integrations(), api.integrationLogs()]).then(([a, b]) => { setList(a); setLogs(b); }).catch((e) => setErr(e.message)); };
  useEffect(load, []);
  const toggle = async (name: string, enabled: boolean) => { try { await api.setIntegration(name, enabled); toast(`${enabled ? "Enabled" : "Disabled"} ${name}`); load(); } catch (e: any) { toast(e.message, "error"); } };
  if (err && !list) return <ErrorBox error={err} retry={load} />;
  if (!list) return <Spinner />;
  return (
    <>
      <PageHeader title="Integrations" sub="External checks are read-only comparisons. They never change case evidence on their own." actions={<Btn variant="secondary" onClick={load}><RefreshCw className="h-3.5 w-3.5" />Refresh</Btn>} />
      <div className="mb-5 rounded-md border border-amber-200 bg-amber-50 p-3 text-sm text-amber-900">
        Mock adapters use built-in fictional data and are labelled “MOCK” wherever their results appear. Stripe and Razorpay adapters accept <b>test keys only</b> and were not exercised against the real providers during development. Run checks from a case workspace.</div>
      <div className="grid gap-4 md:grid-cols-2">
        {list.map((i) => { const [ml, mt] = MODE[i.mode] || [i.mode, "neutral"]; return (
          <div key={i.name} className="card p-4">
            <div className="flex items-start justify-between gap-3"><div><div className="font-medium">{i.label}</div><div className="text-xs text-slate-500">{i.category} · {i.capabilities.join(", ")}</div></div>
              <div className="flex flex-col items-end gap-1"><Badge tone={mt}>{ml}</Badge>{i.connected ? <Badge tone="green">Ready</Badge> : <Badge>Unavailable</Badge>}</div></div>
            <p className="mt-2 text-sm text-slate-600">{i.docs}</p>
            {!i.tested_in_development && <p className="mt-1 text-xs text-amber-700">Not verified against the live provider.</p>}
            {i.config?.live_key_refused && <p className="mt-1 text-xs text-red-700">A live key is set and was refused. Use a test key.</p>}
            <div className="mt-3 flex items-center justify-between text-xs text-slate-500">
              <span>{i.last_sync ? <>Last: {i.last_sync.status} · {when(i.last_sync.ts)}</> : "No activity yet"}</span>
              {can("integrations:manage") && i.name !== "webhook" && <label className="flex items-center gap-1.5"><input type="checkbox" checked={i.enabled} onChange={(e) => toggle(i.name, e.target.checked)} />Enabled</label>}
            </div>
          </div>); })}
      </div>
      <div className="mt-6"><Section title="Synchronisation log">{logs.length === 0 ? <p className="text-sm text-slate-500">No integration activity recorded.</p> :
        <div className="-m-4 overflow-x-auto"><table className="w-full text-sm"><thead className="border-b border-line"><tr><th className="th">When</th><th className="th">Integration</th><th className="th">Mode</th><th className="th">Operation</th><th className="th">Status</th><th className="th">Attempts</th><th className="th">Case</th></tr></thead>
          <tbody className="divide-y divide-line">{logs.map((l) => <tr key={l.id}><td className="td text-xs">{when(l.ts)}</td><td className="td">{l.integration}</td><td className="td">{l.mode}</td><td className="td">{l.operation}</td>
            <td className="td"><Badge tone={l.status === "ok" ? "green" : l.status === "partial" ? "amber" : "red"}>{l.status}</Badge></td><td className="td tabular-nums">{l.attempts}</td><td className="td font-mono text-xs">{l.case_id || "—"}</td></tr>)}</tbody></table></div>}</Section></div>
    </>
  );
}
