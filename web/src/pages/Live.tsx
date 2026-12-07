import { CircleCheck, Eye, EyeSlash, PlayFill, StopFill, TriangleExclamation } from "@gravity-ui/icons";
import { Button, Chip, Input, TextField, ToggleButton, ToggleButtonGroup, toast } from "@heroui/react";
import { useEffect, useRef, useState } from "react";

import { api, fetchPreview, type SessionStatus } from "../api";
import { Tally } from "../components/Tally";
import { useT, type TKey } from "../i18n";
import { useAppState } from "../state";

type SourceKind = "camera" | "video" | "demo";

export function Live({ onNavigate }: { onNavigate: (page: string) => void }) {
  const t = useT();
  const { config, system } = useAppState();
  const [status, setStatus] = useState<SessionStatus | null>(null);
  const [kind, setKind] = useState<SourceKind>("camera");
  const [videoPath, setVideoPath] = useState("");
  const [busy, setBusy] = useState(false);
  const preview = usePreview(status?.state === "running");

  useEffect(() => {
    let alive = true;
    const tick = async () => {
      try {
        const s = await api.get<SessionStatus>("/session/status");
        if (alive) setStatus(s);
      } catch {
        /* keep last status */
      }
    };
    void tick();
    const id = setInterval(tick, 500);
    return () => {
      alive = false;
      clearInterval(id);
    };
  }, []);

  const running = status?.state === "running" || status?.state === "starting";
  const enabledKeys = config?.keys.filter((k) => k.enabled).length ?? 0;

  const start = async () => {
    setBusy(true);
    try {
      const body =
        kind === "video" ? { kind, path: videoPath, loop: true } : { kind, index: config?.settings.camera_index };
      setStatus(await api.post<SessionStatus>("/session/start", body));
    } catch (err) {
      toast.danger(String((err as Error).message));
    } finally {
      setBusy(false);
    }
  };

  const stop = async () => {
    setBusy(true);
    try {
      setStatus(await api.post<SessionStatus>("/session/stop"));
    } finally {
      setBusy(false);
    }
  };

  const toggleOverlay = async () => {
    await api.post("/session/overlay");
  };

  const errorText = status?.error ? errorMessage(status.error, t) : null;

  return (
    <div>
      <div className="mb-6 flex flex-wrap items-center gap-4">
        <Tally state={status?.state ?? "idle"} />
        {running && status?.source && <span className="text-sm text-muted">{status.source}</span>}
        <div className="ml-auto flex flex-wrap items-center gap-3">
          {!running && (
            <ToggleButtonGroup
              aria-label="Kaynak"
              selectionMode="single"
              disallowEmptySelection
              selectedKeys={new Set([kind])}
              onSelectionChange={(keys) => setKind(([...keys][0] as SourceKind) ?? "camera")}
              size="sm"
            >
              <ToggleButton id="camera">{t("live.sourceCamera")}</ToggleButton>
              <ToggleButton id="video">{t("live.sourceVideo")}</ToggleButton>
              <ToggleButton id="demo">{t("live.sourceDemo")}</ToggleButton>
            </ToggleButtonGroup>
          )}
          {running ? (
            <Button variant="danger" onPress={stop} isDisabled={busy}>
              <StopFill className="size-4" />
              {t("live.stop")}
            </Button>
          ) : (
            <Button
              variant="primary"
              onPress={start}
              isDisabled={busy || (kind === "video" && !videoPath.trim())}
            >
              <PlayFill className="size-4" />
              {t("live.start")}
            </Button>
          )}
        </div>
      </div>

      {!running && kind === "video" && (
        <TextField className="mb-6 max-w-2xl" value={videoPath} onChange={setVideoPath} aria-label={t("live.videoPath")}>
          <Input placeholder="C:\\Videos\\oyun.mp4" />
        </TextField>
      )}

      {errorText && (
        <div className="mb-6 flex items-start gap-3 rounded-lg border border-danger/40 bg-danger/10 px-4 py-3 text-sm">
          <TriangleExclamation className="mt-0.5 size-4 shrink-0 text-danger" />
          <span>{errorText}</span>
        </div>
      )}

      <Screen image={preview} running={running} />

      <CurrentLine status={status} />

      {status?.stats && <Stats status={status} onToggle={toggleOverlay} />}

      {!running && (
        <section className="mt-10 grid gap-8 md:grid-cols-2">
          <div>
            <h2 className="text-base font-semibold">{t("live.checklist")}</h2>
            <ul className="mt-3 space-y-2.5 text-sm text-muted">
              <Check ok={enabledKeys > 0 || !!system?.offline_model} text={t("live.checkKeys")} onClick={() => onNavigate("keys")} />
              <Check text={t("live.checkHdcp")} />
              <Check text={t("live.checkTv")} onClick={() => onNavigate("source")} />
            </ul>
          </div>
          {enabledKeys === 0 && (
            <p className="self-start rounded-lg bg-surface-secondary px-4 py-3 text-sm text-muted">{t("live.keysTip")}</p>
          )}
        </section>
      )}
    </div>
  );
}

