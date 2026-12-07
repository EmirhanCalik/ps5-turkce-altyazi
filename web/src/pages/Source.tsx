import { Magnifier } from "@gravity-ui/icons";
import { Button, Spinner, Switch, toast } from "@heroui/react";
import { useEffect, useState } from "react";

import { api, type Monitor } from "../api";
import { Choose, type Choice } from "../components/Choose";
import { Group, PageHeader, Row } from "../components/Section";
import { useT } from "../i18n";
import { useAppState, useSaveSettings } from "../state";

interface ProbeResult {
  requested: string;
  actual_format: string;
  width: number;
  height: number;
  reported_fps: number;
  measured_fps: number;
  opened: boolean;
}

export function Source() {
  const t = useT();
  const { config } = useAppState();
  const save = useSaveSettings();
  const [cameras, setCameras] = useState<number[] | null>(null);
  const [monitors, setMonitors] = useState<Monitor[]>([]);
  const [scanning, setScanning] = useState(false);
  const [probing, setProbing] = useState(false);
  const [probe, setProbe] = useState<{ results: ProbeResult[]; verdict: string } | null>(null);

  useEffect(() => {
    void api.get<{ monitors: Monitor[] }>("/devices").then((d) => setMonitors(d.monitors));
  }, []);

  if (!config) return null;
  const s = config.settings;

  const scan = async () => {
    setScanning(true);
    try {
      const d = await api.get<{ cameras: number[] | null; monitors: Monitor[] }>("/devices?scan=true");
      setCameras(d.cameras ?? []);
      setMonitors(d.monitors);
    } finally {
      setScanning(false);
    }
  };

  const runProbe = async () => {
    setProbing(true);
    setProbe(null);
    try {
      setProbe(await api.post("/probe", { index: s.camera_index, seconds: 3 }));
    } catch (err) {
      toast.danger((err as Error).message);
    } finally {
      setProbing(false);
    }
  };

  const update = async (patch: Parameters<typeof save>[0]) => {
    try {
      await save(patch);
    } catch (err) {
      toast.danger((err as Error).message);
    }
  };

  const cameraChoices: Choice[] = (cameras ?? [s.camera_index]).map((i) => ({ id: String(i), label: `${t("source.device")} ${i}` }));
  if (!cameraChoices.some((c) => c.id === String(s.camera_index))) {
    cameraChoices.unshift({ id: String(s.camera_index), label: `${t("source.device")} ${s.camera_index}` });
  }

  const monitorChoices: Choice[] = [
    { id: "-1", label: t("source.monitorLast") },
    ...monitors.map((m) => ({ id: String(m.index), label: `${t("source.monitor")} ${m.index + 1} · ${m.width}×${m.height}` })),
  ];

  return (
    <div>
      <PageHeader title={t("source.title")} lead={t("source.lead")} />

      <Group title={t("source.camera")}>
        <Row label={t("source.device")}>
          <div className="flex flex-wrap items-center gap-3">
            <Choose label={t("source.device")} value={String(s.camera_index)} choices={cameraChoices} onChange={(v) => update({ camera_index: Number(v) })} />
            <Button variant="secondary" size="sm" onPress={scan} isDisabled={scanning}>
              {scanning ? <Spinner size="sm" /> : <Magnifier className="size-4" />}
              {scanning ? t("source.scanning") : t("source.scan")}
            </Button>
            {cameras?.length === 0 && <span className="text-sm text-danger">{t("source.noCameras")}</span>}
          </div>
        </Row>
        <Row label={t("source.resolution")}>
          <Choose
            label={t("source.resolution")}
            value={`${s.width}x${s.height}`}
            choices={[
              { id: "1920x1080", label: "1920 × 1080 (1080p)" },
              { id: "1280x720", label: "1280 × 720 (720p)" },
            ]}
            onChange={(v) => {
              const [width, height] = v.split("x").map(Number);
              void update({ width, height });
            }}
          />
        </Row>
        <Row label={t("source.fps")}>
          <Choose
            label={t("source.fps")}
            value={String(s.fps)}
            choices={[
              { id: "60", label: "60 fps" },
              { id: "30", label: "30 fps" },
            ]}
            onChange={(v) => update({ fps: Number(v) })}
          />
        </Row>
        <Row label={t("source.format")}>
          <Choose
            label={t("source.format")}
            value={s.pixel_format}
            choices={[
              { id: "auto", label: t("source.formatAuto") },
              { id: "YUY2", label: "YUY2" },
              { id: "MJPG", label: "MJPG" },
            ]}
            onChange={(v) => update({ pixel_format: v })}
          />
        </Row>
        <Row label={t("source.probe")} hint={t("source.probeLead")}>
          <div className="space-y-3">
            <Button variant="secondary" onPress={runProbe} isDisabled={probing}>
              {probing && <Spinner size="sm" />}
              {probing ? t("source.probing") : t("source.probe")}
            </Button>
            {probe && (
              <div className="rounded-lg bg-surface-secondary p-4 text-sm">
                <p className="font-medium">{probe.verdict}</p>
                {probe.results.length > 0 && (
                  <table className="mt-3 w-full text-left tabular-nums">
                    <thead className="text-xs text-muted">
                      <tr>
                        <th className="py-1 font-normal">{t("source.requested")}</th>
                        <th className="py-1 font-normal">{t("source.got")}</th>
                        <th className="py-1 font-normal">{t("source.resolution")}</th>
                        <th className="py-1 font-normal">{t("source.measured")}</th>
                      </tr>
                    </thead>
                    <tbody>
                      {probe.results.map((r) => (
                        <tr key={r.requested} className="border-t border-separator">
                          <td className="py-1.5">{r.requested}</td>
                          <td className="py-1.5">{r.opened ? r.actual_format : "—"}</td>
                          <td className="py-1.5">{r.opened ? `${r.width}×${r.height}` : "—"}</td>
                          <td className="py-1.5">{r.opened ? `${r.measured_fps.toFixed(1)} fps` : "—"}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                )}
              </div>
            )}
          </div>
        </Row>
      </Group>

      <Group title={t("source.output")}>
        <Row label={t("source.monitor")}>
          <Choose label={t("source.monitor")} value={String(s.monitor)} choices={monitorChoices} onChange={(v) => update({ monitor: Number(v) })} />
        </Row>
        <Row label={t("source.fullscreen")}>
          <Switch isSelected={s.fullscreen} onChange={(v) => update({ fullscreen: v })} aria-label={t("source.fullscreen")}>
            <Switch.Content>
              <Switch.Control>
                <Switch.Thumb />
              </Switch.Control>
            </Switch.Content>
          </Switch>
        </Row>
      </Group>
    </div>
  );
}
