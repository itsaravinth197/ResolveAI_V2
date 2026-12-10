import { createContext, ReactNode, useCallback, useContext, useEffect, useState } from "react";
import { Navigate, useLocation } from "react-router-dom";
import { api, auth } from "./api";
import { Spinner } from "./ui";

export type User = { id: string; email: string; name: string; role: "admin" | "investigator" | "reviewer"; permissions: string[]; is_demo: boolean };
type Ctx = { user: User | null; ready: boolean; signIn: (email: string, pw: string) => Promise<void>; register: (n: string, e: string, p: string) => Promise<void>; signOut: () => Promise<void>; refresh: () => Promise<void>; can: (perm: string) => boolean };
const AuthCtx = createContext<Ctx>(null as any);
export const useAuth = () => useContext(AuthCtx);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null); const [ready, setReady] = useState(false);
  const refresh = useCallback(async () => {
    if (!auth.get()) { setUser(null); setReady(true); return; }
    try { setUser(await api.me()); } catch { setUser(null); } finally { setReady(true); }
  }, []);
  useEffect(() => { auth.onUnauthorized(() => setUser(null)); refresh(); }, [refresh]);
  const take = (s: any) => { auth.set(s.token); setUser(s.user); };
  const value: Ctx = {
    user, ready, refresh,
    signIn: async (e, p) => take(await api.login(e, p)),
    register: async (n, e, p) => take(await api.register(n, e, p)),
    signOut: async () => { try { await api.logout(); } catch { /* already invalid */ } auth.set(null); setUser(null); },
    can: (perm) => !!user && (user.permissions.includes("*") || user.permissions.includes(perm)),
  };
  return <AuthCtx.Provider value={value}>{children}</AuthCtx.Provider>;
}

export function RequireAuth({ children, perm }: { children: ReactNode; perm?: string }) {
  const { user, ready, can } = useAuth(); const loc = useLocation();
  if (!ready) return <Spinner label="Checking your session…" />;
  if (!user) return <Navigate to="/login" replace state={{ from: loc.pathname }} />;
  if (perm && !can(perm)) return <div role="alert" className="card p-8 text-center text-sm text-slate-600">Your role ({user.role}) cannot open this page.</div>;
  return <>{children}</>;
}
