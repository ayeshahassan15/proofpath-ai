"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { Button, Card, Empty, ErrorState, Loading, PageHeader, cx } from "@/components/ui";
import { get, post } from "@/lib/api";
import { useI18n } from "@/lib/i18n";
import type { Notification } from "@/lib/types";

export default function NotificationsPage() {
  const { t, formatDate } = useI18n();
  const qc = useQueryClient();
  const q = useQuery({ queryKey: ["notifications"], queryFn: () => get<{ items: Notification[]; unread: number }>("/notifications") });
  const done = () => qc.invalidateQueries({ queryKey: ["notifications"] });
  const readAll = useMutation({ mutationFn: () => post("/notifications/read-all"), onSuccess: done });
  const read = useMutation({ mutationFn: (id: string) => post(`/notifications/${id}/read`), onSuccess: done });
  if (q.isLoading) return <Loading />;
  if (q.error) return <ErrorState error={q.error} />;
  const items = q.data!.items;
  return (
    <>
      <PageHeader title={t("notif.title")} actions={q.data!.unread > 0 && <Button variant="secondary" onClick={() => readAll.mutate()} loading={readAll.isPending}>{t("notif.markAll")}</Button>} />
      {items.length === 0 ? <Empty>{t("notif.empty")}</Empty> : (
        <ul className="space-y-2">
          {items.map((n) => (
            <Card key={n.id} as="li" className={cx("p-4", !n.read && "border-brand")}>
              <div className="flex flex-wrap items-start justify-between gap-2">
                <div>
                  {n.link?.startsWith("/app") ? (
                    <Link href={n.link} onClick={() => !n.read && read.mutate(n.id)} className="font-medium hover:text-brand">{n.title}</Link>
                  ) : <span className="font-medium">{n.title}</span>}
                  {n.body && <p className="text-sm text-muted">{n.body}</p>}
                </div>
                <time className="text-xs text-muted" dateTime={n.created_at}>{formatDate(n.created_at, { dateStyle: "medium", timeStyle: "short" })}</time>
              </div>
            </Card>
          ))}
        </ul>
      )}
    </>
  );
}
