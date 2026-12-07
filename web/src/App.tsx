import {
  CircleInfo,
  ClockArrowRotateLeft,
  Display,
  Globe,
  Key,
  Moon,
  Palette,
  Books,
  SquareDashed,
  Sun,
  Tv,
  Video,
} from "@gravity-ui/icons";
import { Spinner, ToggleButton, ToggleButtonGroup } from "@heroui/react";
import { useEffect, useState, type ComponentType, type SVGProps } from "react";

import { api, type Config, type Theme } from "./api";
import { LanguageContext, useT, type TKey } from "./i18n";
import { About } from "./pages/About";
import { Appearance } from "./pages/Appearance";
import { History } from "./pages/History";
import { Keys } from "./pages/Keys";
import { Live } from "./pages/Live";
import { Packs } from "./pages/Packs";
import { RegionPage } from "./pages/Region";
import { Source } from "./pages/Source";
import { Translation } from "./pages/Translation";
import { useAppState } from "./state";
import { applyTheme, onSystemThemeChange } from "./theme";

type PageId =
  | "live"
  | "keys"
  | "source"
  | "region"
  | "appearance"
  | "translation"
  | "packs"
  | "history"
  | "about";

const NAV: { id: PageId; label: TKey; icon: ComponentType<SVGProps<SVGSVGElement>> }[] = [
  { id: "live", label: "nav.live", icon: Tv },
  { id: "keys", label: "nav.keys", icon: Key },
  { id: "source", label: "nav.source", icon: Video },
  { id: "region", label: "nav.region", icon: SquareDashed },
  { id: "appearance", label: "nav.appearance", icon: Palette },
  { id: "translation", label: "nav.translation", icon: Globe },
  { id: "packs", label: "nav.packs", icon: Books },
  { id: "history", label: "nav.history", icon: ClockArrowRotateLeft },
  { id: "about", label: "nav.about", icon: CircleInfo },
];

export default function App() {
  const { config, loadError } = useAppState();
  const language = config?.ui.language ?? "tr";
  const theme = config?.ui.theme ?? "system";

  useEffect(() => {
    applyTheme(theme);
    if (theme !== "system") return;
    return onSystemThemeChange(() => applyTheme("system"));
  }, [theme]);

  useEffect(() => {
    document.documentElement.lang = language;
  }, [language]);

  return (
    <LanguageContext.Provider value={language}>
      {config ? <Shell /> : <Loading error={loadError} />}
    </LanguageContext.Provider>
  );
}

function Loading({ error }: { error: string | null }) {
  return (
    <div className="grid h-full place-items-center text-muted">
      {error ? <p className="max-w-md text-center text-sm">{error}</p> : <Spinner />}
    </div>
  );
}

function Shell() {
  const t = useT();
  const [page, setPage] = useState<PageId>("live");

  return (
    <div className="flex h-full">
      <nav className="flex w-60 shrink-0 flex-col border-r border-separator bg-surface px-3 py-5" aria-label="Menu">
        <Brand />
        <ul className="mt-8 space-y-0.5">
          {NAV.map(({ id, label, icon: Icon }) => {
            const active = id === page;
            return (
              <li key={id}>
                <button
                  type="button"
                  onClick={() => setPage(id)}
                  aria-current={active ? "page" : undefined}
                  className={[
                    "flex w-full items-center gap-3 rounded-lg px-3 py-2 text-left text-sm transition-colors",
                    active
                      ? "bg-surface-secondary font-semibold text-foreground"
                      : "text-muted hover:bg-surface-secondary hover:text-foreground",
                  ].join(" ")}
                >
                  <Icon className={active ? "size-4 text-accent" : "size-4"} />
                  {t(label)}
                </button>
              </li>
            );
          })}
        </ul>
        <div className="mt-auto">
          <ThemeSwitch />
        </div>
      </nav>
      <main className="min-w-0 flex-1 overflow-y-auto">
        <div className="mx-auto max-w-[72rem] px-10 py-9">
          {page === "live" && <Live onNavigate={(p) => setPage(p as PageId)} />}
          {page === "keys" && <Keys />}
          {page === "source" && <Source />}
          {page === "region" && <RegionPage />}
          {page === "appearance" && <Appearance />}
          {page === "translation" && <Translation />}
          {page === "packs" && <Packs />}
          {page === "history" && <History />}
          {page === "about" && <About />}
        </div>
      </main>
    </div>
  );
}

/** Wordmark: a TV frame with a subtitle strip, the product in one glyph. */
function Brand() {
  const t = useT();
  return (
    <div className="flex items-center gap-3 px-2">
      <svg viewBox="0 0 64 64" className="size-9 shrink-0" aria-hidden>
        <rect x="4" y="10" width="56" height="40" rx="7" className="fill-screen" />
        <rect x="12" y="33" width="40" height="10" rx="2.5" className="fill-subtitle" />
        <rect x="18" y="36.5" width="28" height="3" rx="1.5" className="fill-screen" />
        <circle cx="50" cy="19" r="3.5" className="fill-tally" />
      </svg>
      <div className="leading-tight">
        <div className="text-[0.95rem] font-bold tracking-[-0.01em]">{t("app.title")}</div>
        <div className="text-xs text-muted">İngilizce › Türkçe</div>
      </div>
    </div>
  );
}

function ThemeSwitch() {
  const t = useT();
  const { config, setConfig } = useAppState();
  const theme = config?.ui.theme ?? "system";
  const set = async (value: Theme) => setConfig(await api.put<Config>("/ui", { theme: value }));

  return (
    <ToggleButtonGroup
      aria-label={t("appearance.uiTheme")}
      selectionMode="single"
      disallowEmptySelection
      selectedKeys={new Set([theme])}
      onSelectionChange={(keys) => {
        const value = [...keys][0] as Theme | undefined;
        if (value) void set(value);
      }}
      size="sm"
      className="w-full"
    >
      <ToggleButton id="light" aria-label={t("theme.light")} className="flex-1">
        <Sun className="size-4" />
      </ToggleButton>
      <ToggleButton id="system" aria-label={t("theme.system")} className="flex-1">
        <Display className="size-4" />
      </ToggleButton>
      <ToggleButton id="dark" aria-label={t("theme.dark")} className="flex-1">
        <Moon className="size-4" />
      </ToggleButton>
    </ToggleButtonGroup>
  );
}
