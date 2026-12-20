import { redirect } from "next/navigation";

export default function MemberAccessRedirectPage() {
  redirect("/admin");
}
