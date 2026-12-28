import type { MetadataRoute } from "next";
import { CLUB } from "@/lib/club";

export default function manifest(): MetadataRoute.Manifest {
  return {
    name: CLUB.portalTitle,
    short_name: "TMF Portal",
    description: CLUB.subtitle,
    start_url: "/",
    scope: "/",
    display: "standalone",
    orientation: "portrait",
    background_color: "#08080a",
    theme_color: "#ef233c",
    categories: ["fitness", "health", "lifestyle"],
    icons: [
      {
        src: "/icons/icon-192.png",
        sizes: "192x192",
        type: "image/png",
        purpose: "any",
      },
      {
        src: "/icons/icon-512.png",
        sizes: "512x512",
        type: "image/png",
        purpose: "any",
      },
      {
        src: "/icons/icon-maskable-512.png",
        sizes: "512x512",
        type: "image/png",
        purpose: "maskable",
      },
    ],
    shortcuts: [
      {
        name: "Member Portal & QR Pass",
        short_name: "My QR Pass",
        url: "/user",
        icons: [{ src: "/icons/icon-192.png", sizes: "192x192", type: "image/png" }],
      },
      {
        name: "Entrance Scanner",
        short_name: "Scanner",
        url: "/scanner",
        icons: [{ src: "/icons/icon-192.png", sizes: "192x192", type: "image/png" }],
      },
    ],
  };
}
