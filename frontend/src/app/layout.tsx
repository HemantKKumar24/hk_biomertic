import type { Metadata, Viewport } from "next";
import Link from "next/link";
import { AuthProvider } from "@/components/AuthProvider";
import { CursorRipple } from "@/components/CursorRipple";
import { FooterGate } from "@/components/FooterGate";
import { ExternalLink, Mail, MapPin, Phone } from "@/components/Icons";
import { Navbar } from "@/components/Navbar";
import { PwaRegistrar } from "@/components/PwaRegistrar";
import { CLUB } from "@/lib/club";
import "./globals.css";

export const viewport: Viewport = {
  themeColor: "#ef233c",
  width: "device-width",
  initialScale: 1,
};

export const metadata: Metadata = {
  title: {
    default: CLUB.portalTitle,
    template: `%s | ${CLUB.name} Portal`,
  },
  description: CLUB.subtitle,
  applicationName: "TMF Portal",
  appleWebApp: {
    capable: true,
    statusBarStyle: "black-translucent",
    title: "TMF Portal",
  },
  icons: {
    icon: [
      { url: "/icons/icon-192.png", sizes: "192x192", type: "image/png" },
      { url: "/icons/icon-512.png", sizes: "512x512", type: "image/png" },
    ],
    apple: [{ url: "/icons/apple-touch-icon.png", sizes: "180x180", type: "image/png" }],
  },
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  const year = new Date().getFullYear();

  return (
    <html lang="en">
      <body>
        <AuthProvider>
          <CursorRipple />
          <PwaRegistrar />
          <Navbar />
          <main>{children}</main>
          <FooterGate>
          <footer className="club-footer">
          <div className="wrap footer-grid">
            <div>
              <div style={{ display: "flex", alignItems: "center", gap: ".65rem", marginBottom: ".45rem" }}>
                <img src="/images/tmf-logo.png" alt={CLUB.name} width={34} height={34} className="brand-logo" />
                <strong>{CLUB.name}</strong>
              </div>
              <p>{CLUB.tagline}</p>
              <address className="inline-icon-row">
                <MapPin size={15} aria-hidden="true" />
                <span>{CLUB.address}</span>
              </address>
              <p style={{ fontSize: ".88rem", marginTop: ".5rem" }}>
                {CLUB.hours.weekdays}
                <br />
                {CLUB.hours.sunday}
              </p>
            </div>
            <nav aria-label="Footer">
              <Link href="/login">Portal Sign In</Link>
              <Link href="/request-account">Request Account</Link>
              <Link href="/user">Member Portal</Link>
              <Link href="/scanner">Entrance Scanner</Link>
              <a className="inline-icon-row" href={CLUB.mainSiteUrl} target="_blank" rel="noreferrer">
                <span>teammusclefitness.com</span>
                <ExternalLink size={14} aria-hidden="true" />
              </a>
            </nav>
            <section className="footer-help">
              <strong>Visit &amp; Contact</strong>
              <p>Walk-ins welcome during working hours.</p>
              <a className="inline-icon-row" href={`mailto:${CLUB.email}`}>
                <Mail size={14} aria-hidden="true" />
                <span>{CLUB.email}</span>
              </a>
              <a className="inline-icon-row" href={CLUB.phoneHref}>
                <Phone size={14} aria-hidden="true" />
                <span>{CLUB.phoneDisplay}</span>
              </a>
              <a className="inline-icon-row" href={CLUB.mapsUrl} target="_blank" rel="noreferrer">
                <MapPin size={14} aria-hidden="true" />
                <span>Google Maps</span>
                <ExternalLink size={13} aria-hidden="true" />
              </a>
              <a className="inline-icon-row" href={CLUB.instagramUrl} target="_blank" rel="noreferrer">
                <span>Instagram</span>
                <ExternalLink size={13} aria-hidden="true" />
              </a>
            </section>
            <nav className="footer-legal" aria-label="Club policies">
              <Link href="/privacy">Privacy Policy</Link>
              <Link href="/terms">Terms &amp; Conditions</Link>
            </nav>
            <p className="copyright">&copy; {year} {CLUB.name} GYM. All rights reserved.</p>
          </div>
        </footer>
          </FooterGate>
        </AuthProvider>
      </body>
    </html>
  );
}
