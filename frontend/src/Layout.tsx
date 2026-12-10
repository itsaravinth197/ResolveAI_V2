import { NavLink, Outlet, Link, useNavigate } from "react-router-dom";
import { LayoutDashboard, FolderOpen, FilePlus2, ShieldCheck, Cpu, Plug, Users, UserCircle, LogOut, Moon, Sun } from "lucide-react";
import { useEffect, useState } from "react";
import { api } from "./api";
import { useAuth } from "./auth";
import { applyTheme, currentTheme, Theme } from "./theme";

export const Logo = ({ dark = true }: { dark?: boolean }) => (
  <Link to="/" className="flex items-center gap-2 font-semibold">
    <span className="grid h-7 w-7 place-items-center rounded-md bg-navy-700"><ShieldCheck className="h-4 w-4 text-blue-300" /></span>
    <span className={dark ? "text-white" : "text-ink"}>ResolveAI</span>
  </Link>
);

export function ThemeToggle({ className = "" }: { className?: string }) {
  const [t, setT] = useState<Theme>(currentTheme());
  useEffect(() => applyTheme(t), [t]);
  return <button type="button" onClick={() => setT(t === "dark" ? "light" : "dark")} aria-label={`Switch to ${t === "dark" ? "light" : "dark"} theme`} className={className}>
    {t === "dark" ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}</button>;
}

export default function Layout() {
  const [h, setH] = useState<any>(null); const { user, can, signOut } = useAuth(); const nav = useNavigate();
  useEffect(() => { api.health().then(setH).catch(() => setH({ offline: true })); }, []);
  const link = ({ isActive }: any) => `flex items-center gap-2.5 rounded-md px-3 py-2 text-sm ${isActive ? "bg-navy-700 text-white" : "text-slate-300 hover:bg-navy-800 hover:text-white"}`;
  const out = async () => { await signOut(); nav("/login"); };
  return (
    <div className="min-h-screen md:flex">
      <aside className="flex shrink-0 flex-col bg-navy-900 p-3 md:sticky md:top-0 md:h-screen md:w-60">
        <div className="flex items-center justify-between px-2 py-3"><Logo /><ThemeToggle className="rounded p-1.5 text-slate-300 hover:bg-navy-800 hover:text-white" /></div>
        <nav className="mt-2 flex flex-wrap gap-1 md:flex-col" aria-label="Main">
          <NavLink to="/dashboard" className={link}><LayoutDashboard className="h-4 w-4" />Dashboard</NavLink>
          <NavLink to="/cases" className={link}><FolderOpen className="h-4 w-4" />Cases</NavLink>
          {can("case:create") && <NavLink to="/new" className={link}><FilePlus2 className="h-4 w-4" />New dispute</NavLink>}
          {can("integrations:read") && <NavLink to="/integrations" className={link}><Plug className="h-4 w-4" />Integrations</NavLink>}
          {can("users:manage") && <NavLink to="/users" className={link}><Users className="h-4 w-4" />Users</NavLink>}
          <NavLink to="/profile" className={link}><UserCircle className="h-4 w-4" />Profile</NavLink>
        </nav>
        <div className="mt-auto hidden space-y-3 px-2 pb-2 text-xs text-slate-400 md:block">
          {user && <div className="rounded-md bg-navy-800 p-2.5"><div className="truncate font-medium text-white">{user.name}</div><div className="truncate">{user.email}</div>
            <div className="mt-1 flex items-center justify-between"><span className="rounded bg-navy-700 px-1.5 py-0.5 capitalize text-blue-200">{user.role}</span>
              <button onClick={out} className="inline-flex items-center gap-1 text-slate-300 hover:text-white"><LogOut className="h-3.5 w-3.5" />Sign out</button></div></div>}
          <div className="flex items-center gap-1.5"><Cpu className="h-3.5 w-3.5" />
            {h?.offline ? <span className="text-amber-300">API offline</span> : h ? <span>Rule-based decisions{h.llm_enabled ? " · LLM narration on" : " · no LLM key"}</span> : "Connecting…"}</div>
          {h && !h.offline && !h.ocr_available && <div className="text-slate-500">OCR not installed: scanned files are stored but not read.</div>}
          {h?.demo_mode && <div className="text-amber-300/80">Demo mode</div>}
        </div>
        {user && <button onClick={out} className="mt-2 inline-flex items-center gap-1 px-3 text-xs text-slate-300 md:hidden"><LogOut className="h-3.5 w-3.5" />Sign out</button>}
      </aside>
      <main className="min-w-0 flex-1 p-4 md:p-8"><div className="mx-auto max-w-6xl"><Outlet /></div></main>
    </div>
  );
}
