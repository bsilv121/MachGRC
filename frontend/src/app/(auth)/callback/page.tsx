"use client";

import { useEffect } from "react";
import { useRouter } from "next/navigation";

export default function CallbackPage() {
  const router = useRouter();

  useEffect(() => {
    // The Keycloak JS adapter completes the code exchange on init; just continue to the app.
    router.replace("/dashboard");
  }, [router]);

  return (
    <div className="flex min-h-screen items-center justify-center">
      <p className="font-mono text-xs text-muted-foreground">completing sign-in…</p>
    </div>
  );
}
