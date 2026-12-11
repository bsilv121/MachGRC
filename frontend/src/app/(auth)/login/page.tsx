"use client";

import { useEffect } from "react";
import { useRouter } from "next/navigation";
import { Hexagon } from "lucide-react";
import { useAuth } from "@/providers/auth-provider";
import { Button } from "@/components/ui/button";

export default function LoginPage() {
  const { authenticated, loading, login, devMode } = useAuth();
  const router = useRouter();

  useEffect(() => {
    if (!loading && authenticated) router.replace("/dashboard");
  }, [loading, authenticated, router]);

  return (
    <div className="bg-hero-glow bg-grid relative flex min-h-screen items-center justify-center overflow-hidden">
      <div className="glass w-full max-w-sm rounded-2xl border p-8 text-center shadow-2xl">
        <div className="glow-primary mx-auto mb-5 flex h-14 w-14 items-center justify-center rounded-2xl bg-gradient-to-br from-primary to-info">
          <Hexagon className="h-7 w-7 text-primary-foreground" strokeWidth={2.5} />
        </div>
        <h1 className="text-2xl font-semibold tracking-tight">
          Mach<span className="text-gradient">GRC</span>
        </h1>
        <p className="mt-2 text-sm text-muted-foreground">
          Import your evidence. Map it to HIPAA, PCI DSS, ISO 27001, SOC 2 and CMMC 2.0. Generate the SSP, POA&amp;M and score report.
        </p>
        <Button className="mt-6 w-full" onClick={login} disabled={devMode}>
          {devMode ? "Dev auth is active" : "Sign in with SSO"}
        </Button>
        <p className="mt-4 font-mono text-[10px] uppercase tracking-widest text-muted-foreground">secured by keycloak · oidc + pkce</p>
      </div>
    </div>
  );
}
