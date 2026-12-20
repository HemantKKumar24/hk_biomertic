import { redirect } from "next/navigation";
import { CLUB } from "@/lib/club";

export default function CoachesRedirectPage() {
  redirect(CLUB.mainSiteUrl);
}
