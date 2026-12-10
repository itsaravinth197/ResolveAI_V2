import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Trash2 } from "lucide-react";
import { api } from "../api";
import { Btn, Empty, ErrorBox, PageHeader, Spinner, StatusBadge, inr, when, words } from "../ui";

export default function Cases() {
  const [rows, setRows] = useState<any[] | null>(null); const [err, setErr] = useState(""); const [q, setQ] = useState(""); const [st, setSt] = useState("");
  const load = () => api.cases().then(setRows).catch((e) => setErr(e.message));
  useEffect(() => { load(); }, []);
  if (err) return <ErrorBox error={err} retry={() => { setErr(""); load(); }} />;
  if (!rows) return <Spinner />;
  const shown = rows.filter((r) => (!st || r.status === st) && (r.title + r.order_id + r.customer).toLowerCase().includes(q.toLowerCase()));
  const del = async (id: string) => { if (window.confirm("Delete this case and its audit trail? This cannot be undone.")) { await api.deleteCase(id); load(); } };
  return (
    <>
      <PageHeader title="Cases" sub={`${rows.length} case(s) in this workspace`} actions={<Link to="/new"><Btn>New dispute</Btn></Link>} />
      <div className="mb-3 flex flex-wrap gap-2"><input className="input max-w-xs" placeholder="Search title, order or customer" value={q} onChange={(e) => setQ(e.target.value)} aria-label="Search cases" />
        <select className="input max-w-[200px]" value={st} onChange={(e) => setSt(e.target.value)} aria-label="Filter by status"><option value="">All statuses</option><option value="new">Not investigated</option><option value="awaiting_evidence">Awaiting evidence</option><option value="human_review">Needs human review</option><option value="ready_for_review">Ready for reviewer</option><option value="resolved">Reviewed</option></select></div>
      {shown.length === 0 ? <Empty title={rows.length ? "No cases match" : "No cases yet"} action={!rows.length && <Link to="/dashboard"><Btn variant="secondary">Load a sample from the dashboard</Btn></Link>}>{rows.length ? "Try a different search or status." : "Create a dispute or load one of the samples."}</Empty> :
        <div className="card overflow-x-auto"><table className="w-full text-sm"><thead className="border-b border-line"><tr><th className="th">Case</th><th className="th">Customer</th><th className="th">Amount</th><th className="th">Status</th><th className="th">Outcome</th><th className="th">Updated</th><th /></tr></thead>
          <tbody className="divide-y divide-line">{shown.map((c) => <tr key={c.id} className="hover:bg-slate-50"><td className="td"><Link to={`/cases/${c.id}`} className="font-medium text-brand hover:underline">{c.title}</Link><div className="text-xs text-slate-500">{c.id} · {c.order_id} · {words(c.category)}</div></td>
            <td className="td">{c.customer || "—"}</td><td className="td">{inr(c.amount)}</td><td className="td"><StatusBadge s={c.status} />{c.stale && <div className="mt-1 text-xs text-amber-700">Edited since last run</div>}</td><td className="td text-slate-600">{c.headline || "—"}</td><td className="td text-xs text-slate-500">{when(c.updated_at)}</td>
            <td className="td"><button aria-label={`Delete ${c.title}`} onClick={() => del(c.id)} className="rounded p-1 text-slate-400 hover:bg-red-50 hover:text-red-600"><Trash2 className="h-4 w-4" /></button></td></tr>)}</tbody></table></div>}
    </>
  );
}
