import { useEffect, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { Plus, Trash2, Upload, X } from "lucide-react";
import { api } from "../api";
import { Btn, ErrorBox, PageHeader, Section, Spinner } from "../ui";

const blank = () => ({
  title: "", category: "auto", customer: { name: "", email: "", phone: "" },
  order: { order_id: "", item: "", seller: "", amount: 0, currency: "INR", order_date: "", shipping_address: "", promised_dispatch_by: "", promised_delivery: "", serial_number: "" },
  customer_claim: "", claim_date: "", seller_response: "", payments: [] as any[], delivery: null as any, policy_text: "", evidence: [] as any[], as_of: "",
});
const pay = () => ({ txn_id: "", order_ref: "", amount: 0, status: "success", gateway_confirmation: true, timestamp: "", settlement_id: "", method: "" });
const del = () => ({ tracking_id: "", order_ref: "", courier: "", status: "delivered", dispatched_at: "", delivered_at: "", delivered_address: "", otp_verified: null, signature: null, photo: null, scans: [] });
const KINDS = [["customer_photo", "Customer photo"], ["seller_photo", "Seller pre-dispatch photo"], ["delivery_proof", "Delivery proof"], ["dispatch_proof", "Dispatch proof"], ["courier_report", "Courier report"], ["bank_statement", "Bank statement"], ["gateway_statement", "Gateway statement"], ["invoice", "Invoice"], ["policy", "Policy document"], ["other", "Other"]];
const tri = (v: any) => (v === true ? "yes" : v === false ? "no" : "");
const unTri = (s: string) => (s === "yes" ? true : s === "no" ? false : null);

function F({ label, children, span = "" }: any) { return <label className={`block ${span}`}><span className="label">{label}</span>{children}</label>; }

export default function NewDispute() {
  const { id } = useParams(); const nav = useNavigate();
  const [c, setC] = useState<any>(blank()); const [files, setFiles] = useState<{ file: File; kind: string }[]>([]); const [docs, setDocs] = useState<any[]>([]);
  const [loading, setLoading] = useState(!!id); const [err, setErr] = useState(""); const [saving, setSaving] = useState(false); const [kind, setKind] = useState("customer_photo");
  useEffect(() => { if (id) api.getCase(id).then((r) => { setC({ ...blank(), ...r.case }); setDocs(r.documents); setLoading(false); }).catch((e) => { setErr(e.message); setLoading(false); }); }, [id]);
  const set = (path: string, v: any) => setC((p: any) => { const n = structuredClone(p); const k = path.split("."); let o = n; k.slice(0, -1).forEach((x) => (o = o[x])); o[k[k.length - 1]] = v; return n; });
  const num = (v: string) => (v === "" ? 0 : Number(v));
  const policyFile = (f: File) => setFiles((x) => [...x, { file: f, kind: "policy" }]);
  const save = async (e: React.FormEvent) => {
    e.preventDefault(); setErr(""); setSaving(true);
    try {
      const body = { ...c }; if (body.delivery && !body.delivery.tracking_id && !body.delivery.status) body.delivery = null;
      const r = id ? await api.updateCase(id, body) : await api.createCase(body);
      for (const f of files) await api.upload(r.id, f.file, f.kind);
      nav(`/cases/${r.id}`);
    } catch (x: any) { setErr(x.message); setSaving(false); window.scrollTo({ top: 0, behavior: "smooth" }); }
  };
  const uploadNow = async (f: File) => { try { const r = await api.upload(id!, f, kind); setDocs(r.documents); } catch (x: any) { setErr(x.message); } };
  if (loading) return <Spinner />;
  return (
    <form onSubmit={save} className="space-y-5">
      <PageHeader title={id ? "Edit dispute" : "New dispute"} sub={id ? "Saving marks the last investigation as out of date. Run it again to refresh findings." : "Enter what each party says and what the records show. Only provide what you have; gaps become evidence requests."}
        actions={<><Btn type="button" variant="secondary" onClick={() => nav(-1)}>Cancel</Btn><Btn type="submit" disabled={saving}>{saving ? "Saving…" : id ? "Save changes" : "Create case"}</Btn></>} />
      {err && <ErrorBox error={err} />}
      <Section title="Case">
        <div className="grid gap-4 md:grid-cols-3">
          <F label="Case title *" span="md:col-span-2"><input required className="input" value={c.title} onChange={(e) => set("title", e.target.value)} placeholder="e.g. Laptop marked delivered, customer denies receipt" /></F>
          <F label="Complaint type"><select className="input" value={c.category} onChange={(e) => set("category", e.target.value)}><option value="auto">Detect from complaint text</option><option value="not_delivered">Non-delivery</option><option value="duplicate_payment">Duplicate payment</option><option value="not_dispatched">Non-dispatch</option><option value="damaged">Damaged item</option><option value="refund_rejected">Refund rejected</option></select></F>
          <F label="Customer name"><input className="input" value={c.customer.name} onChange={(e) => set("customer.name", e.target.value)} /></F>
          <F label="Customer email"><input type="email" className="input" value={c.customer.email} onChange={(e) => set("customer.email", e.target.value)} /></F>
          <F label="Customer phone"><input className="input" value={c.customer.phone} onChange={(e) => set("customer.phone", e.target.value)} /></F>
        </div>
      </Section>
      <Section title="Order">
        <div className="grid gap-4 md:grid-cols-3">
          <F label="Order ID *"><input required className="input font-mono" value={c.order.order_id} onChange={(e) => set("order.order_id", e.target.value)} placeholder="ORD-12345" /></F>
          <F label="Item"><input className="input" value={c.order.item} onChange={(e) => set("order.item", e.target.value)} /></F>
          <F label="Seller"><input className="input" value={c.order.seller} onChange={(e) => set("order.seller", e.target.value)} /></F>
          <F label="Disputed amount (₹) *"><input required type="number" min="0" step="0.01" className="input" value={c.order.amount} onChange={(e) => set("order.amount", num(e.target.value))} /></F>
          <F label="Order date"><input type="date" className="input" value={c.order.order_date} onChange={(e) => set("order.order_date", e.target.value)} /></F>
          <F label="Serial number (if recorded)"><input className="input font-mono" value={c.order.serial_number} onChange={(e) => set("order.serial_number", e.target.value)} /></F>
          <F label="Promised dispatch by"><input type="date" className="input" value={c.order.promised_dispatch_by} onChange={(e) => set("order.promised_dispatch_by", e.target.value)} /></F>
          <F label="Promised delivery"><input type="date" className="input" value={c.order.promised_delivery} onChange={(e) => set("order.promised_delivery", e.target.value)} /></F>
          <F label="Shipping address"><input className="input" value={c.order.shipping_address} onChange={(e) => set("order.shipping_address", e.target.value)} /></F>
        </div>
      </Section>
      <Section title="Statements">
        <div className="grid gap-4 md:grid-cols-2">
          <F label="Customer complaint *"><textarea required rows={5} className="input" value={c.customer_claim} onChange={(e) => set("customer_claim", e.target.value)} placeholder="What does the customer say happened?" /></F>
          <F label="Seller response"><textarea rows={5} className="input" value={c.seller_response} onChange={(e) => set("seller_response", e.target.value)} placeholder="What does the seller say?" /></F>
          <F label="Date complaint was raised"><input type="date" className="input" value={c.claim_date} onChange={(e) => set("claim_date", e.target.value)} /></F>
        </div>
      </Section>
      <Section title="Payment records" aside={<Btn type="button" variant="secondary" onClick={() => set("payments", [...c.payments, pay()])}><Plus className="h-3.5 w-3.5" />Add payment</Btn>}>
        {c.payments.length === 0 && <p className="text-sm text-slate-500">No payment record. The payment agent will request gateway confirmation.</p>}
        <div className="space-y-4">{c.payments.map((p: any, i: number) => <div key={i} className="grid gap-3 rounded-md border border-line p-3 md:grid-cols-4">
          <F label="Transaction ID"><input required className="input font-mono" value={p.txn_id} onChange={(e) => set(`payments.${i}.txn_id`, e.target.value)} /></F>
          <F label="Order reference"><input className="input font-mono" value={p.order_ref} onChange={(e) => set(`payments.${i}.order_ref`, e.target.value)} /></F>
          <F label="Amount (₹)"><input type="number" min="0" step="0.01" className="input" value={p.amount} onChange={(e) => set(`payments.${i}.amount`, num(e.target.value))} /></F>
          <F label="Status"><select className="input" value={p.status} onChange={(e) => set(`payments.${i}.status`, e.target.value)}>{["success", "pending", "failed", "reversed"].map((s) => <option key={s}>{s}</option>)}</select></F>
          <F label="Timestamp"><input type="datetime-local" className="input" value={p.timestamp} onChange={(e) => set(`payments.${i}.timestamp`, e.target.value)} /></F>
          <F label="Settlement ID"><input className="input font-mono" value={p.settlement_id} onChange={(e) => set(`payments.${i}.settlement_id`, e.target.value)} /></F>
          <F label="Gateway confirmation"><select className="input" value={p.gateway_confirmation ? "yes" : "no"} onChange={(e) => set(`payments.${i}.gateway_confirmation`, e.target.value === "yes")}><option value="yes">Confirmed</option><option value="no">Not confirmed</option></select></F>
          <div className="flex items-end justify-end"><Btn type="button" variant="danger" onClick={() => set("payments", c.payments.filter((_: any, j: number) => j !== i))}><Trash2 className="h-3.5 w-3.5" />Remove</Btn></div></div>)}</div>
      </Section>
      <Section title="Delivery record" aside={c.delivery ? <Btn type="button" variant="secondary" onClick={() => set("delivery", null)}>Remove</Btn> : <Btn type="button" variant="secondary" onClick={() => set("delivery", del())}><Plus className="h-3.5 w-3.5" />Add delivery record</Btn>}>
        {!c.delivery ? <p className="text-sm text-slate-500">No delivery record. The fulfilment agent will flag it as missing.</p> :
          <div className="grid gap-4 md:grid-cols-4">
            <F label="Tracking ID"><input className="input font-mono" value={c.delivery.tracking_id} onChange={(e) => set("delivery.tracking_id", e.target.value)} /></F>
            <F label="Courier"><input className="input" value={c.delivery.courier} onChange={(e) => set("delivery.courier", e.target.value)} /></F>
            <F label="Status"><select className="input" value={c.delivery.status} onChange={(e) => set("delivery.status", e.target.value)}>{["delivered", "out_for_delivery", "in_transit", "dispatched", "pending", "not_dispatched", "returned", "lost", "unknown"].map((s) => <option key={s}>{s}</option>)}</select></F>
            <F label="Order reference"><input className="input font-mono" value={c.delivery.order_ref} onChange={(e) => set("delivery.order_ref", e.target.value)} /></F>
            <F label="Dispatched at"><input type="datetime-local" className="input" value={c.delivery.dispatched_at} onChange={(e) => set("delivery.dispatched_at", e.target.value)} /></F>
            <F label="Delivered at"><input type="datetime-local" className="input" value={c.delivery.delivered_at} onChange={(e) => set("delivery.delivered_at", e.target.value)} /></F>
            <F label="Delivered to address" span="md:col-span-2"><input className="input" value={c.delivery.delivered_address} onChange={(e) => set("delivery.delivered_address", e.target.value)} /></F>
            {[["otp_verified", "Recipient OTP"], ["signature", "Recipient signature"], ["photo", "Delivery photo"]].map(([k, l]) => <F key={k} label={l}><select className="input" value={tri(c.delivery[k])} onChange={(e) => set(`delivery.${k}`, unTri(e.target.value))}><option value="">Not recorded</option><option value="yes">Present</option><option value="no">Absent</option></select></F>)}
          </div>}
      </Section>
      <Section title="Policy and documents">
        <div className="grid gap-4 md:grid-cols-2">
          <F label="Refund / return policy text"><textarea rows={6} className="input font-mono text-xs" value={c.policy_text} onChange={(e) => set("policy_text", e.target.value)} placeholder={"1. Clause text…\n2. Clause text…"} /></F>
          <div><span className="label">Upload supporting documents (PDF, JPG, PNG, TXT, max 10 MB)</span>
            <div className="flex gap-2"><select className="input" value={kind} onChange={(e) => setKind(e.target.value)} aria-label="Document type">{KINDS.map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select>
              <label className="inline-flex cursor-pointer items-center gap-1.5 rounded-md border border-slate-300 bg-white px-3 py-2 text-sm font-medium hover:bg-slate-50"><Upload className="h-4 w-4" />Choose file<input type="file" className="sr-only" accept=".pdf,.jpg,.jpeg,.png,.txt" onChange={(e) => { const f = e.target.files?.[0]; if (f) { id ? uploadNow(f) : setFiles((x) => [...x, { file: f, kind }]); } e.target.value = ""; }} /></label></div>
            <ul className="mt-3 space-y-1.5 text-sm">
              {docs.map((d) => <li key={d.id} className="flex justify-between rounded border border-line px-2 py-1.5"><span>{d.filename} <span className="text-xs text-slate-500">({d.kind})</span></span><span className="font-mono text-xs text-slate-400">{d.sha256.slice(0, 10)}…</span></li>)}
              {files.map((f, i) => <li key={i} className="flex items-center justify-between rounded border border-dashed border-slate-300 px-2 py-1.5"><span>{f.file.name} <span className="text-xs text-slate-500">({f.kind}, uploads on save)</span></span><button type="button" aria-label="Remove file" onClick={() => setFiles(files.filter((_, j) => j !== i))}><X className="h-4 w-4 text-slate-400" /></button></li>)}
              {!docs.length && !files.length && <li className="text-slate-500">No documents attached.</li>}
            </ul></div>
        </div>
      </Section>
    </form>
  );
}
