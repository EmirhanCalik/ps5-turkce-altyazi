import { ArrowUpRightFromSquare } from "@gravity-ui/icons";

import { Group, PageHeader, Row } from "../components/Section";
import { useT } from "../i18n";
import { useAppState } from "../state";

const REPO = "https://github.com/EmirhanCalik/ps5-turkce-altyazi";

const CREDITS: [string, string, string][] = [
  ["OPUS-MT en-tr", "Helsinki-NLP · CC-BY 4.0", "https://huggingface.co/Helsinki-NLP/opus-mt-tc-big-en-tr"],
  ["RapidOCR", "Apache-2.0", "https://github.com/RapidAI/RapidOCR"],
  ["CTranslate2", "MIT", "https://github.com/OpenNMT/CTranslate2"],
  ["OpenCV", "Apache-2.0", "https://opencv.org"],
  ["HeroUI", "MIT", "https://heroui.com"],
  ["FastAPI · pywebview", "MIT · BSD-3", "https://fastapi.tiangolo.com"],
];

export function About() {
  const t = useT();
  const { system } = useAppState();

  return (
    <div>
      <PageHeader title={t("about.title")} lead={t("about.lead")} />

      <Group>
        <Row label={t("about.version")}>
          <span className="text-sm tabular-nums">{system?.version ?? "—"}</span>
        </Row>
        <Row label={t("about.dataDir")}>
          <code className="text-sm break-all">{system?.data_dir ?? "—"}</code>
        </Row>
        <Row label={t("about.source")}>
          <ExternalLink href={REPO}>github.com/EmirhanCalik/ps5-turkce-altyazi</ExternalLink>
        </Row>
      </Group>

      <Group title={t("about.shortcuts")}>
        <Row label={t("about.shortcutQuit")}>
          <span className="flex gap-1.5">
            <Kbd>Q</Kbd>
            <Kbd>Esc</Kbd>
          </span>
        </Row>
        <Row label={t("about.shortcutToggle")}>
          <Kbd>Space</Kbd>
        </Row>
      </Group>

      <Group title={t("about.credits")}>
        {CREDITS.map(([name, license, url]) => (
          <Row key={name} label={name}>
            <ExternalLink href={url}>{license}</ExternalLink>
          </Row>
        ))}
      </Group>
    </div>
  );
}

function ExternalLink({ href, children }: { href: string; children: React.ReactNode }) {
  return (
    <a href={href} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1.5 text-sm hover:underline">
      {children}
      <ArrowUpRightFromSquare className="size-3.5 text-muted" />
    </a>
  );
}

function Kbd({ children }: { children: React.ReactNode }) {
  return (
    <kbd className="rounded-md border border-border bg-surface-secondary px-2 py-0.5 font-sans text-xs font-semibold">
      {children}
    </kbd>
  );
}
