import { useEffect, useState } from "react";
import { FolderPicker } from "../../components/FolderPicker";
import {
  Banner,
  Button,
  Card,
  DraftBar,
  Field,
  Note,
  NumberInput,
  Pill,
  Select,
  shortHome,
} from "../../components/ui";
import { api, thumbUrl } from "../../lib/api";
import { basename, minutesToSeconds, secondsToMinutes } from "../../lib/format";
import type { Json } from "../../lib/types";
import { MediaGrid } from "./MediaGrid";
import { type PanelProps, wallpaperModel } from "./shared";

export function ImagesPanel({
  state,
  actions,
  toast,
  pictureOption,
}: PanelProps & { pictureOption: string }) {
  const model = wallpaperModel(state);
  const { current, rotation, live, library, rotationActive, singleActive } = model;
  const staticFolders: string[] = model.libraryConfig.static_folders ?? [];
  const { run, isPending, anyPending } = actions;

  const [picker, setPicker] = useState(false);
  const [confirm, setConfirm] = useState<Json | null>(null);
  const [picked, setPicked] = useState("");

  const apply = (path: string) => {
    setPicked(path);
    setConfirm(null);
    void run(
      "single",
      () => api("/api/wallpaper/single", { method: "POST", body: { path, options: pictureOption } }),
      "Papel de parede aplicado.",
    );
  };

  const pick = (item: Json) => {
    const path = String(item.path);
    if (singleActive && current.preview_path === path) {
      toast(`“${String(item.name)}” já é o papel de parede.`, "success", 3000);
      return;
    }
    // Trocar para uma imagem desliga o vídeo: pede confirmação antes.
    if (live.active || rotationActive) setConfirm(item);
    else apply(path);
  };

  // ---- Rotação: rascunho com barra Descartar/Salvar ------------------------
  const rotationItems: Json[] = rotation.items ?? [];
  const serverRotation = {
    files: rotationItems.map((item) => String(item.file)).join("\n"),
    frequency: rotation.login ? "login" : "interval",
    minutes: secondsToMinutes(Number(rotationItems[0]?.duration ?? 1800)),
    transition: Number(rotation.transition ?? 0),
  };
  const serverKey = JSON.stringify(serverRotation);
  const [items, setItems] = useState<Json[]>(rotationItems);
  const [frequency, setFrequency] = useState(serverRotation.frequency);
  const [minutes, setMinutes] = useState(serverRotation.minutes);
  const [transition, setTransition] = useState(serverRotation.transition);
  const resetRotation = () => {
    setItems(rotation.items ?? []);
    setFrequency(serverRotation.frequency);
    setMinutes(serverRotation.minutes);
    setTransition(serverRotation.transition);
  };
  const rotationDirty =
    items.map((item) => String(item.file)).join("\n") !== serverRotation.files ||
    frequency !== serverRotation.frequency ||
    minutes !== serverRotation.minutes ||
    transition !== serverRotation.transition;
  useEffect(() => {
    // O servidor mudou (outra ação ou atualização): sem edição local, acompanha.
    if (!rotationDirty) resetRotation();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [serverKey]);
  const missing = items.filter((item) => item.exists === false).length;

  const saveRotation = () => {
    if (!items.length) {
      toast("Adicione imagens à rotação antes de salvar.", "error", 6000);
      return;
    }
    if (missing > 0) {
      toast("Remova as imagens ausentes da rotação antes de salvar.", "error", 6000);
      return;
    }
    void run(
      "rotation",
      () =>
        api("/api/wallpaper/rotation", {
          method: "POST",
          body: {
            items: items.map((item) => ({ file: item.file })),
            login: frequency === "login",
            duration: minutesToSeconds(minutes),
            transition,
            options: pictureOption || "zoom",
          },
        }),
      "Rotação salva e ativada.",
    );
  };

  const chooseFolder = (path: string) =>
    void run(
      "folders-static",
      () => api("/api/wallpaper/library-config", { method: "POST", body: { static_folders: [path] } }),
      "Pasta das imagens atualizada.",
    );

  return (
    <>
      <Card
        wide
        title="Biblioteca de imagens"
        subtitle="Toque em uma imagem para usá-la como papel de parede."
        aside={<Pill>{library.length} imagens</Pill>}
      >
        {confirm && (
          <div className="mb-4">
            <Banner
              tone="warn"
              title={`Usar “${String(confirm.name)}”?`}
              action={
                <>
                  <Button autoFocus onClick={() => setConfirm(null)}>
                    Cancelar
                  </Button>
                  <Button variant="primary" onClick={() => apply(String(confirm.path))}>
                    Usar imagem
                  </Button>
                </>
              }
            >
              {live.active
                ? "O vídeo do fundo será desativado."
                : "A rotação de imagens será interrompida."}
            </Banner>
          </div>
        )}
        <MediaGrid
          items={library}
          noun={{ one: "imagem", many: "imagens" }}
          folder={staticFolders[0] ?? ""}
          folderLabel="Pasta de imagens"
          onPickFolder={() => setPicker(true)}
          thumb={(item) => thumbUrl(String(item.path), item.version)}
          status={(item) =>
            !live.active && current.preview_path === item.path
              ? rotationActive
                ? "Agora"
                : "Em uso"
              : null
          }
          busyPath={isPending("single") ? picked : undefined}
          disabled={anyPending("folders-")}
          onPick={pick}
        />
      </Card>

      <Card
        wide
        title="Rotação de imagens"
        subtitle="Troca o fundo sozinho, por intervalo ou a cada login."
        aside={
          <Pill tone={rotationActive ? "ok" : "subtle"}>
            {rotationActive
              ? rotation.login
                ? "Ativa · a cada login"
                : `Ativa · próxima em ${rotation.next_seconds ?? "—"} s`
              : "Inativa"}
          </Pill>
        }
      >
        <div className="grid gap-4">
          {live.active && <Note tone="warn">Ativar a rotação desliga o vídeo do fundo.</Note>}
          {rotation.error && <Note tone="warn">{String(rotation.error)}</Note>}
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span className="text-xs font-medium tracking-wide text-slate-400 uppercase">
              Imagens na rotação ({items.length})
              {missing > 0 && <span className="text-rose-300"> · {missing} ausente(s)</span>}
            </span>
            <div className="flex flex-wrap gap-2">
            {missing > 0 && (
              <Button
                className="px-2.5 py-1.5 text-xs"
                onClick={() => setItems((list) => list.filter((item) => item.exists !== false))}
              >
                Remover ausentes ({missing})
              </Button>
            )}
            <Button
              disabled={library.length === 0}
              className="px-2.5 py-1.5 text-xs"
              onClick={() =>
                setItems(library.map((item) => ({ file: item.path, duration: 1800, exists: true })))
              }
            >
              Usar todas da biblioteca ({library.length})
            </Button>
            </div>
          </div>
          {items.length === 0 ? (
            <Note>Nenhuma imagem na rotação ainda.</Note>
          ) : (
            <ol className="flex snap-x gap-2 overflow-x-auto pb-2">
              {items.map((item, index) => {
                const gone = item.exists === false;
                const name = basename(String(item.file));
                return (
                  <li
                    key={`${String(item.file)}-${index}`}
                    className={
                      "relative w-36 shrink-0 snap-start overflow-hidden rounded-xl border " +
                      (gone ? "border-rose-500/50" : "border-slate-800")
                    }
                    title={shortHome(String(item.file))}
                  >
                    <div className="aspect-video bg-slate-900">
                      {gone ? (
                        <div className="grid h-full place-items-center text-xs text-rose-300">Ausente</div>
                      ) : (
                        <img src={thumbUrl(String(item.file))} alt="" loading="lazy" className="h-full w-full object-cover" />
                      )}
                    </div>
                    <span className="absolute top-1.5 left-1.5 rounded-md bg-slate-950/80 px-1.5 text-xs font-bold text-indigo-200">
                      {index + 1}
                    </span>
                    <div className="flex items-center gap-1 px-2 py-1.5">
                      <span className="min-w-0 flex-1 truncate text-xs text-slate-300">{name}</span>
                      <button
                        type="button"
                        aria-label={`Remover ${name} da rotação`}
                        className="cursor-pointer rounded-md px-1.5 text-xs text-slate-400 hover:bg-slate-800 hover:text-rose-300"
                        onClick={() => setItems((list) => list.filter((_, i) => i !== index))}
                      >
                        ✕
                      </button>
                    </div>
                  </li>
                );
              })}
            </ol>
          )}
          <div className="grid gap-4 sm:grid-cols-3">
            <Field label="Trocar">
              <Select value={frequency} onChange={(event) => setFrequency(event.target.value)}>
                <option value="interval">Por intervalo</option>
                <option value="login">A cada login</option>
              </Select>
            </Field>
            <Field label="Intervalo (minutos)" hint="De 1 a 1440.">
              <NumberInput
                value={minutes}
                onValue={setMinutes}
                min={1}
                max={1440}
                disabled={frequency === "login"}
              />
            </Field>
            <Field label="Transição (segundos)" hint="De 0 a 60.">
              <NumberInput value={transition} onValue={setTransition} min={0} max={60} integer />
            </Field>
          </div>
          <DraftBar
            dirty={rotationDirty}
            busy={isPending("rotation")}
            onDiscard={resetRotation}
            onSave={saveRotation}
            saveLabel={rotationActive ? "Salvar rotação" : "Salvar e ativar"}
            saveEnabled={(rotationDirty || !rotationActive) && items.length > 0 && missing === 0}
            hint={
              missing > 0
                ? "Remova as imagens ausentes para salvar"
                : rotationActive
                  ? "Rotação em uso"
                  : "Rotação desligada"
            }
          />
        </div>
      </Card>

      {picker && (
        <FolderPicker
          title="Pasta das imagens de papel de parede"
          initialPath={staticFolders[0] || String(state.app?.home ?? "")}
          onClose={() => setPicker(false)}
          onSelect={chooseFolder}
        />
      )}
    </>
  );
}
