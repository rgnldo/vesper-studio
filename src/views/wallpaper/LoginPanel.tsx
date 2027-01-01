import { useState } from "react";
import { Button, Card, Field, Note, Pill, Select, shortHome } from "../../components/ui";
import { api, thumbUrl, videoThumbUrl } from "../../lib/api";
import { basename } from "../../lib/format";
import type { AppState, Json } from "../../lib/types";
import { type PanelProps, wallpaperModel } from "./shared";

type GdmChoice = { path: string; version: string; video: boolean };

export function LoginPanel({ state, actions, toast }: PanelProps) {
  const { current, live, liveCurrent, library } = wallpaperModel(state);
  const gdm = (state.gdm ?? {}) as Json;
  const { run, isPending } = actions;
  const [source, setSource] = useState("auto");
  const [libraryPath, setLibraryPath] = useState("");
  const [commands, setCommands] = useState("");

  const currentVideo: GdmChoice | null =
    live.active && liveCurrent.video_path
      ? { path: String(liveCurrent.video_path), version: String(liveCurrent.video_version ?? ""), video: true }
      : null;
  const currentWallpaper: GdmChoice | null = current.preview_path
    ? { path: String(current.preview_path), version: String(current.preview_version ?? ""), video: false }
    : null;
  const libraryItem = library.find((item) => String(item.path) === libraryPath) ?? library[0];
  const choice: GdmChoice | null =
    source === "library" && libraryItem
      ? { path: String(libraryItem.path), version: String(libraryItem.version ?? ""), video: false }
      : source === "video"
        ? currentVideo
        : source === "wallpaper"
          ? currentWallpaper
          : source === "auto"
            ? currentVideo ?? currentWallpaper
            : null;
  const previewSrc =
    source === "prepared"
      ? String(gdm.poster_url ?? "")
      : choice
        ? choice.video
          ? videoThumbUrl(choice.path, choice.version)
          : thumbUrl(choice.path, choice.version)
        : "";

  const prepare = () => {
    if (!choice) {
      toast("Escolha uma fonte disponível para a tela de login.", "error", 6000);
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
              source,
              path: source === "library" ? choice.path : "",
              expected_path: choice.path,
              version: choice.version,
            },
          },
        );
        setCommands((result.commands ?? []).join("\n"));
        setSource("prepared");
        return result;
      },
      "Imagem da tela de login preparada.",
    );
  };

  const install = () =>
    void run(
      "gdm-install",
      () => api("/api/wallpaper/gdm-install", { method: "POST", body: { poster_url: gdm.poster_url } }),
      "Imagem da tela de login instalada.",
    );

  const step = (n: number, done: boolean) => (
    <span
      aria-hidden="true"
      className={
        "grid size-6 shrink-0 place-items-center rounded-full text-xs font-bold " +
        (done ? "bg-emerald-500 text-slate-950" : "bg-indigo-500/25 text-indigo-100")
      }
    >
      {done ? "✓" : n}
    </span>
  );

  return (
    <Card
      wide
      title="Tela de login (GDM)"
      subtitle="Mostra uma imagem do seu fundo atual na tela de entrada do GNOME."
      aside={
        <Pill tone={gdm.snippet_installed ? "ok" : "subtle"}>
          {gdm.snippet_installed ? "Instalada" : gdm.installed ? "Parcial" : "Não instalada"}
        </Pill>
      }
    >
      <div className="grid gap-5 md:grid-cols-[1.2fr_1fr]">
        <div className="overflow-hidden rounded-xl border border-slate-800 bg-slate-950/60">
          {previewSrc ? (
            <img src={previewSrc} alt="Prévia da imagem da tela de login" className="aspect-video w-full object-cover" />
          ) : (
            <div className="grid aspect-video place-items-center text-sm text-slate-400">
              Nenhuma imagem disponível
            </div>
          )}
          <p className="truncate px-3 py-2 text-xs text-slate-400">
            {source === "prepared"
              ? "Última imagem preparada"
              : choice
                ? `${choice.video ? "Quadro do vídeo" : "Imagem"}: ${basename(choice.path)}`
                : "Escolha uma fonte disponível."}
          </p>
        </div>
        <ol className="grid content-start gap-4">
          <li className="grid gap-3">
            <div className="flex items-center gap-2 text-sm font-medium text-slate-100">
              {step(1, Boolean(gdm.poster_url))} Escolha e prepare a imagem
            </div>
            <Field label="Fonte">
              <Select value={source} onChange={(event) => setSource(event.target.value)}>
                <option value="auto">Fundo atual (vídeo ou imagem)</option>
                <option value="video" disabled={!currentVideo}>Quadro do vídeo atual</option>
                <option value="wallpaper" disabled={!currentWallpaper}>Imagem atual</option>
                <option value="library" disabled={library.length === 0}>Imagem da biblioteca</option>
                <option value="prepared" disabled={!gdm.poster_exists}>Última imagem preparada</option>
              </Select>
            </Field>
            {source === "library" && (
              <Field label="Imagem">
                <Select
                  value={libraryItem ? String(libraryItem.path) : ""}
                  onChange={(event) => setLibraryPath(event.target.value)}
                >
                  {library.map((item) => (
                    <option key={String(item.path)} value={String(item.path)}>
                      {String(item.name)} — {shortHome(String(item.folder ?? ""))}
                    </option>
                  ))}
                </Select>
              </Field>
            )}
            {!gdm.ffmpeg && (
              <Note tone="warn">ffmpeg não encontrado: quadros de vídeo não podem ser extraídos.</Note>
            )}
            <div>
              <Button
                variant="primary"
                onClick={prepare}
                disabled={isPending("gdm-generate") || source === "prepared" || !choice}
              >
                {isPending("gdm-generate") ? "Preparando…" : "Preparar imagem"}
              </Button>
            </div>
          </li>
          <li className="grid gap-3">
            <div className="flex items-center gap-2 text-sm font-medium text-slate-100">
              {step(2, Boolean(gdm.snippet_installed))} Instale (pede a senha de administrador)
            </div>
            <Note>
              {gdm.overlay
                ? "Aplicada por sobreposição do greeter (Bluefin/GNOME OS)."
                : "Aplicada pelo método dconf do GDM."}{" "}
              Vale a partir da próxima inicialização.
            </Note>
            <div>
              <Button onClick={install} disabled={!gdm.poster_url || isPending("gdm-install")}>
                {isPending("gdm-install") ? "Instalando…" : "Instalar na tela de login"}
              </Button>
            </div>
            {commands && (
              <details className="text-xs text-slate-400">
                <summary className="cursor-pointer hover:text-slate-200">Prefere fazer manualmente?</summary>
                <pre className="mt-2 overflow-x-auto rounded-lg bg-slate-950/70 p-3 text-xs text-slate-300">
                  {commands}
                </pre>
              </details>
            )}
          </li>
        </ol>
      </div>
    </Card>
  );
}
