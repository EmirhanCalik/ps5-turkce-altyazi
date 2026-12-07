import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from "react";

import { api, type Config, type SystemInfo } from "./api";

interface AppState {
  config: Config | null;
  system: SystemInfo | null;
  setConfig: (config: Config) => void;
  refresh: () => Promise<void>;
  refreshSystem: () => Promise<void>;
  loadError: string | null;
}

const StateContext = createContext<AppState | null>(null);

export function AppStateProvider({ children }: { children: ReactNode }) {
  const [config, setConfig] = useState<Config | null>(null);
  const [system, setSystem] = useState<SystemInfo | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);

  const refresh = useCallback(async () => {
    try {
      setConfig(await api.get<Config>("/config"));
      setLoadError(null);
    } catch (err) {
      setLoadError(String(err));
    }
  }, []);

  const refreshSystem = useCallback(async () => {
    try {
      setSystem(await api.get<SystemInfo>("/system"));
    } catch {
      /* shown elsewhere */
    }
  }, []);

  useEffect(() => {
    void refresh();
    void refreshSystem();
  }, [refresh, refreshSystem]);

  return (
    <StateContext.Provider value={{ config, system, setConfig, refresh, refreshSystem, loadError }}>
      {children}
    </StateContext.Provider>
  );
}

export function useAppState(): AppState {
  const value = useContext(StateContext);
  if (!value) throw new Error("useAppState outside provider");
  return value;
}

/** Save a settings patch and update the shared config. */
export function useSaveSettings() {
  const { setConfig } = useAppState();
  return useCallback(
    async (patch: Partial<Config["settings"]>) => {
      setConfig(await api.put<Config>("/settings", patch));
    },
    [setConfig],
  );
}
