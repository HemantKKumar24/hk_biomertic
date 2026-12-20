import { redirect } from "next/navigation";

export default function DemoRedirectPage() {
  redirect("/request-account");
}
