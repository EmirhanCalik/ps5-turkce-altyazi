import { ArrowDownToLine, TrashBin } from "@gravity-ui/icons";
import { Button, toast } from "@heroui/react";
import { useEffect, useState } from "react";

import { api, download, type HistoryItem } from "../api";
import { PageHeader } from "../components/Section";
import { useT } from "../i18n";

export function History() {
  const t = useT();
  const [items, setItems] = useState<HistoryItem[]>([]);

  useEffect(() => {
    let alive = true;
    const load = async () => {
      try {
        const r = await api.get<{ items: HistoryItem[] }>("/history");
        if (alive) setItems(r.items);
      } catch {
        /* keep last list */
      }
    };
    void load();
    const id = setInterval(load, 2000);
    return () => {
      alive = false;
      clearInterval(id);
    };
  }, []);

  const save = async (format: "srt" | "txt") => {
    try {
      await download(`/history/export?format=${format}`, `altyazi.${format}`);
    } catch (err) {
      toast.danger((err as Error).message);
    }
  };

  const clear = async () => {
    await api.del("/history");
    setItems([]);
  };

  const empty = items.length === 0;

  return (
    <div>
      <PageHeader
        title={t("history.title")}
        lead={t("history.lead")}
        actions={
          <>
            <Button variant="secondary" size="sm" onPress={() => save("srt")} isDisabled={empty}>
              <ArrowDownToLine className="size-4" />
              {t("history.exportSrt")}
            </Button>
            <Button variant="ghost" size="sm" onPress={() => save("txt")} isDisabled={empty}>
              {t("history.exportTxt")}
            </Button>
            <Button variant="ghost" size="sm" onPress={clear} isDisabled={empty}>
              <TrashBin className="size-4" />
              {t("history.clear")}
            </Button>
          </>
        }
      />

      {empty ? (
        <p className="rounded-lg bg-surface-secondary px-5 py-8 text-center text-sm text-muted">{t("history.empty")}</p>
      ) : (
        <ol className="divide-y divide-separator">
          {[...items].reverse().map((item) => (
            <li key={`${item.t}-${item.english}`} className="grid gap-x-6 gap-y-1 py-3.5 sm:grid-cols-[5rem_1fr]">
              <time className="text-xs text-muted tabular-nums sm:pt-1">{clock(item.wall)}</time>
              <div className="min-w-0">
                <p className="text-sm text-muted">{item.english}</p>
                <p className="font-subtitle text-lg leading-snug font-bold">{item.turkish}</p>
                <p className="mt-0.5 text-xs text-muted">
                  {item.provider} · {item.ms} ms
                </p>
              </div>
            </li>
          ))}
        </ol>
      )}
    </div>
  );
}

function clock(wall: number): string {
  return new Date(wall * 1000).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit" });
}
