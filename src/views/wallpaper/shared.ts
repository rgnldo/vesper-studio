import type { useActions } from "../../lib/actions";
import type { AppState, Json, ToastKind } from "../../lib/types";

export type ShowToast = (text: string, kind?: ToastKind, duration?: number) => void;
export type Actions = ReturnType<typeof useActions>;

export interface PanelProps {
  state: AppState;
  actions: Actions;
  toast: ShowToast;
}

/** Leitura derivada do estado, compartilhada pelo cabeçalho e pelos painéis. */
export function wallpaperModel(state: AppState) {
  const wp = state.wallpaper;
  const current = (wp.current ?? {}) as Json;
  const rotation = (wp.rotation ?? {}) as Json;
  const live = state.live_wallpaper;
  const extension = (live.extension ?? {}) as Json;
  const liveCurrent = (live.current ?? {}) as Json;
  const rotationActive = !live.active && Boolean(rotation.active || rotation.login);
  const singleActive = !live.active && current.kind === "single" && !rotationActive;
  return {
    current,
    rotation,
    live,
    extension,
    liveCurrent,
    library: (wp.library ?? []) as Json[],
    pictureOptions: (wp.options ?? []) as string[],
    libraryConfig: (state.library_config ?? {}) as Json,
    liveVideos: (live.options?.videos ?? []) as Json[],
    rotationActive,
    singleActive,
    mode: live.active
      ? ("video" as const)
      : rotationActive
        ? ("rotation" as const)
        : singleActive
          ? ("single" as const)
          : ("default" as const),
  };
}

export const RELOGIN_TEXT = {
  stale:
    "O Live Core foi atualizado, mas esta sessão do GNOME ainda usa a versão anterior.",
  fresh: "O Live Core está instalado, mas esta sessão do GNOME ainda não o carregou.",
};
