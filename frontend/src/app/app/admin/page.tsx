"use client";

import * as Tabs from "@radix-ui/react-tabs";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Badge, Button, Card, ErrorState, InlineError, Loading, Notice, PageHeader, Select, Stat, cx } from "@/components/ui";
import { get, patch, post } from "@/lib/api";
import { hasRole, useSession } from "@/lib/auth";
import { useI18n } from "@/lib/i18n";

type Overview = { users: number; demo_users: number; assessments: number; workflows: number; failed_workflows: number; llm_calls_today: number; llm_cost_total_usd: number; providers: Record<string, string> };
type AdminUser = { id: string; email: string; name: string; is_active: boolean; is_demo: boolean; roles: string[]; created_at: string; last_login_at: string | null };
type Provider = { name: string; status: string; models: Record<string, string>; last_test_at: string | null; last_test_ok: boolean | null; last_test_message: string | null };
type Usage = { days: number; items: { provider: string; model: string; task: string; calls: number; tokens_in: number; tokens_out: number; cost_usd: number; avg_latency_ms: number; failures: number }[] };
type Workflow = { id: string; kind: string; status: string; error: string | null; steps: { node: string; status: string; ms: number }[]; tokens_in: number; tokens_out: number; cost_usd: number; created_at: string };
type Audit = { id: string; at: string; actor: string | null; action: string; target_type: string | null; target_id: string | null; details: Record<string, unknown> };
type Evaluation = { id: string; suite: string; provider: string; model: string | null; metrics: Record<string, number>; sample_size: number; created_at: string; notes?: string | null };

function Table({ head, children }: { head: string[]; children: React.ReactNode }) {
  return (
    <div className="overflow-x-auto">
      <table className="w-full min-w-[640px] text-sm">
        <thead className="text-xs text-muted"><tr>{head.map((h) => <th key={h} scope="col" className="px-2 py-2 text-start font-medium">{h}</th>)}</tr></thead>
        <tbody className="divide-y divide-border">{children}</tbody>
      </table>
    </div>
  );
}

function OverviewTab() {
  const { t } = useI18n();
  const q = useQuery({ queryKey: ["admin", "overview"], queryFn: () => get<Overview>("/admin/overview") });
  if (q.isLoading) return <Loading />;
  if (q.error) return <ErrorState error={q.error} />;
  const d = q.data!;
  return (
    <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
      <Stat label={t("admin.users")} value={d.users} sub={`${d.demo_users} demo`} />
      <Stat label={t("nav.assessments")} value={d.assessments} />
      <Stat label={t("admin.workflows")} value={d.workflows} sub={`${d.failed_workflows} failed`} />
      <Stat label={t("admin.calls")} value={d.llm_calls_today} sub={`${t("admin.cost")}: $${d.llm_cost_total_usd.toFixed(4)}`} />
    </div>
  );
}

function UsersTab() {
  const { t, formatDate } = useI18n();
  const qc = useQueryClient();
  const q = useQuery({ queryKey: ["admin", "users"], queryFn: () => get<{ items: AdminUser[] }>("/admin/users") });
  const upd = useMutation({ mutationFn: ({ id, body }: { id: string; body: object }) => patch(`/admin/users/${id}`, body), onSuccess: () => qc.invalidateQueries({ queryKey: ["admin", "users"] }) });
  if (q.isLoading) return <Loading />;
  if (q.error) return <ErrorState error={q.error} />;
  const toggleRole = (u: AdminUser, r: string) => upd.mutate({ id: u.id, body: { roles: u.roles.includes(r) ? u.roles.filter((x) => x !== r) : [...u.roles, r] } });
  return (
    <>
      <InlineError error={upd.error} />
      <Table head={["Email", t("admin.roles"), t("admin.active"), "Last login"]}>
        {q.data!.items.map((u) => (
          <tr key={u.id}>
            <td className="px-2 py-2"><span dir="ltr">{u.email}</span>{u.is_demo && <Badge tone="warn" className="ms-2">demo</Badge>}<span className="block text-xs text-muted">{u.name}</span></td>
            <td className="px-2">
              {["reviewer", "admin"].map((r) => (
                <label key={r} className="me-3 inline-flex items-center gap-1 text-xs"><input type="checkbox" checked={u.roles.includes(r)} onChange={() => toggleRole(u, r)} />{r}</label>
              ))}
            </td>
            <td className="px-2"><input type="checkbox" aria-label={`${t("admin.active")}: ${u.email}`} checked={u.is_active} onChange={(e) => upd.mutate({ id: u.id, body: { is_active: e.target.checked } })} /></td>
            <td className="px-2 text-xs text-muted">{formatDate(u.last_login_at)}</td>
          </tr>
        ))}
      </Table>
    </>
  );
}

