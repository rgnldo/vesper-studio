import { useEffect, useRef, useState } from "react";
import { Button, Card, Check, DraftBar, Field, LiveBadge, Note, PageHeader, Pill, Select, Switch, TextInput } from "../components/ui";
import { useActions, useDraft } from "../lib/actions";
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
  const { run, isPending, anyPending } = useActions(onState, toast);

  // Ajustes do GNOME (funções do GNOME Tweaks assumidas pelo Vesper)
  const dt = (state.desktop_tweaks ?? {}) as Json;
  const dtButtons = (dt.buttons ?? {}) as Record<string, boolean>;
  const [scale, setScale] = useState<number>(Number(dt.text_scaling ?? 1));
  useEffect(() => {
    setScale(Number(dt.text_scaling ?? 1));
  }, [dt.text_scaling]);

  const tweaksCall = (body: Json, key: string, fallback: string) =>
    run(key, () => api("/api/desktop-tweaks", { method: "POST", body }), fallback);

  // Cliques seguidos antes da resposta do GNOME partem do último pedido, não
  // do estado (ainda antigo) vindo do servidor: nenhuma alteração se perde.
  const buttonsRef = useRef({
    minimize: Boolean(dtButtons.minimize),
    maximize: Boolean(dtButtons.maximize),
    close: Boolean(dtButtons.close),
  });
  const buttonsBusy = anyPending("dt:buttons");
  useEffect(() => {
    if (!buttonsBusy) {
      buttonsRef.current = {
        minimize: Boolean(dtButtons.minimize),
        maximize: Boolean(dtButtons.maximize),
        close: Boolean(dtButtons.close),
      };
    }
  }, [buttonsBusy, dtButtons.minimize, dtButtons.maximize, dtButtons.close]);

  const toggleTitlebarButton = (name: string, checked: boolean) => {
    const next = { ...buttonsRef.current, [name]: checked };
    if (!next.minimize && !next.maximize && !next.close) {
      toast("Mantenha ao menos um botão na barra de título.", "error", 5000);
      return;
    }
    buttonsRef.current = next;
    void tweaksCall({ buttons: next }, `dt:buttons:${name}:${Date.now()}`, "Botões da barra de título atualizados.");
  };

  const commitScale = () => {
    const target = Math.round(scale * 100) / 100;
    if (Math.abs(target - Number(dt.text_scaling ?? 1)) < 0.001) return;
    void tweaksCall({ text_scaling: target }, "dt:scale", "Escala de texto atualizada.");
  };

  // Fontes (GNOME Tweaks › Fontes): rascunho local até clicar em Salvar.
  const fontsDraft = useDraft(fontsFromState(dt));
  const fonts = fontsDraft.draft;
  const fontsDirty = fontsDraft.dirty;
  const setFontField = fontsDraft.set;

  const saveFonts = () => {
    if (!fontsDirty) return;
    void run(
      "fonts",
      () => api("/api/desktop-tweaks", { method: "POST", body: { fonts: fontsDraft.changes } }),
      "Fontes atualizadas.",
      fontsDraft.discard,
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
        aside={<LiveBadge />}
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
              disabled={isPending("dt:scale")}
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
        aside={fontsDirty && <Pill tone="warn">Não salvo</Pill>}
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
          <DraftBar
            dirty={fontsDirty}
            busy={isPending("fonts")}
            onDiscard={fontsDraft.discard}
            onSave={saveFonts}
            saveLabel="Salvar fontes"
          />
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
                          <p className="mt-0.5 truncate text-xs text-slate-400" title={detail}>
                            {detail}
                          </p>
                        )}
                      </div>
                      <div className="flex flex-wrap items-center justify-between gap-3">
                        <div className="flex items-center gap-2">
                          <span className="text-xs text-slate-400">Iniciar</span>
                          <Switch
                            checked={Boolean(item.enabled)}
                            disabled={isPending(`startup-toggle:${id}`)}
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
                          disabled={isPending(`startup-remove:${id}`)}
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
                disabled={!chosenCandidate || isPending(`startup-add:${chosenCandidate}`)}
                className="shrink-0"
              >
                {isPending(`startup-add:${chosenCandidate}`) ? "Adicionando…" : "Adicionar"}
              </Button>
            </div>
            <div className="flex items-center gap-3 text-xs tracking-wide text-slate-400 uppercase">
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
                disabled={isPending("startup-custom") || !customCommand.trim()}
              >
                {isPending("startup-custom") ? "Adicionando…" : "Adicionar comando"}
              </Button>
            </div>
          </div>
        </div>
      </Card>
    </div>
  );
}
