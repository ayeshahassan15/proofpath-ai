"use client";

import { Timer } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { cx } from "@/components/ui";
import { useI18n } from "@/lib/i18n";

/** Counts down to `endsAt` (a `Date.now()` value) and calls `onEnd` once. */
export function Countdown({ endsAt, onEnd }: { endsAt: number; onEnd: () => void }) {
  const { t } = useI18n();
  const secondsLeft = () => Math.max(0, Math.ceil((endsAt - Date.now()) / 1000));
  const [left, setLeft] = useState(secondsLeft);
  const end = useRef(onEnd);
  useEffect(() => { end.current = onEnd; });

  useEffect(() => {
    let done = false;
    const tick = () => {
      const s = Math.max(0, Math.ceil((endsAt - Date.now()) / 1000));
      setLeft(s);
      if (s === 0 && !done) { done = true; clearInterval(timer); end.current(); }
    };
    const timer = setInterval(tick, 500);
    return () => clearInterval(timer);
  }, [endsAt]);

  const low = left <= 60;
  return (
    <div className={cx("sticky top-2 z-10 flex items-center gap-2 rounded-lg border px-3 py-2 text-sm font-medium", low ? "border-bad bg-surface text-bad" : "border-border bg-surface")}>
      <Timer className="size-4" aria-hidden />
      <span>{t("assess.timeLeft")}:</span>
      <span role="timer" dir="ltr" className="tabular-nums">{Math.floor(left / 60)}:{String(left % 60).padStart(2, "0")}</span>
      <span aria-live="polite" className="sr-only">{low && left > 0 ? t("assess.oneMinute") : ""}</span>
    </div>
  );
}
