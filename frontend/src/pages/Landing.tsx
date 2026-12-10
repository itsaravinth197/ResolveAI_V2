import { Link } from "react-router-dom";
import { ArrowRight, GitCompareArrows, FileSearch, FlaskConical, Network, ScrollText, ShieldCheck } from "lucide-react";
import { Logo } from "../Layout";

const caps = [
  [GitCompareArrows, "Contradiction detection", "Customer statements, seller responses, gateway records, courier scans and policy text are compared. Every disagreement is listed with what each side said and whether it is resolved."],
  [FileSearch, "Evidence requests with reasons", "When a delivered scan has no OTP, signature or photo, ResolveAI asks for exactly those items and explains why each one matters."],
  [FlaskConical, "What-if simulator", "Add hypothetical evidence, such as a courier OTP or a second settlement, and see how the recommendation, sufficiency and requests change. Simulations never touch the case record."],
  [Network, "Evidence relationship graph", "Claims, records, policy clauses, contradictions and the recommendation are connected so a reviewer can trace any conclusion back to its sources."],
  [ScrollText, "Policy citations, never invented", "Only clauses that exist in the supplied policy text are cited. With no policy, nothing is cited and the policy document is requested."],
  [ShieldCheck, "Tamper-evident audit trail", "Every event is chained with SHA-256. Edits to history, stored results or uploaded files are detected. The check proves integrity, not authenticity."],
] as const;

export default function Landing() {
  return (
    <div className="bg-white">
      <header className="bg-navy-900">
        <div className="mx-auto flex max-w-6xl items-center justify-between px-5 py-4">
          <Logo />
          <Link to="/dashboard" className="rounded-md border border-navy-600 px-3 py-1.5 text-sm text-slate-200 hover:bg-navy-800">Open dashboard</Link>
        </div>
        <div className="mx-auto grid max-w-6xl items-center gap-10 px-5 pb-20 pt-12 md:grid-cols-[1.05fr_1fr] md:pt-16">
          <div>
            <h1 className="text-4xl font-semibold leading-[1.1] text-white md:text-5xl">Every decision deserves evidence.</h1>
            <p className="mt-5 max-w-xl text-lg text-slate-300">ResolveAI investigates e-commerce payment, delivery and refund disputes. It checks the records, finds where the stories disagree, asks for what is missing, and explains every recommendation.</p>
            <p className="mt-3 max-w-xl text-slate-400">When the evidence does not support a decision, it says so and names the next step instead of picking a side.</p>
            <div className="mt-8 flex flex-wrap gap-3">
              <Link to="/dashboard" className="inline-flex items-center gap-2 rounded-md bg-brand px-4 py-2.5 text-sm font-medium text-white hover:bg-brand-dark">Open the dashboard <ArrowRight className="h-4 w-4" /></Link>
              <Link to="/new" className="inline-flex items-center rounded-md border border-navy-600 px-4 py-2.5 text-sm font-medium text-slate-100 hover:bg-navy-800">Start a new dispute</Link>
            </div>
          </div>
          <div className="rounded-lg border border-navy-700 bg-navy-950 p-4 text-sm shadow-xl" aria-label="Example investigation">
            <div className="flex items-center justify-between border-b border-navy-800 pb-3 text-slate-300"><span className="font-medium text-white">Laptop · ORD-24817 · ₹45,000</span><span className="text-xs text-slate-500">Sample case, synthetic data</span></div>
            <div className="mt-3 grid grid-cols-2 gap-3">
              <div className="rounded-md bg-navy-900 p-3"><div className="text-xs text-slate-400">Customer</div><div className="mt-1 text-slate-100">Never received the package</div></div>
              <div className="rounded-md bg-navy-900 p-3"><div className="text-xs text-slate-400">Courier record</div><div className="mt-1 text-slate-100">Delivered 14 Nov, 13:42</div></div>
            </div>
            <div className="mt-3 rounded-md border border-red-400/40 bg-red-500/10 p-3"><div className="font-medium text-red-200">Contradiction, unresolved</div><div className="mt-1 text-slate-300">Delivered scan has no OTP, signature or photograph. Neither side is established.</div></div>
            <div className="mt-3 text-xs font-medium text-slate-400">Evidence requested</div>
            <ul className="mt-1.5 space-y-1 text-slate-200">{["Delivery OTP confirmation", "Recipient signature", "Delivery photograph", "Courier investigation report"].map((x) => <li key={x} className="flex items-center gap-2"><span className="h-1.5 w-1.5 rounded-full bg-amber-400" />{x}</li>)}</ul>
            <div className="mt-4 flex items-center justify-between rounded-md bg-navy-800 px-3 py-2"><span className="text-slate-200">Insufficient evidence to decide</span><span className="text-xs text-slate-400">3 of 4 requirements met</span></div>
          </div>
        </div>
      </header>

      <section className="mx-auto grid max-w-6xl gap-10 px-5 py-16 md:grid-cols-2">
        <div><h2 className="text-2xl font-semibold">The problem</h2>
          <p className="mt-3 text-slate-600">A single dispute can involve a customer message, a seller reply, a gateway record, a courier scan and a policy PDF. They often disagree, and the proof that would settle it is often missing.</p>
          <p className="mt-3 text-slate-600">Manual review is slow, and it is hard to show afterwards why a refund was granted or refused. A chatbot that simply picks a winner makes this worse, because it can sound certain without evidence.</p></div>
        <div><h2 className="text-2xl font-semibold">What ResolveAI does differently</h2>
          <p className="mt-3 text-slate-600">Five agents examine the case: payment, fulfilment, policy, consistency and a coordinator. Their findings are structured and rule-checked, and the coordinator reports their disagreements instead of averaging them away.</p>
          <p className="mt-3 text-slate-600">Every recommendation lists supporting evidence, contradicting evidence, what is missing, the policy basis and a human next step. A person always makes the final decision.</p></div>
      </section>

      <section className="border-t border-line bg-surface">
        <div className="mx-auto max-w-6xl px-5 py-16">
          <h2 className="text-2xl font-semibold">Capabilities</h2>
          <div className="mt-8 grid gap-x-12 gap-y-8 md:grid-cols-2">
            {caps.map(([Icon, t, d]) => <div key={t} className="flex gap-4 border-t border-line pt-5"><Icon className="mt-0.5 h-5 w-5 shrink-0 text-brand" /><div><h3 className="font-semibold">{t}</h3><p className="mt-1 text-slate-600">{d}</p></div></div>)}
          </div>
        </div>
      </section>

      <section className="bg-navy-900">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-4 px-5 py-12">
          <div><h2 className="text-2xl font-semibold text-white">Try it on a sample dispute</h2><p className="mt-1 text-slate-400">Five synthetic scenarios are built in. No API key is needed.</p></div>
          <Link to="/dashboard" className="inline-flex items-center gap-2 rounded-md bg-white px-4 py-2.5 text-sm font-medium text-navy-900 hover:bg-slate-100">Open the dashboard <ArrowRight className="h-4 w-4" /></Link>
        </div>
      </section>
    </div>
  );
}
