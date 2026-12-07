import { ToggleButton, ToggleButtonGroup, toast } from "@heroui/react";
import { useEffect, useRef, useState } from "react";

import { api, type Config, type Language, type Theme } from "../api";
import { SliderField } from "../components/Controls";
import { Group, PageHeader, Row } from "../components/Section";
import { useT } from "../i18n";
import { useAppState, useSaveSettings } from "../state";

const TEXT_COLORS = ["#FFFFFF", "#FFE45C", "#9BE7FF", "#B8F2A0"];
const BAND_COLORS = ["#000000", "#1B2230", "#2A1B30", "#0D2A26"];

export function Appearance() {
  const t = useT();
  const { config, setConfig } = useAppState();
  const save = useSaveSettings();
  const [style, setStyle] = useState(() => pick(config));
  const [preview, setPreview] = useState<string | null>(null);
  const timer = useRef<number | undefined>(undefined);

  // Re-render the server-side preview shortly after the last change.
  useEffect(() => {
    window.clearTimeout(timer.current);
    timer.current = window.setTimeout(async () => {
      try {
        const r = await api.post<{ image: string }>("/overlay/preview", style);
        setPreview(r.image);
      } catch {
        /* invalid colour while typing */
      }
    }, 150);
    return () => window.clearTimeout(timer.current);
  }, [style]);

  if (!config) return null;

  const commit = async (patch: Partial<typeof style>) => {
    const next = { ...style, ...patch };
    setStyle(next);
    try {
      await save(patch);
    } catch (err) {
      toast.danger((err as Error).message);
    }
  };

  const setUi = async (patch: { theme?: Theme; language?: Language }) => {
    setConfig(await api.put<Config>("/ui", patch));
  };

  return (
    <div>
      <PageHeader title={t("appearance.title")} lead={t("appearance.lead")} />

      <figure className="mb-10 max-w-4xl">
        <div className="aspect-video overflow-hidden rounded-xl bg-screen">
          {preview && <img src={preview} alt={t("appearance.preview")} className="size-full object-cover" />}
        </div>
      </figure>

      <div>
        <Group>
          <Row label={t("appearance.textColor")}>
            <Swatches value={style.text_color} options={TEXT_COLORS} onChange={(v) => commit({ text_color: v })} />
          </Row>
          <Row label={t("appearance.bandColor")}>
            <Swatches value={style.band_color} options={BAND_COLORS} onChange={(v) => commit({ band_color: v })} />
          </Row>
          <Row label={t("appearance.opacity")}>
            <SliderField
              label={t("appearance.opacity")}
              value={style.band_opacity}
              min={0.3}
              max={1}
              step={0.05}
              format={(v) => `%${Math.round(v * 100)}`}
              onChange={(v) => setStyle((s) => ({ ...s, band_opacity: v }))}
              onCommit={(v) => commit({ band_opacity: v })}
            />
          </Row>
          <Row label={t("appearance.fontSize")}>
            <SliderField
              label={t("appearance.fontSize")}
              value={style.max_font_size}
              min={24}
              max={72}
              step={2}
              format={(v) => `${v} px`}
              onChange={(v) => setStyle((s) => ({ ...s, max_font_size: v }))}
              onCommit={(v) => commit({ max_font_size: v })}
            />
          </Row>
          <Row label={t("appearance.minShow")} hint={t("appearance.minShowHint")}>
            <SliderField
              label={t("appearance.minShow")}
              value={config.settings.min_show_ms}
              min={0}
              max={4000}
              step={250}
              format={(v) => (v === 0 ? t("appearance.minShowOff") : `${(v / 1000).toFixed(2).replace(/0$/, "")} sn`)}
              onCommit={(v) => save({ min_show_ms: v }).catch((err: Error) => toast.danger(err.message))}
            />
          </Row>
        </Group>
        <Group>
          <Row label={t("appearance.uiTheme")}>
            <ToggleButtonGroup
              aria-label={t("appearance.uiTheme")}
              selectionMode="single"
              disallowEmptySelection
              selectedKeys={new Set([config.ui.theme])}
              onSelectionChange={(k) => setUi({ theme: [...k][0] as Theme })}
              size="sm"
            >
              <ToggleButton id="light">{t("theme.light")}</ToggleButton>
              <ToggleButton id="dark">{t("theme.dark")}</ToggleButton>
              <ToggleButton id="system">{t("theme.system")}</ToggleButton>
            </ToggleButtonGroup>
          </Row>
          <Row label={t("appearance.language")}>
            <ToggleButtonGroup
              aria-label={t("appearance.language")}
              selectionMode="single"
              disallowEmptySelection
              selectedKeys={new Set([config.ui.language])}
              onSelectionChange={(k) => setUi({ language: [...k][0] as Language })}
              size="sm"
            >
              <ToggleButton id="tr">Türkçe</ToggleButton>
              <ToggleButton id="en">English</ToggleButton>
            </ToggleButtonGroup>
          </Row>
        </Group>
      </div>
    </div>
  );
}

function pick(config: Config | null) {
  const s = config?.settings;
  return {
    text_color: s?.text_color ?? "#FFFFFF",
    band_color: s?.band_color ?? "#000000",
    band_opacity: s?.band_opacity ?? 1,
    max_font_size: s?.max_font_size ?? 46,
  };
}

function Swatches({ value, options, onChange }: { value: string; options: string[]; onChange: (v: string) => void }) {
  const custom = !options.includes(value.toUpperCase());
  return (
    <div className="flex flex-wrap items-center gap-2">
      {options.map((color) => {
        const active = value.toUpperCase() === color;
        return (
          <button
            key={color}
            type="button"
            aria-label={color}
            aria-pressed={active}
            onClick={() => onChange(color)}
            className={[
              "size-8 rounded-full border border-border transition-[box-shadow]",
              active ? "ring-2 ring-accent ring-offset-2 ring-offset-background" : "",
            ].join(" ")}
            style={{ background: color }}
          />
        );
      })}
      <label
        className={[
          "relative grid size-8 cursor-pointer place-items-center overflow-hidden rounded-full border border-border text-xs text-muted",
          custom ? "ring-2 ring-accent ring-offset-2 ring-offset-background" : "",
        ].join(" ")}
        style={custom ? { background: value } : undefined}
      >
        {!custom && "+"}
        <input
          type="color"
          value={value}
          onChange={(e) => onChange(e.target.value.toUpperCase())}
          className="absolute inset-0 cursor-pointer opacity-0"
        />
      </label>
    </div>
  );
}
