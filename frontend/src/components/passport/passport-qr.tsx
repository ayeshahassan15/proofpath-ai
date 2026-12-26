"use client";

import { Download } from "lucide-react";
import { QRCodeCanvas } from "qrcode.react";
import { useRef } from "react";
import { Button } from "@/components/ui";
import { useI18n } from "@/lib/i18n";

/** QR code for a passport link. Made in the browser, so the link is not sent to any other service. */
export function PassportQr({ url, title, help }: { url: string; title: string; help: string }) {
  const { t } = useI18n();
  const canvas = useRef<HTMLCanvasElement>(null);
  const download = () => {
    const a = document.createElement("a");
    a.href = canvas.current!.toDataURL("image/png");
    a.download = "career-passport-qr.png";
    a.click();
  };
  return (
    <div className="flex flex-wrap items-center gap-4 rounded-lg border border-border p-3">
      {/* Drawn large so the downloaded picture stays sharp in print. The white margin is needed for scanning. */}
      <QRCodeCanvas ref={canvas} value={url} size={1024} marginSize={4} level="M" role="img"
        aria-label={t("passport.qrAlt", { url })} className="rounded" style={{ width: 144, height: 144 }} />
      <div className="min-w-48 flex-1 space-y-2 text-sm">
        <p className="font-medium">{title}</p>
        <p className="text-muted">{help}</p>
        <Button type="button" variant="secondary" onClick={download}><Download className="size-4" aria-hidden />{t("passport.qrDownload")}</Button>
      </div>
    </div>
  );
}
