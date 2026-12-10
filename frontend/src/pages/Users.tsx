import { FormEvent, useEffect, useState } from "react";
import { UserPlus } from "lucide-react";
import { api } from "../api";
import { useAuth } from "../auth";
import { useToast } from "../toast";
import { Badge, Btn, ErrorBox, PageHeader, Section, Spinner, when } from "../ui";

export default function UsersPage() {
  const { user } = useAuth(); const toast = useToast();
  const [users, setUsers] = useState<any[] | null>(null); const [events, setEvents] = useState<any[]>([]); const [err, setErr] = useState("");
  const [f, setF] = useState({ name: "", email: "", password: "", role: "investigator" }); const [busy, setBusy] = useState(false);
  const load = () => Promise.all([api.users(), api.securityEvents()]).then(([u, e]) => { setUsers(u); setEvents(e); }).catch((e) => setErr(e.message));
  useEffect(() => { load(); }, []);
  const patch = async (id: string, p: any) => { try { await api.patchUser(id, p); toast("User updated"); load(); } catch (e: any) { toast(e.message, "error"); } };
  const create = async (e: FormEvent) => { e.preventDefault(); setBusy(true); try { await api.createUser(f); toast(`Created ${f.email}`); setF({ name: "", email: "", password: "", role: "investigator" }); load(); } catch (ex: any) { toast(ex.message, "error"); } setBusy(false); };
  if (err && !users) return <ErrorBox error={err} />;
  if (!users) return <Spinner />;
  return (
    <>
      <PageHeader title="Users and access" sub="Admins manage every case and user. Investigators see only cases they own or are assigned. Reviewers see every case and record decisions." />
      <div className="grid gap-5 lg:grid-cols-[2fr_1fr]">
        <Section title={`${users.length} user(s)`}><div className="-m-4 overflow-x-auto"><table className="w-full text-sm"><thead className="border-b border-line"><tr><th className="th">User</th><th className="th">Role</th><th className="th">Status</th><th className="th">Last sign-in</th></tr></thead>
          <tbody className="divide-y divide-line">{users.map((u) => <tr key={u.id}><td className="td"><div className="font-medium">{u.name} {u.is_demo && <Badge tone="amber">demo</Badge>}</div><div className="text-xs text-slate-500">{u.email}</div></td>
            <td className="td"><select aria-label={`Role for ${u.email}`} className="input py-1" value={u.role} disabled={u.id === user?.id} onChange={(e) => patch(u.id, { role: e.target.value })}>{["admin", "investigator", "reviewer"].map((r) => <option key={r}>{r}</option>)}</select></td>
            <td className="td"><label className="flex items-center gap-1.5"><input type="checkbox" checked={u.active} disabled={u.id === user?.id} onChange={(e) => patch(u.id, { active: e.target.checked })} />{u.active ? "Active" : "Disabled"}</label></td>
            <td className="td text-xs text-slate-500">{when(u.last_login_at)}</td></tr>)}</tbody></table></div></Section>
        <Section title="Add user"><form onSubmit={create} className="space-y-3">
          <label className="block"><span className="label">Name</span><input className="input" required value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} /></label>
          <label className="block"><span className="label">E-mail</span><input className="input" type="email" required value={f.email} onChange={(e) => setF({ ...f, email: e.target.value })} /></label>
          <label className="block"><span className="label">Temporary password</span><input className="input" type="password" required minLength={10} value={f.password} onChange={(e) => setF({ ...f, password: e.target.value })} /></label>
          <label className="block"><span className="label">Role</span><select className="input" value={f.role} onChange={(e) => setF({ ...f, role: e.target.value })}>{["investigator", "reviewer", "admin"].map((r) => <option key={r}>{r}</option>)}</select></label>
          <Btn type="submit" disabled={busy}><UserPlus className="h-4 w-4" />Create user</Btn></form></Section>
      </div>
      <div className="mt-5"><Section title="Security events (latest 200)"><div className="-m-4 max-h-80 overflow-auto"><table className="w-full text-sm"><thead className="border-b border-line"><tr><th className="th">When</th><th className="th">Event</th><th className="th">User</th><th className="th">IP</th><th className="th">Detail</th></tr></thead>
        <tbody className="divide-y divide-line">{events.map((e) => <tr key={e.id}><td className="td text-xs">{when(e.ts)}</td><td className="td"><Badge tone={e.event_type.includes("FAILED") || e.event_type.includes("BLOCKED") ? "red" : "neutral"}>{e.event_type}</Badge></td><td className="td font-mono text-xs">{e.actor || "—"}</td><td className="td text-xs">{e.ip || "—"}</td><td className="td text-xs text-slate-500">{e.detail}</td></tr>)}</tbody></table></div></Section></div>
    </>
  );
}