function ProvidersTab() {
  const { t, formatDate } = useI18n();
  const qc = useQueryClient();
  const q = useQuery({ queryKey: ["admin", "providers"], queryFn: () => get<{ items: Provider[] }>("/admin/providers") });
  const test = useMutation({ mutationFn: (name: string) => post(`/admin/providers/${name}/test`), onSettled: () => qc.invalidateQueries({ queryKey: ["admin", "providers"] }) });
  if (q.isLoading) return <Loading />;
  if (q.error) return <ErrorState error={q.error} />;
  return (
    <div className="grid gap-4 md:grid-cols-3">
      {q.data!.items.map((p) => (
        <Card key={p.name}>
          <div className="flex items-center justify-between"><h3 className="font-semibold capitalize">{p.name}</h3><Badge tone={p.status === "configured" ? "ok" : "neutral"}>{p.status}</Badge></div>
          <ul className="mt-2 text-xs text-muted">{Object.entries(p.models).map(([tier, m]) => <li key={tier}>{tier}: <span dir="ltr">{m}</span></li>)}</ul>
          {p.last_test_at && <p className={cx("mt-2 text-xs", p.last_test_ok ? "text-ok" : "text-bad")}>{formatDate(p.last_test_at, { dateStyle: "short", timeStyle: "short" })}: {p.last_test_message}</p>}
          <Button size="sm" variant="secondary" className="mt-3" disabled={p.status !== "configured"} onClick={() => test.mutate(p.name)} loading={test.isPending && test.variables === p.name}>{t("admin.test")}</Button>
        </Card>
      ))}
      <div className="md:col-span-3"><InlineError error={test.error} /></div>
    </div>
  );
}

function UsageTab() {
  const { t } = useI18n();
  const q = useQuery({ queryKey: ["admin", "usage"], queryFn: () => get<Usage>("/admin/usage") });
  if (q.isLoading) return <Loading />;
  if (q.error) return <ErrorState error={q.error} />;
  return (
    <Table head={["Provider", "Model", "Task", t("admin.calls"), "Tokens in/out", t("admin.cost"), t("admin.latency"), "Failures"]}>
      {q.data!.items.map((u, i) => (
        <tr key={i}>
          <td className="px-2 py-2">{u.provider}</td><td className="px-2" dir="ltr">{u.model}</td><td className="px-2">{u.task}</td><td className="px-2">{u.calls}</td>
          <td className="px-2">{u.tokens_in}/{u.tokens_out}</td><td className="px-2">${u.cost_usd.toFixed(4)}</td><td className="px-2">{u.avg_latency_ms} ms</td><td className="px-2">{u.failures}</td>
        </tr>
      ))}
    </Table>
  );
}

function WorkflowsTab() {
  const { formatDate } = useI18n();
  const q = useQuery({ queryKey: ["admin", "workflows"], queryFn: () => get<{ items: Workflow[] }>("/admin/workflows") });
  if (q.isLoading) return <Loading />;
  if (q.error) return <ErrorState error={q.error} />;
  return (
    <Table head={["Kind", "Status", "Steps", "Tokens", "Cost", "Created"]}>
      {q.data!.items.map((w) => (
        <tr key={w.id}>
          <td className="px-2 py-2">{w.kind}</td>
          <td className="px-2"><Badge tone={w.status === "completed" ? "ok" : w.status === "failed" ? "bad" : "warn"}>{w.status}</Badge>{w.error && <span className="block text-xs text-bad">{w.error}</span>}</td>
          <td className="px-2 text-xs">{w.steps.map((s) => `${s.node} (${s.ms}ms)`).join(" → ")}</td>
          <td className="px-2">{w.tokens_in + w.tokens_out}</td><td className="px-2">${w.cost_usd.toFixed(4)}</td>
          <td className="px-2 text-xs text-muted">{formatDate(w.created_at, { dateStyle: "short", timeStyle: "short" })}</td>
        </tr>
      ))}
    </Table>
  );
}

