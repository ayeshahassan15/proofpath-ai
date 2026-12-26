"use client";

import * as RDialog from "@radix-ui/react-dialog";
import { clsx } from "clsx";
import { AlertTriangle, Bot, Cog, FlaskConical, Loader2, X } from "lucide-react";
import Link from "next/link";
import { forwardRef, useId } from "react";
import { errorMessage } from "@/lib/api";
import { useI18n } from "@/lib/i18n";
import type { SkillStatus } from "@/lib/types";

export const cx = clsx;

type ButtonVariant = "primary" | "secondary" | "ghost" | "danger";
const btnBase =
  "inline-flex items-center justify-center gap-2 rounded-lg px-4 py-2 text-sm font-medium transition-colors disabled:opacity-50 disabled:cursor-not-allowed min-h-10";
const btnVariants: Record<ButtonVariant, string> = {
  primary: "bg-brand text-brand-fg enabled:hover:bg-brand-hover [a&]:hover:bg-brand-hover",
  secondary: "border border-border bg-surface enabled:hover:border-brand enabled:hover:bg-brand-soft [a&]:hover:border-brand [a&]:hover:bg-brand-soft",
  ghost: "enabled:hover:bg-brand-soft [a&]:hover:bg-brand-soft",
  danger: "bg-bad text-white hover:opacity-90 dark:text-black",
};

export const Button = forwardRef<
  HTMLButtonElement,
  React.ButtonHTMLAttributes<HTMLButtonElement> & { variant?: ButtonVariant; loading?: boolean; size?: "sm" | "md" }
>(function Button({ variant = "primary", loading, size = "md", className, children, disabled, ...rest }, ref) {
  return (
    <button
      ref={ref}
      className={cx(btnBase, btnVariants[variant], size === "sm" && "px-3 py-1 min-h-8 text-xs", className)}
      disabled={disabled || loading}
      aria-busy={loading || undefined}
      {...rest}
    >
      {loading && <Loader2 className="size-4 animate-spin" aria-hidden />}
      {children}
    </button>
  );
});

export function ButtonLink({
  href,
  variant = "primary",
  className,
  children,
}: { href: string; variant?: ButtonVariant; className?: string; children: React.ReactNode }) {
  return (
    <Link href={href} className={cx(btnBase, btnVariants[variant], className)}>
      {children}
    </Link>
  );
}

export function Card({ className, children, as: As = "section", ...rest }: React.HTMLAttributes<HTMLElement> & { as?: "section" | "div" | "article" | "li" }) {
  return (
    <As className={cx("rounded-xl border border-border bg-surface p-5", className)} {...rest}>
      {children}
    </As>
  );
}

export function CardTitle({ children, className, as: As = "h2" }: { children: React.ReactNode; className?: string; as?: "h2" | "h3" }) {
  return <As className={cx("text-base font-semibold mb-3", className)}>{children}</As>;
}

export function PageHeader({ title, sub, actions }: { title: string; sub?: string; actions?: React.ReactNode }) {
  return (
    <div className="mb-6 flex flex-wrap items-start justify-between gap-4">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">{title}</h1>
        {sub && <p className="mt-1 max-w-3xl text-sm text-muted">{sub}</p>}
      </div>
      {actions && <div className="flex flex-wrap gap-2">{actions}</div>}
    </div>
  );
}

type Tone = "neutral" | "brand" | "ok" | "warn" | "bad";
const toneCls: Record<Tone, string> = {
  neutral: "bg-surface-2 text-muted",
  brand: "bg-brand-soft text-brand",
  ok: "bg-ok-soft text-ok",
  warn: "bg-warn-soft text-warn",
  bad: "bg-bad-soft text-bad",
};

export function Badge({ tone = "neutral", children, className, title }: { tone?: Tone; children: React.ReactNode; className?: string; title?: string }) {
  return (
    <span title={title} className={cx("inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-xs font-medium", toneCls[tone], className)}>
      {children}
    </span>
  );
}

