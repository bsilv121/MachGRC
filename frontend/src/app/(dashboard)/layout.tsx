"use client";

import { useEffect } from "react";
import { Hexagon, ShieldAlert } from "lucide-react";
import { AppSidebar } from "@/components/layout/app-sidebar";
import { Topbar } from "@/components/layout/topbar";
import { Button } from "@/components/ui/button";
import { useAuth } from "@/providers/auth-provider";

function Splash({ children }: { children?: React.ReactNode }) {
  return (
    <div className="bg-hero-glow flex min-h-screen flex-col items-center justify-center gap-4">
      <div className="glow-primary flex h-12 w-12 items-center justify-center rounded-xl bg-gradient-to-br from-primary to-info">
        <Hexagon className="h-6 w-6 text-primary-foreground" strokeWidth={2.5} />
      </div>
      {children}
    </div>
  );
}

export default function DashboardLayout({ children }: { children: React.ReactNode }) {
  const { authenticated, loading, error, userInfo, login, logout, devMode } = useAuth();

  useEffect(() => {
    if (!loading && !authenticated && !error && !devMode) login();
  }, [loading, authenticated, error, devMode, login]);

  if (loading) {
    return (
      <Splash>
        <div className="font-mono text-xs text-muted-foreground">initializing session…</div>
      </Splash>
    );
  }

  if (error || (authenticated && !userInfo)) {
    return (
      <Splash>
        <div className="max-w-md text-center">
          <ShieldAlert className="mx-auto mb-3 h-8 w-8 text-warning" />
          <h1 className="text-lg font-semibold">We couldn&apos;t open your workspace</h1>
          <p className="mt-2 text-sm text-muted-foreground">{error ?? "Your profile could not be loaded."}</p>
          <div className="mt-5 flex justify-center gap-2">
            <Button variant="outline" onClick={() => window.location.reload()}>
              Retry
            </Button>
            {!devMode && <Button onClick={logout}>Sign out</Button>}
          </div>
        </div>
      </Splash>
    );
  }

  if (!authenticated) {
    return (
      <Splash>
        <div className="font-mono text-xs text-muted-foreground">redirecting to sign-in…</div>
      </Splash>
    );
  }

  return (
    <div className="flex h-screen overflow-hidden">
      <AppSidebar />
      <div className="flex min-w-0 flex-1 flex-col overflow-hidden">
        <Topbar />
        <main className="bg-hero-glow flex-1 overflow-y-auto p-6">
          <div className="mx-auto max-w-[1400px] space-y-6">{children}</div>
        </main>
      </div>
    </div>
  );
}
