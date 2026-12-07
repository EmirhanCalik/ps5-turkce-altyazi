import { ArrowDown, ArrowUp, ArrowUpRightFromSquare, Plus, TrashBin } from "@gravity-ui/icons";
import { Button, Input, Spinner, Switch, TextField, toast } from "@heroui/react";
import { useState } from "react";

import { api, type Config, type KeyInfo, type ProviderInfo } from "../api";
import { PageHeader } from "../components/Section";
import { useT } from "../i18n";
import { useAppState } from "../state";

interface TestResult {
  ok: boolean;
  ms: number;
  text?: string;
  error?: string;
  model: string;
}

export function Keys() {
  const t = useT();
  const { config, setConfig, refreshSystem } = useAppState();
  if (!config) return null;

  const move = async (index: number, delta: number) => {
    const order = config.providers.map((p) => p.id);
    const target = index + delta;
    if (target < 0 || target >= order.length) return;
    [order[index], order[target]] = [order[target], order[index]];
    setConfig(await api.put<Config>("/order", { order }));
  };

  return (
    <div>
      <PageHeader title={t("keys.title")} lead={t("keys.lead")} />
      <ol className="space-y-4">
        {config.providers.map((provider, index) => (
          <ProviderBlock
            key={provider.id}
            position={index + 1}
            provider={provider}
            keys={config.keys.filter((k) => k.provider === provider.id)}
            onUp={index > 0 ? () => move(index, -1) : undefined}
            onDown={index < config.providers.length - 1 ? () => move(index, 1) : undefined}
            onChange={(c) => {
              setConfig(c);
              void refreshSystem();
            }}
          />
        ))}
      </ol>
    </div>
  );
}

function ProviderBlock({
  position,
  provider,
  keys,
  onUp,
  onDown,
  onChange,
}: {
  position: number;
  provider: ProviderInfo;
  keys: KeyInfo[];
  onUp?: () => void;
  onDown?: () => void;
  onChange: (config: Config) => void;
}) {
  const t = useT();
  const [draft, setDraft] = useState("");
  const [model, setModel] = useState(provider.model === provider.default_model ? "" : provider.model);
  const [adding, setAdding] = useState(false);

  const add = async () => {
    setAdding(true);
    try {
      onChange(await api.post<Config>("/keys", { provider: provider.id, key: draft }));
      setDraft("");
      toast.success(t("keys.added"));
    } catch (err) {
      toast.danger((err as Error).message);
    } finally {
      setAdding(false);
    }
  };

  const saveModel = async () => {
    const value = model.trim();
    const current = provider.model === provider.default_model ? "" : provider.model;
    if (value === current) return;
    onChange(await api.put<Config>(`/models/${provider.id}`, { model: value || null }));
    toast.success(t("common.saved"));
  };

  return (
    <li className="rounded-xl border border-border bg-surface">
      <div className="flex flex-wrap items-center gap-3 border-b border-separator px-5 py-3.5">
        {/* The order is real: translators are tried top to bottom. */}
        <span className="grid size-6 place-items-center rounded-md bg-surface-secondary text-xs font-bold tabular-nums text-muted">
          {position}
        </span>
        <h2 className="text-base font-semibold">{provider.title}</h2>
        <span className="text-xs text-muted">{keys.filter((k) => k.enabled).length} / {keys.length}</span>
        <a
          href={provider.url}
          target="_blank"
          rel="noreferrer"
          className="ml-auto inline-flex items-center gap-1.5 text-sm text-muted hover:text-foreground"
        >
          {t("keys.getKey")}
          <ArrowUpRightFromSquare className="size-3.5" />
        </a>
        <div className="flex gap-1">
          <Button size="sm" variant="ghost" isIconOnly aria-label={t("keys.up")} isDisabled={!onUp} onPress={onUp}>
            <ArrowUp className="size-4" />
          </Button>
          <Button size="sm" variant="ghost" isIconOnly aria-label={t("keys.down")} isDisabled={!onDown} onPress={onDown}>
            <ArrowDown className="size-4" />
          </Button>
        </div>
      </div>

      <div className="space-y-1 px-5 py-3">
        {keys.length === 0 && <p className="py-1 text-sm text-muted">{t("keys.empty")}</p>}
        {keys.map((key) => (
          <KeyRow key={key.id} item={key} onChange={onChange} />
        ))}
      </div>

      <form
        className="grid gap-3 border-t border-separator px-5 py-4 md:grid-cols-[1fr_auto_16rem]"
        autoComplete="off"
        onSubmit={(e) => {
          e.preventDefault();
          if (draft.trim()) void add();
        }}
      >
        <TextField value={draft} onChange={setDraft} type="password" aria-label={t("keys.placeholder")}>
          <Input placeholder={t("keys.placeholder")} autoComplete="new-password" />
        </TextField>
        <Button type="submit" variant="secondary" isDisabled={!draft.trim() || adding}>
          <Plus className="size-4" />
          {t("keys.add")}
        </Button>
        <TextField value={model} onChange={setModel} aria-label={t("keys.model")}>
          <Input placeholder={provider.default_model} onBlur={saveModel} title={t("keys.modelHint")} />
        </TextField>
      </form>
    </li>
  );
}

function KeyRow({ item, onChange }: { item: KeyInfo; onChange: (config: Config) => void }) {
  const t = useT();
  const [testing, setTesting] = useState(false);
  const [result, setResult] = useState<TestResult | null>(null);

  const test = async () => {
    setTesting(true);
    setResult(null);
    try {
      setResult(await api.post<TestResult>(`/keys/${item.id}/test`));
    } finally {
      setTesting(false);
    }
  };

  const remove = async () => {
    onChange(await api.del<Config>(`/keys/${item.id}`));
    toast(t("keys.removed"));
  };

  const toggle = async (enabled: boolean) => {
    onChange(await api.patch<Config>(`/keys/${item.id}`, { enabled }));
  };

  return (
    <div className="flex flex-wrap items-center gap-x-4 gap-y-1 py-1.5">
      <Switch isSelected={item.enabled} onChange={toggle} aria-label={t("keys.enabled")} size="sm">
        <Switch.Content>
          <Switch.Control>
            <Switch.Thumb />
          </Switch.Control>
        </Switch.Content>
      </Switch>
      <code className={item.enabled ? "text-sm" : "text-sm text-muted line-through"}>{item.masked}</code>
      {!item.readable && <span className="text-xs text-danger">{t("keys.unreadable")}</span>}
      <div className="min-w-0 flex-1 truncate text-sm" title={result?.text ?? result?.error}>
        {testing && <Spinner size="sm" />}
        {result?.ok && (
          <span className="text-success">
            {t("keys.testOk")} · {result.ms} ms · <span className="text-muted">{result.text}</span>
          </span>
        )}
        {result && !result.ok && (
          <span className="text-danger">
            {t("keys.testFail")}: {result.error}
          </span>
        )}
      </div>
      <Button size="sm" variant="ghost" onPress={test} isDisabled={testing || !item.readable}>
        {t("common.test")}
      </Button>
      <Button size="sm" variant="ghost" isIconOnly aria-label={t("common.delete")} onPress={remove}>
        <TrashBin className="size-4" />
      </Button>
    </div>
  );
}
