"use client";

import { useState } from "react";
import Link from "next/link";
import { CheckCircle2, Loader2, Plus, Save, Trash2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input, Label, Select, Textarea } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import { PageHeader } from "@/components/console/page-header";
import { Callout, Eyebrow, errorMessage, useCanWrite } from "@/components/assessments/shared";
import { useSaveSystemProfile, useSystemProfile } from "@/hooks/use-machgrc";
import { useOrgId } from "@/hooks/use-org-id";
import { ApiError } from "@/lib/api";
import type { SystemProfile } from "@/lib/machgrc-types";

type RoleRow = { role?: string; name?: string; responsibilities?: string };
type InterconnectionRow = { name?: string; type?: string; description?: string };
type TextKey = Exclude<keyof SystemProfile, "roles" | "interconnections">;

const OPERATING_STATUSES = ["Operational", "Under development", "Major modification"];

function Section({ title, hint, children }: { title: string; hint?: string; children: React.ReactNode }) {
  return (
    <section className="rounded-xl border bg-card/70 p-5">
      <Eyebrow>{title}</Eyebrow>
      {hint && <p className="mt-1 text-xs text-muted-foreground">{hint}</p>}
      <div className="mt-4 grid gap-4 md:grid-cols-2">{children}</div>
    </section>
  );
}

function Field({ label, htmlFor, wide, children }: { label: string; htmlFor: string; wide?: boolean; children: React.ReactNode }) {
  return (
    <div className={wide ? "md:col-span-2" : undefined}>
      <Label htmlFor={htmlFor}>{label}</Label>
      {children}
    </div>
  );
}

