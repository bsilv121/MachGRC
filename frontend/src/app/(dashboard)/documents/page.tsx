import { redirect } from "next/navigation";

// The standalone Documents page was folded into Policies (policy/procedure files)
// and Evidence (evidence/other files). Keep old links and bookmarks working.
export default function DocumentsRedirect() {
  redirect("/policies?tab=documents");
}