function AuditTab() {
  const { formatDate } = useI18n();
  const q = useQuery({ queryKey: ["admin", "audit"], queryFn: () => get<{ items: Audit[] }>("/admin/audit-logs") });
  if (q.isLoading) return <Loading />;
  if (q.error) return <ErrorState error={q.error} />;
  return (
    <Table head={["Time", "Action", "Target", "Actor"]}>
      {q.data!.items.map((a) => (
        <tr key={a.id}>
          <td className="px-2 py-2 text-xs text-muted">{formatDate(a.at, { dateStyle: "short", timeStyle: "medium" })}</td>
          <td className="px-2">{a.action}</td>
          <td className="px-2 text-xs" dir="ltr">{a.target_type} {a.target_id?.slice(0, 8)}</td>
          <td className="px-2 text-xs" dir="ltr">{a.actor?.slice(0, 8) ?? "system"}</td>
        </tr>
      ))}
    </Table>
  );
}

function EvaluationsTab() {
  const { t, formatDate } = useI18n();
  const qc = useQueryClient();
  const q = useQuery({ queryKey: ["admin", "evals"], queryFn: () => get<{ items: Evaluation[] }>("/admin/model-evaluations") });
  const [suite, setSuite] = useState("skill_extraction");
  const run = useMutation({ mutationFn: () => post("/admin/model-evaluations", { suite, providers: ["baseline"] }), onSuccess: () => qc.invalidateQueries({ queryKey: ["admin", "evals"] }) });
  const reindex = useMutation({ mutationFn: () => post("/admin/resources/reindex") });
  return (
    <div className="space-y-4">
      <Notice tone="neutral">Metrics come only from runs recorded here. Datasets are small and author-labelled; see EVALUATION.md for limitations.</Notice>
      <div className="flex flex-wrap items-center gap-3">
        <Select aria-label="Suite" value={suite} onChange={(e) => setSuite(e.target.value)} className="w-auto">
          {["skill_extraction", "retrieval", "challenge_validity"].map((s) => <option key={s} value={s}>{s}</option>)}
        </Select>
        <Button onClick={() => run.mutate()} loading={run.isPending}>{t("admin.run")} (baseline)</Button>
        <Button variant="secondary" onClick={() => reindex.mutate()} loading={reindex.isPending}>{t("admin.reindex")}</Button>
        {reindex.isSuccess && <span role="status" className="text-sm text-ok">{t("app.saved")}</span>}
      </div>
      <InlineError error={run.error ?? reindex.error} />
      {q.isLoading ? <Loading /> : (
        <Table head={["Suite", "Provider", "Metrics", "n", "Date"]}>
          {q.data?.items.map((e) => (
            <tr key={e.id}>
              <td className="px-2 py-2">{e.suite}</td><td className="px-2">{e.provider}{e.model && <span className="block text-xs text-muted" dir="ltr">{e.model}</span>}</td>
              <td className="px-2 text-xs" dir="ltr">{Object.entries(e.metrics).map(([k, v]) => `${k}=${typeof v === "number" ? v.toFixed(3) : v}`).join(", ")}</td>
              <td className="px-2">{e.sample_size}</td><td className="px-2 text-xs text-muted">{formatDate(e.created_at)}</td>
            </tr>
          ))}
        </Table>
      )}
    </div>
  );
}

const TABS = [
  ["overview", "nav.overview", OverviewTab],
  ["users", "admin.users", UsersTab],
  ["providers", "admin.providers", ProvidersTab],
  ["usage", "admin.usage", UsageTab],
  ["workflows", "admin.workflows", WorkflowsTab],
  ["audit", "admin.audit", AuditTab],
  ["evaluations", "admin.evaluations", EvaluationsTab],
] as const;

export default function AdminPage() {
  const { t, dir } = useI18n();
  const { user } = useSession();
  if (!hasRole(user, "admin")) return <Notice tone="bad">403</Notice>;
  return (
    <>
      <PageHeader title={t("admin.title")} />
      <Tabs.Root defaultValue="overview" dir={dir}>
        <Tabs.List className="mb-6 flex flex-wrap gap-1 border-b border-border" aria-label={t("admin.title")}>
          {TABS.map(([v, k]) => (
            <Tabs.Trigger key={v} value={v} className="rounded-t-md px-3 py-2 text-sm text-muted data-[state=active]:border-b-2 data-[state=active]:border-brand data-[state=active]:text-text">
              {t(k)}
            </Tabs.Trigger>
          ))}
        </Tabs.List>
        {TABS.map(([v, , C]) => <Tabs.Content key={v} value={v}><C /></Tabs.Content>)}
      </Tabs.Root>
    </>
  );
}
