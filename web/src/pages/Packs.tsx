import { CircleCheckFill, FileArrowUp, TrashBin } from "@gravity-ui/icons";
import { Button, Input, Spinner, TextField, ToggleButton, ToggleButtonGroup, toast } from "@heroui/react";
import { useEffect, useState } from "react";

import { api, type Config, type PackInfo } from "../api";
import { Group, PageHeader, Row } from "../components/Section";
import { useT } from "../i18n";
import { useAppState } from "../state";

interface PacksPayload {
  packs: PackInfo[];
  active: string;
  imported?: { id: string; entries: number };
}

type Mode = "xml" | "tsv";

export function Packs() {
  const t = useT();
  const { setConfig } = useAppState();
  const [data, setData] = useState<PacksPayload | null>(null);

  useEffect(() => {
    void api.get<PacksPayload>("/packs").then(setData);
  }, []);

  const refresh = async (next: PacksPayload) => {
    setData(next);
    setConfig(await api.get<Config>("/config"));
  };

  const activate = async (id: string) => {
    setConfig(await api.put<Config>("/settings", { active_pack: id }));
    setData((d) => (d ? { ...d, active: id } : d));
  };

  const remove = async (pack: PackInfo) => {
    await refresh(await api.del<PacksPayload>(`/packs/${pack.id}`));
    toast.success(t("packs.removed"));
  };

  return (
    <div>
      <PageHeader title={t("packs.title")} lead={t("packs.lead")} />

      <Group>
        {data === null ? (
          <Spinner size="sm" />
        ) : data.packs.length === 0 ? (
          <p className="rounded-lg bg-surface-secondary px-5 py-6 text-sm text-muted">{t("packs.empty")}</p>
        ) : (
          <ul className="divide-y divide-separator rounded-lg border border-border" aria-label={t("packs.title")}>
            {data.packs.map((pack) => {
              const active = data.active === pack.id;
              return (
                <li key={pack.id} className="flex flex-wrap items-center gap-4 px-4 py-3">
                  <div className="min-w-0 flex-1">
                    <div className="flex items-center gap-2 font-medium">
                      {pack.name}
                      {active && (
                        <span className="inline-flex items-center gap-1 text-xs font-semibold text-success">
                          <CircleCheckFill className="size-3.5" />
                          {t("packs.inUse")}
                        </span>
                      )}
                    </div>
                    <div className="mt-0.5 text-xs text-muted tabular-nums">
                      {t("packs.lines", { n: pack.entries.toLocaleString("tr-TR") })}
                      {pack.source ? ` · ${pack.source}` : ""}
                    </div>
                  </div>
                  {active ? (
                    <Button size="sm" variant="ghost" onPress={() => activate("")}>
                      {t("packs.stop")}
                    </Button>
                  ) : (
                    <Button size="sm" variant="secondary" onPress={() => activate(pack.id)}>
                      {t("packs.use")}
                    </Button>
                  )}
                  <Button size="sm" variant="ghost" isIconOnly aria-label={`${t("common.delete")}: ${pack.name}`} onPress={() => remove(pack)}>
                    <TrashBin className="size-4" />
                  </Button>
                </li>
              );
            })}
          </ul>
        )}
      </Group>

      <ImportForm
        onImported={async (next) => {
          await refresh(next);
          toast.success(t("packs.imported", { n: (next.imported?.entries ?? 0).toLocaleString("tr-TR") }));
        }}
      />
    </div>
  );
}

function ImportForm({ onImported }: { onImported: (next: PacksPayload) => Promise<void> }) {
  const t = useT();
  const [mode, setMode] = useState<Mode>("xml");
  const [name, setName] = useState("");
  const [source, setSource] = useState("");
  const [english, setEnglish] = useState<File | null>(null);
  const [turkish, setTurkish] = useState<File | null>(null);
  const [tsv, setTsv] = useState<File | null>(null);
  const [busy, setBusy] = useState(false);

  const ready = name.trim() !== "" && (mode === "xml" ? english !== null && turkish !== null : tsv !== null);

  const submit = async () => {
    if (!ready) return;
    setBusy(true);
    try {
      const body =
        mode === "xml"
          ? { name, source, english: await english!.text(), turkish: await turkish!.text() }
          : { name, source, tsv: await tsv!.text() };
      await onImported(await api.post<PacksPayload>("/packs/import", body));
      setName("");
      setSource("");
      setEnglish(null);
      setTurkish(null);
      setTsv(null);
    } catch (err) {
      toast.danger((err as Error).message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <Group title={t("packs.importTitle")} lead={t("packs.importLead")}>
      <Row label={t("packs.name")}>
        <TextField value={name} onChange={setName} aria-label={t("packs.name")}>
          <Input placeholder="Red Dead Redemption 2" />
        </TextField>
      </Row>
      <Row label={t("packs.format")}>
        <ToggleButtonGroup
          aria-label={t("packs.format")}
          selectionMode="single"
          disallowEmptySelection
          selectedKeys={new Set([mode])}
          onSelectionChange={(k) => setMode([...k][0] as Mode)}
          size="sm"
        >
          <ToggleButton id="xml">{t("packs.formatXml")}</ToggleButton>
          <ToggleButton id="tsv">{t("packs.formatTsv")}</ToggleButton>
        </ToggleButtonGroup>
      </Row>
      {mode === "xml" ? (
        <>
          <Row label={t("packs.english")} hint={t("packs.englishHint")}>
            <FilePick label={t("packs.english")} accept=".xml" file={english} onPick={setEnglish} />
          </Row>
          <Row label={t("packs.turkish")} hint={t("packs.turkishHint")}>
            <FilePick label={t("packs.turkish")} accept=".xml" file={turkish} onPick={setTurkish} />
          </Row>
        </>
      ) : (
        <Row label={t("packs.tsv")} hint={t("packs.tsvHint")}>
          <FilePick label={t("packs.tsv")} accept=".tsv,.txt" file={tsv} onPick={setTsv} />
        </Row>
      )}
      <Row label={t("packs.source")} hint={t("packs.sourceHint")}>
        <TextField value={source} onChange={setSource} aria-label={t("packs.source")}>
          <Input placeholder="turkce-yama.com" />
        </TextField>
      </Row>
      <div className="flex justify-end">
        <Button variant="primary" onPress={submit} isDisabled={!ready || busy}>
          {busy && <Spinner size="sm" />}
          {busy ? t("packs.importing") : t("packs.import")}
        </Button>
      </div>
    </Group>
  );
}

function FilePick({
  label,
  accept,
  file,
  onPick,
}: {
  label: string;
  accept: string;
  file: File | null;
  onPick: (f: File | null) => void;
}) {
  const t = useT();
  return (
    <label className="flex cursor-pointer items-center gap-3 rounded-lg border border-dashed border-border px-4 py-3 text-sm hover:bg-surface-secondary focus-within:outline-2 focus-within:outline-focus">
      <FileArrowUp className="size-5 shrink-0 text-muted" />
      <span className={file ? "truncate font-medium" : "text-muted"}>
        {file ? `${file.name} · ${(file.size / 1048576).toFixed(1)} MB` : t("packs.pick")}
      </span>
      <input
        type="file"
        accept={accept}
        aria-label={label}
        className="sr-only"
        onChange={(e) => onPick(e.target.files?.[0] ?? null)}
      />
    </label>
  );
}
