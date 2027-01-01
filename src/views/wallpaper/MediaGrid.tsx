import { clsx } from "clsx";
import { Check, Loader2, Search } from "lucide-react";
import { useState } from "react";
import { FolderField, Note, Select, TextInput, shortHome } from "../../components/ui";
import { filterBySearch } from "../../lib/format";
import type { Json } from "../../lib/types";

/**
 * Galeria de mídia (imagens ou vídeos) no estilo "Wallpaper e estilo" do
 * Android e da biblioteca do Lively: pasta + filtro + busca numa barra única,
 * miniaturas grandes, selo no item em uso e indicador no item sendo aplicado.
 */
export function MediaGrid({
  items,
  noun,
  folder,
  folderLabel,
  onPickFolder,
  thumb,
  status,
  busyPath,
  onPick,
  disabled,
}: {
  items: Json[];
  noun: { one: string; many: string };
  folder: string;
  folderLabel: string;
  onPickFolder: () => void;
  thumb: (item: Json) => string;
  status: (item: Json) => string | null;
  busyPath?: string;
  onPick: (item: Json) => void;
  disabled?: boolean;
}) {
  const [search, setSearch] = useState("");
  const [subfolder, setSubfolder] = useState("__all__");
  const folders = Array.from(new Set(items.map((item) => String(item.folder ?? "")).filter(Boolean)));
  const selectedFolder = folders.includes(subfolder) ? subfolder : "__all__";
  const visible = filterBySearch(items, search).filter(
    (item) => selectedFolder === "__all__" || String(item.folder ?? "") === selectedFolder,
  );

  return (
    <div className="grid gap-4">
      <div className="grid items-end gap-3 sm:grid-cols-2 lg:grid-cols-[1.2fr_1fr_1.2fr]">
        <FolderField label={folderLabel} path={folder} onPick={onPickFolder} />
        <label className="block min-w-0">
          <span className="mb-1.5 block text-xs font-medium tracking-wide text-slate-400 uppercase">
            Subpasta
          </span>
          <Select
            value={selectedFolder}
            onChange={(event) => setSubfolder(event.target.value)}
            disabled={folders.length < 2}
          >
            <option value="__all__">Todas ({items.length})</option>
            {folders.map((path) => (
              <option key={path} value={path}>
                {shortHome(path)}
              </option>
            ))}
          </Select>
        </label>
        <label className="relative block min-w-0 sm:col-span-2 lg:col-span-1">
          <span className="sr-only">Buscar {noun.many}</span>
          <Search
            aria-hidden="true"
            className="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-slate-400"
          />
          <TextInput
            type="search"
            value={search}
            onChange={(event) => setSearch(event.target.value)}
            placeholder={`Buscar ${noun.many}…`}
            className="pl-9"
          />
        </label>
      </div>

      {visible.length === 0 ? (
        <div className="rounded-xl border border-dashed border-slate-700 p-8 text-center">
          <Note>
            {items.length === 0
              ? `Nenhum(a) ${noun.one} nesta pasta. Escolha outra pasta acima.`
              : "Nada encontrado para este filtro."}
          </Note>
        </div>
      ) : (
        <ul
          aria-label={`Biblioteca de ${noun.many}`}
          className="grid max-h-[28rem] grid-cols-[repeat(auto-fill,minmax(min(100%,10.5rem),1fr))] gap-3 overflow-y-auto p-0.5 pr-1"
        >
          {visible.map((item) => {
            const path = String(item.path);
            const label = status(item);
            const busy = busyPath === path;
            return (
              <li key={path} className="min-w-0">
                <button
                  type="button"
                  title={`${String(item.name)} — ${shortHome(String(item.folder ?? ""))}`}
                  aria-label={`${label ? `${label}: ` : "Aplicar "}${String(item.name)}`}
                  aria-current={label ? "true" : undefined}
                  disabled={disabled || busy}
                  onClick={() => onPick(item)}
                  className={clsx(
                    "group block w-full cursor-pointer overflow-hidden rounded-xl border-2 bg-slate-950/50 text-left transition disabled:cursor-not-allowed disabled:opacity-60",
                    label
                      ? "border-indigo-400 shadow-lg shadow-indigo-500/10"
                      : "border-slate-800 hover:border-slate-500",
                  )}
                >
                  <span className="relative block aspect-video w-full overflow-hidden bg-slate-900">
                    <img
                      src={thumb(item)}
                      alt=""
                      loading="lazy"
                      decoding="async"
                      className="h-full w-full object-cover transition duration-300 group-hover:scale-[1.03]"
                    />
                    {label && (
                      <span className="absolute top-1.5 right-1.5 inline-flex items-center gap-1 rounded-full bg-indigo-500 px-2 py-0.5 text-xs font-semibold text-white shadow">
                        <Check className="size-3" aria-hidden="true" />
                        {label}
                      </span>
                    )}
                    {busy && (
                      <span className="absolute inset-0 grid place-items-center bg-slate-950/60">
                        <Loader2 className="size-6 animate-spin text-white" aria-hidden="true" />
                      </span>
                    )}
                  </span>
                  <span className="block truncate px-2.5 py-2 text-xs text-slate-300">
                    {String(item.name)}
                  </span>
                </button>
              </li>
            );
          })}
        </ul>
      )}
    </div>
  );
}
