// Thin client for the local Python API. The per-launch token is injected
// into index.html by the server; dev mode reads it from VITE_ALTYAZI_TOKEN.

const token =
  document.querySelector<HTMLMetaElement>('meta[name="altyazi-token"]')?.content ??
  (import.meta.env.VITE_ALTYAZI_TOKEN as string | undefined) ??
  "";

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

async function request<T>(method: string, path: string, body?: unknown): Promise<T> {
  const res = await fetch(`./api${path}`, {
    method,
    headers: {
      "X-Altyazi-Token": token,
      ...(body !== undefined ? { "Content-Type": "application/json" } : {}),
    },
    body: body !== undefined ? JSON.stringify(body) : undefined,
  });
  if (res.status === 204) return null as T;
  const type = res.headers.get("content-type") ?? "";
  const data = type.includes("application/json") ? await res.json() : await res.text();
  if (!res.ok) {
    const detail = typeof data === "object" && data && "detail" in data ? String(data.detail) : String(data);
    throw new ApiError(res.status, detail);
  }
  return data as T;
}

export const api = {
  get: <T>(path: string) => request<T>("GET", path),
  post: <T>(path: string, body?: unknown) => request<T>("POST", path, body ?? {}),
  put: <T>(path: string, body: unknown) => request<T>("PUT", path, body),
  patch: <T>(path: string, body: unknown) => request<T>("PATCH", path, body),
  del: <T>(path: string) => request<T>("DELETE", path),
  previewUrl: () => `./api/session/preview.jpg`,
  token,
};

export async function fetchPreview(): Promise<string | null> {
  const res = await fetch(`./api/session/preview.jpg?t=${Date.now()}`, {
    headers: { "X-Altyazi-Token": token },
  });
  if (res.status !== 200) return null;
  return URL.createObjectURL(await res.blob());
}

export async function download(path: string, filename: string): Promise<void> {
  const res = await fetch(`./api${path}`, { headers: { "X-Altyazi-Token": token } });
  if (!res.ok) throw new ApiError(res.status, await res.text());
  const url = URL.createObjectURL(await res.blob());
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

// --- shared types -----------------------------------------------------------

export type Theme = "system" | "light" | "dark";
export type Language = "tr" | "en";

export interface Settings {
  camera_index: number;
  width: number;
  height: number;
  fps: number;
  pixel_format: string;
  region: [number, number, number, number];
  text_threshold: number;
  ocr_interval_ms: number;
  min_ocr_score: number;
  ocr_det_size: number;
  ocr_model: "tiny" | "small";
  request_timeout_s: number;
  uncensored: boolean;
  context_lines: number;
  glossary: Record<string, string>;
  max_font_size: number;
  text_color: string;
  band_color: string;
  band_opacity: number;
  min_show_ms: number;
  active_pack: string;
  monitor: number;
  fullscreen: boolean;
}

export interface PackInfo {
  id: string;
  name: string;
  source: string;
  entries: number;
  size: number;
}

export interface KeyInfo {
  id: string;
  provider: string;
  masked: string;
  enabled: boolean;
  readable: boolean;
}

export interface ProviderInfo {
  id: string;
  title: string;
  url: string;
  default_model: string;
  model: string;
}

export interface Config {
  settings: Settings;
  defaults: Settings;
  keys: KeyInfo[];
  providers: ProviderInfo[];
  ui: { theme: Theme; language: Language };
}

export interface SessionStatus {
  state: "idle" | "starting" | "running" | "error";
  error: string | null;
  source: string;
  translators: string[];
  overlay_enabled: boolean;
  last_error: string | null;
  current: { english: string; turkish: string; provider: string } | null;
  stats: {
    uptime_s: number;
    fps_in: number;
    fps_out: number;
    ocr_ms: number;
    translate_ms: number;
    translations: number;
  } | null;
}

export interface SystemInfo {
  version: string;
  data_dir: string;
  offline_model: boolean;
  offline_model_dir: string;
  ocr_installed: boolean;
  keys: number;
}

export interface HistoryItem {
  t: number;
  wall: number;
  english: string;
  turkish: string;
  provider: string;
  ms: number;
  cached: boolean;
}

export interface Monitor {
  index: number;
  x: number;
  y: number;
  width: number;
  height: number;
}