function ProfileForm({ initial, orgId, canWrite }: { initial: SystemProfile; orgId: string; canWrite: boolean }) {
  const save = useSaveSystemProfile(orgId);
  const [form, setForm] = useState<SystemProfile>(initial);
  const [saved, setSaved] = useState(false);

  const set = (key: TextKey, value: string) => {
    setSaved(false);
    setForm((f) => ({ ...f, [key]: value }));
  };
  const text = (key: TextKey) => form[key] ?? "";

  const roles: RoleRow[] = form.roles ?? [];
  const interconnections: InterconnectionRow[] = form.interconnections ?? [];

  const patchRole = (i: number, patch: RoleRow) => {
    setSaved(false);
    setForm((f) => ({ ...f, roles: (f.roles ?? []).map((r, idx) => (idx === i ? { ...r, ...patch } : r)) }));
  };
  const patchConn = (i: number, patch: InterconnectionRow) => {
    setSaved(false);
    setForm((f) => ({ ...f, interconnections: (f.interconnections ?? []).map((r, idx) => (idx === i ? { ...r, ...patch } : r)) }));
  };

  const statusOptions =
    form.operating_status && !OPERATING_STATUSES.includes(form.operating_status)
      ? [...OPERATING_STATUSES, form.operating_status]
      : OPERATING_STATUSES;

  const submit = (e: React.FormEvent) => {
    e.preventDefault();
    setSaved(false);
    const payload: SystemProfile = {
      ...form,
      roles: roles.filter((r) => r.role?.trim() || r.name?.trim() || r.responsibilities?.trim()),
      interconnections: interconnections.filter((r) => r.name?.trim() || r.type?.trim() || r.description?.trim()),
    };
    save.mutate(payload, { onSuccess: () => setSaved(true) });
  };

  return (
    <form onSubmit={submit} className="space-y-5">
      <fieldset disabled={!canWrite || save.isPending} className="m-0 min-w-0 space-y-5 border-0 p-0">
        <Section title="system identification">
          <Field label="System name" htmlFor="sp-name">
            <Input id="sp-name" value={text("system_name")} onChange={(e) => set("system_name", e.target.value)} />
          </Field>
          <Field label="Abbreviation" htmlFor="sp-abbr">
            <Input id="sp-abbr" value={text("system_abbreviation")} onChange={(e) => set("system_abbreviation", e.target.value)} />
          </Field>
          <Field label="System description" htmlFor="sp-desc" wide>
            <Textarea id="sp-desc" value={text("system_description")} onChange={(e) => set("system_description", e.target.value)} />
          </Field>
          <Field label="Operating status" htmlFor="sp-status">
            <Select id="sp-status" value={text("operating_status")} onChange={(e) => set("operating_status", e.target.value)}>
              <option value="">Not specified</option>
              {statusOptions.map((s) => (
                <option key={s} value={s}>
                  {s}
                </option>
              ))}
            </Select>
          </Field>
          <Field label="Categorization" htmlFor="sp-cat">
            <Input
              id="sp-cat"
              placeholder="e.g. Moderate (FIPS 199)"
              value={text("categorization")}
              onChange={(e) => set("categorization", e.target.value)}
            />
          </Field>
          <Field label="Information types (CUI / FCI / ePHI / CHD)" htmlFor="sp-types" wide>
            <Textarea
              id="sp-types"
              placeholder="e.g. CUI (Controlled Technical Information), FCI, ePHI"
              value={text("data_types")}
              onChange={(e) => set("data_types", e.target.value)}
              className="min-h-[60px]"
            />
          </Field>
        </Section>

        <Section title="responsible parties & identifiers">
          <Field label="System owner" htmlFor="sp-owner">
            <Input id="sp-owner" value={text("system_owner")} onChange={(e) => set("system_owner", e.target.value)} />
          </Field>
          <Field label="Security officer" htmlFor="sp-so">
            <Input id="sp-so" value={text("security_officer")} onChange={(e) => set("security_officer", e.target.value)} />
          </Field>
          <Field label="Authorizing official" htmlFor="sp-ao">
            <Input id="sp-ao" value={text("authorizing_official")} onChange={(e) => set("authorizing_official", e.target.value)} />
          </Field>
          <div className="grid grid-cols-2 gap-4">
            <Field label="CAGE code" htmlFor="sp-cage">
              <Input id="sp-cage" className="font-mono" value={text("cage_code")} onChange={(e) => set("cage_code", e.target.value)} />
            </Field>
            <Field label="UEI" htmlFor="sp-uei">
              <Input id="sp-uei" className="font-mono" value={text("duns_uei")} onChange={(e) => set("duns_uei", e.target.value)} />
            </Field>
          </div>
        </Section>

        <Section title="boundary & environment">
          <Field label="Authorization boundary" htmlFor="sp-boundary" wide>
            <Textarea id="sp-boundary" value={text("boundary_description")} onChange={(e) => set("boundary_description", e.target.value)} />
          </Field>
          <Field label="Environment description" htmlFor="sp-env" wide>
            <Textarea id="sp-env" value={text("environment_description")} onChange={(e) => set("environment_description", e.target.value)} />
          </Field>
          <Field label="Network architecture" htmlFor="sp-net" wide>
            <Textarea id="sp-net" value={text("network_architecture")} onChange={(e) => set("network_architecture", e.target.value)} />
          </Field>
        </Section>

        <section className="rounded-xl border bg-card/70 p-5">
          <div className="flex items-center justify-between">
            <Eyebrow>roles ({roles.length})</Eyebrow>
            <Button
              type="button"
              size="sm"
              variant="outline"
              onClick={() => {
                setSaved(false);
                setForm((f) => ({ ...f, roles: [...(f.roles ?? []), { role: "", name: "", responsibilities: "" }] }));
              }}
            >
              <Plus /> Add role
            </Button>
          </div>
          {roles.length === 0 ? (
            <p className="mt-3 text-sm text-muted-foreground">No roles listed. Add system roles such as administrators, users or ISSO.</p>
          ) : (
            <ul className="mt-3 space-y-2">
              {roles.map((r, i) => (
                <li key={i} className="grid gap-2 md:grid-cols-[180px_200px_1fr_auto]">
                  <Input aria-label={`Role ${i + 1} title`} placeholder="Role" value={r.role ?? ""} onChange={(e) => patchRole(i, { role: e.target.value })} />
                  <Input aria-label={`Role ${i + 1} name`} placeholder="Name" value={r.name ?? ""} onChange={(e) => patchRole(i, { name: e.target.value })} />
                  <Input
                    aria-label={`Role ${i + 1} responsibilities`}
                    placeholder="Responsibilities"
                    value={r.responsibilities ?? ""}
                    onChange={(e) => patchRole(i, { responsibilities: e.target.value })}
                  />
                  <Button
                    type="button"
                    variant="ghost"
                    size="icon"
                    aria-label={`Remove role ${i + 1}`}
                    onClick={() => {
                      setSaved(false);
                      setForm((f) => ({ ...f, roles: (f.roles ?? []).filter((_, idx) => idx !== i) }));
                    }}
                  >
                    <Trash2 className="text-danger" />
                  </Button>
                </li>
              ))}
            </ul>
          )}
        </section>

        <section className="rounded-xl border bg-card/70 p-5">
          <div className="flex items-center justify-between">
            <Eyebrow>interconnections ({interconnections.length})</Eyebrow>
            <Button
              type="button"
              size="sm"
              variant="outline"
              onClick={() => {
                setSaved(false);
                setForm((f) => ({ ...f, interconnections: [...(f.interconnections ?? []), { name: "", type: "", description: "" }] }));
              }}
            >
              <Plus /> Add interconnection
            </Button>
          </div>
          {interconnections.length === 0 ? (
            <p className="mt-3 text-sm text-muted-foreground">No interconnections listed. Add connections to external systems or services.</p>
          ) : (
            <ul className="mt-3 space-y-2">
              {interconnections.map((r, i) => (
                <li key={i} className="grid gap-2 md:grid-cols-[200px_160px_1fr_auto]">
                  <Input aria-label={`Interconnection ${i + 1} name`} placeholder="Name" value={r.name ?? ""} onChange={(e) => patchConn(i, { name: e.target.value })} />
                  <Input aria-label={`Interconnection ${i + 1} type`} placeholder="Type (e.g. API, VPN)" value={r.type ?? ""} onChange={(e) => patchConn(i, { type: e.target.value })} />
                  <Input
                    aria-label={`Interconnection ${i + 1} description`}
                    placeholder="Description"
                    value={r.description ?? ""}
                    onChange={(e) => patchConn(i, { description: e.target.value })}
                  />
                  <Button
                    type="button"
                    variant="ghost"
                    size="icon"
                    aria-label={`Remove interconnection ${i + 1}`}
                    onClick={() => {
                      setSaved(false);
                      setForm((f) => ({ ...f, interconnections: (f.interconnections ?? []).filter((_, idx) => idx !== i) }));
                    }}
                  >
                    <Trash2 className="text-danger" />
                  </Button>
                </li>
              ))}
            </ul>
          )}
        </section>
      </fieldset>

      <div className="sticky bottom-4 z-10 flex flex-wrap items-center gap-3 rounded-xl border bg-card/90 p-3 backdrop-blur">
        <Button type="submit" disabled={!canWrite || save.isPending}>
          {save.isPending ? <Loader2 className="animate-spin" /> : <Save />} Save system profile
        </Button>
        {saved && !save.error && (
          <span className="inline-flex items-center gap-1.5 font-mono text-xs text-success" role="status">
            <CheckCircle2 className="h-3.5 w-3.5" /> Saved
          </span>
        )}
        {save.error && (
          <span className="text-xs text-danger" role="alert">
            Save failed: {errorMessage(save.error)}
          </span>
        )}
        {!canWrite && <span className="text-xs text-muted-foreground">Read-only: your role cannot edit the system profile.</span>}
      </div>
    </form>
  );
}

export default function SystemProfilePage() {
  const orgId = useOrgId();
  const canWrite = useCanWrite();
  const profile = useSystemProfile(orgId);

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="ssp inputs"
        title="System profile"
        description="Describes the system being assessed. These details are printed in the System Security Plan."
      />

      <Callout tone="info" title="Used by the SSP">
        Everything on this page appears in the generated System Security Plan: identification, boundary, environment, roles and
        interconnections. Per-requirement implementation statements are entered in each{" "}
        <Link href="/assessments" className="text-primary hover:underline">
          assessment
        </Link>
        .
      </Callout>

      {profile.isLoading || !orgId ? (
        <div className="space-y-4">
          <Skeleton className="h-64 w-full rounded-xl" />
          <Skeleton className="h-48 w-full rounded-xl" />
        </div>
      ) : profile.error && !(profile.error instanceof ApiError && profile.error.status === 404) ? (
        <Callout tone="danger" title="Could not load the system profile">
          {errorMessage(profile.error)}
        </Callout>
      ) : (
        <ProfileForm initial={profile.data ?? {}} orgId={orgId} canWrite={canWrite} />
      )}
    </div>
  );
}
