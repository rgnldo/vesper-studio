import { Film, Image as ImageIcon, LogIn, RefreshCw } from "lucide-react";
import { Activity, useEffect, useState } from "react";
import {
  Banner,
  Button,
  ConfirmAction,
  Field,
  LiveBadge,
  Note,
  PageHeader,
  Pill,
  Segmented,
} from "../components/ui";
import { useActions } from "../lib/actions";
import { api, imageUrl, videoThumbUrl } from "../lib/api";
import { basename } from "../lib/format";
import type { AppState } from "../lib/types";
import { ImagesPanel } from "./wallpaper/ImagesPanel";
import { LoginPanel } from "./wallpaper/LoginPanel";
import { VideosPanel } from "./wallpaper/VideosPanel";
import { RELOGIN_TEXT, type ShowToast, wallpaperModel } from "./wallpaper/shared";

type Section = "images" | "videos" | "login";

const PICTURE_LABELS: Record<string, string> = {
  zoom: "Preencher",
  scaled: "Ajustar",
  centered: "Centralizar",
  stretched: "Esticar",
  wallpaper: "Mosaico",
  wallpapered: "Mosaico",
  spanned: "Estender entre telas",
  none: "Nenhum",
};

const MODE_LABEL = {
  video: "Vídeo",
  rotation: "Rotação",
  single: "Imagem",
  default: "Padrão do sistema",
};

