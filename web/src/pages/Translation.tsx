import { Plus, TrashBin } from "@gravity-ui/icons";
import { Button, Input, Spinner, TextField, toast } from "@heroui/react";
import { useEffect, useState } from "react";

import { api } from "../api";
import { SliderField, Toggle } from "../components/Controls";
import { Group, PageHeader, Row } from "../components/Section";
import { useT } from "../i18n";
import { useAppState, useSaveSettings } from "../state";

interface TranslateResult {
  ok: boolean;
  text?: string;
  provider?: string;
  cached?: boolean;
  ms?: number;
  error?: string;
}

export function Translation() {
  const t = useT();
  const { config, system } = useAppState();
  const save = useSaveSettings();
  const [entries, setEntries] = useState<number | null>(null);

  useEffect(() => {
    void api.get<{ entries: number }>("/cache").then((r) => setEntries(r.entries)).catch(() => setEntries(null));
  }, []);

  if (!config) return null;
  const s = config.settings;

  const commit = async (patch: Parameters<typeof save>[0]) => {
    try {
      await save(patch);
    } catch (err) {
      toast.danger((err as Error).message);
    }
  };

  const clearCache = async () => {
    const r = await api.del<{ entries: number }>("/cache");
    setEntries(r.entries);
    toast.success(t("translation.cacheCleared"));
  };

  return (
    <div>
      <PageHeader title={t("translation.title")} lead={t("translation.lead")} />

      <TryBox />

      <Group>
        <Row label={t("translation.uncensored")} hint={t("translation.uncensoredHint")}>
          <Toggle label={t("translation.uncensored")} value={s.uncensored} onChange={(v) => commit({ uncensored: v })} />
        </Row>
        <Row label={t("translation.context")} hint={t("translation.contextHint")}>
          <SliderField label={t("translation.context")} value={s.context_lines} min={0} max={8} onCommit={(v) => commit({ context_lines: v })} />
        </Row>
        <Row label={t("translation.timeout")}>
          <SliderField
            label={t("translation.timeout")}
            value={s.request_timeout_s}
            min={1}
            max={10}
            step={0.5}
            format={(v) => `${v.toFixed(1)} sn`}
            onCommit={(v) => commit({ request_timeout_s: v })}
          />
        </Row>
      </Group>

      <Group title={t("translation.glossary")} lead={t("translation.glossaryLead")}>
        <Glossary value={s.glossary} onSave={(glossary) => commit({ glossary })} />
      </Group>

      <Group>
        <Row label={t("translation.cache")} hint={t("translation.cacheLead")}>
          <div className="flex flex-wrap items-center gap-4">
            <span className="text-sm tabular-nums">
              {entries ?? "—"} {t("translation.cacheEntries")}
            </span>
            <Button size="sm" variant="secondary" onPress={clearCache} isDisabled={!entries}>
              {t("translation.cacheClear")}
            </Button>
          </div>
        </Row>
        <Row label={t("translation.offline")} hint={system?.offline_model_dir}>
          <span className={system?.offline_model ? "text-sm text-success" : "text-sm text-muted"}>
            {system?.offline_model ? t("translation.offlineReady") : t("translation.offlineMissing")}
          </span>
        </Row>
      </Group>
    </div>
  );
}

function TryBox() {
  const t = useT();
  const [text, setText] = useState("You son of a bitch, you set me up!");
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<TranslateResult | null>(null);

  const run = async () => {
    if (!text.trim()) return;
    setBusy(true);
    try {
      setResult(await api.post<TranslateResult>("/translate", { text }));
    } catch (err) {
      setResult({ ok: false, error: (err as Error).message });
    } finally {
      setBusy(false);
    }
  };

  return (
    <section className="mb-10 rounded-xl bg-screen p-5 text-white sm:p-6">
      <h2 className="text-sm font-medium text-white/70">{t("translation.try")}</h2>
      <div className="mt-3 flex flex-col gap-3 sm:flex-row">
        <TextField className="flex-1" value={text} onChange={setText} aria-label={t("translation.try")}>
          <Input
            placeholder={t("translation.tryPlaceholder")}
            onKeyDown={(e) => {
              if (e.key === "Enter") void run();
            }}
          />
        </TextField>
        <Button variant="primary" onPress={run} isDisabled={busy || !text.trim()}>
          {busy && <Spinner size="sm" />}
          {t("translation.translate")}
        </Button>
      </div>
      <div className="mt-5 min-h-16" aria-live="polite">
        {result?.ok && (
          <>
            <p className="font-subtitle text-2xl leading-snug font-bold">{result.text}</p>
            <p className="mt-2 text-xs text-white/55">
              {result.provider} · {result.ms} ms{result.cached ? ` · ${t("translation.cached")}` : ""}
            </p>
          </>
        )}
        {result && !result.ok && <p className="text-sm text-red-300">{result.error}</p>}
      </div>
    </section>
  );
}

function Glossary({ value, onSave }: { value: Record<string, string>; onSave: (g: Record<string, string>) => void }) {
  const t = useT();
  const [rows, setRows] = useState<[string, string][]>(() => Object.entries(value));
  const [en, setEn] = useState("");
  const [tr, setTr] = useState("");
  const [synced, setSynced] = useState(value);
  if (value !== synced) {
    setSynced(value);
    setRows(Object.entries(value));
  }

  const persist = (next: [string, string][]) => {
    setRows(next);
    onSave(Object.fromEntries(next.filter(([a, b]) => a.trim() && b.trim())));
  };

  const add = () => {
    if (!en.trim() || !tr.trim()) return;
    persist([...rows.filter(([a]) => a.toLowerCase() !== en.trim().toLowerCase()), [en.trim(), tr.trim()]]);
    setEn("");
    setTr("");
  };

  return (
    <div className="py-4">
      {rows.length > 0 && (
        <ul className="mb-4 divide-y divide-separator rounded-lg border border-border">
          {rows.map(([a, b]) => (
            <li key={a} className="grid grid-cols-[1fr_1fr_auto] items-center gap-4 px-4 py-2 text-sm">
              <span>{a}</span>
              <span className="font-medium">{b}</span>
              <Button
                size="sm"
                variant="ghost"
                isIconOnly
                aria-label={t("common.delete")}
                onPress={() => persist(rows.filter(([x]) => x !== a))}
              >
                <TrashBin className="size-4" />
              </Button>
            </li>
          ))}
        </ul>
      )}
      <div className="grid gap-3 sm:grid-cols-[1fr_1fr_auto]">
        <TextField value={en} onChange={setEn} aria-label={t("translation.term")}>
          <Input placeholder={`${t("translation.term")}: Kratos`} />
        </TextField>
        <TextField value={tr} onChange={setTr} aria-label={t("translation.termTr")}>
          <Input
            placeholder={`${t("translation.termTr")}: Kratos`}
            onKeyDown={(e) => {
              if (e.key === "Enter") add();
            }}
          />
        </TextField>
        <Button variant="secondary" onPress={add} isDisabled={!en.trim() || !tr.trim()}>
          <Plus className="size-4" />
          {t("translation.addTerm")}
        </Button>
      </div>
    </div>
  );
}
