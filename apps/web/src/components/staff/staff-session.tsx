"use client";
// The staff sign-in both workspaces share (/ban-hang, /admin). The login (/login) keeps the token and the role until
// the token expires (lib/staff-token.ts). The role only decides which links are shown: the API checks every call.
import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { Logo } from "@/components/brand/Logo";
import { clearStaff, readStaff } from "@/lib/staff-token";

export type StaffSession = {
  /** null while the page has not read the stored session yet; "" when nobody is signed in. */
  token: string | null;
  role: string;
  signOut: () => void;
};

export function useStaffSession(): StaffSession {
  const [token, setToken] = useState<string | null>(null);
  const [role, setRole] = useState("");

  useEffect(() => {
    const staff = readStaff();
    setToken(staff?.token || "");
    setRole(staff?.role || "");
  }, []);

  const signOut = useCallback(() => {
    clearStaff();
    setToken("");
    setRole("");
  }, []);

  return { token, role, signOut };
}

/** What a signed-out person sees in a staff workspace: one card and the way to the login, back to ``next`` after. */
export function StaffGate({ title, text, next }: { title: string; text: string; next: string }) {
  return (
    <div className="sl-gate">
      <div className="sl-gate-card">
        <Logo height={40} className="text-brand" />
        <h1>{title}</h1>
        <p>{text}</p>
        <Link className="sl-btn" href={`/login?next=${encodeURIComponent(next)}`}>
          Đăng nhập
        </Link>
      </div>
    </div>
  );
}
