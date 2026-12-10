export class ApiError extends Error {
  status: number;
  constructor(msg: string, status = 0) { super(msg); this.status = status; }
}

// The access token lives in sessionStorage: it survives a reload but not a closed tab, and is never in a URL.
const KEY = "resolveai.token";
let token: string | null = (() => { try { return sessionStorage.getItem(KEY); } catch { return null; } })();
let onUnauthorized: () => void = () => {};
export const auth = {
  get: () => token,
  set: (t: string | null) => { token = t; try { t ? sessionStorage.setItem(KEY, t) : sessionStorage.removeItem(KEY); } catch { /* storage unavailable */ } },
  onUnauthorized: (fn: () => void) => { onUnauthorized = fn; },
};

async function raw(path: string, init: RequestInit = {}): Promise<Response> {
  const headers = new Headers(init.headers || {});
  if (token) headers.set("Authorization", "Bearer " + token);
  let res: Response;
  try {
    res = await fetch("/api" + path, { ...init, headers });
  } catch {
    throw new ApiError("Cannot reach the ResolveAI API. Start the backend (uvicorn app.main:app --port 8000) and retry.");
  }
  if (!res.ok) {
    let msg = res.statusText;
    try {
      const j = await res.json();
      msg = typeof j.detail === "string" ? j.detail : Array.isArray(j.detail) ? j.detail.map((d: any) => `${(d.loc || []).slice(1).join(".")}: ${d.msg}`).join("; ") : msg;
    } catch { /* non-JSON error body */ }
    if (res.status === 401 && !path.startsWith("/auth/login")) { auth.set(null); onUnauthorized(); }
    throw new ApiError(msg, res.status);
  }
  return res;
}
async function req(path: string, init?: RequestInit): Promise<any> {
  const res = await raw(path, init);
  return res.status === 204 ? null : res.json();
}
const json = (method: string, body?: any): RequestInit => ({ method, headers: { "Content-Type": "application/json" }, body: body === undefined ? undefined : JSON.stringify(body) });
const qs = (o: Record<string, any>) => { const p = new URLSearchParams(); Object.entries(o).forEach(([k, v]) => { if (v !== "" && v !== undefined && v !== null) p.set(k, String(v)); }); const s = p.toString(); return s ? "?" + s : ""; };

/** Authenticated download: fetch with the bearer token, then save the blob (a plain link cannot send the token). */
async function download(path: string, filename: string) {
  const blob = await (await raw(path)).blob();
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a"); a.href = url; a.download = filename; document.body.appendChild(a); a.click(); a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 10_000);
}

export const api = {
  health: () => req("/health"),
  login: (email: string, password: string) => req("/auth/login", json("POST", { email, password })),
  register: (name: string, email: string, password: string) => req("/auth/register", json("POST", { name, email, password })),
  me: () => req("/auth/me"),
  logout: () => req("/auth/logout", json("POST")),
  logoutAll: () => req("/auth/logout-all", json("POST")),
  changePassword: (current_password: string, new_password: string) => req("/auth/password", json("POST", { current_password, new_password })),
  updateMe: (name: string) => req("/auth/me", json("PATCH", { name })),
  users: () => req("/users"),
  createUser: (u: any) => req("/users", json("POST", u)),
  patchUser: (id: string, p: any) => req(`/users/${id}`, json("PATCH", p)),
  securityEvents: () => req("/security/events"),
  dashboard: () => req("/dashboard"),
  analytics: (f: Record<string, any>) => req("/analytics" + qs(f)),
  samples: () => req("/samples"),
  loadSample: (id: string, investigate = false) => req(`/samples/${id}/load?investigate=${investigate}`, json("POST")),
  cases: () => req("/cases"),
  getCase: (id: string) => req(`/cases/${id}`),
  createCase: (c: any) => req("/cases", json("POST", c)),
  updateCase: (id: string, c: any) => req(`/cases/${id}`, json("PUT", c)),
  deleteCase: (id: string) => req(`/cases/${id}`, json("DELETE")),
  assign: (id: string, assignee_id: string | null) => req(`/cases/${id}/assign`, json("POST", { assignee_id })),
  investigate: (id: string) => req(`/cases/${id}/investigate`, json("POST")),
  addEvidence: (id: string, e: any) => req(`/cases/${id}/evidence`, json("POST", e)),
  upload: (id: string, file: File, kind: string) => {
    const f = new FormData(); f.append("file", file); f.append("kind", kind);
    return req(`/cases/${id}/documents`, { method: "POST", body: f });
  },
  docText: (id: string, did: string) => req(`/cases/${id}/documents/${did}/text`),
  downloadDoc: (id: string, did: string, name: string) => download(`/cases/${id}/documents/${did}/file`, name),
  templates: () => req("/whatif/templates"),
  whatif: (id: string, selections: any[], name = "") => req(`/cases/${id}/whatif`, json("POST", { selections, name })),
  simulations: (id: string) => req(`/cases/${id}/simulations`),
  compare: (id: string, simulation_ids: string[]) => req(`/cases/${id}/simulations/compare`, json("POST", { simulation_ids })),
  review: (id: string, b: any) => req(`/cases/${id}/review`, json("POST", b)),
  audit: (id: string) => req(`/cases/${id}/audit`),
  runs: (id: string) => req(`/cases/${id}/investigations`),
  integrations: () => req("/integrations"),
  setIntegration: (name: string, enabled: boolean) => req(`/integrations/${name}`, json("PUT", { enabled })),
  integrationLogs: () => req("/integrations/logs"),
  verifyPayments: (id: string, name: string) => req(`/cases/${id}/integrations/${name}/verify-payments`, json("POST")),
  track: (id: string, name: string) => req(`/cases/${id}/integrations/${name}/track`, json("POST")),
  reportBlobUrl: async (id: string) => URL.createObjectURL(await (await raw(`/cases/${id}/report.pdf`)).blob()),
  downloadReport: (id: string) => download(`/cases/${id}/report.pdf`, `ResolveAI-${id}.pdf`),
  downloadExport: (id: string) => download(`/cases/${id}/export.json`, `ResolveAI-${id}-export.json`),
};
