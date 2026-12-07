import type { SessionStatus } from "../api";
import { useT } from "../i18n";

/** The broadcast "on air" light. Pulses only while live. */
export function Tally({ state }: { state: SessionStatus["state"] }) {
  const t = useT();
  const live = state === "running";
  const label = {
    running: t("live.onAir"),
    starting: t("live.starting"),
    error: t("live.error"),
    idle: t("live.idle"),
  }[state];
  return (
    <span
      className={[
        "inline-flex items-center gap-2 rounded-full px-3 py-1 text-sm font-semibold",
        live ? "bg-tally text-white" : "bg-surface-secondary text-muted",
      ].join(" ")}
      role="status"
    >
      <span
        className={[
          "size-2 rounded-full",
          live ? "tally-live bg-white" : state === "error" ? "bg-danger" : state === "starting" ? "bg-warning" : "bg-muted",
        ].join(" ")}
      />
      {label}
    </span>
  );
}