const statusTone: Record<SkillStatus, Tone> = {
  not_assessed: "neutral",
  self_reported: "neutral",
  evidence_submitted: "warn",
  partially_demonstrated: "warn",
  demonstrated: "ok",
  independently_reviewed: "brand",
};

export function StatusBadge({ status }: { status: SkillStatus }) {
  const { t } = useI18n();
  return <Badge tone={statusTone[status] ?? "neutral"}>{t(`status.${status}`)}</Badge>;
}

/** Labels who produced a piece of content: an AI model, deterministic rules, or a development mock. */
export function SourceLabel({ generatedBy, isMock }: { generatedBy?: string | null; isMock?: boolean }) {
  const { t } = useI18n();
  if (!generatedBy) return null;
  const mock = isMock || generatedBy.startsWith("mock");
  if (mock)
    return (
      <Badge tone="warn" title={generatedBy}>
        <FlaskConical className="size-3" aria-hidden /> {t("app.mockLabel")}
      </Badge>
    );
  const ruleLike = /^(rules|planner-rules|template|curated|deterministic|keyword|rule)/.test(generatedBy);
  return ruleLike ? (
    <Badge title={generatedBy}>
      <Cog className="size-3" aria-hidden /> {t("app.rulesLabel")}
    </Badge>
  ) : (
    <Badge tone="brand" title={generatedBy}>
      <Bot className="size-3" aria-hidden /> {t("app.aiLabel")}
    </Badge>
  );
}

export function Progress({ value, label, className }: { value: number; label: string; className?: string }) {
  const pct = Math.max(0, Math.min(100, Math.round(value * 100)));
  return (
    <div className={className}>
      <div role="progressbar" aria-label={label} aria-valuenow={pct} aria-valuemin={0} aria-valuemax={100} className="h-2 w-full overflow-hidden rounded-full bg-surface-2">
        <div className="h-full rounded-full bg-brand transition-all" style={{ width: `${pct}%` }} />
      </div>
    </div>
  );
}

export function Loading({ label }: { label?: string }) {
  const { t } = useI18n();
  return (
    <div role="status" className="flex items-center gap-2 py-10 justify-center text-muted">
      <Loader2 className="size-5 animate-spin" aria-hidden />
      {/* A page that streams in can hydrate after the saved language was applied; the texts then differ. */}
      <span suppressHydrationWarning>{label ?? t("app.loading")}</span>
    </div>
  );
}

export function ErrorState({ error, onRetry }: { error: unknown; onRetry?: () => void }) {
  const { t } = useI18n();
  return (
    <div role="alert" className="rounded-xl border border-bad/40 bg-bad-soft p-4 text-sm text-bad flex flex-wrap items-center gap-3">
      <AlertTriangle className="size-4" aria-hidden />
      <span>{errorMessage(error) || t("app.error")}</span>
      {onRetry && (
        <Button variant="secondary" size="sm" onClick={onRetry}>
          {t("app.retry")}
        </Button>
      )}
    </div>
  );
}

export function InlineError({ error }: { error: unknown }) {
  if (!error) return null;
  return (
    <p role="alert" className="text-sm text-bad">
      {errorMessage(error)}
    </p>
  );
}

export function Notice({ tone = "brand", children }: { tone?: Tone; children: React.ReactNode }) {
  return <div className={cx("rounded-lg px-4 py-3 text-sm", toneCls[tone])}>{children}</div>;
}

export function Empty({ children, action }: { children: React.ReactNode; action?: React.ReactNode }) {
  return (
    <div className="rounded-xl border border-dashed border-border p-8 text-center text-sm text-muted">
      <p>{children}</p>
      {action && <div className="mt-4">{action}</div>}
    </div>
  );
}

const inputCls =
  "w-full rounded-lg border border-border bg-surface px-3 py-2 text-sm transition-colors placeholder:text-muted hover:border-brand focus:border-brand focus:outline-none aria-invalid:border-bad min-h-10";

type FieldProps = { label: string; hint?: string; error?: string; optional?: boolean; children: (id: string, describedBy?: string) => React.ReactNode };

