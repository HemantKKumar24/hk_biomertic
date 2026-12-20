"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { routeForRole, TokenLifecycleState, useAuth } from "@/components/AuthProvider";
import {
  ExternalLink,
  LogIn,
  LogOut,
  Menu,
  QrCode,
  ShieldCheck,
  UserCheck,
  X,
} from "@/components/Icons";
import { CLUB } from "@/lib/club";

const SIGN_IN_ACTIVITY_ROUTES = ["/login", "/forgot-password", "/reset-password", "/set-password"];

function tokenStatusBadge(state: TokenLifecycleState): { label: string; tone: "active" | "warn" | "neutral" } | null {
  if (state === "token_created") return { label: "Session Active", tone: "active" };
  if (state === "token_exchanged") return { label: "Token Exchanged", tone: "active" };
  if (state === "token_expired") return { label: "Session Expired", tone: "warn" };
  if (state === "logged_out") return { label: "Logged Out", tone: "neutral" };
  return null;
}

export function Navbar() {
  const pathname = usePathname();
  const router = useRouter();
  const { user, loading, tokenState, logout } = useAuth();
  const [scrolled, setScrolled] = useState(false);
  const [open, setOpen] = useState(false);
  const [loggingOut, setLoggingOut] = useState(false);

  useEffect(() => {
    const onScroll = () => setScrolled(window.scrollY > 40);
    onScroll();
    window.addEventListener("scroll", onScroll, { passive: true });
    return () => window.removeEventListener("scroll", onScroll);
  }, []);

  useEffect(() => {
    setOpen(false);
  }, [pathname]);

  const onSignInActivityPage = SIGN_IN_ACTIVITY_ROUTES.some(
    (route) => pathname === route || pathname.startsWith(`${route}/`)
  );
  const statusBadge = tokenStatusBadge(tokenState);
  const portalHref = user ? routeForRole(user.role) : "/login";

  async function handleLogoutClick() {
    setLoggingOut(true);
    try {
      await logout();
      router.replace("/login");
    } finally {
      setLoggingOut(false);
    }
  }

  if (pathname === "/user" || pathname.startsWith("/user/")) {
    return null;
  }

  return (
    <header className={`site-header${scrolled ? " scrolled" : ""}`}>
      <div className="wrap nav">
        <Link className="brand" href="/">
          <img
            src="/images/tmf-logo.png"
            alt={CLUB.name}
            width={40}
            height={40}
            className="brand-logo"
          />
          <div>
            <strong>{CLUB.name}</strong>
            <small className="brand-sub">{CLUB.portalSubdomain}</small>
          </div>
        </Link>
        <button
          type="button"
          className="menu-toggle"
          aria-expanded={open}
          aria-controls="primary-nav"
          onClick={() => setOpen((prev) => !prev)}
        >
          {open ? <X size={18} /> : <Menu size={18} />}
          <span>{open ? "Close" : "Menu"}</span>
        </button>
        <nav id="primary-nav" className={`nav-actions${open ? " open" : ""}`} aria-label="Primary">
          <Link
            className={`nav-link inline-icon-link${pathname === "/scanner" ? " active-nav" : ""}`}
            href="/scanner"
          >
            <QrCode size={15} aria-hidden="true" />
            <span>Scanner</span>
          </Link>
          {user ? (
            <Link
              className={`nav-link inline-icon-link${pathname.startsWith(portalHref) ? " active-nav" : ""}`}
              href={portalHref}
              title={`Signed in as ${user.email} (${user.role})`}
            >
              <ShieldCheck size={15} aria-hidden="true" />
              <span>{user.role === "SUPER_ADMIN" ? "Super Admin" : user.role === "ADMIN" ? "Admin" : "Portal"}</span>
            </Link>
          ) : null}
          {statusBadge ? (
            <span
              className={`badge ${statusBadge.tone === "active" ? "ok-badge" : statusBadge.tone === "warn" ? "expired" : ""}`}
              title={
                user
                  ? `Session active for ${user.email} (expires ${new Date(user.session_expires_at).toLocaleTimeString()})`
                  : statusBadge.label
              }
            >
              {statusBadge.label}
            </span>
          ) : null}
          {user ? (
            <button
              type="button"
              className="nav-link inline-icon-link"
              disabled={loggingOut}
              onClick={handleLogoutClick}
              aria-label="Logout"
              style={{ background: "transparent", color: "inherit", cursor: "pointer" }}
            >
              <LogOut size={15} aria-hidden="true" />
              <span>{loggingOut ? "Logging out…" : "Logout"}</span>
            </button>
          ) : onSignInActivityPage ? (
            <Link
              className={`nav-link inline-icon-link${pathname === "/request-account" ? " active-nav" : ""}`}
              href="/request-account"
            >
              <UserCheck size={15} aria-hidden="true" />
              <span>{loading ? "…" : "Register"}</span>
            </Link>
          ) : (
            <Link
              className={`nav-link inline-icon-link${pathname === "/login" ? " active-nav" : ""}`}
              href="/login"
            >
              <LogIn size={15} aria-hidden="true" />
              <span>Login</span>
            </Link>
          )}
          <a
            className="nav-link inline-icon-link"
            href={CLUB.mainSiteUrl}
            target="_blank"
            rel="noreferrer"
            title="Visit teammusclefitness.com"
          >
            <span>Main Site</span>
            <ExternalLink size={14} aria-hidden="true" />
          </a>
        </nav>
      </div>
    </header>
  );
}
