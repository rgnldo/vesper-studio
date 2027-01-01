import { useEffect, useRef, useState } from "react";
import { Button, Card, Check, Field, Note, PageHeader, Pill, Select, Switch, TextInput } from "../components/ui";
import { api } from "../lib/api";
import type { AppState, Json, ToastKind } from "../lib/types";

type ShowToast = (text: string, kind?: ToastKind, duration?: number) => void;

interface Props {
  state: AppState;
  onState: (state: AppState) => void;
  toast: ShowToast;
}

interface FontsDraft {
  interface: string;
  document: string;
  monospace: string;
  titlebar: string;
  antialiasing: string;
  hinting: string;
  titlebar_uses_system: boolean;
}

type FontTextKey = Exclude<keyof FontsDraft, "titlebar_uses_system">;

const FONT_FIELDS: { field: FontTextKey; label: string; placeholder: string }[] = [
  { field: "interface", label: "Fonte da interface", placeholder: "Cantarell 11" },
  { field: "document", label: "Fonte de documentos", placeholder: "Cantarell 11" },
  { field: "monospace", label: "Fonte monoespaçada", placeholder: "Source Code Pro 11" },
  { field: "titlebar", label: "Títulos de janela (legado)", placeholder: "Cantarell Bold 11" },
];

const AA_OPTIONS = [
  { value: "none", label: "Nenhuma" },
  { value: "grayscale", label: "Escala de cinza" },
  { value: "rgba", label: "Subpixel (RGBA)" },
];

const HINTING_OPTIONS = [
  { value: "none", label: "Nenhum" },
  { value: "slight", label: "Leve" },
  { value: "medium", label: "Médio" },
  { value: "full", label: "Completo" },
];

function fontsFromState(dt: Json): FontsDraft {
  const fonts = (dt.fonts ?? {}) as Json;
  return {
    interface: String(fonts.interface ?? ""),
    document: String(fonts.document ?? ""),
    monospace: String(fonts.monospace ?? ""),
    titlebar: String(fonts.titlebar ?? ""),
    antialiasing: String(fonts.antialiasing ?? "grayscale"),
    hinting: String(fonts.hinting ?? "slight"),
    titlebar_uses_system: Boolean(fonts.titlebar_uses_system),
  };
}

