import { useState } from "react";
import { Check } from "lucide-react";
import { Button, Card, ConfirmAction, Field, Note, PageHeader, Pill, Select } from "../components/ui";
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
  catalog,
  state,
  onState,
  toast,
}: {
  catalog: boolean;
  state: AppState;
  onState: (state: AppState) => void;
  toast: ShowToast;
}) {
  const { theme } = state;
  const options = theme.options as Json;
  const current = theme.current as Record<string, string>;
  const [edits, setEdits] = useState<Partial<ThemeDraft>>({});
  const draft = { ...draftFromState(state), ...edits };
  const [busy, setBusy] = useState(false);
  const [pending, setPending] = useState("");

  const dirty = Object.keys(themeDiff(current, edits)).length > 0;
  const locked = busy || Boolean(pending);
  const setField = (field: keyof ThemeDraft, value: string) => {
    if (locked) return;
    setEdits((prev) => {
      const next = { ...prev, [field]: value };
      if (value === current[field]) delete next[field];
      return next;
    });
  };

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
  const discard = () => setEdits({});

  const applyDraft = async () => {
    const payload = themeDiff(current, edits);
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
      if (result.state) {
        onState(result.state);
        discard();
      }
      toast(result.message || "Tema aplicado.", "success", 9000);
    } catch (err) {
      toast(err instanceof Error ? err.message : "Falha ao aplicar o tema.", "error", 9000);
    } finally {
      setBusy(false);
    }
  };

  const resetAll = () => {
    return run(
      "reset",
      () => api("/api/theme/reset", { method: "POST", body: {} }),
      "Temas restaurados.",
      discard,
    );
  };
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
  const applyAuthorial = (id: string) => {
    return run(
      `authorial-apply:${id}`,
      () => api("/api/authorial-themes/apply", { method: "POST", body: { id } }),
      "Tema autoral aplicado.",
      discard,
    );
  };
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

  const appearance = (
    <>
      <PageHeader
        title="Aparência"
        description="Escolha o visual do GNOME e confirme em Aplicar alterações."
      />

      <Card title="Estilo">
        <Field label="Modo de cor">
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

      <Card title="Cor de destaque" aside={<Pill>{accentColors.find((entry) => entry.value === draft.accent_color)?.label ?? draft.accent_color}</Pill>}>
        <div className="flex flex-wrap gap-2" role="group" aria-label="Cor de destaque">
          {accentColors.map((entry) => (
            <button
              key={entry.value}
              type="button"
              title={entry.label}
              aria-label={entry.label}
              aria-pressed={draft.accent_color === entry.value}
              onClick={() => setField("accent_color", entry.value)}
              className={
                "grid h-9 w-9 cursor-pointer place-items-center rounded-full border-2 transition " +
                (draft.accent_color === entry.value
                  ? "scale-110 border-white shadow-lg"
                  : "border-slate-700 hover:border-slate-400")
              }
              style={{ backgroundColor: entry.hex }}
            >
              {draft.accent_color === entry.value && <Check aria-hidden="true" className="size-5 text-white drop-shadow-md" />}
            </button>
          ))}
        </div>
      </Card>

      <Card
        wide
        title="Tema do Shell"
        subtitle="Escolha uma miniatura e confirme em Aplicar alterações. As prévias são ilustrativas."
        aside={<Pill>GNOME {shellVersion || "?"}</Pill>}
      >
        <div className="grid gap-3">
          <div role="radiogroup" aria-label="Tema do Shell" className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-5">
            {[{name:""},...shellOptions].map(({name},i)=>{
              const theme = authorial.find(x=>x.name===name);
              const [bg,accent,tint]=theme?.swatches ?? ["#242424","#3584e4","#545bcb"];
              const label=name.replace(/^Vesper /,"") || "Adwaita (padrão)";
              const selected=name===draft.shell_theme;
              const light=theme?.appearance==="light";
              const ink=light?"#292c40":"#fff";
              return <label key={name} className="relative min-w-0 cursor-pointer">
                <input type="radio" className="peer sr-only" name="shell" aria-label={label} checked={selected}
                  disabled={!options.user_theme_available || locked} onChange={()=>setField("shell_theme",name)} />
                <span className="block rounded-xl border-2 border-slate-700/60 bg-slate-950/50 p-1 transition hover:border-slate-500 peer-checked:border-indigo-400 peer-checked:bg-indigo-500/10 peer-focus-visible:ring-2 peer-focus-visible:ring-white peer-disabled:opacity-60">
                  <svg aria-hidden="true" viewBox="0 0 210 126" className="w-full rounded-lg">
                    <defs>
                      <linearGradient id={`sky${i}`} x2="1" y2="1">
                        <stop stopColor={tint}/><stop offset=".6" stopColor={accent}/><stop offset="1" stopColor={bg}/>
                      </linearGradient>
                    </defs>
                    <rect width="210" height="126" fill={`url(#sky${i})`}/>
                    <path d="M0 73Q54 10 111 60T210 18V126H0" fill="#fff" opacity=".19"/>
                    <path d="M0 97C58 87 48 6 166 72L210 82V126H0" fill="#19203d" opacity=".45"/>
                    <path d="M0 105Q47 135 105 85T210 62V126H0" fill={bg} opacity=".5"/>
                    <path d="M0 0H210V14H0Z" fill={bg}/>
                    <g fill={ink}>
                      <rect x="7" y="5" width="13" height="4" rx="2"/><circle cx="25" cy="7" r="2" opacity=".6"/>
                      <text x="105" y="10" fontSize="7" fontWeight="bold" textAnchor="middle">10:24</text>
                      <path d="M178 5q4-3 8 0l-4 5Z M188 6h2l3-2v6l-3-2h-2Z"/>
                      <rect x="197" y="5" width="7" height="4" rx="1"/>
                    </g>
                    <g transform="translate(111 19)">
                      <rect width="93" height="73" rx="10" fill={bg} opacity={name.includes("Glass") ? 0.8 : 1}/>
                      {[0,1,2,3].map(j=><circle key={j} cx={40+13*j} cy="10" r="5" fill={ink} opacity=".19"/>)}
                      {[0,1].map(j=><g key={j} transform={`translate(7 ${22+j*10})`}>
                        <circle cx="3" r="2.5" fill={ink}/><rect x="10" y="-1.5" width="68" height="3" rx="1.5" fill={ink} opacity=".2"/>
                        <rect x="10" y="-1.5" width={45-j*14} height="3" rx="1.5" fill={accent}/><circle cx={55-j*14} r="3" fill={ink}/>
                      </g>)}
                      {[0,1,2,3].map(j=><g key={j} transform={`translate(${6+j%2*42} ${40+Math.floor(j/2)*15})`}>
                        <rect width="39" height="12" rx="6" fill={j<2?accent:ink} opacity={j<2?1:.15}/>
                        <path d="M6 6h3m4 0h15" stroke={j<2&&i>1?bg:ink} strokeWidth="2" strokeLinecap="round"/>
                      </g>)}
                    </g>
                    <rect x="56" y="103" width="98" height="19" rx="8" fill={bg}/>
                    {["#5cafef","#ef9f76","#92d6aa",accent,"#e79dbb","#b4bbdf"].map((c,j)=><rect key={j} x={62+j*15} y="107" width="11" height="11" rx="3" fill={c}/>)}
                  </svg>
                  <span className="flex min-h-9 items-center justify-between gap-1 px-1.5 text-xs font-medium">
                    {label}
                    {selected && <Check aria-hidden="true" className="size-4 shrink-0 rounded-full bg-indigo-500 p-0.5 text-white"/>}
                  </span>
                </span>
              </label>;
            })}
          </div>
          <Note>Em uso: {current.shell_theme || "Adwaita"}{draft.shell_theme !== current.shell_theme && ` · Seleção: ${draft.shell_theme || "Adwaita"}`}</Note>
          {!options.user_theme_available && (
            <Note tone="warn">
              A extensão User Themes não está instalada: o Shell permanece no padrão do sistema.
            </Note>
          )}
        </div>
      </Card>

      <Card title="Aplicativos GTK">
        <Field
          label="Tema GTK"
          hint="Alguns aplicativos precisam ser reabertos para exibir as novas cores."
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
          <Note tone="ok">Camada GTK 4 ativa: {layer.theme}</Note>
        )}
      </Card>

      <Card
        title="Ícones e cursor"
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

    </>
  );

  if (catalog) return (
    <div className="grid grid-cols-1 gap-5 md:grid-cols-2">
      <PageHeader title="Catálogo" description="Instale novos temas e ícones ou aplique uma paleta do Vesper diretamente." />
      <Card
        wide
        title="Temas e ícones"
        subtitle="Após instalar, selecione o item em Aparência."
        aside={<Pill>{compatibleCount} compatíveis</Pill>}
      >
        <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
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
                  <div className="mt-auto grid gap-2 pt-2 xl:grid-cols-2">
                    {item.url && (
                      <a
                        href={item.url}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="inline-flex items-center justify-center rounded-lg border border-slate-700 px-3 py-2 text-xs font-medium text-slate-200 hover:border-slate-500"
                      >
                        Página oficial
                      </a>
                    )}
                    <Button
                      variant={installed || !compatible ? "ghost" : "primary"}
                      disabled={installed || !compatible || locked}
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
        subtitle="Gerar prepara o tema. Aplicar altera imediatamente o Shell, o GTK 4 e o modo de cor."
        aside={<Pill>{generatedCount}/{authorial.length} gerados</Pill>}
      >
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {authorial.map((item) => {
            const installed = Boolean(item.installed);
            const appearanceLabel = item.appearance === "light" ? "Claro" : "Escuro";
            const active =
              installed &&
              current.shell_theme === item.name &&
              current.gtk_theme === item.name &&
              layer.installed && layer.theme === item.name &&
              current.color_scheme === (item.appearance === "light" ? "prefer-light" : "prefer-dark");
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
                      <ConfirmAction
                        key={dirty ? "pending" : "clean"}
                        question={`Aplicar ${item.name}?`}
                        detail="As edições pendentes em Aparência serão descartadas."
                        action="Aplicar"
                        disabled={active || locked}
                        onConfirm={() => void applyAuthorial(item.id)}
                      >
                        {(request) => (
                          <>
                            <Button
                              variant="primary"
                              disabled={active || locked}
                              onClick={(event) => {
                                if (dirty) request(event.currentTarget);
                                else void applyAuthorial(item.id);
                              }}
                              className="px-3 py-2 text-xs"
                            >
                              {active
                                ? "Aplicado"
                                : pending === `authorial-apply:${item.id}`
                                  ? "Aplicando…"
                                  : "Aplicar"}
                            </Button>
                            <Button
                              disabled={locked}
                              onClick={() => void generateAuthorial(item.id)}
                              className="px-3 py-2 text-xs"
                            >
                              {pending === `authorial-gen:${item.id}` ? "Gerando…" : "Gerar novamente"}
                            </Button>
                          </>
                        )}
                      </ConfirmAction>
                    ) : (
                      <Button
                        variant="primary"
                        disabled={locked}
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
        title="Blur my Shell"
        subtitle="Adicione desfoque ao painel, à visão geral e aos menus. A extensão será carregada no próximo login."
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
            disabled={locked}
            onClick={() => void installBlur()}
          >
            {pending === "blurmy" ? "Aplicando…" : blurButton}
          </Button>
        </div>
      </Card>

    </div>
  );

  return (
    <div className="grid grid-cols-1 gap-5 md:grid-cols-2">
      {appearance}
      <div className="rounded-2xl border border-slate-800/80 bg-slate-900/90 p-4 shadow-lg backdrop-blur md:col-span-2">
        <ConfirmAction
          question="Restaurar temas, ícones, cursor e cores do Bluefin?"
          detail={dirty ? "As edições pendentes serão descartadas." : undefined}
          action="Restaurar"
          disabled={locked}
          onConfirm={() => void resetAll()}
        >
          {(request) => (
            <div className="flex flex-wrap items-center gap-3">
              <span className="flex items-center gap-2 text-sm text-slate-400">
                <span className={"h-2 w-2 rounded-full " + (dirty ? "bg-amber-400" : "bg-emerald-400")} />
                {dirty ? "Alterações pendentes" : "Sem alterações pendentes"}
              </span>
              <div className="ml-auto flex flex-wrap gap-2">
                <Button onClick={(event) => request(event.currentTarget)} disabled={locked}>
                  {pending === "reset" ? "Restaurando…" : "Restaurar padrão Bluefin"}
                </Button>
                <Button onClick={discard} disabled={!dirty || locked}>Descartar</Button>
                <Button variant="primary" onClick={() => void applyDraft()} disabled={!dirty || locked}>
                  {busy ? "Aplicando…" : "Aplicar alterações"}
                </Button>
              </div>
            </div>
          )}
        </ConfirmAction>
      </div>
    </div>
  );
}
