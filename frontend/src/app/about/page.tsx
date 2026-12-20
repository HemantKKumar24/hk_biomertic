import { redirect } from "next/navigation";
import { CLUB } from "@/lib/club";

export default function AboutRedirectPage() {
  redirect(CLUB.mainSiteUrl);
}
