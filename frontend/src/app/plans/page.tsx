import { redirect } from "next/navigation";
import { CLUB } from "@/lib/club";

export default function PlansRedirectPage() {
  redirect(CLUB.mainSiteUrl);
}
