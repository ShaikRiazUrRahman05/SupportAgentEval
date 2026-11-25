// Thin client for the FastAPI backend. The session lives in an httpOnly cookie, so no tokens in JS.
export class ApiError extends Error {
  constructor(status, message) {
    super(message);
    this.status = status;
  }
}

async function request(method, path, body) {
  let res;
  try {
    res = await fetch(`/api${path}`, {
      method,
      credentials: "same-origin",
      headers: body !== undefined ? { "Content-Type": "application/json" } : {},
      body: body !== undefined ? JSON.stringify(body) : undefined,
    });
  } catch {
    throw new ApiError(0, "Couldn't reach the server. Check your connection and try again.");
  }
  if (res.status === 204) return null;
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    const detail = Array.isArray(data.detail)
      ? data.detail.map((d) => d.msg).join(" ")
      : data.detail || `Something went wrong (${res.status}).`;
    throw new ApiError(res.status, detail);
  }
  return data;
}

export const api = {
  me: () => request("GET", "/auth/me"),
  login: (email, password) => request("POST", "/auth/login", { email, password }),
  signup: (name, email, password) => request("POST", "/auth/signup", { name, email, password }),
  demo: () => request("POST", "/auth/demo", {}),
  logout: () => request("POST", "/auth/logout", {}),
  tickets: (params = {}) => {
    const qs = new URLSearchParams(Object.entries(params).filter(([, v]) => v)).toString();
    return request("GET", `/tickets${qs ? `?${qs}` : ""}`);
  },
  ticket: (id) => request("GET", `/tickets/${id}`),
  createTicket: (text) => request("POST", "/tickets", { text }),
  addSamples: () => request("POST", "/tickets/samples", {}),
  act: (id, kind, extra = {}) => request("POST", `/tickets/${id}/actions`, { kind, ...extra }),
  stats: () => request("GET", "/stats"),
};
