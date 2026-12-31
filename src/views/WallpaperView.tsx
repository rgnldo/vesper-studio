import { useState } from "react";
import { Button, Card, Field, Note, Pill, Select } from "../components/ui";
import { api, imageUrl, thumbUrl, videoThumbUrl } from "../lib/api";
import { basename, filterBySearch, minutesToSeconds, secondsToMinutes } from "../lib/format";
import type { AppState, Json, ToastKind } from "../lib/types";

type ShowToast = (text: string, kind?: ToastKind, duration?: number) => void;

interface ViewProps {
  state: AppState;
  onState: (state: AppState) => void;
  toast: ShowToast;
}

function Check({
  checked,
  onChange,
  label,
}: {
  checked: boolean;
  onChange: (value: boolean) => void;
  label: string;
}) {
  return (
    <label className="flex cursor-pointer items-center gap-2 text-sm text-slate-300">
      <input
        type="checkbox"
        checked={checked}
        onChange={(event) => onChange(event.target.checked)}
        className="h-4 w-4 cursor-pointer accent-indigo-500"
      />
      {label}
    </label>
  );
}

export function WallpaperView({ state, onState, toast }: ViewProps) {
  const wp = state.wallpaper;
  const current = (wp.current ?? {}) as Json;
  const rotation = (wp.rotation ?? {}) as Json;
  const library: Json[] = wp.library ?? [];
  const pictureOptions: string[] = wp.options ?? [];
  const live = state.live_wallpaper;
  const extension = (live.extension ?? {}) as Json;
  const liveCurrent = (live.current ?? {}) as Json;
  const liveVideos: Json[] = live.options?.videos ?? [];
  const fits: Json[] = live.options?.content_fits ?? [];
  const gdm = state.gdm ?? {};

  const [pending, setPending] = useState("");
  const [librarySearch, setLibrarySearch] = useState("");
  const [liveSearch, setLiveSearch] = useState("");
  const [frequency, setFrequency] = useState<string>(rotation.login ? "login" : "interval");
  const [minutes, setMinutes] = useState<string>(
    String(secondsToMinutes(Number(rotation.items?.[0]?.duration ?? 1800))),
  );
  const [transition, setTransition] = useState<string>(String(Number(rotation.transition ?? 0)));
  const [pictureOption, setPictureOption] = useState<string>(
    String(current.picture_options || pictureOptions[0] || "zoom"),
  );
  const [liveDraft, setLiveDraft] = useState({
    mute: Boolean(liveCurrent.mute),
    volume: Number(liveCurrent.volume ?? 50),
    content_fit: Number(liveCurrent.content_fit ?? 0),
    show_on_lock_screen: Boolean(liveCurrent.show_on_lock_screen),
    random_start: Boolean(liveCurrent.random_start),
    change_wallpaper: Boolean(liveCurrent.change_wallpaper),
  });

  const run = async (
    key: string,
    loader: () => Promise<{ state?: AppState; message?: string }>,
    fallback: string,
  ) => {
    setPending(key);
    try {
      const result = await loader();
      if (result.state) onState(result.state);
      toast(result.message || fallback, "success", 8000);
      return true;
    } catch (err) {
      toast(err instanceof Error ? err.message : fallback, "error", 9000);
      return false;
    } finally {
      setPending("");
    }
  };

  const singleActive = current.kind === "single" && !current.is_rotation_active;
  const rotationItems: Json[] = rotation.items ?? [];
  const filteredLibrary = filterBySearch(library, librarySearch);
  const filteredVideos = filterBySearch(liveVideos, liveSearch);

  const applySingle = (path: string) =>
    run(
      `single:${path}`,
      () => api("/api/wallpaper/single", { method: "POST", body: { path, options: pictureOption } }),
      "Papel de parede fixo aplicado.",
    );

  const toggleStatic = () => {
    if (singleActive) {
      void run(
        "bluefin-default",
        () => api("/api/wallpaper/bluefin-default", { method: "POST", body: {} }),
        "Papel de parede padrão do Bluefin restaurado.",
      );
      return;
    }
    const path = current.preview_path || library[0]?.path;
    if (!path) {
      toast("Nenhum wallpaper estático encontrado na biblioteca configurada.", "error", 7000);
      return;
    }
    void applySingle(String(path));
  };

  const changePictureOptions = (value: string) => {
    setPictureOption(value);
    void run(
      "picture-options",
      () => api("/api/wallpaper/options", { method: "POST", body: { options: value } }),
      "Enquadramento atualizado.",
    );
  };

  const saveRotation = () => {
    if (!rotationItems.length) {
      toast(
        "Nenhuma imagem encontrada. Configure a pasta estática na Biblioteca abaixo.",
        "error",
        7000,
      );
      return;
    }
    void run(
      "rotation",
      () =>
        api("/api/wallpaper/rotation", {
          method: "POST",
          body: {
            items: rotationItems.map((item) => ({ file: item.file })),
            login: frequency === "login",
            duration: minutesToSeconds(minutes),
            transition: Number(transition) || 0,
            options: pictureOption || "zoom",
          },
        }),
      "Rotação salva e ativada.",
    );
  };

  const liveAction = (body: Json, fallback: string, key = `lw:${body.action}`) => {
    if (extension.needs_relogin && ["apply", "repair", "pause", "resume"].includes(body.action)) {
      toast(
        "A extensão está instalada, mas esta sessão do GNOME ainda não a reconhece. Saia da sessão e entre novamente; depois recarregue o Vesper.",
        "error",
        10000,
      );
      return;
    }
    void run(
      key,
      () => api("/api/live-wallpaper", { method: "POST", body }),
      fallback,
    );
  };

  const saveLiveSettings = () =>
    liveAction({ action: "settings", ...liveDraft }, "Configurações do papel de parede vivo aplicadas.", "lw:settings");

  const toggleLive = () => {
    if (live.active) {
      liveAction({ action: "stop" }, "Papel de parede vivo desativado.");
      return;
    }
    const videoPath = liveCurrent.video_path || liveVideos[0]?.path;
    if (!videoPath) {
      toast("Nenhum vídeo encontrado na biblioteca de live wallpapers.", "error", 7000);
      return;
    }
    liveAction({ action: "apply", video_path: videoPath }, "Papel de parede vivo ativado.");
  };

  const prepareGdm = () =>
    run(
      "gdm-generate",
      () =>
        api("/api/wallpaper/gdm-poster", {
          method: "POST",
          body: { source: "current", path: "", expected_path: "", version: "" },
        }),
      "Imagem do GDM preparada.",
    );

  const installGdm = () => {
    if (!gdm.poster_url) {
      toast("Prepare a imagem do GDM antes de instalar.", "error", 6000);
      return;
    }
    void run(
      "gdm-install",
      () => api("/api/wallpaper/gdm-install", { method: "POST", body: { poster_url: gdm.poster_url } }),
      "Imagem do GDM instalada.",
    );
  };

  const previewSrc = current.preview_path
    ? imageUrl(String(current.preview_path), current.preview_version)
    : "";
  const liveState = live.active
    ? live.paused
      ? { label: "Vídeo pausado", tone: "warn" as const }
      : { label: "Vídeo ativo", tone: "ok" as const }
    : extension.enabled
      ? { label: "Extensão carregada", tone: "subtle" as const }
      : { label: "Desativado", tone: "subtle" as const };

  return (
    <div className="grid gap-4 md:grid-cols-2">
      <Card
        wide
        title="Papel atual e rotação automática"
        subtitle="O visual do desktop e da tela de bloqueio agora."
        aside={
          <Pill tone={current.is_rotation_active ? "ok" : "subtle"}>
            {current.is_rotation_active
              ? "Rotação ativa"
              : current.kind === "single"
                ? "Imagem fixa"
                : "Bluefin padrão"}
          </Pill>
        }
      >
        <div className="grid gap-4 md:grid-cols-[1.2fr_1fr]">
          <div className="overflow-hidden rounded-xl border border-slate-800 bg-slate-950/60">
            {previewSrc ? (
              <img
                src={previewSrc}
                alt="Prévia do papel de parede atual"
                className="aspect-video w-full object-cover"
              />
            ) : (
              <div className="flex aspect-video items-center justify-center text-sm text-slate-500">
                Sem prévia disponível
              </div>
            )}
          </div>
          <div className="flex flex-col gap-3">
            <div>
              <strong className="block text-sm text-slate-100">
                {current.preview_path ? basename(String(current.preview_path)) : "Papel de parede do sistema"}
              </strong>
              <Note>
                {current.is_rotation_active
                  ? `Rotação: ${rotationItems.length} imagens · ${rotation.active_index + 1} ativa`
                  : current.kind === "single"
                    ? "Imagem fixa aplicada pelo Vesper."
                    : "Usando o papel de parede padrão do Bluefin."}
              </Note>
            </div>
            <Field label="Enquadramento">
              <Select value={pictureOption} onChange={(event) => changePictureOptions(event.target.value)}>
                {pictureOptions.map((option) => (
                  <option key={option} value={option}>
                    {option}
                  </option>
                ))}
              </Select>
            </Field>
            <div className="flex flex-wrap gap-2">
              <Button
                variant={singleActive ? "ghost" : "primary"}
                disabled={pending.startsWith("single:") || pending === "bluefin-default"}
                onClick={toggleStatic}
              >
                {singleActive ? "Desativar imagem fixa" : "Ativar imagem fixa"}
              </Button>
              <Button
                disabled={pending === "bluefin-default"}
                onClick={() =>
                  void run(
                    "bluefin-default",
                    () => api("/api/wallpaper/bluefin-default", { method: "POST", body: {} }),
                    "Papel de parede padrão do Bluefin restaurado.",
                  )
                }
              >
                Restaurar Bluefin
              </Button>
            </div>
          </div>
        </div>
      </Card>

      <Card
        title="Rotação de papéis de parede"
        subtitle="Troca automática das imagens da pasta estática (XML nativo do GNOME)."
        aside={<Pill tone={rotation.active ? "ok" : "subtle"}>{rotationItems.length} imagens</Pill>}
      >
        <div className="grid gap-3">
          <Note>
            {rotation.path ? String(rotation.path) : "Configure a pasta estática na Biblioteca."}
          </Note>
          {rotation.error && <Note tone="warn">{String(rotation.error)}</Note>}
          <div className="grid gap-3 sm:grid-cols-2">
            <Field label="Frequência">
              <Select value={frequency} onChange={(event) => setFrequency(event.target.value)}>
                <option value="interval">Por intervalo</option>
                <option value="login">Somente a cada login</option>
              </Select>
            </Field>
            <Field label="Duração (minutos)">
              <input
                type="number"
                min={1}
                step={0.5}
                value={minutes}
                onChange={(event) => setMinutes(event.target.value)}
                disabled={frequency === "login"}
                className="w-full rounded-lg border border-slate-700 bg-slate-950/70 px-3 py-2 text-sm text-slate-100 outline-none focus:border-indigo-500 disabled:opacity-50"
              />
            </Field>
            <Field label="Transição (segundos)">
              <input
                type="number"
                min={0}
                max={60}
                step={1}
                value={transition}
                onChange={(event) => setTransition(event.target.value)}
                className="w-full rounded-lg border border-slate-700 bg-slate-950/70 px-3 py-2 text-sm text-slate-100 outline-none focus:border-indigo-500"
              />
            </Field>
          </div>
          <div className="flex items-center gap-3">
            <Button variant="primary" onClick={saveRotation} disabled={pending === "rotation"}>
              {pending === "rotation" ? "Salvando…" : "Salvar rotação"}
            </Button>
            <Note>
              {rotation.active
                ? `Ativa · próxima troca em ${rotation.next_seconds ?? "—"} s`
                : "Rotação inativa"}
            </Note>
          </div>
        </div>
      </Card>

      <Card
        wide
        title="Biblioteca de imagens"
        subtitle="Clique em uma imagem para aplicá-la como papel de parede fixo."
        aside={<Pill>{library.length} imagens</Pill>}
      >
        <input
          type="search"
          value={librarySearch}
          onChange={(event) => setLibrarySearch(event.target.value)}
          placeholder="Buscar por nome ou pasta…"
          className="mb-4 w-full rounded-lg border border-slate-700 bg-slate-950/70 px-3 py-2 text-sm text-slate-100 outline-none focus:border-indigo-500"
        />
        {filteredLibrary.length === 0 ? (
          <Note>Nenhuma imagem encontrada.</Note>
        ) : (
          <div className="grid max-h-80 grid-cols-3 gap-3 overflow-y-auto pr-1 sm:grid-cols-4 lg:grid-cols-6">
            {filteredLibrary.map((item) => (
              <button
                key={item.path}
                type="button"
                title={`${item.name} — ${item.folder}`}
                onClick={() => void applySingle(String(item.path))}
                className="group cursor-pointer overflow-hidden rounded-lg border border-slate-800 bg-slate-950/50 text-left transition hover:border-indigo-500"
              >
                <img
                  src={thumbUrl(String(item.path))}
                  alt={String(item.name)}
                  loading="lazy"
                  className="aspect-video w-full object-cover transition group-hover:opacity-90"
                />
                <span className="block truncate px-2 py-1.5 text-[11px] text-slate-400">
                  {String(item.name)}
                </span>
              </button>
            ))}
          </div>
        )}
      </Card>

      <Card
        wide
        title="Papel de parede vivo"
        subtitle="Vídeo animado no desktop via extensão Live Core (embutida)."
        aside={<Pill tone={liveState.tone}>{liveState.label}</Pill>}
      >
        <div className="grid gap-4 md:grid-cols-[1.1fr_1fr]">
          <div className="flex flex-col gap-3">
            <Note>
              {extension.installed
                ? extension.enabled
                  ? `Extensão ativa · renderer ${extension.renderer_processes ?? 0} processo(s)`
                  : "Extensão instalada, mas desabilitada."
                : "Extensão Live Core ainda não instalada."}
            </Note>
            {liveCurrent.video_name && (
              <Note>
                Vídeo atual: <strong className="text-slate-300">{String(liveCurrent.video_name)}</strong>
              </Note>
            )}
            <div className="flex flex-wrap gap-2">
              <Button
                variant={live.active ? "ghost" : "primary"}
                disabled={pending === "lw:apply" || pending === "lw:stop"}
                onClick={toggleLive}
              >
                {live.active ? "Desativar papel vivo" : "Ativar papel vivo"}
              </Button>
              {live.active && (
                <Button
                  disabled={pending === "lw:pause" || pending === "lw:resume"}
                  onClick={() =>
                    liveAction(
                      { action: live.paused ? "resume" : "pause" },
                      live.paused ? "Vídeo retomado." : "Vídeo pausado.",
                    )
                  }
                >
                  {live.paused ? "Retomar" : "Pausar"}
                </Button>
              )}
              <Button
                disabled={pending === "lw:restore"}
                onClick={() =>
                  liveAction({ action: "restore" }, "Renderização do papel de parede vivo restaurada.")
                }
              >
                Restaurar renderização
              </Button>
            </div>
            <div className="grid gap-2 sm:grid-cols-2">
              <Field label="Volume">
                <input
                  type="range"
                  min={0}
                  max={100}
                  value={liveDraft.volume}
                  onChange={(event) =>
                    setLiveDraft((prev) => ({ ...prev, volume: Number(event.target.value) }))
                  }
                  className="w-full accent-indigo-500"
                />
              </Field>
              <Field label="Enquadramento do vídeo">
                <Select
                  value={liveDraft.content_fit}
                  onChange={(event) =>
                    setLiveDraft((prev) => ({ ...prev, content_fit: Number(event.target.value) }))
                  }
                >
                  {fits.map((entry) => (
                    <option key={entry.value} value={entry.value}>
                      {entry.label}
                    </option>
                  ))}
                </Select>
              </Field>
            </div>
            <div className="flex flex-wrap gap-x-5 gap-y-2">
              <Check
                checked={liveDraft.mute}
                onChange={(value) => setLiveDraft((prev) => ({ ...prev, mute: value }))}
                label="Sem som"
              />
              <Check
                checked={liveDraft.show_on_lock_screen}
                onChange={(value) => setLiveDraft((prev) => ({ ...prev, show_on_lock_screen: value }))}
                label="Mostrar na tela de bloqueio"
              />
              <Check
                checked={liveDraft.random_start}
                onChange={(value) => setLiveDraft((prev) => ({ ...prev, random_start: value }))}
                label="Início aleatório"
              />
              <Check
                checked={liveDraft.change_wallpaper}
                onChange={(value) => setLiveDraft((prev) => ({ ...prev, change_wallpaper: value }))}
                label="Trocar wallpaper (intervalo)"
              />
            </div>
            <div>
              <Button variant="primary" onClick={saveLiveSettings} disabled={pending === "lw:settings"}>
                {pending === "lw:settings" ? "Salvando…" : "Salvar configurações do vídeo"}
              </Button>
            </div>
          </div>
          <div className="flex flex-col gap-2">
            <strong className="text-xs font-medium tracking-wide text-slate-400 uppercase">
              Vídeos da biblioteca ({liveVideos.length})
            </strong>
            <input
              type="search"
              value={liveSearch}
              onChange={(event) => setLiveSearch(event.target.value)}
              placeholder="Buscar vídeos…"
              className="w-full rounded-lg border border-slate-700 bg-slate-950/70 px-3 py-2 text-sm text-slate-100 outline-none focus:border-indigo-500"
            />
            <div className="grid max-h-72 grid-cols-2 gap-3 overflow-y-auto pr-1 sm:grid-cols-3">
              {filteredVideos.map((item) => (
                <button
                  key={item.path}
                  type="button"
                  title={String(item.name)}
                  onClick={() =>
                    liveAction(
                      { action: "apply", video_path: item.path },
                      "Papel de parede vivo atualizado.",
                    )
                  }
                  className="group cursor-pointer overflow-hidden rounded-lg border border-slate-800 bg-slate-950/50 text-left transition hover:border-indigo-500"
                >
                  <img
                    src={videoThumbUrl(String(item.path))}
                    alt={String(item.name)}
                    loading="lazy"
                    className="aspect-video w-full object-cover"
                  />
                  <span className="block truncate px-2 py-1.5 text-[11px] text-slate-400">
                    {String(item.name)}
                  </span>
                </button>
              ))}
            </div>
          </div>
        </div>
      </Card>

      <Card
        wide
        title="Tela de login (GDM)"
        subtitle="Imagem estática preparada a partir do papel atual para o greeter do GNOME. A tela de login não reproduz vídeo."
        aside={
          <Pill tone={gdm.snippet_installed ? "ok" : "subtle"}>
            {gdm.snippet_installed ? "Instalada" : gdm.installed ? "Parcial" : "Não instalada"}
          </Pill>
        }
      >
        <div className="grid gap-4 md:grid-cols-[1fr_1.2fr]">
          <div className="overflow-hidden rounded-xl border border-slate-800 bg-slate-950/60">
            {gdm.poster_url ? (
              <img src={String(gdm.poster_url)} alt="Prévia do GDM" className="aspect-video w-full object-cover" />
            ) : (
              <div className="flex aspect-video items-center justify-center text-sm text-slate-500">
                Nenhuma imagem do GDM preparada
              </div>
            )}
          </div>
          <div className="flex flex-col gap-3">
            <Note>
              {gdm.overlay
                ? "Bluefin/GNOME OS com org.gnome.Shell@gdm.service: a imagem é aplicada por sobreposição do greeter (requer administrador)."
                : "Método legado via dconf; a instalação usa pkexec."}
            </Note>
            {!gdm.ffmpeg && (
              <Note tone="warn">ffmpeg não encontrado no host: quadros de vídeo não podem ser extraídos.</Note>
            )}
            <div className="flex flex-wrap gap-2">
              <Button
                variant="primary"
                onClick={prepareGdm}
                disabled={pending === "gdm-generate"}
              >
                {pending === "gdm-generate" ? "Gerando…" : "Preparar imagem do GDM"}
              </Button>
              <Button
                onClick={installGdm}
                disabled={!gdm.poster_url || pending === "gdm-install"}
              >
                {pending === "gdm-install" ? "Instalando…" : "Instalar no GDM (pedir senha)"}
              </Button>
            </div>
            <Note>
              Salve o trabalho e reinicie o computador para iniciar uma nova sessão do greeter.
            </Note>
          </div>
        </div>
      </Card>
    </div>
  );
}
