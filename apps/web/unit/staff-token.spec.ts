import { test, expect } from "@playwright/test";
import { parseStaff, tokenExpiry } from "../src/lib/staff-token";

// A JWT the way the identity service signs one: only the payload matters here, the API checks the signature.
function jwt(payload: object): string {
  const part = Buffer.from(JSON.stringify(payload)).toString("base64url");
  return `eyJhbGciOiJIUzI1NiJ9.${part}.signature`;
}

test("the expiry is read from the token's exp, in milliseconds", () => {
  expect(tokenExpiry(jwt({ sub: "1", role: "admin", exp: 1_800_000_000 }))).toBe(1_800_000_000_000);
  expect(tokenExpiry("not-a-jwt")).toBe(0);
  expect(tokenExpiry("a.%%%.c")).toBe(0);
  expect(tokenExpiry(jwt({ sub: "1" }))).toBe(0);
});

test("a stored session counts until its expiry, then not", () => {
  const raw = JSON.stringify({ token: "t", role: "admin", exp: 2_000 });
  expect(parseStaff(raw, 1_999)).toEqual({ token: "t", role: "admin", exp: 2_000 });
  expect(parseStaff(raw, 2_000)).toBeNull();
  expect(parseStaff(null, 0)).toBeNull();
  expect(parseStaff("{broken", 0)).toBeNull();
  expect(parseStaff(JSON.stringify({ token: "", role: "admin", exp: 9_999 }), 0)).toBeNull();
});