function usePreview(active: boolean): string | null {
  const [url, setUrl] = useState<string | null>(null);
  const last = useRef<string | null>(null);
  useEffect(() => {
    if (!active) return;
    let alive = true;
    const tick = async () => {
      const next = await fetchPreview().catch(() => null);
      if (!alive || !next) return;
      if (last.current) URL.revokeObjectURL(last.current);
      last.current = next;
      setUrl(next);
    };
    const id = setInterval(tick, 250);
    void tick();
    return () => {
      alive = false;
      clearInterval(id);
    };
  }, [active]);
  return active ? url : null;
}

/** The TV picture, framed like a monitor in a control room. */
function Screen({ image, running }: { image: string | null; running: boolean }) {
  const t = useT();
  return (
    <div className="relative aspect-video w-full overflow-hidden rounded-xl bg-screen ring-1 ring-black/10 dark:ring-white/5">
      {image ? (
        <img src={image} alt="" className="size-full object-contain" />
      ) : (
        <div className="absolute inset-0 flex flex-col items-center justify-end pb-[9%]">
          <div className="rounded-md bg-black/70 px-6 py-2.5 font-subtitle text-[clamp(1rem,2.2vw,1.6rem)] text-white/90">
            {running ? t("live.waiting") : t("live.noPreview")}
          </div>
        </div>
      )}
    </div>
  );
}

function CurrentLine({ status }: { status: SessionStatus | null }) {
  const t = useT();
  const current = status?.current;
  if (!current) return null;
  return (
    <section className="mt-6 grid gap-1" aria-live="polite">
      <div className="text-sm text-muted">{current.english}</div>
      <div className="font-subtitle text-2xl leading-snug font-bold text-foreground">{current.turkish}</div>
      <div className="text-xs text-muted">
        {t("history.provider")}: {current.provider}
      </div>
    </section>
  );
}

function Stats({ status, onToggle }: { status: SessionStatus; onToggle: () => void }) {
  const t = useT();
  const s = status.stats!;
  const items: [TKey, string][] = [
    ["live.fpsIn", `${s.fps_in} fps`],
    ["live.fpsOut", `${s.fps_out} fps`],
    ["live.ocr", `${s.ocr_ms} ms`],
    ["live.translate", `${s.translate_ms} ms`],
    ["live.count", String(s.translations)],
    ["live.uptime", formatDuration(s.uptime_s)],
  ];
  return (
    <section className="mt-8 border-t border-separator pt-6">
      <dl className="grid grid-cols-2 gap-x-8 gap-y-4 sm:grid-cols-3 lg:grid-cols-6">
        {items.map(([label, value]) => (
          <div key={label}>
            <dt className="text-xs text-muted">{t(label)}</dt>
            <dd className="mt-0.5 text-lg font-semibold tabular-nums">{value}</dd>
          </div>
        ))}
      </dl>
      <div className="mt-6 flex flex-wrap items-center gap-2">
        <span className="mr-1 text-xs text-muted">{t("live.translators")}:</span>
        {status.translators.map((name) => (
          <Chip key={name} size="sm" variant="soft">
            <Chip.Label>{name}</Chip.Label>
          </Chip>
        ))}
        <Button size="sm" variant="ghost" className="ml-auto" onPress={onToggle}>
          {status.overlay_enabled ? <Eye className="size-4" /> : <EyeSlash className="size-4" />}
          {status.overlay_enabled ? t("live.overlayOn") : t("live.overlayOff")}
        </Button>
      </div>
      {status.last_error && (
        <p className="mt-4 text-sm text-danger">
          {t("live.translationFailed")}: {status.last_error}
        </p>
      )}
    </section>
  );
}

function Check({ text, ok, onClick }: { text: string; ok?: boolean; onClick?: () => void }) {
  const content = (
    <span className="flex items-start gap-2.5">
      <CircleCheck className={ok ? "mt-0.5 size-4 shrink-0 text-success" : "mt-0.5 size-4 shrink-0 text-muted/60"} />
      <span>{text}</span>
    </span>
  );
  return (
    <li>
      {onClick ? (
        <button type="button" onClick={onClick} className="text-left hover:text-foreground">
          {content}
        </button>
      ) : (
        content
      )}
    </li>
  );
}

function errorMessage(code: string, t: (k: TKey) => string): string {
  if (code === "no_translator") return t("err.no_translator");
  if (code === "camera_open_failed") return t("err.camera_open_failed");
  if (code === "ocr_missing") return t("err.ocr_missing");
  return code;
}

function formatDuration(seconds: number): string {
  const s = Math.floor(seconds);
  const m = Math.floor(s / 60);
  const h = Math.floor(m / 60);
  const pad = (n: number) => String(n).padStart(2, "0");
  return h > 0 ? `${h}:${pad(m % 60)}:${pad(s % 60)}` : `${pad(m)}:${pad(s % 60)}`;
}
