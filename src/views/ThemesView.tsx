import { useEffect, useRef, useState } from "react";
import { Button, Card, Check, Field, Note, PageHeader, Pill, Select } from "../components/ui";
import { api, authorialPreviewUrl } from "../lib/api";
import { themeDiff } from "../lib/format";
import type { AppState, Json, ToastKind } from "../lib/types";

type ShowToast = (text: string, kind?: ToastKind, duration?: number) => void;

interface ThemeDraft {
  gtk_theme: string;
  shell_theme: string;
  icon_theme: string;
  cursor_theme: string;
  color_scheme: string;
  accent_color: string;
}

function draftFromState(state: AppState): ThemeDraft {
  const current = state.theme.current as Record<string, string>;
  return {
    gtk_theme: current.gtk_theme ?? "",
    shell_theme: current.shell_theme ?? "",
    icon_theme: current.icon_theme ?? "",
    cursor_theme: current.cursor_theme ?? "",
    color_scheme: current.color_scheme ?? "default",
    accent_color: current.accent_color ?? "slate",
  };
}

export function ThemesView({
  state,
  onState,
  toast,
}: {
  state: AppState;
  onState: (state: AppState) => void;
  toast: ShowToast;
}) {
  const { theme } = state;
  const options = theme.options as Json;
  const current = theme.current as Record<string, string>;
  const [draft, setDraft] = useState<ThemeDraft>(() => draftFromState(state));
  const [busy, setBusy] = useState(false);
  const [pending, setPending] = useState("");

  const dirty = Object.keys(themeDiff(current, draft)).length > 0;
  const dirtyRef = useRef(dirty);
  dirtyRef.current = dirty;

  // Ressincroniza o rascunho quando o sistema muda e não há edição pendente.
  useEffect(() => {
    if (!dirtyRef.current) setDraft(draftFromState(state));
  }, [theme.current, state]);

  const setField = (field: keyof ThemeDraft, value: string) =>
    setDraft((prev) => ({ ...prev, [field]: value }));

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

  const applyDraft = async () => {
    const payload = themeDiff(current, draft);
    if (!Object.keys(payload).length) {
      toast("Nada para aplicar: o rascunho já está igual ao sistema.", "success", 4000);
      return;
    }
    setBusy(true);
    try {
      const result = await api<{ state?: AppState; message?: string }>("/api/theme", {
        method: "POST",
        body: payload,
      });
      if (result.state) onState(result.state);
      toast(result.message || "Tema aplicado.", "success", 9000);
    } catch (err) {
      toast(err instanceof Error ? err.message : "Falha ao aplicar o tema.", "error", 9000);
    } finally {
      setBusy(false);
    }
  };

  const resetAll = () =>
    run("reset", () => api("/api/theme/reset", { method: "POST", body: {} }), "Temas restaurados.");
  const resetShell = () =>
    run(
      "reset-shell",
      () => api("/api/theme/reset-shell", { method: "POST", body: {} }),
      "Tema do Shell restaurado para o padrão do GNOME.",
    );
  const installFeed = (id: string) =>
    run(
      `feed:${id}`,
      () => api("/api/theme-feed/install", { method: "POST", body: { id } }),
      "Tema instalado.",
    );
  const generateAuthorial = (id: string) =>
    run(
      `authorial-gen:${id}`,
      () => api("/api/authorial-themes/generate", { method: "POST", body: { id } }),
      "Tema autoral gerado.",
    );
  const applyAuthorial = (id: string) =>
    run(
      `authorial-apply:${id}`,
      () => api("/api/authorial-themes/apply", { method: "POST", body: { id } }),
      "Tema autoral aplicado.",
    );
  const installBlur = () =>
    run(
      "blurmy",
      () => api("/api/blurmy/install", { method: "POST", body: { preset: true, enable: true } }),
      "Blur my Shell instalado.",
    );

  const shellOptions: Json[] = options.shell ?? [];
  const gtkOptions: Json[] = options.gtk ?? [];
  const iconOptions: Json[] = options.icons ?? [];
  const cursorOptions: Json[] = options.cursors ?? [];
  const colorSchemes: Json[] = options.color_schemes ?? [];
  const accentColors: Json[] = options.accent_colors ?? [];
  const feed: Json[] = theme.feed ?? [];
  const authorial: Json[] = theme.authorial ?? [];
  const blurmy = state.blurmy ?? {};
  const shellSelected = shellOptions.find((entry) => entry.name === draft.shell_theme);
  const shellVersion = options.shell_version || "";
  const layer = (options.libadwaita_layer ?? {}) as Json;
  const compatibleCount = feed.filter((item) => item.compatible).length;
  const generatedCount = authorial.filter((item) => item.installed).length;

  const blurActive = Boolean(blurmy.active);
  const blurInstalled = Boolean(blurmy.installed);
  const blurLabel = blurActive && blurInstalled
    ? "Ativo (clone do usuário)"
    : blurActive
      ? "Ativo (extensão do sistema)"
      : blurInstalled
        ? "Instalado (aguardando login)"
        : blurmy.enabled
          ? "Ativado"
          : "Não instalado";
  const blurButton = blurActive && blurInstalled
    ? "Reinstalar e aplicar preset"
    : blurActive
      ? "Instalar clone e aplicar preset"
      : "Instalar, ativar e aplicar preset";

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

  return (
    <div className="grid gap-5 md:grid-cols-2">
      <PageHeader
        title="Temas do GNOME e do Bluefin"
        description="Aparência do sistema: estilo, cor de destaque, Shell, GTK 4/libadwaita, ícones, cursor e ajustes do GNOME. Tudo é aplicado somente em Aplicar alterações."
      />

      <Card title="Estilo" subtitle="Esquema claro/escuro do GNOME (org.gnome.desktop.interface).">
        <Field label="Esquema">
          <Select
            value={draft.color_scheme}
            onChange={(event) => setField("color_scheme", event.target.value)}
          >
            {colorSchemes.map((entry) => (
              <option key={entry.value} value={entry.value}>
                {entry.label}
              </option>
            ))}
          </Select>
        </Field>
      </Card>

      <Card title="Cor de destaque" subtitle="Cor nativa do GNOME (accent-color) usada por libadwaita e Shell.">
        <div className="flex flex-wrap gap-2" role="group" aria-label="Cor de destaque">
          {accentColors.map((entry) => (
            <button
              key={entry.value}
              type="button"
              title={entry.label}
              onClick={() => setField("accent_color", entry.value)}
              className={
                "h-9 w-9 cursor-pointer rounded-full border-2 transition " +
                (draft.accent_color === entry.value
                  ? "scale-110 border-white shadow-lg"
                  : "border-slate-700 hover:border-slate-400")
              }
              style={{ backgroundColor: entry.hex }}
            />
          ))}
        </div>
        <Note>
          Atual: {accentColors.find((entry) => entry.value === draft.accent_color)?.label ?? draft.accent_color}
        </Note>
      </Card>

      <Card
        wide
        title="Tema do Shell"
        subtitle="Barra superior, menus, painel e visão geral. Só aparecem temas com a parte do Shell validada para a versão atual."
        aside={<Pill>user-theme · GNOME {shellVersion || "?"}</Pill>}
      >
        <div className="grid gap-3">
          <Field label="Tema do Shell">
            <Select
              value={draft.shell_theme}
              disabled={!options.user_theme_available}
              onChange={(event) => setField("shell_theme", event.target.value)}
            >
              <option value="">Padrão do sistema (Adwaita)</option>
              {shellOptions.map((entry) => (
                <option key={entry.name} value={entry.name}>
                  {entry.name} — {entry.coverage ?? "?"}% · {entry.source}
                </option>
              ))}
            </Select>
          </Field>
          <div className="flex flex-wrap items-center gap-2">
            <Button onClick={resetShell} disabled={pending === "reset-shell"}>
              Restaurar shell padrão
            </Button>
            <Note>
              {shellSelected
                ? shellSelected.reason
                : "Padrão do sistema: usa o tema do GNOME sem user-theme."}
            </Note>
          </div>
          {!options.user_theme_available && (
            <Note tone="warn">
              A extensão User Themes não está instalada: o Shell permanece no padrão do sistema.
            </Note>
          )}
          <Note>
            Temas incompatíveis com o GNOME Shell {shellVersion || "atual"} (cobertura abaixo de{" "}
            {options.shell_compat_threshold ?? 85}% das classes) não são listados nem aplicados.
          </Note>
        </div>
      </Card>

      <Card title="Tema GTK 3/4" subtitle="Tema para aplicativos GTK e camada libadwaita (apps modernos).">
        <Field
          label="Tema GTK"
          hint="Temas com camada libadwaita aplicam a paleta aos apps GTK 4 sem substituir o layout."
        >
          <Select
            value={draft.gtk_theme}
            onChange={(event) => setField("gtk_theme", event.target.value)}
          >
            {gtkOptions.map((entry) => (
              <option key={entry.name} value={entry.name}>
                {entry.name} ({entry.source})
              </option>
            ))}
          </Select>
        </Field>
        {layer.installed && (
          <Note tone="ok">Camada GTK 4 ativa: {String(layer.installed)}</Note>
        )}
      </Card>

      <Card
        title="Ícones e cursor"
        subtitle="Conjunto de ícones dos aplicativos e ponteiro do mouse."
      >
        <div className="grid gap-4 sm:grid-cols-2">
          <Field label="Conjunto de ícones">
            <Select
              value={draft.icon_theme}
              onChange={(event) => setField("icon_theme", event.target.value)}
            >
              {iconOptions.map((entry) => (
                <option key={entry.name} value={entry.name}>
                  {entry.name} ({entry.source})
                </option>
              ))}
            </Select>
          </Field>
          <Field label="Tema do cursor">
            <Select
              value={draft.cursor_theme}
              onChange={(event) => setField("cursor_theme", event.target.value)}
            >
              {cursorOptions.map((entry) => (
                <option key={entry.name} value={entry.name}>
                  {entry.name} ({entry.source})
                </option>
              ))}
            </Select>
          </Field>
        </div>
      </Card>

      <Card
        wide
        title="Ajustes do GNOME (estilo GNOME Tweaks)"
        subtitle="Funções do GNOME Tweaks assumidas pelo Vesper: botões da barra de título, escala de texto e indicadores da barra superior."
        aside={<Pill>gsettings</Pill>}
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
                    void tweaksCall({ [field]: value }, `dt:${field}`, "Ajuste da barra superior atualizado.")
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
        title="Temas e ícones compatíveis"
        subtitle="Curadoria para a versão atual do GNOME Shell. A compatibilidade é verificada antes do download e de novo após extrair o pacote; nada é aplicado automaticamente."
        aside={<Pill>{compatibleCount} compatíveis</Pill>}
      >
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {feed.map((item) => {
            const compatible = Boolean(item.compatible);
            const installed = Boolean(item.installed);
            return (
              <article
                key={item.id}
                className="flex flex-col overflow-hidden rounded-xl border border-slate-800 bg-slate-950/50"
              >
                <div className="relative flex h-36 items-center justify-center bg-slate-950/50 p-3">
                  {item.thumb && (
                    <img
                      src={item.thumb}
                      alt=""
                      loading="lazy"
                      className="h-full w-full rounded-lg object-contain"
                    />
                  )}
                  <span className="absolute top-2 right-2">
                    <Pill tone={compatible ? "ok" : "danger"}>
                      {compatible ? `Compatível GNOME ${shellVersion}` : `Incompatível GNOME ${shellVersion}`}
                    </Pill>
                  </span>
                </div>
                <div className="flex flex-1 flex-col gap-1.5 p-3.5">
                  <strong className="text-sm">{item.name}</strong>
                  <p className="text-xs leading-relaxed text-slate-400">{item.description}</p>
                  <small className="text-[11px] text-slate-500">
                    {item.source} · {item.kind === "icon" ? "Ícones" : "Tema"}
                  </small>
                  {item.provides && (
                    <small className="text-[11px] text-slate-500">Fornece: {item.provides}</small>
                  )}
                  <div className="mt-auto flex flex-wrap gap-2 pt-2">
                    {item.url && (
                      <a
                        href={item.url}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="inline-flex items-center rounded-lg border border-slate-700 px-3 py-2 text-xs font-medium text-slate-200 hover:border-slate-500"
                      >
                        Página oficial
                      </a>
                    )}
                    <Button
                      variant={installed || !compatible ? "ghost" : "primary"}
                      disabled={installed || !compatible || pending === `feed:${item.id}`}
                      onClick={() => void installFeed(item.id)}
                      className="px-3 py-2 text-xs"
                    >
                      {installed
                        ? "Instalado"
                        : compatible
                          ? pending === `feed:${item.id}`
                            ? "Baixando…"
                            : "Baixar e instalar"
                          : "Baixar e instalar"}
                    </Button>
                  </div>
                </div>
              </article>
            );
          })}
        </div>
      </Card>

      <Card
        wide
        title="Temas autorais Vesper"
        subtitle="Paletas próprias (Nord, Catppuccin, Liquid Glass e outras) geradas para GNOME Shell + GTK 4/libadwaita. O Shell é recolorido a partir do CSS padrão do sistema (cobertura total) e nada é aplicado automaticamente."
        aside={<Pill>{generatedCount}/{authorial.length} gerados</Pill>}
      >
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {authorial.map((item) => {
            const installed = Boolean(item.installed);
            const appearanceLabel = item.appearance === "light" ? "Claro" : "Escuro";
            return (
              <article
                key={item.id}
                className="flex flex-col overflow-hidden rounded-xl border border-slate-800 bg-slate-950/50"
              >
                <div className="relative flex h-36 items-center justify-center bg-slate-950/50 p-3">
                  <img
                    src={authorialPreviewUrl(item.id)}
                    alt={`Prévia de ${item.name}`}
                    loading="lazy"
                    className="h-full w-full rounded-lg object-contain"
                  />
                  <span className="absolute top-2 right-2">
                    <Pill>
                      {appearanceLabel}
                      {installed ? " · gerado" : ""}
                    </Pill>
                  </span>
                </div>
                <div className="flex flex-1 flex-col gap-1.5 p-3.5">
                  <strong className="text-sm">{item.name}</strong>
                  <p className="text-xs leading-relaxed text-slate-400">{item.description}</p>
                  <small className="text-[11px] text-slate-500">
                    {item.author || "Vesper"} · Tema autoral · {appearanceLabel}
                  </small>
                  <div className="mt-auto flex flex-wrap gap-2 pt-2">
                    {installed ? (
                      <>
                        <Button
                          variant="primary"
                          disabled={pending === `authorial-apply:${item.id}`}
                          onClick={() => void applyAuthorial(item.id)}
                          className="px-3 py-2 text-xs"
                        >
                          {pending === `authorial-apply:${item.id}` ? "Aplicando…" : "Aplicar"}
                        </Button>
                        <Button
                          disabled={pending === `authorial-gen:${item.id}`}
                          onClick={() => void generateAuthorial(item.id)}
                          className="px-3 py-2 text-xs"
                        >
                          {pending === `authorial-gen:${item.id}` ? "Gerando…" : "Gerar novamente"}
                        </Button>
                      </>
                    ) : (
                      <Button
                        variant="primary"
                        disabled={pending === `authorial-gen:${item.id}`}
                        onClick={() => void generateAuthorial(item.id)}
                        className="px-3 py-2 text-xs"
                      >
                        {pending === `authorial-gen:${item.id}` ? "Gerando…" : "Gerar tema"}
                      </Button>
                    )}
                  </div>
                </div>
              </article>
            );
          })}
        </div>
      </Card>

      <Card
        wide
        title="Blur my Shell (embutido)"
        subtitle="Clone embutido no Vesper, pré-configurado com a configuração atual (painel, visão geral, popups, tela de bloqueio e fundo de apps). A cópia do usuário substitui a extensão do sistema no próximo login."
        aside={<Pill tone={blurActive ? "ok" : "subtle"}>{blurLabel}</Pill>}
      >
        <div className="flex flex-wrap items-center gap-3">
          <Note>
            {blurInstalled
              ? "Clone do usuário instalado — o Shell o carrega no próximo login."
              : blurmy.enabled
                ? "Usando a extensão do sistema; instale o clone para fixar o preset embutido."
                : "Extensão desativada — use o botão para instalar e ativar."}
          </Note>
          <Button
            variant="primary"
            className="ml-auto"
            disabled={pending === "blurmy"}
            onClick={() => void installBlur()}
          >
            {pending === "blurmy" ? "Aplicando…" : blurButton}
          </Button>
        </div>
      </Card>

      <div className="rounded-2xl border border-slate-800/80 bg-slate-900/90 p-4 shadow-lg backdrop-blur md:col-span-2">
        <div className="flex flex-wrap items-center gap-3">
          <span className="flex items-center gap-2 text-sm text-slate-400">
            <span
              className={
                "h-2 w-2 rounded-full " + (dirty ? "bg-amber-400" : "bg-emerald-400")
              }
            />
            {dirty ? "Alterações pendentes no rascunho." : "Tudo sincronizado com o sistema."}
          </span>
          <div className="ml-auto flex flex-wrap gap-2">
            <Button onClick={() => void resetAll()} disabled={busy || pending === "reset"}>
              Restaurar padrão Bluefin
            </Button>
            <Button onClick={() => setDraft(draftFromState(state))} disabled={!dirty || busy}>
              Descartar
            </Button>
            <Button variant="primary" onClick={() => void applyDraft()} disabled={!dirty || busy}>
              {busy ? "Aplicando…" : "Aplicar alterações"}
            </Button>
          </div>
        </div>
      </div>
    </div>
  );
}
