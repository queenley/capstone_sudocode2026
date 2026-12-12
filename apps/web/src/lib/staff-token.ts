// The staff sign-in, kept in localStorage until the token's own expiry ("exp" of the JWT the identity service
// signs, 8 hours): a reload, a new tab or a link to /admin keeps the session; past "exp" it is gone. The role only
// decides which links are shown: the API checks every call.
const KEY = "staff-session";
// Sessions saved before this module kept the token per tab.
const OLD_TOKEN = "staff-token";
const OLD_ROLE = "staff-role";

export type StoredStaff = { token: string; role: string; exp: number };

/** The token's expiry in epoch milliseconds, or 0 when it cannot be read. */
export function tokenExpiry(token: string): number {
  const payload = token.split(".")[1];
  if (!payload) return 0;
  try {
    const json = atob(payload.replace(/-/g, "+").replace(/_/g, "/"));
    const exp = Number(JSON.parse(json).exp);
    return Number.isFinite(exp) ? exp * 1000 : 0;
  } catch {
    return 0;
  }
}

/** The stored session when it is still valid at ``now``, else null (and an expired one is removed). */
export function parseStaff(raw: string | null, now: number): StoredStaff | null {
  if (!raw) return null;
  try {
    const value = JSON.parse(raw) as StoredStaff;
    if (typeof value.token === "string" && value.token && value.exp > now) return value;
  } catch {
    // unreadable: treat as signed out
  }
  return null;
}

export function readStaff(): StoredStaff | null {
  const raw = localStorage.getItem(KEY);
  const value = parseStaff(raw, Date.now());
  if (raw && !value) localStorage.removeItem(KEY);
  if (value) return value;
  // This tab's session: one signed in before this change (moved over once), or a token with no expiry to read
  // (a role token, an offline fixture), which lasts as long as the tab, as every session did before.
  const old = sessionStorage.getItem(OLD_TOKEN);
  if (!old) return null;
  const role = sessionStorage.getItem(OLD_ROLE) || "";
  const exp = tokenExpiry(old);
  if (!exp) return { token: old, role, exp: Number.POSITIVE_INFINITY };
  if (exp > Date.now()) {
    saveStaff(old, role);
    return readStaff();
  }
  return null;
}

export function saveStaff(token: string, role: string): void {
  const exp = tokenExpiry(token);
  if (!exp) {
    sessionStorage.setItem(OLD_TOKEN, token);
    sessionStorage.setItem(OLD_ROLE, role);
    return;
  }
  localStorage.setItem(KEY, JSON.stringify({ token, role, exp }));
  sessionStorage.removeItem(OLD_TOKEN);
  sessionStorage.removeItem(OLD_ROLE);
}

export function clearStaff(): void {
  localStorage.removeItem(KEY);
  sessionStorage.removeItem(OLD_TOKEN);
  sessionStorage.removeItem(OLD_ROLE);
}

/** The token of the signed-in staff member, or "" when nobody is (or the session expired). */
export function staffToken(): string {
  return readStaff()?.token || "";
}
