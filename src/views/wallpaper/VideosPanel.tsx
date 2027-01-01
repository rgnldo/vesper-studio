import { useState } from "react";
import { FolderPicker } from "../../components/FolderPicker";
import {
  Button,
  Card,
  ConfirmAction,
  DraftBar,
  Field,
  FolderField,
  Note,
  NumberInput,
  Pill,
  Select,
  SwitchRow,
} from "../../components/ui";
import { useDraft } from "../../lib/actions";
import { api, videoThumbUrl } from "../../lib/api";
import type { Json } from "../../lib/types";
import { MediaGrid } from "./MediaGrid";
import { type PanelProps, wallpaperModel } from "./shared";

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

type Picker = "library" | "rotation" | null;

export function VideosPanel({ state, actions, toast }: PanelProps) {
  const { live, extension, liveCurrent, liveVideos } = wallpaperModel(state);
  const liveFolders: string[] = wallpaperModel(state).libraryConfig.live_folders ?? [];
  const fits: Json[] = live.options?.content_fits ?? [];
  const pauseModes: Json[] = live.options?.pause_modes ?? [];
  const { run, isPending, anyPending } = actions;
  const blocked = Boolean(extension.needs_relogin);
  const usable = Boolean(extension.installed) && !blocked;

  const [picker, setPicker] = useState<Picker>(null);
  const [picked, setPicked] = useState("");
  const settings = useDraft(liveDraftFromState(liveCurrent));
  const { draft, set } = settings;

  const liveAction = (body: Json, fallback: string, onDone?: () => void) =>
    void run(
      `lw:${String(body.action)}`,
      () => api("/api/live-wallpaper", { method: "POST", body }),
      fallback,
      onDone,
    );

  const toggleLive = (on: boolean) => {
    if (!on) {
      liveAction({ action: "stop" }, "Vídeo do fundo desativado.");
      return;
    }
    const videoPath = liveCurrent.video_path && !liveCurrent.video_missing
      ? liveCurrent.video_path
      : liveVideos[0]?.path;
    if (!videoPath) {
      toast("Nenhum vídeo encontrado na pasta de vídeos.", "error", 7000);
      return;
    }
    setPicked(String(videoPath));
    liveAction({ action: "apply", video_path: videoPath }, "Vídeo do fundo ativado.");
  };

  const pick = (item: Json) => {
    if (live.active && liveCurrent.video_path === item.path) {
      if (live.paused) liveAction({ action: "resume" }, "Vídeo retomado.");
      else toast(`“${String(item.name)}” já está no fundo.`, "success", 3000);
      return;
    }
    setPicked(String(item.path));
    liveAction({ action: "apply", video_path: item.path }, "Vídeo do fundo atualizado.");
  };

  const saveSettings = () => {
    const body: Json = { action: "settings", ...settings.changes };
    if ("change_wallpaper" in body || "change_wallpaper_login" in body) {
      // O backend trata "a cada login" junto com a ativação da rotação.
      body.change_wallpaper = draft.change_wallpaper;
      body.change_wallpaper_login = draft.change_wallpaper && draft.change_wallpaper_login;
    }
    if (typeof body.change_wallpaper_directory === "string") {
      body.change_wallpaper_directory = body.change_wallpaper_directory.trim();
    }
    liveAction(body, "Ajustes do vídeo salvos.", settings.discard);
  };

  const chooseFolder = (path: string) => {
    if (picker === "rotation") {
      set("change_wallpaper_directory", path);
      return;
    }
    void run(
      "folders-live",
      () => api("/api/wallpaper/library-config", { method: "POST", body: { live_folders: [path] } }),
      "Pasta dos vídeos atualizada.",
    );
  };

  const statusPill = blocked
    ? { label: "Relogin necessário", tone: "warn" as const }
    : live.active
      ? live.paused
        ? { label: "Pausado", tone: "warn" as const }
        : { label: "Reproduzindo", tone: "ok" as const }
      : { label: "Desligado", tone: "subtle" as const };

  return (
    <>
      <Card
        wide
        title="Vídeo como papel de parede"
        subtitle="Reproduz um vídeo atrás das janelas com a extensão Live Core."
        aside={<Pill tone={statusPill.tone}>{statusPill.label}</Pill>}
      >
        <div className="grid gap-3">
          <SwitchRow
            label="Usar vídeo no fundo"
            description={
              !extension.installed
                ? "A extensão Live Core não está instalada. Reinstale o Vesper para restaurá-la."
                : live.active
                  ? `Tocando ${String(liveCurrent.video_name ?? "")}${live.paused ? " · pausado" : ""}. Desligue para voltar à imagem.`
                  : "Liga o último vídeo usado ou o primeiro da pasta."
            }
            checked={Boolean(live.active)}
            disabled={
              anyPending("lw:apply") ||
              anyPending("lw:stop") ||
              !extension.installed ||
              (blocked && !live.active) ||
              (!live.active && liveVideos.length === 0 && !liveCurrent.video_path)
            }
            onChange={toggleLive}
          />
          {liveCurrent.video_missing && (
            <Note tone="warn">O vídeo salvo não existe mais. Escolha outro na biblioteca abaixo.</Note>
          )}
          <div className="flex flex-wrap gap-2">
            {live.active && (
              <Button
                disabled={blocked || isPending("lw:pause") || isPending("lw:resume")}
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
              disabled={isPending("lw:battery_saver") || !extension.installed}
              title="Pausa o vídeo na bateria, com janelas por cima ou em foco e na tela de bloqueio"
              onClick={() =>
                liveAction(
                  { action: "battery_saver" },
                  "Modo economia aplicado.",
                  settings.discard,
                )
              }
            >
              Modo economia
            </Button>
            <ConfirmAction
              question="Restaurar os ajustes de reprodução?"
              detail="Enquadramento, cantos e rotação de vídeos voltam ao padrão."
              action="Restaurar"
              onConfirm={() =>
                liveAction({ action: "restore" }, "Ajustes de reprodução restaurados.", settings.discard)
              }
            >
              {(request) => (
                <Button
                  disabled={isPending("lw:restore") || !extension.installed}
                  onClick={(event) => request(event.currentTarget)}
                >
                  Restaurar padrão
                </Button>
              )}
            </ConfirmAction>
          </div>
        </div>
      </Card>

      <Card
        wide
        title="Biblioteca de vídeos"
        subtitle={
          blocked
            ? "Disponível depois de sair e entrar novamente na sessão."
            : "Toque em um vídeo para colocá-lo no fundo."
        }
        aside={<Pill>{liveVideos.length} vídeos</Pill>}
      >
        <MediaGrid
          items={liveVideos}
          noun={{ one: "vídeo", many: "vídeos" }}
          folder={liveFolders[0] ?? ""}
          folderLabel="Pasta de vídeos"
          onPickFolder={() => setPicker("library")}
          thumb={(item) => videoThumbUrl(String(item.path), item.version)}
          status={(item) =>
            live.active && liveCurrent.video_path === item.path
              ? live.paused
                ? "Pausado"
                : "No fundo"
              : null
          }
          busyPath={isPending("lw:apply") ? picked : undefined}
          disabled={!usable || anyPending("folders-")}
          onPick={pick}
        />
      </Card>

      <Card
        wide
        title="Reprodução"
        subtitle="Estes ajustes valem depois de salvar."
      >
        <div className="grid gap-4">
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <Field label={`Volume · ${draft.mute ? "mudo" : `${draft.volume}%`}`}>
              <input
                type="range"
                aria-label="Volume do vídeo"
                min={0}
                max={100}
                step={5}
                value={draft.volume}
                disabled={draft.mute}
                onChange={(event) => set("volume", Number(event.target.value))}
                className="w-full accent-indigo-500"
              />
            </Field>
            <Field label="Enquadramento">
              <Select
                value={draft.content_fit}
                onChange={(event) => set("content_fit", Number(event.target.value))}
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
                value={draft.pause_on_fullscreen}
                onChange={(event) => set("pause_on_fullscreen", Number(event.target.value))}
              >
                {pauseModes.map((mode) => (
                  <option key={String(mode.value)} value={String(mode.value)}>
                    {String(mode.label)}
                  </option>
                ))}
              </Select>
            </Field>
            <Field label="Cantos arredondados (px)" hint="De 0 a 100.">
              <NumberInput
                value={draft.corner_radius}
                onValue={(value) => set("corner_radius", value)}
                min={0}
                max={100}
                integer
              />
            </Field>
          </div>
          <div className="grid gap-2 sm:grid-cols-2">
            <SwitchRow checked={draft.mute} onChange={(value) => set("mute", value)} label="Sem som" />
            <SwitchRow
              checked={draft.show_on_lock_screen}
              onChange={(value) => set("show_on_lock_screen", value)}
              label="Mostrar na tela de bloqueio"
            />
            <SwitchRow
              checked={draft.random_start}
              onChange={(value) => set("random_start", value)}
              label="Começar em um ponto aleatório"
            />
            <SwitchRow
              checked={draft.change_wallpaper}
              onChange={(value) => set("change_wallpaper", value)}
              label="Alternar entre vídeos de uma pasta"
            />
          </div>
          {draft.change_wallpaper && (
            <div className="grid gap-4 rounded-xl border border-slate-800/70 bg-slate-950/30 p-4 sm:grid-cols-2 lg:grid-cols-4">
              <Field label="Trocar vídeo">
                <Select
                  value={draft.change_wallpaper_login ? "login" : "interval"}
                  onChange={(event) => set("change_wallpaper_login", event.target.value === "login")}
                >
                  <option value="interval">Por intervalo</option>
                  <option value="login">A cada login</option>
                </Select>
              </Field>
              <Field label="Intervalo (minutos)" hint="De 1 a 1440.">
                <NumberInput
                  value={draft.change_wallpaper_interval}
                  onValue={(value) => set("change_wallpaper_interval", value)}
                  min={1}
                  max={1440}
                  integer
                  disabled={draft.change_wallpaper_login}
                />
              </Field>
              <Field label="Ordem">
                <Select
                  value={draft.change_wallpaper_mode}
                  onChange={(event) => set("change_wallpaper_mode", Number(event.target.value))}
                >
                  <option value={0}>Sequencial</option>
                  <option value={1}>Sequencial inversa</option>
                  <option value={2}>Aleatória</option>
                </Select>
              </Field>
              <FolderField
                label="Pasta dos vídeos"
                path={draft.change_wallpaper_directory}
                onPick={() => setPicker("rotation")}
              />
            </div>
          )}
          <DraftBar
            dirty={settings.dirty}
            busy={isPending("lw:settings")}
            onDiscard={settings.discard}
            onSave={saveSettings}
            saveLabel="Salvar ajustes"
            disabled={!extension.installed || !extension.schema_available}
          />
        </div>
      </Card>

      {picker && (
        <FolderPicker
          title={picker === "library" ? "Pasta dos vídeos" : "Pasta da troca automática de vídeos"}
          initialPath={
            (picker === "library" ? liveFolders[0] : draft.change_wallpaper_directory) ||
            String(state.app?.home ?? "")
          }
          onClose={() => setPicker(null)}
          onSelect={chooseFolder}
        />
      )}
    </>
  );
}