export function Field({ label, hint, error, optional, children }: FieldProps) {
  const id = useId();
  const { t } = useI18n();
  const hintId = hint ? `${id}-hint` : undefined;
  const errId = error ? `${id}-err` : undefined;
  const describedBy = [hintId, errId].filter(Boolean).join(" ") || undefined;
  return (
    <div className="space-y-1">
      <label htmlFor={id} className="block text-sm font-medium">
        {label} {optional && <span className="font-normal text-muted">({t("app.optional")})</span>}
      </label>
      {children(id, describedBy)}
      {hint && (
        <p id={hintId} className="text-xs text-muted">
          {hint}
        </p>
      )}
      {error && (
        <p id={errId} role="alert" className="text-xs text-bad">
          {error}
        </p>
      )}
    </div>
  );
}

export const Input = forwardRef<HTMLInputElement, React.InputHTMLAttributes<HTMLInputElement>>(function Input({ className, ...rest }, ref) {
  return <input ref={ref} className={cx(inputCls, className)} {...rest} />;
});

export const Textarea = forwardRef<HTMLTextAreaElement, React.TextareaHTMLAttributes<HTMLTextAreaElement>>(function Textarea({ className, ...rest }, ref) {
  return <textarea ref={ref} className={cx(inputCls, "min-h-28", className)} {...rest} />;
});

export const Select = forwardRef<HTMLSelectElement, React.SelectHTMLAttributes<HTMLSelectElement>>(function Select({ className, children, ...rest }, ref) {
  return (
    <select ref={ref} className={cx(inputCls, className)} {...rest}>
      {children}
    </select>
  );
});

export function Dialog({
  open,
  onOpenChange,
  title,
  description,
  children,
}: { open: boolean; onOpenChange: (o: boolean) => void; title: string; description?: string; children: React.ReactNode }) {
  const { t, dir } = useI18n();
  return (
    <RDialog.Root open={open} onOpenChange={onOpenChange}>
      <RDialog.Portal>
        <RDialog.Overlay className="fixed inset-0 z-40 bg-black/50" />
        <RDialog.Content
          dir={dir}
          className="fixed left-1/2 top-1/2 z-50 w-[min(92vw,32rem)] -translate-x-1/2 -translate-y-1/2 rounded-xl border border-border bg-surface p-6 shadow-xl max-h-[90vh] overflow-y-auto"
        >
          <div className="mb-4 flex items-start justify-between gap-4">
            <div>
              <RDialog.Title className="text-lg font-semibold">{title}</RDialog.Title>
              {description ? (
                <RDialog.Description className="mt-1 text-sm text-muted">{description}</RDialog.Description>
              ) : (
                <RDialog.Description className="sr-only">{title}</RDialog.Description>
              )}
            </div>
            <RDialog.Close className="rounded p-1 hover:bg-surface-2" aria-label={t("app.close")}>
              <X className="size-4" aria-hidden />
            </RDialog.Close>
          </div>
          {children}
        </RDialog.Content>
      </RDialog.Portal>
    </RDialog.Root>
  );
}

export function Stat({ label, value, sub }: { label: string; value: React.ReactNode; sub?: React.ReactNode }) {
  return (
    <Card as="div" className="p-4">
      <p className="text-xs text-muted">{label}</p>
      <p className="mt-1 text-2xl font-semibold">{value}</p>
      {sub && <p className="mt-1 text-xs text-muted">{sub}</p>}
    </Card>
  );
}

export function CodeBlock({ children }: { children: string }) {
  return (
    <pre className="overflow-x-auto rounded-lg bg-surface-2 p-3 text-xs font-mono" dir="ltr">
      <code>{children}</code>
    </pre>
  );
}

/** Renders untrusted text safely as paragraphs (no HTML). */
export function Prose({ text, className }: { text?: string | null; className?: string }) {
  if (!text) return null;
  return (
    <div className={cx("space-y-2 text-sm leading-relaxed", className)}>
      {text.split(/\n{2,}/).map((p, i) => (
        <p key={i} className="whitespace-pre-wrap">
          {p}
        </p>
      ))}
    </div>
  );
}
