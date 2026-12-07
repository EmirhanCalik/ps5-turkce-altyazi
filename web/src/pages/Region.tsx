import { Camera } from "@gravity-ui/icons";
import { Button, Spinner, ToggleButton, ToggleButtonGroup, toast } from "@heroui/react";
import { useRef, useState, type PointerEvent as ReactPointerEvent } from "react";

import { api } from "../api";
import { SliderField } from "../components/Controls";
import { Group, PageHeader, Row } from "../components/Section";
import { useT } from "../i18n";
import { useAppState, useSaveSettings } from "../state";

type Box = [number, number, number, number]; // x0, y0, x1, y1 as fractions
type Handle = "move" | "nw" | "ne" | "sw" | "se" | "n" | "s" | "w" | "e";

const PRESETS: { label: "region.presetBottom" | "region.presetWide" | "region.presetLow"; box: Box }[] = [
  { label: "region.presetBottom", box: [0.08, 0.7, 0.92, 0.97] },
  { label: "region.presetWide", box: [0.02, 0.62, 0.98, 0.98] },
  { label: "region.presetLow", box: [0.1, 0.82, 0.9, 0.97] },
];

const MIN_SIZE = 0.04;

export function RegionPage() {
  const t = useT();
  const { config } = useAppState();
  const save = useSaveSettings();
  const [image, setImage] = useState<string | null>(null);
  const [grabbing, setGrabbing] = useState(false);
  const saved = config?.settings.region ?? PRESETS[0].box;
  const savedKey = saved.join(",");
  const [box, setBox] = useState<Box>(saved);
  const [syncedKey, setSyncedKey] = useState(savedKey);
  if (savedKey !== syncedKey) {
    setSyncedKey(savedKey);
    setBox(saved);
  }

  if (!config) return null;
  const s = config.settings;
  const dirty = box.some((v, i) => Math.abs(v - s.region[i]) > 1e-4);

  const grab = async (kind: "camera" | "demo") => {
    setGrabbing(true);
    try {
      const r = await api.post<{ image: string }>("/snapshot", { kind, index: s.camera_index });
      setImage(r.image);
    } catch (err) {
      toast.danger((err as Error).message);
    } finally {
      setGrabbing(false);
    }
  };

  const commit = async (patch: Parameters<typeof save>[0]) => {
    try {
      await save(patch);
    } catch (err) {
      toast.danger((err as Error).message);
    }
  };

  return (
    <div>
      <PageHeader
        title={t("region.title")}
        lead={t("region.lead")}
        actions={
          <>
            <Button variant="ghost" onPress={() => grab("demo")} isDisabled={grabbing}>
              {t("region.grabDemo")}
            </Button>
            <Button variant="secondary" onPress={() => grab("camera")} isDisabled={grabbing}>
              {grabbing ? <Spinner size="sm" /> : <Camera className="size-4" />}
              {grabbing ? t("region.grabbing") : t("region.grab")}
            </Button>
          </>
        }
      />

      <RegionEditor image={image} box={box} onChange={setBox} emptyText={t("region.noFrame")} />

      <div className="mt-4 flex flex-wrap items-center gap-2">
        {PRESETS.map((p) => (
          <Button key={p.label} size="sm" variant="ghost" onPress={() => setBox(p.box)}>
            {t(p.label)}
          </Button>
        ))}
        <span className="ml-2 text-xs text-muted tabular-nums">
          {box.map((v) => v.toFixed(2)).join("  ")}
        </span>
        <Button className="ml-auto" variant="primary" isDisabled={!dirty} onPress={() => commit({ region: box })}>
          {t("region.apply")}
        </Button>
      </div>

      <div className="mt-10">
        <Group>
          <Row label={t("region.threshold")} hint={t("region.thresholdHint")}>
            <SliderField label={t("region.threshold")} value={s.text_threshold} min={120} max={250} onCommit={(v) => commit({ text_threshold: v })} />
          </Row>
          <Row label={t("region.interval")}>
            <SliderField label={t("region.interval")} value={s.ocr_interval_ms} min={60} max={500} step={10} format={(v) => `${v} ms`} onCommit={(v) => commit({ ocr_interval_ms: v })} />
          </Row>
          <Row label={t("region.minScore")}>
            <SliderField label={t("region.minScore")} value={s.min_ocr_score} min={0.3} max={0.95} step={0.05} format={(v) => `%${Math.round(v * 100)}`} onCommit={(v) => commit({ min_ocr_score: v })} />
          </Row>
          <Row label={t("region.model")} hint={t("region.modelHint")}>
            <ToggleButtonGroup
              aria-label={t("region.model")}
              selectionMode="single"
              disallowEmptySelection
              selectedKeys={new Set([s.ocr_model])}
              onSelectionChange={(k) => commit({ ocr_model: [...k][0] as "tiny" | "small" })}
              size="sm"
            >
              <ToggleButton id="tiny">{t("region.modelTiny")}</ToggleButton>
              <ToggleButton id="small">{t("region.modelSmall")}</ToggleButton>
            </ToggleButtonGroup>
          </Row>
          <Row label={t("region.detSize")} hint={t("region.detSizeHint")}>
            <SliderField label={t("region.detSize")} value={s.ocr_det_size} min={480} max={1280} step={32} format={(v) => `${v} px`} onCommit={(v) => commit({ ocr_det_size: v })} />
          </Row>
        </Group>
      </div>
    </div>
  );
}

