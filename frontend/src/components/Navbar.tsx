"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";
import { CalendarDays, Dumbbell, ExternalLink, Menu, Sparkles, UserCheck, Users, X } from "@/components/Icons";
import { CLUB } from "@/lib/club";

const LINKS = [
  { href: "/plans", label: "Plans", Icon: Sparkles },
  { href: "/classes", label: "Schedule", Icon: CalendarDays },
  { href: "/coaches", label: "Coaches", Icon: Users },
  { href: "/features", label: "Features", Icon: Dumbbell },
  { href: "/member", label: "Member Portal", Icon: UserCheck },
];

export function Navbar() {
  const pathname = usePathname();
  const [scrolled, setScrolled] = useState(false);
  const [open, setOpen] = useState(false);

  useEffect(() => {
    const onScroll = () => setScrolled(window.scrollY > 40);
    onScroll();
    window.addEventListener("scroll", onScroll, { passive: true });
    return () => window.removeEventListener("scroll", onScroll);
  }, []);

  useEffect(() => {
    setOpen(false);
  }, [pathname]);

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
          {LINKS.map((item) => {
            const active = pathname === item.href || (item.href !== "/" && pathname.startsWith(`${item.href}/`));
            const NavIcon = item.Icon;
            return (
              <Link
                key={item.href}
                className={`nav-link inline-icon-link${active ? " active-nav" : ""}`}
                href={item.href}
              >
                <NavIcon size={15} aria-hidden="true" />
                <span>{item.label}</span>
              </Link>
            );
          })}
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
