"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { cn } from "@/lib/utils";
import { useAuth } from "@/providers/auth-provider";
import { useDocumentStats } from "@/hooks/use-machgrc";
import { useOrgId } from "@/hooks/use-org-id";
import {
  LayoutDashboard,
  Shield,
  ListChecks,
  FileText,
  FileStack,
  FileCheck,
  Bot,
  AlertTriangle,
  Plug,
  ClipboardCheck,
  Rocket,
  AlertCircle,
  Building2,
  GraduationCap,
  UserCheck,
  Activity,
  MessageSquare,
  Globe,
  BarChart3,
  Settings,
  Bell,
  History,
  GitBranch,
  Search,
  ShieldCheck,
  FolderInput,
  Link2,
  Gauge,
  FileOutput,
  ServerCog,
  Hexagon,
} from "lucide-react";

const ADMIN_ROLES = ["super_admin", "admin"];
const COMPLIANCE_ROLES = ["super_admin", "admin", "compliance_manager"];
const CONTRIBUTORS = ["super_admin", "admin", "compliance_manager", "control_owner"];
const EXECUTIVE_PLUS = ["super_admin", "admin", "compliance_manager", "executive", "auditor_internal"];
const INTERNAL = ["super_admin", "admin", "compliance_manager", "control_owner", "employee", "executive", "auditor_internal"];

interface NavItem {
  href: string;
  label: string;
  icon: React.ComponentType<{ className?: string }>;
  section: string;
  allowedRoles?: string[];
  badge?: "queue";
}

const navItems: NavItem[] = [
  // Mission control
  { href: "/dashboard", label: "Dashboard", icon: LayoutDashboard, section: "Mission Control" },
  { href: "/documents", label: "Documents", icon: FolderInput, section: "Mission Control", allowedRoles: INTERNAL },
  { href: "/mappings", label: "Mapping Queue", icon: Link2, section: "Mission Control", allowedRoles: COMPLIANCE_ROLES, badge: "queue" },
  { href: "/assessments", label: "Assessments", icon: Gauge, section: "Mission Control", allowedRoles: EXECUTIVE_PLUS },
  { href: "/deliverables", label: "SSP · POA&M · Scores", icon: FileOutput, section: "Mission Control", allowedRoles: EXECUTIVE_PLUS },
  // Programme
  { href: "/frameworks", label: "Frameworks", icon: Shield, section: "Programme", allowedRoles: EXECUTIVE_PLUS },
  { href: "/controls", label: "Controls", icon: ListChecks, section: "Programme", allowedRoles: EXECUTIVE_PLUS },
  { href: "/evidence", label: "Evidence", icon: FileCheck, section: "Programme", allowedRoles: CONTRIBUTORS },
  { href: "/policies", label: "Policies", icon: FileText, section: "Programme", allowedRoles: EXECUTIVE_PLUS },
  { href: "/gap-analysis", label: "Gap Analysis", icon: GitBranch, section: "Programme", allowedRoles: COMPLIANCE_ROLES },
  { href: "/risks", label: "Risk Register", icon: AlertTriangle, section: "Programme", allowedRoles: EXECUTIVE_PLUS },
  // Operations
  { href: "/incidents", label: "Incidents", icon: AlertCircle, section: "Operations", allowedRoles: COMPLIANCE_ROLES },
  { href: "/vendors", label: "Vendor Risk", icon: Building2, section: "Operations", allowedRoles: COMPLIANCE_ROLES },
  { href: "/monitoring", label: "Monitoring", icon: Activity, section: "Operations", allowedRoles: COMPLIANCE_ROLES },
  { href: "/prowler", label: "Security Scanner", icon: ShieldCheck, section: "Operations", allowedRoles: COMPLIANCE_ROLES },
  { href: "/training", label: "Training", icon: GraduationCap, section: "Operations" },
  { href: "/access-reviews", label: "Access Reviews", icon: UserCheck, section: "Operations", allowedRoles: COMPLIANCE_ROLES },
  // Trust & audit
  { href: "/audits", label: "Audits", icon: ClipboardCheck, section: "Trust & Audit", allowedRoles: COMPLIANCE_ROLES },
  { href: "/auditor-marketplace", label: "Auditor Market", icon: Search, section: "Trust & Audit", allowedRoles: COMPLIANCE_ROLES },
  { href: "/questionnaires", label: "Questionnaires", icon: MessageSquare, section: "Trust & Audit", allowedRoles: COMPLIANCE_ROLES },
  { href: "/trust-center", label: "Trust Center", icon: Globe, section: "Trust & Audit", allowedRoles: COMPLIANCE_ROLES },
  // Agents
  { href: "/agents", label: "AI Agents", icon: Bot, section: "Agents", allowedRoles: COMPLIANCE_ROLES },
  { href: "/onboarding", label: "Quick Start", icon: Rocket, section: "Agents", allowedRoles: COMPLIANCE_ROLES },
  // System
  { href: "/system-profile", label: "System Profile", icon: ServerCog, section: "System", allowedRoles: COMPLIANCE_ROLES },
  { href: "/integrations", label: "Integrations", icon: Plug, section: "System", allowedRoles: COMPLIANCE_ROLES },
  { href: "/control-templates", label: "Templates", icon: FileStack, section: "System", allowedRoles: COMPLIANCE_ROLES },
  { href: "/reports", label: "Reports", icon: BarChart3, section: "System", allowedRoles: EXECUTIVE_PLUS },
  { href: "/notifications", label: "Notifications", icon: Bell, section: "System" },
  { href: "/audit-log", label: "Audit Log", icon: History, section: "System", allowedRoles: ADMIN_ROLES },
  { href: "/settings", label: "Settings", icon: Settings, section: "System", allowedRoles: ADMIN_ROLES },
];

