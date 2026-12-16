import { redirect } from "next/navigation";

// The page was renamed from "Deliverables" to "Results". Keep old links and bookmarks working.
export default async function DeliverablesRedirect({
  searchParams,
}: {
  searchParams: Promise<Record<string, string | string[] | undefined>>;
}) {
  const sp = await searchParams;
  const qs = new URLSearchParams();
  for (const [key, value] of Object.entries(sp)) {
    if (typeof value === "string") qs.set(key, value);
  }
  const query = qs.toString();
  redirect(query ? `/results?${query}` : "/results");
}