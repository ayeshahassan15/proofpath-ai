"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Download } from "lucide-react";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { Badge, Button, Card, CardTitle, ErrorState, Field, InlineError, Input, Loading, Notice, PageHeader, Select } from "@/components/ui";
import { api, del, get, patch, post } from "@/lib/api";
import { useSession } from "@/lib/auth";
import { useI18n } from "@/lib/i18n";
import { type Theme, useTheme } from "@/lib/theme";
import { isLocale, LOCALE_NAMES, LOCALES } from "@/i18n";

type Prefs = { ui_language: string; explanation_language: string; assessment_difficulty: string; weekly_hours: number; learning_styles: string[]; theme: Theme; email_notifications: boolean };
type Sess = { id: string; created_at: string; last_seen_at: string | null; expires_at: string; user_agent: string | null; current: boolean };

function Preferences() {
  const { t, setLocale } = useI18n();
  const { setTheme } = useTheme();
  const q = useQuery({ queryKey: ["prefs"], queryFn: () => get<Prefs>("/preferences") });
  const [p, setP] = useState<Prefs | null>(null);
  // eslint-disable-next-line react-hooks/set-state-in-effect
  useEffect(() => { if (q.data) setP(q.data); }, [q.data]);
  const save = useMutation({
    mutationFn: () => patch<Prefs>("/preferences", p),
    onSuccess: (r) => { if (isLocale(r.ui_language)) setLocale(r.ui_language); setTheme(r.theme); },
  });
  if (q.isLoading || !p) return <Loading />;
  if (q.error) return <ErrorState error={q.error} />;
  return (
    <Card>
      <CardTitle>{t("settings.preferences")}</CardTitle>
      <form className="grid gap-4 sm:grid-cols-2" onSubmit={(e) => { e.preventDefault(); save.mutate(); }}>
        <Field label={t("onboarding.uiLang")}>{(id) => <Select id={id} value={p.ui_language} onChange={(e) => setP({ ...p, ui_language: e.target.value })}>{LOCALES.map((l) => <option key={l} value={l}>{LOCALE_NAMES[l]}</option>)}</Select>}</Field>
        <Field label={t("onboarding.explLang")}>{(id) => <Select id={id} value={p.explanation_language} onChange={(e) => setP({ ...p, explanation_language: e.target.value })}>{LOCALES.map((l) => <option key={l} value={l}>{LOCALE_NAMES[l]}</option>)}</Select>}</Field>
        <Field label={t("onboarding.difficulty")}>{(id) => <Select id={id} value={p.assessment_difficulty} onChange={(e) => setP({ ...p, assessment_difficulty: e.target.value })}>{["easy", "medium", "hard", "adaptive"].map((d) => <option key={d} value={d}>{t(`onboarding.diff_${d}` as never)}</option>)}</Select>}</Field>
        <Field label={t("onboarding.weeklyHours")}>{(id) => <Input id={id} type="number" min={1} max={60} value={p.weekly_hours} onChange={(e) => setP({ ...p, weekly_hours: Number(e.target.value) })} />}</Field>
        <Field label={t("app.theme")}>{(id) => <Select id={id} value={p.theme} onChange={(e) => setP({ ...p, theme: e.target.value as Theme })}>{(["light", "dark", "system"] as const).map((x) => <option key={x} value={x}>{t(`app.${x}`)}</option>)}</Select>}</Field>
        <fieldset className="sm:col-span-2">
          <legend className="mb-1 text-sm font-medium">{t("onboarding.styles")}</legend>
          <div className="flex flex-wrap gap-4">
            {["reading", "video", "hands_on", "projects"].map((s) => (
              <label key={s} className="inline-flex items-center gap-2 text-sm">
                <input type="checkbox" checked={p.learning_styles.includes(s)} onChange={(e) => setP({ ...p, learning_styles: e.target.checked ? [...p.learning_styles, s] : p.learning_styles.filter((x) => x !== s) })} />
                {t(`onboarding.style_${s}` as never)}
              </label>
            ))}
          </div>
        </fieldset>
        <label className="inline-flex items-center gap-2 text-sm sm:col-span-2"><input type="checkbox" checked={p.email_notifications} onChange={(e) => setP({ ...p, email_notifications: e.target.checked })} />{t("settings.notifications")}</label>
        <div className="flex items-center gap-3 sm:col-span-2"><Button type="submit" loading={save.isPending}>{t("app.save")}</Button>{save.isSuccess && <span role="status" className="text-sm text-ok">{t("app.saved")}</span>}<InlineError error={save.error} /></div>
      </form>
    </Card>
  );
}

