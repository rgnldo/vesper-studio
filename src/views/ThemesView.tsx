import { useEffect, useRef, useState } from "react";
import { Button, Card, Field, Note, PageHeader, Pill, Select } from "../components/ui";
import { api, authorialPreviewUrl } from "../lib/api";
import { themeDiff } from "../lib/format";
import type { AppState, Json, ToastKind } from "../lib/types";
import { GnomeTweaks } from "./GnomeTweaks";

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
  const draftRef = useRef(draft);
  draftRef.current = draft;
  const previousCurrentRef = useRef(current);

  // Ressincroniza o rascunho quando o sistema muda por fora (tema autoral,
  // reset, etc.) e o rascunho não tinha edições em relação ao estado anterior.
  // Sem isso o rascunho antigo marcava "alterações pendentes" e "Aplicar
  // alterações" revertia o tema recém-aplicado.
  useEffect(() => {
    const previous = previousCurrentRef.current;
    previousCurrentRef.current = current;
    const untouched = Object.keys(themeDiff(previous, draftRef.current)).length === 0;
    if (untouched) setDraft(draftFromState(state));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [theme.current, state]);

  const setField = (field: keyof ThemeDraft, value: string) =>
    setDraft((prev) => ({ ...prev, [field]: value }));

  const run = async (
    key: string,
    loader: () => Promise<{ state?: AppState; message?: string }>,
    fallback: string,
    after?: (state: AppState) => void,
  ) => {
    setPending(key);
    try {
      const result = await loader();
      if (result.state) {
        onState(result.state);
        after?.(result.state);
      }
      toast(result.message || fallback, "success", 9000);
    } catch (err) {
      toast(err instanceof Error ? err.message : fallback, "error", 9000);
    } finally {
      setPending("");
    }
  };
  const adoptState = (next: AppState) => setDraft(draftFromState(next));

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
    run(
      "reset",
      () => api("/api/theme/reset", { method: "POST", body: {} }),
      "Temas restaurados.",
      adoptState,
    );
  const resetShell = () =>
    run(
      "reset-shell",
      () => api("/api/theme/reset-shell", { method: "POST", body: {} }),
      "Tema do Shell restaurado para o padrão do GNOME.",
      adoptState,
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
      adoptState,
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

  return (
    <div className="grid gap-5 md:grid-cols-2">
      <PageHeader
        title="Temas do GNOME e do Bluefin"
        description="Aparência do sistema: estilo, cor de destaque, Shell, GTK 4/libadwaita, ícones e cursor. As opções de tema são aplicadas em Aplicar alterações; ajustes do GNOME, fontes e inicialização valem na hora."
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

      <GnomeTweaks state={state} onState={onState} toast={toast} />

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
                  {installed && (
                    <span className="absolute top-2 right-2">
                      <Pill tone="ok">Instalado</Pill>
                    </span>
                  )}
                </div>
                <div className="flex flex-1 flex-col gap-1.5 p-3.5">
                  <strong className="text-sm">{item.name}</strong>
                  <p className="text-xs leading-relaxed text-slate-400">{item.description}</p>
                  <p
                    className={
                      "flex items-start gap-1.5 text-[11px] leading-snug font-medium " +
                      (compatible ? "text-emerald-300" : "text-rose-300")
                    }
                    title={String(item.reason ?? "")}
                  >
                    <span
                      aria-hidden="true"
                      className={
                        "mt-1 h-1.5 w-1.5 shrink-0 rounded-full " +
                        (compatible ? "bg-emerald-400" : "bg-rose-400")
                      }
                    />
                    <span>
                      {compatible
                        ? `Compatível com GNOME ${shellVersion || "atual"}`
                        : `Incompatível com GNOME ${shellVersion || "atual"}`}
                      {compatible && item.coverage != null ? ` · ${item.coverage}%` : ""}
                    </span>
                  </p>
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
            const active =
              installed &&
              current.shell_theme === item.name &&
              current.gtk_theme === item.name;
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
                    <Pill tone={active ? "ok" : "subtle"}>
                      {active ? "Em uso" : appearanceLabel}
                    </Pill>
                  </span>
                </div>
                <div className="flex flex-1 flex-col gap-1.5 p-3.5">
                  <strong className="text-sm">{item.name}</strong>
                  <p className="text-xs leading-relaxed text-slate-400">{item.description}</p>
                  <small className="text-[11px] text-slate-500">
                    {item.author || "Vesper"} · Tema autoral · {appearanceLabel}
                    {installed ? " · gerado" : ""}
                  </small>
                  <div className="mt-auto flex flex-wrap gap-2 pt-2">
                    {installed ? (
                      <>
                        <Button
                          variant="primary"
                          disabled={active || pending === `authorial-apply:${item.id}`}
                          onClick={() => void applyAuthorial(item.id)}
                          className="px-3 py-2 text-xs"
                        >
                          {active
                            ? "Aplicado"
                            : pending === `authorial-apply:${item.id}`
                              ? "Aplicando…"
                              : "Aplicar"}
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
