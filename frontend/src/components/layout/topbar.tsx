"use client";

import { usePathname } from "next/navigation";
import { LogOut, Moon, Sun, Building2, Cpu } from "lucide-react";
import { useTheme } from "next-themes";
import { useAuth } from "@/providers/auth-provider";
import { Button } from "@/components/ui/button";
import { useDocumentStats } from "@/hooks/use-machgrc";
import { useOrgId } from "@/hooks/use-org-id";

const ROLE_LABEL: Record<string, string> = {
  super_admin: "Platform admin",
  admin: "Admin",
  compliance_manager: "Compliance manager",
  control_owner: "Control owner",
  employee: "Employee",
  executive: "Executive",
  auditor_internal: "Internal auditor",
  auditor_external: "External auditor",
};

function Breadcrumb() {
  const pathname = usePathname();
  const parts = pathname.split("/").filter(Boolean);
  return (
    <div className="flex items-center gap-1.5 font-mono text-xs text-muted-foreground">
      <span className="text-primary">~</span>
      {parts.map((p, i) => (
        <span key={i} className="flex items-center gap-1.5">
          <span>/</span>
          <span className={i === parts.length - 1 ? "text-foreground" : ""}>
            {/^[0-9a-f-]{20,}$/i.test(p) ? p.slice(0, 8) : p.replace(/-/g, " ")}
          </span>
        </span>
      ))}
    </div>
  );
}

export function Topbar() {
  const { userInfo, logout, devMode } = useAuth();
  const { theme, setTheme } = useTheme();
  const orgId = useOrgId();
  const { data: stats } = useDocumentStats(orgId);
  const active = (stats?.by_status?.processing ?? 0) + (stats?.by_status?.uploaded ?? 0);

  return (
    <header className="glass sticky top-0 z-20 flex h-14 items-center justify-between gap-4 whitespace-nowrap border-b px-6">
      <Breadcrumb />
      <div className="flex items-center gap-3">
        {devMode && (
          <span className="rounded-md border border-warning/30 bg-warning/10 px-2 py-1 font-mono text-[10px] uppercase tracking-wider text-warning">
            dev auth
          </span>
        )}
        <div
          className="flex items-center gap-2 rounded-md border bg-card/60 px-2.5 py-1 font-mono text-[11px]"
          title="Document analysis agent"
        >
          <Cpu className="h-3.5 w-3.5 text-muted-foreground" />
          {active > 0 ? (
            <>
              <span className="live-dot h-1.5 w-1.5 rounded-full bg-info" />
              <span className="text-info">analyzing {active}</span>
            </>
          ) : (
            <>
              <span className="h-1.5 w-1.5 rounded-full bg-success" />
              <span className="text-muted-foreground">agent idle</span>
            </>
          )}
        </div>
        {userInfo?.org_name && (
          <div className="hidden items-center gap-1.5 text-xs text-muted-foreground md:flex">
            <Building2 className="h-3.5 w-3.5" />
            {userInfo.org_name}
          </div>
        )}
        <Button
          variant="ghost"
          size="icon"
          aria-label="Toggle theme"
          onClick={() => setTheme(theme === "dark" ? "light" : "dark")}
        >
          <Sun className="h-4 w-4 hidden dark:block" />
          <Moon className="h-4 w-4 dark:hidden" />
        </Button>
        {userInfo && (
          <div className="flex items-center gap-2.5 border-l pl-3">
            <div className="flex h-7 w-7 items-center justify-center rounded-full bg-gradient-to-br from-primary to-info text-[11px] font-semibold text-primary-foreground">
              {(userInfo.name || userInfo.email).slice(0, 1).toUpperCase()}
            </div>
            <div className="hidden leading-tight sm:block">
              <div className="text-xs font-medium">{userInfo.name || userInfo.email}</div>
              <div className="text-[10px] text-muted-foreground">{ROLE_LABEL[userInfo.role] ?? userInfo.role}</div>
            </div>
            {!devMode && (
              <Button variant="ghost" size="icon" aria-label="Sign out" onClick={logout}>
                <LogOut className="h-4 w-4" />
              </Button>
            )}
          </div>
        )}
      </div>
    </header>
  );
}