export function WallpaperView({
  state,
  onState,
  toast,
  onRefresh,
}: {
  state: AppState;
  onState: (state: AppState) => void;
  toast: ShowToast;
  onRefresh: () => Promise<boolean>;
}) {
  const model = wallpaperModel(state);
  const { current, rotation, live, extension, liveCurrent, library, liveVideos, mode } = model;
  const actions = useActions(onState, toast);
  const { run, isPending } = actions;
  const [section, setSection] = useState<Section>(live.active ? "videos" : "images");
  const [checking, setChecking] = useState(false);

  const serverPictureOption = String(current.picture_options || model.pictureOptions[0] || "zoom");
  const [pictureOption, setPictureOption] = useState(serverPictureOption);
  useEffect(() => setPictureOption(serverPictureOption), [serverPictureOption]);

  const changePictureOption = (value: string) => {
    setPictureOption(value);
    void run(
      "picture-options",
      () => api("/api/wallpaper/options", { method: "POST", body: { options: value } }),
      "Enquadramento atualizado.",
    );
  };

  const recheck = async () => {
    setChecking(true);
    const ok = await onRefresh();
    setChecking(false);
    if (ok) toast("Estado do GNOME verificado.", "success", 3000);
  };

  const previewSrc =
    live.active && liveCurrent.video_path
      ? videoThumbUrl(String(liveCurrent.video_path), liveCurrent.video_version)
      : current.preview_path
        ? imageUrl(String(current.preview_path), current.preview_version)
        : "";
  const title =
    live.active && liveCurrent.video_path
      ? basename(String(liveCurrent.video_path))
      : current.preview_path
        ? basename(String(current.preview_path))
        : "Papel de parede do sistema";
  const rotationCount = (rotation.items ?? []).length;
  const description = {
    video: live.paused ? "Vídeo pausado." : "O vídeo toca atrás das janelas.",
    rotation: rotation.login
      ? `${rotationCount} imagens · troca a cada login.`
      : `${rotationCount} imagens · imagem ${Number(rotation.active_index ?? 0) + 1} agora.`,
    single: "Imagem fixa escolhida no Vesper.",
    default: "Papel de parede padrão do sistema.",
  }[mode];

  return (
    <div className="grid grid-cols-1 gap-5 md:grid-cols-2">
      <PageHeader
        title="Papéis de parede"
        description="Escolha uma imagem, programe uma rotação ou use um vídeo como fundo."
      />

      {/* Agora na tela: prévia grande e ações rápidas, como no Android. */}
      <section
        aria-label="Papel de parede atual"
        className="grid overflow-hidden rounded-2xl border border-slate-800 bg-slate-900/65 shadow-lg shadow-black/10 md:col-span-2 md:grid-cols-[minmax(0,1.5fr)_minmax(0,1fr)]"
      >
        <div className="relative bg-slate-950">
          {previewSrc ? (
            <img src={previewSrc} alt="" className="aspect-video h-full w-full object-cover" />
          ) : (
            <div className="grid aspect-video place-items-center text-sm text-slate-400">
              Sem prévia disponível
            </div>
          )}
          <span className="absolute top-3 left-3 inline-flex items-center gap-1.5 rounded-full bg-slate-950/80 px-2.5 py-1 text-xs font-medium text-slate-100 backdrop-blur">
            {mode === "video" ? <Film className="size-3.5" aria-hidden="true" /> : <ImageIcon className="size-3.5" aria-hidden="true" />}
            {MODE_LABEL[mode]}
            {mode === "video" && live.paused && " · pausado"}
          </span>
        </div>
        <div className="flex min-w-0 flex-col gap-4 p-4 sm:p-5">
          <div className="min-w-0">
            <p className="text-xs font-medium tracking-wide text-slate-400 uppercase">Agora na tela</p>
            <h3 className="mt-1 truncate text-lg font-semibold text-slate-50" title={title}>
              {title}
            </h3>
            <Note>{description}</Note>
          </div>
          {mode !== "video" && (
            <Field label={<span className="flex items-center gap-2">Enquadramento <LiveBadge /></span>}>
              <div className="flex flex-wrap gap-1.5" role="radiogroup" aria-label="Enquadramento da imagem">
                {model.pictureOptions
                  .filter((option) => option !== "none")
                  .map((option) => (
                    <button
                      key={option}
                      type="button"
                      role="radio"
                      aria-checked={pictureOption === option}
                      disabled={isPending("picture-options")}
                      onClick={() => changePictureOption(option)}
                      className={
                        "cursor-pointer rounded-lg border px-2.5 py-1.5 text-xs font-medium transition disabled:cursor-wait " +
                        (pictureOption === option
                          ? "border-indigo-400 bg-indigo-500/20 text-indigo-50"
                          : "border-slate-700 text-slate-300 hover:border-slate-500")
                      }
                    >
                      {PICTURE_LABELS[option] ?? option}
                    </button>
                  ))}
              </div>
            </Field>
          )}
          <div className="mt-auto flex flex-wrap gap-2">
            {mode === "video" && (
              <Button
                disabled={Boolean(extension.needs_relogin) || isPending("lw:pause") || isPending("lw:resume")}
                onClick={() =>
                  void run(
                    `lw:${live.paused ? "resume" : "pause"}`,
                    () =>
                      api("/api/live-wallpaper", {
                        method: "POST",
                        body: { action: live.paused ? "resume" : "pause" },
                      }),
                    live.paused ? "Vídeo retomado." : "Vídeo pausado.",
                  )
                }
              >
                {live.paused ? "Retomar vídeo" : "Pausar vídeo"}
              </Button>
            )}
            {mode !== "default" && (
              <ConfirmAction
                question="Voltar ao papel de parede padrão?"
                detail={
                  mode === "video"
                    ? "O vídeo será desligado."
                    : mode === "rotation"
                      ? "A rotação será interrompida."
                      : undefined
                }
                action="Restaurar"
                onConfirm={() =>
                  void run(
                    "bluefin-default",
                    () => api("/api/wallpaper/bluefin-default", { method: "POST", body: { options: pictureOption } }),
                    "Papel de parede padrão restaurado.",
                  )
                }
              >
                {(request) => (
                  <Button
                    disabled={isPending("bluefin-default")}
                    onClick={(event) => request(event.currentTarget)}
                  >
                    {isPending("bluefin-default") ? "Restaurando…" : "Restaurar padrão"}
                  </Button>
                )}
              </ConfirmAction>
            )}
          </div>
        </div>
      </section>

      {extension.needs_relogin && (
        <Banner
          tone="warn"
          title="Saia e entre novamente na sessão"
          action={
            <Button onClick={() => void recheck()} disabled={checking}>
              <RefreshCw className={checking ? "size-4 animate-spin" : "size-4"} aria-hidden="true" />
              Verificar novamente
            </Button>
          }
        >
          {extension.script_stale ? RELOGIN_TEXT.stale : RELOGIN_TEXT.fresh} Até lá, o vídeo não
          pode ser ligado nem pausado.
        </Banner>
      )}

      <Segmented<Section>
        label="Tipo de papel de parede"
        value={section}
        onChange={setSection}
        items={[
          {
            id: "images",
            label: "Imagens",
            icon: ImageIcon,
            badge: mode === "single" || mode === "rotation" ? <Dot /> : undefined,
          },
          {
            id: "videos",
            label: "Vídeos",
            icon: Film,
            badge: mode === "video" ? <Dot /> : extension.needs_relogin ? <Pill tone="warn">!</Pill> : undefined,
          },
          { id: "login", label: "Tela de login", icon: LogIn },
        ]}
      />

      {/* Activity mantém rascunhos e filtros de cada aba ao alternar. */}
      <Activity mode={section === "images" ? "visible" : "hidden"}>
        <div role="tabpanel" aria-label="Imagens" className="grid grid-cols-1 gap-5 md:col-span-2 md:grid-cols-2">
          <ImagesPanel state={state} actions={actions} toast={toast} pictureOption={pictureOption} />
        </div>
      </Activity>
      <Activity mode={section === "videos" ? "visible" : "hidden"}>
        <div role="tabpanel" aria-label="Vídeos" className="grid grid-cols-1 gap-5 md:col-span-2 md:grid-cols-2">
          <VideosPanel state={state} actions={actions} toast={toast} />
        </div>
      </Activity>
      <Activity mode={section === "login" ? "visible" : "hidden"}>
        <div role="tabpanel" aria-label="Tela de login" className="grid grid-cols-1 gap-5 md:col-span-2 md:grid-cols-2">
          <LoginPanel state={state} actions={actions} toast={toast} />
        </div>
      </Activity>

      {library.length === 0 && liveVideos.length === 0 && (
        <Note>Dica: escolha as pastas de imagens e de vídeos dentro de cada aba.</Note>
      )}
    </div>
  );
}

/** Marca a aba do tipo de fundo em uso. */
function Dot() {
  return (
    <span className="size-2 shrink-0 rounded-full bg-emerald-400" aria-label="em uso" role="img" />
  );
}
