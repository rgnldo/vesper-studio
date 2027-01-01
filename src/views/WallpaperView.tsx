import { useEffect, useRef, useState } from "react";
import { FolderOpen } from "lucide-react";
import { FolderPicker } from "../components/FolderPicker";
import {
  Button,
  Card,
  Check,
  Field,
  Note,
  PageHeader,
  Pill,
  Select,
  Switch,
  TextInput,
} from "../components/ui";
import { api, imageUrl, thumbUrl, videoThumbUrl } from "../lib/api";
import { basename, filterBySearch, minutesToSeconds, secondsToMinutes } from "../lib/format";
import type { AppState, Json, ToastKind } from "../lib/types";

type ShowToast = (text: string, kind?: ToastKind, duration?: number) => void;

interface ViewProps {
  state: AppState;
  onState: (state: AppState) => void;
  toast: ShowToast;
}

interface LiveDraft {
  mute: boolean;
  volume: number;
  content_fit: number;
  pause_on_fullscreen: number;
  show_on_lock_screen: boolean;
  random_start: boolean;
  change_wallpaper: boolean;
  change_wallpaper_login: boolean;
  change_wallpaper_interval: number;
  change_wallpaper_mode: number;
  change_wallpaper_directory: string;
  corner_radius: number;
}

function liveDraftFromState(current: Json): LiveDraft {
  const loginRotation = Boolean(current.change_wallpaper_login);
  return {
    mute: Boolean(current.mute),
    volume: Number(current.volume ?? 50),
    content_fit: Number(current.content_fit ?? 1),
    pause_on_fullscreen: Number(current.pause_on_fullscreen ?? 0),
    show_on_lock_screen: current.show_on_lock_screen !== false,
    random_start: Boolean(current.random_start),
    change_wallpaper: Boolean(current.change_wallpaper) || loginRotation,
    change_wallpaper_login: loginRotation,
    change_wallpaper_interval: Number(current.change_wallpaper_interval ?? 15),
    change_wallpaper_mode: Number(current.change_wallpaper_mode ?? 1),
    change_wallpaper_directory: String(current.change_wallpaper_directory ?? ""),
    corner_radius: Number(current.corner_radius ?? 30),
  };
}

function shortHome(path: string): string {
  return path.replace(/^\/home\/[^/]+/, "~");
}

type PickerKind = "static" | "live" | "liveDir";

