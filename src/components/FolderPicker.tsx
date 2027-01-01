import { useEffect, useState } from "react";
import { ChevronUp, Folder, Home } from "lucide-react";
import { Button, Note } from "./ui";
import { api } from "../lib/api";
import type { Json } from "../lib/types";

interface Props {
  title: string;
  initialPath?: string;
  onClose: () => void;
  onSelect: (path: string) => void;
}

function shortHome(path: string): string {
  return path.replace(/^\/home\/[^/]+/, "~");
}

export function FolderPicker({ title, initialPath, onClose, onSelect }: Props) {
  const [path, setPath] = useState("");
  const [parent, setParent] = useState<string | null>(null);
  const [dirs, setDirs] = useState<Json[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const load = async (target: string) => {
    setLoading(true);
    setError("");
    try {
      const result = await api<{ path: string; parent: string | null; dirs: Json[] }>(
        "/api/wallpaper/browse-folders",
        { method: "POST", body: { path: target || "" } },
      );
      setPath(result.path);
      setParent(result.parent);
      setDirs(result.dirs ?? []);
    } catch (err) {
      if (target) {
        // A pasta salva pode ter sido removida: volta para a pasta pessoal.
        setLoading(false);
        void load("");
        return;
      }
      setError(err instanceof Error ? err.message : "Falha ao listar as pastas.");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void load(initialPath || "");
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [initialPath]);

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4 backdrop-blur-sm"
      role="dialog"
      aria-modal="true"
      aria-label={title}
    >
      <div className="flex max-h-[85vh] w-full max-w-lg flex-col rounded-2xl border border-slate-700 bg-slate-900 p-5 shadow-2xl">
        <div className="flex items-start justify-between gap-3">
          <div>
            <h2 className="text-base font-semibold text-slate-100">{title}</h2>
            <p className="mt-1 text-xs text-slate-400">Escolha uma pasta dentro da sua pasta pessoal.</p>
          </div>
          <Button onClick={onClose} className="px-2.5 py-1.5 text-xs">
            Fechar
          </Button>
        </div>

        <div className="mt-4 flex items-center gap-2 rounded-lg border border-slate-700 bg-slate-950/70 px-3 py-2 text-sm text-slate-300">
          <Folder className="size-4 shrink-0 text-indigo-300" aria-hidden="true" />
          <span className="min-w-0 flex-1 truncate font-mono text-xs" title={path}>
            {shortHome(path) || "~"}
          </span>
        </div>

        <div className="mt-3 flex items-center gap-2">
          <Button
            disabled={!parent || loading}
            onClick={() => parent && void load(parent)}
            className="px-2.5 py-1.5 text-xs"
          >
            <ChevronUp className="size-3.5" aria-hidden="true" /> Pasta anterior
          </Button>
          <Button disabled={loading} onClick={() => void load("")} className="px-2.5 py-1.5 text-xs">
            <Home className="size-3.5" aria-hidden="true" /> Início
          </Button>
        </div>

        <div className="mt-3 min-h-44 flex-1 overflow-y-auto rounded-xl border border-slate-800 bg-slate-950/50 p-2">
          {loading && <Note>Carregando pastas…</Note>}
          {error && <Note tone="warn">{error}</Note>}
          {!loading && !error && dirs.length === 0 && (
            <p className="p-3 text-xs leading-relaxed text-slate-400">
              Esta pasta não tem subpastas. Se for a que você quer, use “Usar esta pasta”.
            </p>
          )}
          <div className="grid gap-1">
            {dirs.map((dir) => (
              <button
                key={String(dir.path)}
                type="button"
                onClick={() => void load(String(dir.path))}
                className="flex cursor-pointer items-center gap-2 rounded-lg px-3 py-2 text-left text-sm text-slate-200 transition hover:bg-slate-800/70"
              >
                <Folder className="size-4 shrink-0 text-amber-300" aria-hidden="true" />
                <span className="truncate">{String(dir.name)}</span>
              </button>
            ))}
          </div>
        </div>

        <div className="mt-4 flex flex-wrap justify-end gap-2">
          <Button onClick={onClose}>Cancelar</Button>
          <Button
            variant="primary"
            disabled={!path || loading}
            onClick={() => {
              onSelect(path);
              onClose();
            }}
          >
            Usar esta pasta
          </Button>
        </div>
      </div>
    </div>
  );
}
