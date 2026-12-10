import { FormEvent, useState } from "react";
import { useNavigate } from "react-router-dom";
import { api } from "../api";
import { useAuth } from "../auth";
import { useToast } from "../toast";
import { ThemeToggle } from "../Layout";
import { Badge, Btn, PageHeader, Section } from "../ui";

export default function Profile() {
  const { user, refresh, signOut } = useAuth(); const toast = useToast(); const nav = useNavigate();
  const [name, setName] = useState(user?.name || ""); const [pw, setPw] = useState({ current: "", next: "" });
  const save = async (e: FormEvent) => { e.preventDefault(); try { await api.updateMe(name); await refresh(); toast("Profile saved"); } catch (ex: any) { toast(ex.message, "error"); } };
  const change = async (e: FormEvent) => { e.preventDefault(); try { await api.changePassword(pw.current, pw.next); toast("Password changed. Please sign in again."); await signOut(); nav("/login"); } catch (ex: any) { toast(ex.message, "error"); } };
  const everywhere = async () => { try { await api.logoutAll(); await signOut(); nav("/login"); } catch (ex: any) { toast(ex.message, "error"); } };
  if (!user) return null;
  return (
    <>
      <PageHeader title="Profile and settings" sub={<>{user.email} · <Badge tone="blue">{user.role}</Badge>{user.is_demo && <> <Badge tone="amber">demo account</Badge></>}</>} />
      <div className="grid gap-5 md:grid-cols-2">
        <Section title="Profile"><form onSubmit={save} className="space-y-3"><label className="block"><span className="label">Display name (shown in the audit trail)</span><input className="input" required maxLength={120} value={name} onChange={(e) => setName(e.target.value)} /></label><Btn type="submit">Save</Btn></form></Section>
        <Section title="Password"><form onSubmit={change} className="space-y-3">
          <label className="block"><span className="label">Current password</span><input className="input" type="password" required autoComplete="current-password" value={pw.current} onChange={(e) => setPw({ ...pw, current: e.target.value })} /></label>
          <label className="block"><span className="label">New password</span><input className="input" type="password" required minLength={10} autoComplete="new-password" value={pw.next} onChange={(e) => setPw({ ...pw, next: e.target.value })} /></label>
          <Btn type="submit">Change password</Btn><p className="text-xs text-slate-500">Changing your password signs out every session.</p></form></Section>
        <Section title="Appearance"><div className="flex items-center gap-3 text-sm">Theme <ThemeToggle className="rounded-md border border-slate-300 p-2" /></div></Section>
        <Section title="Sessions"><p className="mb-3 text-sm text-slate-600">Sign out of ResolveAI on every device and browser.</p><Btn variant="danger" onClick={everywhere}>Sign out everywhere</Btn></Section>
        <Section title="Permissions"><div className="flex flex-wrap gap-1">{user.permissions.map((p) => <Badge key={p}>{p === "*" ? "all permissions" : p}</Badge>)}</div></Section>
      </div>
    </>
  );
}