export function WallpaperView({ state, onState, toast }: ViewProps) {
  const wp = state.wallpaper;
  const current = (wp.current ?? {}) as Json;
  const rotation = (wp.rotation ?? {}) as Json;
  const library: Json[] = wp.library ?? [];
  const pictureOptions: string[] = wp.options ?? [];
  const libraryConfig = (state.library_config ?? {}) as Json;
  const staticFolders: string[] = libraryConfig.static_folders ?? [];
  const liveFolders: string[] = libraryConfig.live_folders ?? [];
  const live = state.live_wallpaper;
  const extension = (live.extension ?? {}) as Json;
  const liveCurrent = (live.current ?? {}) as Json;
  const liveVideos: Json[] = live.options?.videos ?? [];
  const fits: Json[] = live.options?.content_fits ?? [];
  const pauseModes: Json[] = live.options?.pause_modes ?? [];
  const gdm = state.gdm ?? {};

  const [pending, setPending] = useState("");
  const [librarySearch, setLibrarySearch] = useState("");
  const [liveSearch, setLiveSearch] = useState("");
  const [libraryFolder, setLibraryFolder] = useState("__all__");
  const [liveFolder, setLiveFolder] = useState("__all__");
  const [picker, setPicker] = useState<PickerKind | null>(null);
  const [frequency, setFrequency] = useState<string>(rotation.login ? "login" : "interval");
  const [minutes, setMinutes] = useState<string>(
    String(secondsToMinutes(Number(rotation.items?.[0]?.duration ?? 1800))),
  );
  const [transition, setTransition] = useState<string>(String(Number(rotation.transition ?? 0)));
  const [pictureOption, setPictureOption] = useState<string>(
    String(current.picture_options || pictureOptions[0] || "zoom"),
  );

  const [gdmSource, setGdmSource] = useState("auto");
  const [gdmLibraryPath, setGdmLibraryPath] = useState("");
  const [gdmCommands, setGdmCommands] = useState("");

  const [liveDraft, setLiveDraft] = useState<LiveDraft>(() => liveDraftFromState(liveCurrent));
  const liveBase = liveDraftFromState(liveCurrent);
  const liveKey = JSON.stringify(liveBase);
  const liveDirty = JSON.stringify(liveDraft) !== liveKey;
  const liveDirtyRef = useRef(false);
  liveDirtyRef.current = liveDirty;
  useEffect(() => {
    if (!liveDirtyRef.current) setLiveDraft(liveDraftFromState(liveCurrent));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [liveKey]);

  const setLiveField = <K extends keyof LiveDraft>(field: K, value: LiveDraft[K]) =>
    setLiveDraft((prev) => ({ ...prev, [field]: value }));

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

  const rotationActive = !live.active && (rotation.active || rotation.login);
  const singleActive = !live.active && current.kind === "single" && !rotationActive;
  const rotationItems: Json[] = rotation.items ?? [];
  const rotationKey = [
    String(rotation.path ?? ""),
    String(rotation.modified ?? ""),
    ...rotationItems.map((item) => `${String(item.file)}:${String(item.exists)}`),
  ].join("|");
  const [rotationDraft, setRotationDraft] = useState<Json[]>(() => rotationItems);
  useEffect(() => {
    setRotationDraft(rotation.items ?? []);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [rotationKey]);
  const rotationMissing = rotationDraft.filter((item) => item.exists === false).length;

  const libraryFolders = Array.from(new Set(library.map((item) => String(item.folder ?? "")).filter(Boolean)));
  const selectedLibraryFolder = libraryFolders.includes(libraryFolder) ? libraryFolder : "__all__";
  const filteredLibrary = filterBySearch(library, librarySearch).filter(
    (item) => selectedLibraryFolder === "__all__" || String(item.folder ?? "") === selectedLibraryFolder,
  );

  const liveFoldersFound = Array.from(new Set(liveVideos.map((item) => String(item.folder ?? "")).filter(Boolean)));
  const selectedLiveFolder = liveFoldersFound.includes(liveFolder) ? liveFolder : "__all__";
  const filteredVideos = filterBySearch(liveVideos, liveSearch).filter(
    (item) => selectedLiveFolder === "__all__" || String(item.folder ?? "") === selectedLiveFolder,
  );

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
    if (!rotationDraft.length) {
      toast(
        "Nenhuma imagem encontrada. Use as imagens da biblioteca ou configure a pasta de imagens.",
        "error",
        7000,
      );
      return;
    }
    if (rotationMissing > 0) {
      toast("Remova as imagens ausentes da rotação antes de salvar.", "error", 6000);
      return;
    }
    void run(
      "rotation",
      () =>
        api("/api/wallpaper/rotation", {
          method: "POST",
          body: {
            items: rotationDraft.map((item) => ({ file: item.file })),
            login: frequency === "login",
            duration: minutesToSeconds(minutes),
            transition: Number(transition) || 0,
            options: pictureOption || "zoom",
          },
        }),
      "Rotação salva e ativada.",
    );
  };

  const liveAction = (
    body: Json,
    fallback: string,
    key = `lw:${body.action}`,
    onDone?: () => void,
  ) => {
    if (extension.needs_relogin && ["apply", "repair", "pause", "resume"].includes(body.action)) {
      toast(
        extension.script_stale
          ? "O Live Core foi atualizado, mas esta sessão do GNOME ainda está usando a versão anterior. Saia da sessão e entre novamente para aplicar a integração com o Blur my Shell."
          : "A extensão está instalada, mas esta sessão do GNOME ainda não a reconhece. Saia da sessão e entre novamente; depois recarregue o Vesper.",
        "error",
        12000,
      );
      return;
    }
    void run(
      key,
      async () => {
        const result = await api<{ state?: AppState; message?: string }>("/api/live-wallpaper", {
          method: "POST",
          body,
        });
        onDone?.();
        return result;
      },
      fallback,
    );
  };

  const saveLiveSettings = () =>
    liveAction(
      {
        action: "settings",
        ...liveDraft,
        // O backend trata a opção "a cada login" separadamente.
        change_wallpaper_login: liveDraft.change_wallpaper && liveDraft.change_wallpaper_login,
        change_wallpaper_directory: liveDraft.change_wallpaper_directory.trim(),
      },
      "Configurações do papel de parede vivo aplicadas.",
      "lw:settings",
    );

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

  const activateVideo = (item: Json) => {
    if (live.active && liveCurrent.video_path === item.path) {
      if (live.paused) {
        liveAction({ action: "resume" }, "Vídeo retomado.");
      } else {
        toast(`“${String(item.name)}” já é o papel de parede vivo ativo.`, "success", 4000);
      }
      return;
    }
    liveAction({ action: "apply", video_path: item.path }, "Papel de parede vivo atualizado.");
  };

  // Fonte escolhida para o quadro do GDM.
  type GdmChoice = { path: string; version: string; video: boolean };
  const currentVideo: GdmChoice | null =
    live.active && liveCurrent.video_path
      ? {
          path: String(liveCurrent.video_path),
          version: String(liveCurrent.video_version ?? ""),
          video: true,
        }
      : null;
  const currentWallpaper: GdmChoice | null = current.preview_path
    ? {
        path: String(current.preview_path),
        version: String(current.preview_version ?? ""),
        video: false,
      }
    : null;
  const selectedLibraryItem = library.find((item) => String(item.path) === gdmLibraryPath) ?? library[0];
  let gdmChoice: GdmChoice | null = null;
  if (gdmSource === "library" && selectedLibraryItem) {
    gdmChoice = {
      path: String(selectedLibraryItem.path),
      version: String(selectedLibraryItem.version ?? ""),
      video: false,
    };
  } else if (gdmSource === "video") {
    gdmChoice = currentVideo;
  } else if (gdmSource === "wallpaper") {
    gdmChoice = currentWallpaper;
  } else if (gdmSource === "auto") {
    gdmChoice = currentVideo ?? currentWallpaper;
  }
  const gdmPreviewSrc =
    gdmSource === "prepared"
      ? gdm.poster_url
        ? String(gdm.poster_url)
        : ""
      : gdmChoice
        ? gdmChoice.video
          ? videoThumbUrl(gdmChoice.path, gdmChoice.version)
          : thumbUrl(gdmChoice.path, gdmChoice.version)
        : "";
  const gdmChoiceLabel = gdmSource === "prepared"
    ? "Último JPEG preparado para instalação"
    : gdmChoice
      ? `${gdmChoice.video ? "Quadro do vídeo" : "Imagem"}: ${basename(gdmChoice.path)}`
      : "Escolha uma fonte disponível.";

  const prepareGdm = () => {
    if (!gdmChoice) {
      toast("Escolha uma fonte disponível para o GDM.", "error", 6000);
      return;
    }
    void run(
      "gdm-generate",
      async () => {
        const result = await api<{ state?: AppState; message?: string; commands?: string[] }>(
          "/api/wallpaper/gdm-poster",
          {
            method: "POST",
            body: {
              source: gdmSource,
              path: gdmSource === "library" ? gdmChoice.path : "",
              expected_path: gdmChoice.path,
              version: gdmChoice.version,
            },
          },
        );
        setGdmCommands((result.commands ?? []).join("\n"));
        setGdmSource("prepared");
        return result;
      },
      "Imagem do GDM preparada.",
    );
  };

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

  const previewSrc = currentVideo ? videoThumbUrl(currentVideo.path, currentVideo.version) : current.preview_path
    ? imageUrl(String(current.preview_path), current.preview_version)
    : "";
  const liveState = extension.needs_relogin
    ? { label: "Relogin necessário", tone: "warn" as const }
    : live.active
      ? live.paused
        ? { label: "Vídeo pausado", tone: "warn" as const }
        : { label: "Vídeo ativo", tone: "ok" as const }
      : extension.enabled
        ? { label: "Extensão carregada", tone: "subtle" as const }
        : { label: "Desativado", tone: "subtle" as const };

  const pickerInitial =
    picker === "static"
      ? staticFolders[0] ?? ""
      : picker === "live"
        ? liveFolders[0] ?? ""
        : liveDraft.change_wallpaper_directory;

  const pickerTitle =
    picker === "static"
      ? "Pasta das imagens de papel de parede"
      : picker === "live"
        ? "Pasta dos vídeos (live wallpapers)"
        : "Pasta da rotação de vídeos do Live Core";

  const chooseFolder = (path: string) => {
    if (picker === "liveDir") {
      setLiveField("change_wallpaper_directory", path);
      return;
    }
    if (picker === "static") {
      setLibraryFolder("__all__");
      void run(
        "folders-static",
        () =>
          api("/api/wallpaper/library-config", {
            method: "POST",
            body: { static_folders: [path] },
          }),
        "Pasta das imagens atualizada.",
      );
      return;
    }
    if (picker === "live") {
      setLiveFolder("__all__");
      void run(
        "folders-live",
        () =>
          api("/api/wallpaper/library-config", {
            method: "POST",
            body: { live_folders: [path] },
          }),
        "Pasta dos vídeos atualizada.",
      );
    }
  };

  return (
    <div className="grid grid-cols-1 gap-5 md:grid-cols-2">
      <PageHeader
        title="Papéis de parede"
        description="Escolha uma imagem, programe uma rotação ou use um vídeo como fundo."
      />

      <Card
        wide
        title="Papel de parede atual"
        aside={
          <Pill tone={live.active ? liveState.tone : rotationActive ? "ok" : "subtle"}>
            {live.active ? liveState.label : rotationActive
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
              <div className="aspect-video w-full overflow-hidden">
                <img
                  src={previewSrc}
                  alt="Prévia do papel de parede atual"
                  className="h-full w-full object-cover"
                />
              </div>
            ) : (
              <div className="flex aspect-video items-center justify-center text-sm text-slate-500">
                Sem prévia disponível
              </div>
            )}
          </div>
          <div className="flex flex-col gap-3">
            <div>
              <strong className="block text-sm text-slate-100">
                {currentVideo ? basename(currentVideo.path) : current.preview_path ? basename(String(current.preview_path)) : "Papel de parede do sistema"}
              </strong>
              <Note>
                {live.active
                  ? "Ao desativar o vídeo, o fundo anterior volta a aparecer."
                  : rotation.login ? "A imagem muda a cada login."
                  : current.is_rotation_active
                  ? `Rotação: ${rotationItems.length} imagens · ${rotation.active_index + 1} ativa`
                  : current.kind === "single"
                    ? "Imagem fixa aplicada pelo Vesper."
                    : "Usando o papel de parede padrão do Bluefin."}
              </Note>
            </div>
            {!live.active && <Field label="Enquadramento">
              <Select value={pictureOption} onChange={(event) => changePictureOptions(event.target.value)}>
                {pictureOptions.map((option) => (
                  <option key={option} value={option}>
                    {option}
                  </option>
                ))}
              </Select>
            </Field>}
            <div className="flex items-center justify-between gap-4 rounded-xl border border-slate-800 bg-slate-950/45 px-4 py-3">
              <div className="min-w-0">
                <p className="text-sm font-medium text-slate-100">Imagem fixa</p>
                <Note>
                  {singleActive
                    ? "Ativa. Desative para voltar ao fundo padrão do Bluefin."
                    : "Ative para aplicar a imagem selecionada acima."}
                </Note>
              </div>
              <div className="flex shrink-0 items-center gap-3">
                {(pending.startsWith("single:") || pending === "bluefin-default") && (
                  <span className="text-xs text-slate-400">Aplicando…</span>
                )}
                <Switch
                  checked={Boolean(singleActive)}
                  disabled={pending.startsWith("single:") || pending === "bluefin-default"}
                  label={singleActive ? "Desativar imagem fixa" : "Ativar imagem fixa"}
                  onChange={toggleStatic}
                />
              </div>
            </div>
            <div className="flex flex-wrap gap-2">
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
        wide
        title="Rotação de imagens"
        aside={<Pill tone={rotationActive ? "ok" : "subtle"}>{rotationActive ? "Ativa" : "Inativa"}</Pill>}
      >
        <details>
          <summary className="cursor-pointer text-sm text-slate-300 hover:text-white">
            Configurar rotação · {rotationDraft.length} imagens
            {rotationMissing > 0 && ` · ${rotationMissing} ausente(s)`}
          </summary>
        <div className="mt-4 grid gap-4">
          {live.active && <Note>Salvar a rotação desativa o vídeo e exibe as imagens selecionadas.</Note>}
          {rotation.error && <Note tone="warn">{String(rotation.error)}</Note>}
          <div className="grid gap-2">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span className="text-xs font-medium tracking-wide text-slate-400 uppercase">
                Imagens na rotação ({rotationDraft.length})
              </span>
              <Button
                disabled={library.length === 0}
                onClick={() =>
                  setRotationDraft(
                    library.map((item) => ({
                      file: item.path,
                      duration: 1800,
                      exists: true,
                    })),
                  )
                }
                className="px-2.5 py-1.5 text-xs"
              >
                Usar imagens da biblioteca
              </Button>
            </div>
            {rotationDraft.length === 0 ? (
              <Note>Nenhuma imagem na rotação. Use as imagens da biblioteca atual.</Note>
            ) : (
              <ul className="grid max-h-64 gap-2 overflow-y-auto rounded-xl border border-slate-800 bg-slate-950/40 p-2">
                {rotationDraft.map((item, index) => {
                  const missing = item.exists === false;
                  const name = basename(String(item.file));
                  return (
                    <li
                      key={`${String(item.file)}-${index}`}
                      className={
                        "grid grid-cols-[72px_minmax(0,1fr)_auto] items-center gap-3 rounded-xl border px-2.5 py-2 transition sm:grid-cols-[86px_minmax(0,1fr)_auto] " +
                        (missing
                          ? "border-rose-500/30 bg-rose-500/5"
                          : "border-slate-800 bg-slate-950/50 hover:border-slate-700 hover:bg-slate-900/60")
                      }
                    >
                      <div className="aspect-[86/56] w-full overflow-hidden rounded-lg border border-slate-800 bg-gradient-to-br from-slate-800 to-slate-950">
                        {missing ? (
                          <div className="flex h-full w-full items-center justify-center text-[10px] font-medium text-rose-300">
                            Ausente
                          </div>
                        ) : (
                          <img
                            src={thumbUrl(String(item.file))}
                            alt=""
                            loading="lazy"
                            className="h-full w-full object-cover"
                          />
                        )}
                      </div>
                      <div className="min-w-0">
                        <div className="flex min-w-0 items-center gap-2">
                          <span className="inline-flex h-5 min-w-5 shrink-0 items-center justify-center rounded-md border border-indigo-400/20 bg-indigo-500/15 px-1.5 text-[10px] font-bold text-indigo-200">
                            {index + 1}
                          </span>
                          <span
                            className={"min-w-0 flex-1 truncate text-xs font-medium " + (missing ? "text-rose-200" : "text-slate-100")}
                            title={String(item.file)}
                          >
                            {name}
                          </span>
                        </div>
                        <p
                          className="mt-1 truncate text-[11px] text-slate-500"
                          title={String(item.file)}
                        >
                          {missing ? "Arquivo não encontrado — remova para salvar" : shortHome(String(item.file))}
                        </p>
                      </div>
                      <Button
                        onClick={() =>
                          setRotationDraft((items) => items.filter((_, i) => i !== index))
                        }
                        className="px-2.5 py-1.5 text-[11px]"
                        aria-label={`Remover ${name} da rotação`}
                      >
                        Remover
                      </Button>
                    </li>
                  );
                })}
              </ul>
            )}
            {rotationMissing > 0 && (
              <Note tone="warn">
                {rotationMissing} imagem(ns) não existe(m) mais. Remova-a(s) para salvar a rotação.
              </Note>
            )}
          </div>
          <div className="grid gap-4 sm:grid-cols-3">
            <Field label="Frequência">
              <Select value={frequency} onChange={(event) => setFrequency(event.target.value)}>
                <option value="interval">Por intervalo</option>
                <option value="login">Somente a cada login</option>
              </Select>
            </Field>
            <Field label="Duração (minutos)">
              <TextInput
                type="number"
                min={1}
                step={0.5}
                value={minutes}
                onChange={(event) => setMinutes(event.target.value)}
                disabled={frequency === "login"}
              />
            </Field>
            <Field label="Transição (segundos)">
              <TextInput
                type="number"
                min={0}
                max={60}
                step={1}
                value={transition}
                onChange={(event) => setTransition(event.target.value)}
              />
            </Field>
          </div>
          <div className="flex flex-wrap items-center gap-3">
            <Button variant="primary" onClick={saveRotation} disabled={pending === "rotation"}>
              {pending === "rotation" ? "Salvando…" : "Salvar rotação"}
            </Button>
            <Note>
              {rotationActive && rotation.login ? "Ativa · a cada login" : rotationActive
                ? `Ativa · próxima troca em ${rotation.next_seconds ?? "—"} s`
                : "Rotação inativa"}
            </Note>
          </div>
        </div>
        </details>
      </Card>

      <Card
        wide
        title="Biblioteca de imagens"
        subtitle={live.active ? "Escolher uma imagem desativa o vídeo e aplica o fundo fixo." : "Clique em uma imagem para aplicá-la como papel de parede fixo."}
        aside={<Pill>{library.length} imagens</Pill>}
      >
        <div className="mb-4 grid gap-4 sm:grid-cols-2">
          <Field label="Pasta de imagens" hint="As imagens e a rotação usam esta pasta.">
            <button
              type="button"
              onClick={() => setPicker("static")}
              className="flex w-full cursor-pointer items-center justify-between gap-2 rounded-lg border border-slate-700 bg-slate-950/80 px-3 py-2 text-left text-sm text-slate-100 transition hover:border-slate-500"
            >
              <span className="min-w-0 truncate" title={staticFolders[0] ?? ""}>
                {staticFolders[0] ? shortHome(staticFolders[0]) : "Escolher pasta…"}
              </span>
              <FolderOpen className="size-4 shrink-0 text-slate-400" aria-hidden="true" />
            </button>
          </Field>
          <Field label="Filtrar por pasta">
            <Select
              value={selectedLibraryFolder}
              onChange={(event) => setLibraryFolder(event.target.value)}
              disabled={libraryFolders.length === 0}
            >
              <option value="__all__">Todas as pastas</option>
              {libraryFolders.map((folder) => (
                <option key={folder} value={folder}>
                  {shortHome(folder)}
                </option>
              ))}
            </Select>
          </Field>
        </div>
        <TextInput
          type="search"
          aria-label="Buscar imagens por nome ou pasta"
          value={librarySearch}
          onChange={(event) => setLibrarySearch(event.target.value)}
          placeholder="Buscar por nome ou pasta…"
          className="mb-4"
        />
        {filteredLibrary.length === 0 ? (
          <Note>
            {library.length === 0
              ? "Nenhuma imagem encontrada. Escolha a pasta de imagens acima."
              : "Nenhuma imagem encontrada para este filtro."}
          </Note>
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
                <div className="aspect-video w-full overflow-hidden">
                  <img
                    src={thumbUrl(String(item.path))}
                    alt={String(item.name)}
                    loading="lazy"
                    className="h-full w-full object-cover transition group-hover:opacity-90"
                  />
                </div>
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
        title="Papel de parede em vídeo"
        subtitle="Reproduza vídeos na área de trabalho com a extensão Live Core."
        aside={<Pill tone={liveState.tone}>{liveState.label}</Pill>}
      >
        <div className="grid gap-4">
          <Note tone={extension.needs_relogin ? "warn" : "muted"}>
            {!extension.installed
              ? "A extensão Live Core não está instalada — ela acompanha o Vesper; reinstale o pacote para restaurá-la."
              : extension.needs_relogin
                ? extension.script_stale
                  ? "Live Core foi atualizada, mas esta sessão do GNOME ainda está usando a versão anterior. Saia da sessão e entre novamente para aplicar a integração com o Blur my Shell."
                  : "Live Core instalada, mas esta sessão do GNOME ainda não a carregou. Saia da sessão e entre novamente para usar o vídeo."
                : extension.enabled
                  ? `Extensão ativa · renderer ${extension.renderer_processes ?? 0} processo(s)`
                  : "Extensão instalada, mas desabilitada."}
          </Note>
          {liveCurrent.video_missing && (
            <Note tone="warn">
              O vídeo selecionado não existe mais. Escolha outro na biblioteca abaixo e ative o
              papel de parede vivo.
            </Note>
          )}
          {liveCurrent.video_name && (
            <Note>
              Vídeo atual: <strong className="text-slate-300">{String(liveCurrent.video_name)}</strong>
              {live.paused ? " · pausado" : ""}
            </Note>
          )}
          <div className="flex items-center justify-between gap-4 rounded-xl border border-slate-800 bg-slate-950/45 px-4 py-3">
            <div className="min-w-0">
              <p className="text-sm font-medium text-slate-100">Papel de parede vivo</p>
              <Note>
                {live.active
                  ? "Ativo. Desative para voltar ao fundo anterior."
                  : "Ative para reproduzir o vídeo selecionado."}
              </Note>
            </div>
            <div className="flex shrink-0 items-center gap-3">
              {(pending === "lw:apply" || pending === "lw:stop") && (
                <span className="text-xs text-slate-400">Aplicando…</span>
              )}
              <Switch
                checked={Boolean(live.active)}
                disabled={
                  pending === "lw:apply" ||
                  pending === "lw:stop" ||
                  !extension.installed ||
                  (extension.needs_relogin && !live.active) ||
                  (!live.active && !liveCurrent.video_path && liveVideos.length === 0)
                }
                label={live.active ? "Desativar papel vivo" : "Ativar papel vivo"}
                onChange={toggleLive}
              />
            </div>
          </div>
          <div className="flex flex-wrap gap-2">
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
              disabled={pending === "lw:battery_saver" || !extension.installed}
              onClick={() =>
                liveAction(
                  { action: "battery_saver" },
                  "Modo economia aplicado: pausa na bateria, com janelas cobrindo o fundo e na tela de bloqueio.",
                )
              }
              title="Pausa o vídeo quando ninguém pode estar vendo: bateria, janelas por cima, foco em outra janela e tela de bloqueio"
            >
              Modo economia
            </Button>
            <Button
              disabled={pending === "lw:restore" || !extension.installed}
              onClick={() =>
                liveAction({ action: "restore" }, "Renderização do papel de parede vivo restaurada.")
              }
            >
              Restaurar renderização
            </Button>
          </div>

          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            <Field label={`Volume · ${liveDraft.volume}%`}>
              <input
                type="range"
                aria-label="Volume do vídeo"
                min={0}
                max={100}
                step={5}
                value={liveDraft.volume}
                onChange={(event) => setLiveField("volume", Number(event.target.value))}
                className="w-full accent-indigo-500"
              />
            </Field>
            <Field label="Enquadramento do vídeo">
              <Select
                value={liveDraft.content_fit}
                onChange={(event) => setLiveField("content_fit", Number(event.target.value))}
              >
                {fits.map((entry) => (
                  <option key={String(entry.value)} value={String(entry.value)}>
                    {String(entry.label)}
                  </option>
                ))}
              </Select>
            </Field>
            <Field label="Pausar automaticamente">
              <Select
                value={liveDraft.pause_on_fullscreen}
                onChange={(event) => setLiveField("pause_on_fullscreen", Number(event.target.value))}
              >
                {pauseModes.map((mode) => (
                  <option key={String(mode.value)} value={String(mode.value)}>
                    {String(mode.label)}
                  </option>
                ))}
              </Select>
            </Field>
            <Field label="Raio do canto (px)">
              <TextInput
                type="number"
                min={0}
                max={100}
                step={1}
                value={liveDraft.corner_radius}
                onChange={(event) => setLiveField("corner_radius", Number(event.target.value))}
              />
            </Field>
          </div>
          <div className="grid gap-2 sm:grid-cols-2">
            <Check
              checked={liveDraft.mute}
              onChange={(value) => setLiveField("mute", value)}
              label="Sem som"
            />
            <Check
              checked={liveDraft.show_on_lock_screen}
              onChange={(value) => setLiveField("show_on_lock_screen", value)}
              label="Mostrar na tela de bloqueio"
            />
            <Check
              checked={liveDraft.random_start}
              onChange={(value) => setLiveField("random_start", value)}
              label="Início aleatório"
            />
            <Check
              checked={liveDraft.change_wallpaper}
              onChange={(value) => setLiveField("change_wallpaper", value)}
              label="Rotacionar vídeos do papel de parede vivo"
            />
          </div>
          {liveDraft.change_wallpaper && (
            <div className="grid gap-4 rounded-xl border border-slate-800/70 bg-slate-950/30 p-4 sm:grid-cols-2 lg:grid-cols-3">
              <Field label="Trocar vídeo">
                <Select
                  value={liveDraft.change_wallpaper_login ? "login" : "interval"}
                  onChange={(event) =>
                    setLiveField("change_wallpaper_login", event.target.value === "login")
                  }
                >
                  <option value="interval">Por intervalo</option>
                  <option value="login">Somente a cada login</option>
                </Select>
              </Field>
              <Field label="Tempo da rotação (minutos)">
                <TextInput
                  type="number"
                  min={1}
                  max={1440}
                  step={1}
                  value={liveDraft.change_wallpaper_interval}
                  disabled={liveDraft.change_wallpaper_login}
                  onChange={(event) =>
                    setLiveField("change_wallpaper_interval", Number(event.target.value))
                  }
                />
              </Field>
              <Field label="Ordem da rotação de vídeos">
                <Select
                  value={liveDraft.change_wallpaper_mode}
                  onChange={(event) =>
                    setLiveField("change_wallpaper_mode", Number(event.target.value))
                  }
                >
                  <option value={0}>Sequencial</option>
                  <option value={1}>Sequencial inversa</option>
                  <option value={2}>Aleatória</option>
                </Select>
              </Field>
              <Field
                label="Pasta da rotação (Live Core)"
                hint="Use uma pasta com vídeos para a rotação automática."
              >
                <button
                  type="button"
                  onClick={() => setPicker("liveDir")}
                  className="flex w-full cursor-pointer items-center justify-between gap-2 rounded-lg border border-slate-700 bg-slate-950/80 px-3 py-2 text-left text-sm text-slate-100 transition hover:border-slate-500"
                >
                  <span className="min-w-0 truncate" title={liveDraft.change_wallpaper_directory}>
                    {liveDraft.change_wallpaper_directory
                      ? shortHome(liveDraft.change_wallpaper_directory)
                      : "Escolher pasta…"}
                  </span>
                  <FolderOpen className="size-4 shrink-0 text-slate-400" aria-hidden="true" />
                </button>
              </Field>
            </div>
          )}
          <div className="flex flex-wrap items-center gap-3">
            <Button
              variant="primary"
              onClick={saveLiveSettings}
              disabled={pending === "lw:settings" || !extension.installed || !extension.schema_available}
            >
              {pending === "lw:settings" ? "Salvando…" : "Salvar configurações do vídeo"}
            </Button>
            {liveDirty && <Note tone="warn">Alterações ainda não salvas.</Note>}
          </div>
        </div>
      </Card>

      <Card
        wide
        title="Biblioteca de live wallpapers"
        subtitle="Clique em um vídeo para aplicá-lo como papel de parede vivo."
        aside={<Pill>{liveVideos.length} vídeos</Pill>}
      >
        <div className="mb-4 grid gap-4 sm:grid-cols-2">
          <Field label="Pasta de vídeos" hint="Os vídeos exibidos abaixo vêm desta pasta.">
            <button
              type="button"
              onClick={() => setPicker("live")}
              className="flex w-full cursor-pointer items-center justify-between gap-2 rounded-lg border border-slate-700 bg-slate-950/80 px-3 py-2 text-left text-sm text-slate-100 transition hover:border-slate-500"
            >
              <span className="min-w-0 truncate" title={liveFolders[0] ?? ""}>
                {liveFolders[0] ? shortHome(liveFolders[0]) : "Escolher pasta…"}
              </span>
              <FolderOpen className="size-4 shrink-0 text-slate-400" aria-hidden="true" />
            </button>
          </Field>
          <Field label="Filtrar por pasta">
            <Select
              value={selectedLiveFolder}
              onChange={(event) => setLiveFolder(event.target.value)}
              disabled={liveFoldersFound.length === 0}
            >
              <option value="__all__">Todas as pastas</option>
              {liveFoldersFound.map((folder) => (
                <option key={folder} value={folder}>
                  {shortHome(folder)}
                </option>
              ))}
            </Select>
          </Field>
        </div>
        <TextInput
          type="search"
          aria-label="Buscar vídeos"
          value={liveSearch}
          onChange={(event) => setLiveSearch(event.target.value)}
          placeholder="Buscar vídeos…"
          className="mb-4"
        />
        {filteredVideos.length === 0 ? (
          <Note>
            {liveVideos.length === 0
              ? "Nenhum vídeo encontrado. Escolha a pasta de vídeos acima."
              : "Nenhum vídeo encontrado para este filtro."}
          </Note>
        ) : (
          <div className="grid max-h-80 grid-cols-2 gap-3 overflow-y-auto pr-1 sm:grid-cols-3 lg:grid-cols-5">
            {filteredVideos.map((item) => {
              const activeVideo = live.active && liveCurrent.video_path === item.path;
              return (
                <button
                  key={item.path}
                  type="button"
                  title={String(item.name)}
                  onClick={() => activateVideo(item)}
                  className={
                    "group cursor-pointer overflow-hidden rounded-lg border bg-slate-950/50 text-left transition " +
                    (activeVideo
                      ? "border-indigo-400 ring-1 ring-indigo-400/50"
                      : "border-slate-800 hover:border-indigo-500")
                  }
                >
                  <div className="aspect-video w-full overflow-hidden">
                    <img
                      src={videoThumbUrl(String(item.path))}
                      alt={String(item.name)}
                      loading="lazy"
                      className="h-full w-full object-cover"
                    />
                  </div>
                  <span className="flex items-center justify-between gap-1 px-2 py-1.5 text-[11px]">
                    <span className="min-w-0 truncate text-slate-400">{String(item.name)}</span>
                    {activeVideo && (
                      <span className="shrink-0 text-[10px] font-medium text-indigo-300">
                        {live.paused ? "Pausado" : "Ativo"}
                      </span>
                    )}
                  </span>
                </button>
              );
            })}
          </div>
        )}
      </Card>

      <Card
        wide
        title="Tela de login (GDM)"
        subtitle="Use uma imagem estática do fundo atual na tela de login do GNOME."
        aside={
          <Pill tone={gdm.snippet_installed ? "ok" : "subtle"}>
            {gdm.snippet_installed ? "Instalada" : gdm.installed ? "Parcial" : "Não instalada"}
          </Pill>
        }
      >
        <div className="grid gap-4 md:grid-cols-[1fr_1.2fr]">
          <div className="overflow-hidden rounded-xl border border-slate-800 bg-slate-950/60">
            {gdmPreviewSrc ? (
              <div className="aspect-video w-full overflow-hidden">
                <img
                  src={gdmPreviewSrc}
                  alt="Prévia da imagem do GDM"
                  className="h-full w-full object-cover"
                />
              </div>
            ) : (
              <div className="flex aspect-video items-center justify-center text-sm text-slate-500">
                Nenhuma imagem disponível
              </div>
            )}
          </div>
          <div className="flex flex-col gap-3">
            <Note>
              {gdm.overlay
                ? "Bluefin/GNOME OS com org.gnome.Shell@gdm.service: a imagem é aplicada por sobreposição do greeter (requer administrador)."
                : "Método legado via dconf; a instalação usa pkexec."}
            </Note>
            <Field label="Fonte da imagem">
              <Select value={gdmSource} onChange={(event) => setGdmSource(event.target.value)}>
                <option value="auto">Vídeo atual ou wallpaper atual</option>
                <option value="video">Quadro do vídeo atual</option>
                <option value="wallpaper">Wallpaper atual</option>
                <option value="library">Imagem da biblioteca</option>
                <option value="prepared" disabled={!gdm.poster_exists}>
                  Última imagem preparada
                </option>
              </Select>
            </Field>
            {gdmSource === "library" && (
              <Field label="Imagem da biblioteca">
                <Select
                  value={selectedLibraryItem ? String(selectedLibraryItem.path) : ""}
                  onChange={(event) => setGdmLibraryPath(event.target.value)}
                  disabled={library.length === 0}
                >
                  {library.length === 0 && <option value="">Nenhuma imagem na biblioteca</option>}
                  {library.map((item) => (
                    <option key={String(item.path)} value={String(item.path)}>
                      {String(item.name)} — {shortHome(String(item.folder ?? ""))}
                    </option>
                  ))}
                </Select>
              </Field>
            )}
            <Note>{gdmChoiceLabel}</Note>
            {!gdm.ffmpeg && (
              <Note tone="warn">ffmpeg não encontrado no host: quadros de vídeo não podem ser extraídos.</Note>
            )}
            <div className="flex flex-wrap gap-2">
              <Button
                variant="primary"
                onClick={prepareGdm}
                disabled={
                  pending === "gdm-generate" ||
                  gdmSource === "prepared" ||
                  !gdmChoice
                }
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
            {gdmCommands && (
              <div>
                <Note>Alternativa manual à instalação pelo botão:</Note>
                <pre className="mt-1 overflow-x-auto rounded-lg bg-slate-950/70 p-3 text-[11px] text-slate-300">
                  {gdmCommands}
                </pre>
              </div>
            )}
            <Note>
              Salve o trabalho e reinicie o computador para iniciar uma nova sessão do greeter.
            </Note>
          </div>
        </div>
      </Card>

      {picker && (
        <FolderPicker
          title={pickerTitle}
          initialPath={pickerInitial || String(state.app?.home ?? "")}
          onClose={() => setPicker(null)}
          onSelect={chooseFolder}
        />
      )}
    </div>
  );
}