/** Cartões de ajustes do GNOME (janela, fontes e inicialização) na aba Temas. */
export function GnomeTweaks({ state, onState, toast }: Props) {
  const [pending, setPending] = useState("");

  const run = async (
    key: string,
    loader: () => Promise<{ state?: AppState; message?: string }>,
    fallback: string,
  ) => {
    setPending(key);
    try {
      const result = await loader();
      if (result.state) onState(result.state);
      toast(result.message || fallback, "success", 9000);
    } catch (err) {
      toast(err instanceof Error ? err.message : fallback, "error", 9000);
    } finally {
      setPending("");
    }
  };

  // Ajustes do GNOME (funções do GNOME Tweaks assumidas pelo Vesper)
  const dt = (state.desktop_tweaks ?? {}) as Json;
  const dtButtons = (dt.buttons ?? {}) as Record<string, boolean>;
  const [scale, setScale] = useState<number>(Number(dt.text_scaling ?? 1));
  useEffect(() => {
    setScale(Number(dt.text_scaling ?? 1));
  }, [dt.text_scaling]);

  const tweaksCall = (body: Json, key: string, fallback: string) =>
    run(key, () => api("/api/desktop-tweaks", { method: "POST", body }), fallback);

  const toggleTitlebarButton = (name: string, checked: boolean) => {
    const next = {
      minimize: Boolean(dtButtons.minimize),
      maximize: Boolean(dtButtons.maximize),
      close: Boolean(dtButtons.close),
      [name]: checked,
    };
    if (!next.minimize && !next.maximize && !next.close) {
      toast("Mantenha ao menos um botão na barra de título.", "error", 5000);
      return;
    }
    void tweaksCall({ buttons: next }, `dt:${name}`, "Botões da barra de título atualizados.");
  };

  const commitScale = () => {
    const target = Math.round(scale * 100) / 100;
    if (Math.abs(target - Number(dt.text_scaling ?? 1)) < 0.001) return;
    void tweaksCall({ text_scaling: target }, "dt:scale", "Escala de texto atualizada.");
  };

  // Fontes (GNOME Tweaks › Fontes): rascunho local até clicar em Salvar fontes.
  const [fonts, setFonts] = useState<FontsDraft>(() => fontsFromState(dt));
  const fontsFromDt = fontsFromState(dt);
  const fontsKey = JSON.stringify(fontsFromDt);
  const fontsDirty = JSON.stringify(fonts) !== fontsKey;
  const fontsDirtyRef = useRef(false);
  fontsDirtyRef.current = fontsDirty;
  useEffect(() => {
    if (!fontsDirtyRef.current) setFonts(fontsFromState(dt));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [fontsKey]);

  const setFontField = <K extends keyof FontsDraft>(field: K, value: FontsDraft[K]) =>
    setFonts((prev) => ({ ...prev, [field]: value }));

  const saveFonts = () => {
    const base = fontsFromState(dt);
    const diff: Json = {};
    for (const key of Object.keys(fonts) as (keyof FontsDraft)[]) {
      if (fonts[key] !== base[key]) diff[key] = fonts[key];
    }
    if (!Object.keys(diff).length) return;
    void run(
      "fonts",
      () => api("/api/desktop-tweaks", { method: "POST", body: { fonts: diff } }),
      "Fontes atualizadas.",
    );
  };

  // Inicialização automática (GNOME Tweaks › Aplicativos de inicialização)
  const startup = (state.startup ?? {}) as Json;
  const startupItems: Json[] = startup.items ?? [];
  const startupCandidates: Json[] = startup.candidates ?? [];
  const [startupCandidate, setStartupCandidate] = useState("");
  const [customName, setCustomName] = useState("");
  const [customCommand, setCustomCommand] = useState("");
  const usedIds = new Set(startupItems.map((item) => String(item.id)));
  const availableCandidates = startupCandidates.filter(
    (item) => !usedIds.has(String(item.id)),
  );
  const chosenCandidate = availableCandidates.some(
    (item) => String(item.id) === startupCandidate,
  )
    ? startupCandidate
    : "";

  const addInstalled = () => {
    if (!chosenCandidate) {
      toast("Escolha um aplicativo instalado.", "error", 4000);
      return;
    }
    void run(
      `startup-add:${chosenCandidate}`,
      async () => {
        const result = await api<{ state?: AppState; message?: string }>(
          "/api/startup-apps/add",
          { method: "POST", body: { id: chosenCandidate } },
        );
        setStartupCandidate("");
        return result;
      },
      "Aplicativo adicionado à inicialização.",
    );
  };

  const addCustom = () => {
    const command = customCommand.trim();
    if (!command) {
      toast("Informe o comando do aplicativo.", "error", 4000);
      return;
    }
    const name = customName.trim() || command.split(/\s+/)[0];
    void run(
      "startup-custom",
      async () => {
        const result = await api<{ state?: AppState; message?: string }>(
          "/api/startup-apps/add",
          { method: "POST", body: { name, command } },
        );
        setCustomName("");
        setCustomCommand("");
        return result;
      },
      "Aplicativo adicionado à inicialização.",
    );
  };

  return (
    <div className="grid grid-cols-1 gap-5 md:grid-cols-2">
      <PageHeader title="Ajustes" description="Personalize as janelas, a leitura e os aplicativos que abrem ao entrar no GNOME." />
      <Card
        wide
        title="Janelas e barra superior"
        aside={<Pill>Aplicação imediata</Pill>}
      >
        <div className="grid gap-5 md:grid-cols-3">
          <div>
            <span className="mb-2 block text-xs font-medium tracking-wide text-slate-400 uppercase">
              Botões da barra de título
            </span>
            <div className="flex flex-col gap-2">
              {(
                [
                  ["minimize", "Minimizar"],
                  ["maximize", "Maximizar"],
                  ["close", "Fechar"],
                ] as const
              ).map(([name, label]) => (
                <Check
                  key={name}
                  checked={Boolean(dtButtons[name])}
                  onChange={(value) => toggleTitlebarButton(name, value)}
                  label={label}
                />
              ))}
            </div>
          </div>
          <div>
            <span className="mb-2 block text-xs font-medium tracking-wide text-slate-400 uppercase">
              Escala de texto · {scale.toFixed(2)}×
            </span>
            <input
              type="range"
              aria-label="Escala de texto"
              min={0.8}
              max={2}
              step={0.05}
              value={scale}
              disabled={pending === "dt:scale"}
              onChange={(event) => setScale(Number(event.target.value))}
              onPointerUp={() => commitScale()}
              onKeyUp={() => commitScale()}
              onBlur={() => commitScale()}
              className="w-full accent-indigo-500"
            />
            <Note>1,00× é o padrão do GNOME. Aplicado em todo o sistema.</Note>
          </div>
          <div>
            <span className="mb-2 block text-xs font-medium tracking-wide text-slate-400 uppercase">
              Barra superior
            </span>
            <div className="flex flex-col gap-2">
              {(
                [
                  ["clock_show_seconds", "Segundos no relógio"],
                  ["clock_show_weekday", "Dia da semana no relógio"],
                  ["clock_show_date", "Data no relógio"],
                  ["battery_percentage", "Porcentagem da bateria"],
                ] as const
              ).map(([field, label]) => (
                <Check
                  key={field}
                  checked={Boolean(dt[field])}
                  onChange={(value) =>
                    void tweaksCall(
                      { [field]: value },
                      `dt:${field}`,
                      "Ajuste da barra superior atualizado.",
                    )
                  }
                  label={label}
                />
              ))}
            </div>
          </div>
        </div>
      </Card>

      <Card
        wide
        title="Fontes"
        subtitle="Informe a família e o tamanho, por exemplo: Adwaita Sans 11."
        aside={fontsDirty && <Pill tone="warn">Alterações pendentes</Pill>}
      >
        <div className="grid gap-4">
          <div className="grid gap-4 sm:grid-cols-2">
            {FONT_FIELDS.map(({ field, label, placeholder }) => (
              <Field key={field} label={label}>
                <TextInput
                  value={fonts[field]}
                  placeholder={placeholder}
                  spellCheck={false}
                  autoComplete="off"
                  disabled={field === "titlebar" && fonts.titlebar_uses_system}
                  onChange={(event) => setFontField(field, event.target.value)}
                />
              </Field>
            ))}
          </div>
          <Check
            checked={fonts.titlebar_uses_system}
            onChange={(value) => setFontField("titlebar_uses_system", value)}
            label="Usar a fonte padrão do sistema nos títulos de janela (legado)"
          />
          <div className="grid gap-4 sm:grid-cols-2">
            <Field label="Suavização (antialiasing)">
              <Select
                value={fonts.antialiasing}
                onChange={(event) => setFontField("antialiasing", event.target.value)}
              >
                {AA_OPTIONS.map((entry) => (
                  <option key={entry.value} value={entry.value}>
                    {entry.label}
                  </option>
                ))}
              </Select>
            </Field>
            <Field label="Hinting">
              <Select
                value={fonts.hinting}
                onChange={(event) => setFontField("hinting", event.target.value)}
              >
                {HINTING_OPTIONS.map((entry) => (
                  <option key={entry.value} value={entry.value}>
                    {entry.label}
                  </option>
                ))}
              </Select>
            </Field>
          </div>
          <div className="flex flex-wrap items-center gap-3">
            <Button variant="primary" onClick={saveFonts} disabled={!fontsDirty || pending === "fonts"}>
              {pending === "fonts" ? "Salvando…" : "Salvar fontes"}
            </Button>
            <Button disabled={!fontsDirty || pending === "fonts"} onClick={() => setFonts(fontsFromDt)}>Descartar</Button>
          </div>
        </div>
      </Card>

      <Card
        wide
        title="Inicialização automática"
        subtitle="Escolha quais aplicativos abrir ao entrar no GNOME."
        aside={<Pill>{startupItems.filter((item) => item.enabled).length} de {startupItems.length} ativos</Pill>}
      >
        <div className="grid grid-cols-1 items-start gap-5 lg:grid-cols-2">
          <div className="grid min-w-0 grid-cols-1 gap-3">
            <span className="block text-xs font-medium tracking-wide text-slate-400 uppercase">
              Iniciar com a sessão
            </span>
            {startupItems.length === 0 ? (
              <Note>Nenhum aplicativo inicia automaticamente com a sessão.</Note>
            ) : (
              <ul className="flex min-w-0 flex-col gap-2">
                {startupItems.map((item) => {
                  const id = String(item.id);
                  const name = String(item.name ?? id);
                  const detail = String(item.comment || item.exec || "");
                  return (
                    <li
                      key={id}
                      className="grid min-w-0 grid-cols-1 items-center gap-3 rounded-xl border border-slate-800 bg-slate-950/50 px-3.5 py-3 sm:grid-cols-[minmax(0,1fr)_auto]"
                    >
                <div className="min-w-0 flex-1">
                        <p className="truncate text-sm font-medium text-slate-100" title={name}>
                          {name}
                        </p>
                        {detail && (
                          <p className="mt-0.5 truncate text-[11px] text-slate-500" title={detail}>
                            {detail}
                          </p>
                        )}
                      </div>
                      <div className="flex flex-wrap items-center justify-between gap-3">
                        <div className="flex items-center gap-2">
                          <span className="text-xs text-slate-400">Iniciar</span>
                          <Switch
                            checked={Boolean(item.enabled)}
                            disabled={pending === `startup-toggle:${id}`}
                            label={`Iniciar ${name} com a sessão`}
                            onChange={(value) =>
                              void run(
                                `startup-toggle:${id}`,
                                () =>
                                  api("/api/startup-apps/toggle", {
                                    method: "POST",
                                    body: { id, enabled: value },
                                  }),
                                "Inicialização atualizada.",
                              )
                            }
                          />
                        </div>
                        <Button
                          disabled={pending === `startup-remove:${id}`}
                          onClick={() =>
                            void run(
                              `startup-remove:${id}`,
                              () =>
                                api("/api/startup-apps/remove", {
                                  method: "POST",
                                  body: { id },
                                }),
                              "Aplicativo removido da inicialização.",
                            )
                          }
                          className="px-2.5 py-1.5 text-xs"
                        >
                          Remover
                        </Button>
                      </div>
                    </li>
                  );
                })}
              </ul>
            )}
          </div>

          <div className="grid min-w-0 grid-cols-1 gap-4 rounded-xl border border-slate-800/70 bg-slate-950/30 p-4">
            <span className="block text-xs font-medium tracking-wide text-slate-400 uppercase">
              Adicionar à inicialização
            </span>
            <div className="flex flex-col gap-2 sm:flex-row sm:items-end">
              <div className="min-w-0 flex-1">
                <Field label="Aplicativo instalado">
                  <Select
                    value={chosenCandidate}
                    onChange={(event) => setStartupCandidate(event.target.value)}
                  >
                    <option value="">Escolha um aplicativo…</option>
                    {availableCandidates.map((item) => (
                      <option key={String(item.id)} value={String(item.id)}>
                        {String(item.name)}
                        {item.comment ? ` — ${String(item.comment)}` : ""}
                      </option>
                    ))}
                  </Select>
                </Field>
              </div>
              <Button
                variant="primary"
                onClick={addInstalled}
                disabled={!chosenCandidate || pending === `startup-add:${chosenCandidate}`}
                className="shrink-0"
              >
                {pending === `startup-add:${chosenCandidate}` ? "Adicionando…" : "Adicionar"}
              </Button>
            </div>
            <div className="flex items-center gap-3 text-[11px] tracking-wide text-slate-500 uppercase">
              <span className="h-px flex-1 bg-slate-800" />
              ou comando próprio
              <span className="h-px flex-1 bg-slate-800" />
            </div>
            <div className="grid gap-3 sm:grid-cols-2">
              <Field label="Nome (opcional)">
                <TextInput
                  value={customName}
                  placeholder="Meu aplicativo"
                  onChange={(event) => setCustomName(event.target.value)}
                />
              </Field>
              <Field label="Comando">
                <TextInput
                  value={customCommand}
                  placeholder="flatpak run org.exemplo.App"
                  spellCheck={false}
                  autoComplete="off"
                  onChange={(event) => setCustomCommand(event.target.value)}
                  onKeyDown={(event) => {
                    if (event.key === "Enter") addCustom();
                  }}
                />
              </Field>
            </div>
            <div>
              <Button
                onClick={addCustom}
                disabled={pending === "startup-custom" || !customCommand.trim()}
              >
                {pending === "startup-custom" ? "Adicionando…" : "Adicionar comando"}
              </Button>
            </div>
          </div>
        </div>
      </Card>
    </div>
  );
}
