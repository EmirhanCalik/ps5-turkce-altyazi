import type { ReactNode } from "react";

/** Page header: one title and one plain sentence about what the page is for. */
export function PageHeader({ title, lead, actions }: { title: string; lead?: string; actions?: ReactNode }) {
  return (
    <header className="mb-8 flex flex-wrap items-end justify-between gap-4">
      <div className="max-w-2xl">
        <h1 className="text-[1.75rem] leading-tight font-semibold tracking-[-0.01em]">{title}</h1>
        {lead && <p className="mt-2 text-[0.95rem] leading-relaxed text-muted">{lead}</p>}
      </div>
      {actions && <div className="flex items-center gap-2">{actions}</div>}
    </header>
  );
}

/** A group of related settings, separated by a hairline instead of a card. */
export function Group({ title, lead, children }: { title?: string; lead?: string; children: ReactNode }) {
  return (
    <section className="border-t border-separator py-6 first-of-type:border-t-0 first-of-type:pt-0">
      {title && <h2 className="text-base font-semibold">{title}</h2>}
      {lead && <p className="mt-1 max-w-2xl text-sm text-muted">{lead}</p>}
      <div className={title || lead ? "mt-5 space-y-5" : "space-y-5"}>{children}</div>
    </section>
  );
}

/** Label on the left, control on the right; stacks on narrow windows. */
export function Row({ label, hint, children }: { label: string; hint?: string; children: ReactNode }) {
  return (
    <div className="grid items-center gap-2 md:grid-cols-[minmax(12rem,16rem)_1fr] md:gap-8">
      <div>
        <div className="text-sm font-medium">{label}</div>
        {hint && <div className="mt-0.5 text-xs text-muted">{hint}</div>}
      </div>
      <div className="min-w-0">{children}</div>
    </div>
  );
}
