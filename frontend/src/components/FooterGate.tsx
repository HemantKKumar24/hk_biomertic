"use client";

import { usePathname } from "next/navigation";
import { ReactNode } from "react";

export function FooterGate({ children }: { children: ReactNode }) {
  const pathname = usePathname();
  if (pathname === "/user" || pathname.startsWith("/user/")) {
    return null;
  }
  return <>{children}</>;
}
