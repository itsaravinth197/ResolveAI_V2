import { FormEvent, useEffect, useState } from "react";
import { Link, Navigate, useLocation, useNavigate } from "react-router-dom";
import { ShieldCheck } from "lucide-react";
import { api } from "../api";
import { useAuth } from "../auth";
import { Btn, ErrorBox } from "../ui";

export default function Login({ mode = "login" }: { mode?: "login" | "register" }) {
  const { user, signIn, register } = useAuth(); const nav = useNavigate(); const loc = useLocation() as any;
  const [f, setF] = useState({ name: "", email: "", password: "" }); const [err, setErr] = useState(""); const [busy, setBusy] = useState(false);
  const [h, setH] = useState<any>(null);
  useEffect(() => { api.health().then(setH).catch(() => setH(null)); }, []);
  if (user) return <Navigate to={loc.state?.from || "/dashboard"} replace />;
  const submit = async (e: FormEvent) => {
    e.preventDefault(); setErr(""); setBusy(true);
    try { mode === "login" ? await signIn(f.email, f.password) : await register(f.name, f.email, f.password); nav(loc.state?.from || "/dashboard", { replace: true }); }
    catch (ex: any) { setErr(ex.message); } finally { setBusy(false); }
  };
  const set = (k: string) => (e: any) => setF({ ...f, [k]: e.target.value });
  return (
    <div className="grid min-h-screen place-items-center bg-surface p-4">
      <div className="w-full max-w-sm">
        <Link to="/" className="mb-6 flex items-center justify-center gap-2 font-semibold"><span className="grid h-8 w-8 place-items-center rounded-md bg-navy-700"><ShieldCheck className="h-4 w-4 text-blue-300" /></span>ResolveAI</Link>
        <form onSubmit={submit} className="card space-y-4 p-6" aria-label={mode === "login" ? "Sign in" : "Create account"}>
          <h1 className="text-lg font-semibold">{mode === "login" ? "Sign in" : "Create your account"}</h1>
          {mode === "register" && <label className="block"><span className="label">Full name</span><input className="input" required maxLength={120} value={f.name} onChange={set("name")} autoComplete="name" /></label>}
          <label className="block"><span className="label">E-mail</span><input className="input" type="email" required value={f.email} onChange={set("email")} autoComplete="email" /></label>
          <label className="block"><span className="label">Password</span><input className="input" type="password" required minLength={mode === "register" ? 10 : 1} value={f.password} onChange={set("password")} autoComplete={mode === "login" ? "current-password" : "new-password"} />
            {mode === "register" && <span className="mt-1 block text-xs text-slate-500">At least 10 characters, with a letter and a digit.</span>}</label>
          {err && <ErrorBox error={err} />}
          <Btn type="submit" className="w-full" disabled={busy}>{busy ? "Please wait…" : mode === "login" ? "Sign in" : "Create account"}</Btn>
          <p className="text-center text-sm text-slate-500">
            {mode === "login" ? (h?.registration_open ? <>No account? <Link to="/register" className="text-brand hover:underline">Create one</Link></> : "Accounts are created by an administrator.")
              : <>Already registered? <Link to="/login" className="text-brand hover:underline">Sign in</Link></>}
          </p>
        </form>
        {h?.demo_mode && mode === "login" && <div className="mt-4 rounded-md border border-amber-200 bg-amber-50 p-3 text-xs text-amber-900">
          <b>Demo mode.</b> Accounts: admin@resolveai.demo, investigator@resolveai.demo, reviewer@resolveai.demo. The password is the value of <code>RESOLVEAI_DEMO_PASSWORD</code>, or, if unset, is in <code>backend/data/demo_credentials.txt</code>.
        </div>}
      </div>
    </div>
  );
}