export function AppSidebar() {
  const pathname = usePathname();
  const { userInfo } = useAuth();
  const orgId = useOrgId();
  const { data: docStats } = useDocumentStats(orgId);
  const role = userInfo?.role;

  const items = navItems.filter((item) => !item.allowedRoles || (role ? item.allowedRoles.includes(role) : false));

  const sections: { name: string; items: NavItem[] }[] = [];
  for (const item of items) {
    const last = sections[sections.length - 1];
    if (!last || last.name !== item.section) sections.push({ name: item.section, items: [item] });
    else last.items.push(item);
  }

  const queue = docStats?.mappings.suggested ?? 0;

  return (
    <aside className="flex h-screen w-60 shrink-0 flex-col border-r bg-sidebar text-sidebar-foreground">
      <div className="flex h-14 items-center border-b px-4">
        <Link href="/dashboard" className="group flex items-center gap-2.5">
          <div className="glow-primary flex h-8 w-8 items-center justify-center rounded-lg bg-gradient-to-br from-primary to-info">
            <Hexagon className="h-4 w-4 text-primary-foreground" strokeWidth={2.5} />
          </div>
          <div className="leading-tight">
            <div className="text-[15px] font-semibold tracking-tight">
              Mach<span className="text-gradient">GRC</span>
            </div>
            <div className="font-mono text-[9px] uppercase tracking-[0.2em] text-muted-foreground">agentic grc</div>
          </div>
        </Link>
      </div>

      <nav className="flex-1 overflow-y-auto px-3 py-3">
        {sections.map((section) => (
          <div key={section.name} className="mb-4">
            <div className="mb-1 px-2 font-mono text-[10px] font-medium uppercase tracking-[0.16em] text-muted-foreground/70">
              {section.name}
            </div>
            <div className="space-y-0.5">
              {section.items.map((item) => {
                const active = pathname === item.href || pathname.startsWith(item.href + "/");
                return (
                  <Link
                    key={item.href}
                    href={item.href}
                    className={cn(
                      "group relative flex items-center gap-2.5 rounded-md px-2.5 py-1.5 text-[13px] transition-colors",
                      active
                        ? "bg-sidebar-accent font-medium text-sidebar-accent-foreground"
                        : "text-sidebar-foreground/65 hover:bg-sidebar-accent/50 hover:text-sidebar-foreground"
                    )}
                  >
                    {active && <span className="absolute inset-y-1.5 left-0 w-0.5 rounded-full bg-primary" />}
                    <item.icon className={cn("h-4 w-4 shrink-0", active ? "text-primary" : "text-muted-foreground group-hover:text-foreground")} />
                    <span className="truncate">{item.label}</span>
                    {item.badge === "queue" && queue > 0 && (
                      <span className="ml-auto rounded-full bg-primary/15 px-1.5 py-0.5 font-mono text-[10px] text-primary">
                        {queue > 99 ? "99+" : queue}
                      </span>
                    )}
                  </Link>
                );
              })}
            </div>
          </div>
        ))}
      </nav>

      <div className="border-t px-4 py-3">
        <div className="flex items-center gap-2 font-mono text-[10px] text-muted-foreground">
          <span className="live-dot h-1.5 w-1.5 rounded-full bg-success" />
          MachGRC v1.0
        </div>
      </div>
    </aside>
  );
}
