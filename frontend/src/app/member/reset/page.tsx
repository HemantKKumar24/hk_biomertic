import { redirect } from "next/navigation";

export default function MemberResetRedirectPage() {
  redirect("/reset-password");
}
