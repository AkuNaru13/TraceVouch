export const key = () => sessionStorage.getItem("apiKey") || "";
// Earlier builds used email addresses in guide preference keys.
for (const name of Object.keys(sessionStorage)) {
  if (name.startsWith("guide:") && name.includes("@"))
    sessionStorage.removeItem(name);
}
export function forget() {
  sessionStorage.removeItem("tracevouch.guide");
  sessionStorage.removeItem("jwt");
  sessionStorage.removeItem("apiKey");
}
export class ApiError extends Error {
  readonly status: number;

  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

export async function api(path: string, method = "GET", body?: unknown) {
  const token = sessionStorage.getItem("jwt");
  if (!token) throw Error("Login required");
  const r = await fetch("/api" + path, {
    method,
    headers: {
      "X-API-KEY": key(),
      Authorization: "Bearer " + token,
      ...(body ? { "Content-Type": "application/json" } : {}),
    },
    body: body ? JSON.stringify(body) : undefined,
    redirect: "error",
  });
  if (r.status === 401) {
    forget();
    location.replace("/login");
    throw Error("Session expired");
  }
  if (!r.ok) throw new ApiError(r.status, (await r.json()).detail || "API request failed");
  if (r.status !== 204) return r.json();
}