/** Frame with a draggable, resizable yellow rectangle (fractions of the frame). */
function RegionEditor({
  image,
  box,
  onChange,
  emptyText,
}: {
  image: string | null;
  box: Box;
  onChange: (box: Box) => void;
  emptyText: string;
}) {
  const ref = useRef<HTMLDivElement>(null);
  const drag = useRef<{ handle: Handle; start: [number, number]; box: Box } | null>(null);

  const point = (e: PointerEvent | ReactPointerEvent): [number, number] => {
    const rect = ref.current!.getBoundingClientRect();
    return [(e.clientX - rect.left) / rect.width, (e.clientY - rect.top) / rect.height];
  };

  const begin = (handle: Handle) => (e: ReactPointerEvent) => {
    e.preventDefault();
    e.stopPropagation();
    drag.current = { handle, start: point(e), box: [...box] as Box };
    const move = (ev: PointerEvent) => {
      const d = drag.current;
      if (!d) return;
      const [px, py] = point(ev);
      const dx = px - d.start[0];
      const dy = py - d.start[1];
      let [x0, y0, x1, y1] = d.box;
      if (d.handle === "move") {
        const w = x1 - x0;
        const h = y1 - y0;
        x0 = clamp(x0 + dx, 0, 1 - w);
        y0 = clamp(y0 + dy, 0, 1 - h);
        x1 = x0 + w;
        y1 = y0 + h;
      } else {
        if (d.handle.includes("w")) x0 = clamp(x0 + dx, 0, x1 - MIN_SIZE);
        if (d.handle.includes("e")) x1 = clamp(x1 + dx, x0 + MIN_SIZE, 1);
        if (d.handle.includes("n")) y0 = clamp(y0 + dy, 0, y1 - MIN_SIZE);
        if (d.handle.includes("s")) y1 = clamp(y1 + dy, y0 + MIN_SIZE, 1);
      }
      onChange([round(x0), round(y0), round(x1), round(y1)]);
    };
    const up = () => {
      drag.current = null;
      window.removeEventListener("pointermove", move);
      window.removeEventListener("pointerup", up);
    };
    window.addEventListener("pointermove", move);
    window.addEventListener("pointerup", up);
  };

  const [x0, y0, x1, y1] = box;
  const pct = (v: number) => `${v * 100}%`;
  const handles: [Handle, string][] = [
    ["nw", "left-0 top-0 -translate-x-1/2 -translate-y-1/2 cursor-nwse-resize"],
    ["ne", "right-0 top-0 translate-x-1/2 -translate-y-1/2 cursor-nesw-resize"],
    ["sw", "left-0 bottom-0 -translate-x-1/2 translate-y-1/2 cursor-nesw-resize"],
    ["se", "right-0 bottom-0 translate-x-1/2 translate-y-1/2 cursor-nwse-resize"],
    ["n", "left-1/2 top-0 -translate-x-1/2 -translate-y-1/2 cursor-ns-resize"],
    ["s", "left-1/2 bottom-0 -translate-x-1/2 translate-y-1/2 cursor-ns-resize"],
    ["w", "left-0 top-1/2 -translate-x-1/2 -translate-y-1/2 cursor-ew-resize"],
    ["e", "right-0 top-1/2 translate-x-1/2 -translate-y-1/2 cursor-ew-resize"],
  ];

  return (
    <div ref={ref} className="relative aspect-video w-full touch-none overflow-hidden rounded-xl bg-screen select-none">
      {image ? (
        <img src={image} alt="" className="pointer-events-none size-full object-fill" draggable={false} />
      ) : (
        <p className="absolute inset-x-0 top-[38%] px-8 text-center text-sm text-white/60">{emptyText}</p>
      )}
      {/* Dim everything outside the box so the reading area stands out. */}
      <div
        className="pointer-events-none absolute inset-0 bg-black/45"
        style={{
          clipPath: `polygon(0 0, 100% 0, 100% 100%, 0 100%, 0 ${pct(y0)}, ${pct(x0)} ${pct(y0)}, ${pct(x0)} ${pct(y1)}, ${pct(x1)} ${pct(y1)}, ${pct(x1)} ${pct(y0)}, 0 ${pct(y0)})`,
        }}
      />
      <div
        role="slider"
        aria-label="Altyazı bölgesi"
        aria-valuetext={box.map((v) => v.toFixed(2)).join(", ")}
        tabIndex={0}
        onPointerDown={begin("move")}
        onKeyDown={(e) => {
          const step = e.shiftKey ? 0.05 : 0.01;
          const moves: Record<string, [number, number]> = {
            ArrowLeft: [-step, 0],
            ArrowRight: [step, 0],
            ArrowUp: [0, -step],
            ArrowDown: [0, step],
          };
          const m = moves[e.key];
          if (!m) return;
          e.preventDefault();
          const w = x1 - x0;
          const h = y1 - y0;
          const nx = clamp(x0 + m[0], 0, 1 - w);
          const ny = clamp(y0 + m[1], 0, 1 - h);
          onChange([round(nx), round(ny), round(nx + w), round(ny + h)]);
        }}
        className="absolute cursor-move border-2 border-subtitle"
        style={{ left: pct(x0), top: pct(y0), width: pct(x1 - x0), height: pct(y1 - y0) }}
      >
        {handles.map(([h, cls]) => (
          <span key={h} className={`region-handle ${cls}`} onPointerDown={begin(h)} />
        ))}
      </div>
    </div>
  );
}

const clamp = (v: number, lo: number, hi: number) => Math.min(Math.max(v, lo), hi);
const round = (v: number) => Math.round(v * 1000) / 1000;
