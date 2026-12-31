import { clsx } from "clsx";
import { AppWindow, Image as ImageIcon, Info, LayoutGrid } from "lucide-react";
import type { TabId } from "../lib/types";

const TABS: { id: TabId; label: string; icon: typeof LayoutGrid }[] = [
  { id: "themes", label: "Temas", icon: LayoutGrid },
  { id: "wallpaper", label: "Papéis de parede", icon: ImageIcon },
  { id: "apps", label: "Aplicativos", icon: AppWindow },
  { id: "about", label: "Sobre", icon: Info },
];

export function Topbar({
  tab,
  onTab,
  version,
}: {
  tab: TabId;
  onTab: (tab: TabId) => void;
  version?: string;
}) {
  return (
    <header className="mx-auto flex w-full max-w-6xl flex-wrap items-center gap-4 px-4 pt-5">
      <div className="flex items-center gap-3">
        <img
          src="/static/icon.svg"
          alt="Logo do Vesper"
          className="h-11 w-11 rounded-xl shadow-lg shadow-indigo-950/50 ring-1 ring-slate-700/70"
        />
        <div>
          <div className="flex items-center gap-2">
            <h1 className="text-lg font-semibold tracking-tight">Vesper</h1>
            {version && (
              <span
                className="rounded-full border border-indigo-400/40 bg-indigo-500/15 px-2 py-0.5 text-[11px] font-semibold text-indigo-200"
                title="Versão do Vesper"
              >
                v{version}
              </span>
            )}
          </div>
          <p className="text-xs text-slate-400">Estúdio de aparência para Bluefin / GNOME</p>
        </div>
      </div>
      <nav className="flex flex-wrap items-center gap-1 rounded-xl border border-slate-800 bg-slate-900/70 p-1">
        {TABS.map(({ id, label, icon: Icon }) => (
          <button
            key={id}
            type="button"
            onClick={() => onTab(id)}
            className={clsx(
              "inline-flex cursor-pointer items-center gap-2 rounded-lg px-3.5 py-2 text-sm font-medium transition",
              tab === id
                ? "bg-slate-700/70 text-white shadow"
                : "text-slate-400 hover:text-slate-100",
            )}
          >
            <Icon className="h-4 w-4" />
            {label}
          </button>
        ))}
      </nav>
      <span className="ml-auto inline-flex items-center gap-1.5 rounded-full border border-emerald-500/30 bg-emerald-500/10 px-3 py-1 text-xs font-medium text-emerald-300">
        <span className="h-1.5 w-1.5 rounded-full bg-emerald-400" />
        Local
      </span>
    </header>
  );
}