function Security() {
  const { t, formatDate } = useI18n();
  const qc = useQueryClient();
  const { user } = useSession();
  const sessions = useQuery({ queryKey: ["sessions"], queryFn: () => get<Sess[] | { items: Sess[] }>("/auth/sessions") });
  const revoke = useMutation({ mutationFn: (id: string) => del(`/auth/sessions/${id}`), onSuccess: () => qc.invalidateQueries({ queryKey: ["sessions"] }) });
  const revokeOthers = useMutation({ mutationFn: () => post("/auth/sessions/revoke-others"), onSuccess: () => qc.invalidateQueries({ queryKey: ["sessions"] }) });
  const [pw, setPw] = useState({ current_password: "", new_password: "" });
  const change = useMutation({ mutationFn: () => post("/auth/change-password", pw), onSuccess: () => setPw({ current_password: "", new_password: "" }) });
  const list = Array.isArray(sessions.data) ? sessions.data : sessions.data?.items ?? [];
  return (
    <Card>
      <CardTitle>{t("settings.security")}</CardTitle>
      {!user?.is_demo && (
        <form className="mb-6 grid gap-3 sm:grid-cols-3 sm:items-end" onSubmit={(e) => { e.preventDefault(); change.mutate(); }}>
          <Field label={t("auth.currentPassword")}>{(id) => <Input id={id} type="password" autoComplete="current-password" required value={pw.current_password} onChange={(e) => setPw({ ...pw, current_password: e.target.value })} />}</Field>
          <Field label={t("auth.newPassword")}>{(id) => <Input id={id} type="password" autoComplete="new-password" minLength={10} required value={pw.new_password} onChange={(e) => setPw({ ...pw, new_password: e.target.value })} />}</Field>
          <Button type="submit" variant="secondary" loading={change.isPending}>{t("auth.changePassword")}</Button>
          <div className="sm:col-span-3"><InlineError error={change.error} />{change.isSuccess && <span role="status" className="text-sm text-ok">{t("app.saved")}</span>}</div>
        </form>
      )}
      <div className="mb-2 flex items-center justify-between"><h3 className="text-sm font-semibold">{t("settings.sessions")}</h3><Button size="sm" variant="ghost" onClick={() => revokeOthers.mutate()} loading={revokeOthers.isPending}>{t("settings.revokeOthers")}</Button></div>
      <ul className="divide-y divide-border text-sm">
        {list.map((s) => (
          <li key={s.id} className="flex flex-wrap items-center justify-between gap-2 py-2">
            <span>
              <span className="block max-w-md truncate" dir="ltr">{s.user_agent ?? "—"}</span>
              <span className="text-xs text-muted">{formatDate(s.last_seen_at ?? s.created_at, { dateStyle: "medium", timeStyle: "short" })}</span>
            </span>
            {s.current ? <Badge tone="ok">{t("settings.current")}</Badge> : <Button size="sm" variant="ghost" onClick={() => revoke.mutate(s.id)}>{t("settings.revoke")}</Button>}
          </li>
        ))}
      </ul>
    </Card>
  );
}

function Privacy() {
  const { t } = useI18n();
  const { user } = useSession();
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const exportData = useMutation({
    mutationFn: async () => {
      const data = await api<unknown>("/me/export");
      const blob = new Blob([JSON.stringify(data, null, 2)], { type: "application/json" });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `proofpath-export-${new Date().toISOString().slice(0, 10)}.json`;
      a.click();
      URL.revokeObjectURL(url);
    },
  });
  const qc = useQueryClient();
  const router = useRouter();
  const remove = useMutation({ mutationFn: () => post("/me/delete-account", { password, confirm }), onSuccess: () => { qc.clear(); router.replace("/"); } });
  return (
    <Card>
      <CardTitle>{t("settings.privacy")}</CardTitle>
      <Button variant="secondary" onClick={() => exportData.mutate()} loading={exportData.isPending}><Download className="size-4" aria-hidden />{t("settings.export")}</Button>
      <InlineError error={exportData.error} />
      {!user?.is_demo && (
        <form className="mt-6 space-y-3 rounded-lg border border-bad/40 p-4" onSubmit={(e) => { e.preventDefault(); remove.mutate(); }}>
          <h3 className="font-semibold text-bad">{t("settings.deleteAccount")}</h3>
          <Notice tone="bad">{t("settings.deleteWarn")}</Notice>
          <div className="grid gap-3 sm:grid-cols-2">
            <Field label={t("auth.password")}>{(id) => <Input id={id} type="password" autoComplete="current-password" required value={password} onChange={(e) => setPassword(e.target.value)} />}</Field>
            <Field label="DELETE">{(id) => <Input id={id} required value={confirm} onChange={(e) => setConfirm(e.target.value)} dir="ltr" />}</Field>
          </div>
          <InlineError error={remove.error} />
          <Button type="submit" variant="danger" disabled={confirm !== "DELETE" || !password} loading={remove.isPending}>{t("settings.deleteAccount")}</Button>
        </form>
      )}
    </Card>
  );
}

export default function SettingsPage() {
  const { t } = useI18n();
  return (
    <>
      <PageHeader title={t("settings.title")} />
      <div className="space-y-6"><Preferences /><Security /><Privacy /></div>
    </>
  );
}
