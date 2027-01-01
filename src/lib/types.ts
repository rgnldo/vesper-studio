// O backend Python devolve objetos JSON grandes; os tipos abaixo cobrem os
// campos usados pela interface (o restante fica acessível via Json).
export type Json = Record<string, any>;

export interface AppState {
  app: Json;
  theme: Json;
  wallpaper: Json;
  library_config: Json;
  live_wallpaper: Json;
  blurmy: Json;
  gdm: Json;
  desktop_tweaks?: Json;
  startup?: Json;
}

export type TabId = "themes" | "catalog" | "wallpaper" | "settings" | "about";

export type ToastKind = "success" | "error";

export interface ToastMessage {
  id: number;
  kind: ToastKind;
  text: string;
}

export interface ApiResult {
  ok?: boolean;
  message?: string;
  state?: AppState;
  [key: string]: unknown;
}
