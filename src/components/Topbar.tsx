import { clsx } from "clsx";
import { Image as ImageIcon, Info, LayoutGrid, Palette, SlidersHorizontal } from "lucide-react";
import type { TabId } from "../lib/types";

const TABS: { id: TabId; label: string; icon: typeof LayoutGrid }[] = [
  { id: "themes", label: "Aparência", icon: Palette },
  { id: "catalog", label: "Catálogo", icon: LayoutGrid },
  { id: "wallpaper", label: "Papéis de parede", icon: ImageIcon },
  { id: "settings", label: "Ajustes", icon: SlidersHorizontal },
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
    <header className="sticky top-0 z-20 border-b border-slate-800 bg-[#090e1b]/95 backdrop-blur-xl">
      <div className="mx-auto flex w-full max-w-6xl items-center gap-4 px-4 py-3">
      <div className="flex items-center gap-3">
        <img
          src="/static/icon.svg"
          alt="Logo do Vesper"
          className="h-9 w-9 rounded-xl ring-1 ring-slate-700/70"
        />
        <div>
          <div className="flex items-center gap-2">
            <h1 className="hidden text-lg font-semibold tracking-tight md:block">Vesper</h1>
            {version && (
              <span
                className="hidden rounded-full border border-indigo-400/40 bg-indigo-500/15 px-2 py-0.5 text-[11px] font-semibold text-indigo-200 lg:inline"
                title="Versão do Vesper"
              >
                v{version}
              </span>
            )}
          </div>
        </div>
      </div>
      <nav aria-label="Seções" className="ml-auto flex min-w-0 items-center gap-1 overflow-x-auto rounded-xl border border-slate-800 bg-slate-900/70 p-1">
        {TABS.map(({ id, label, icon: Icon }) => (
          <button
            key={id}
            type="button"
            aria-current={tab === id ? "page" : undefined}
            aria-label={label}
            title={label}
            onClick={() => onTab(id)}
            className={clsx(
              "inline-flex shrink-0 cursor-pointer items-center gap-2 rounded-lg px-2.5 py-2 text-sm font-medium transition lg:px-3.5",
              tab === id
                ? "bg-indigo-500/20 text-indigo-100 ring-1 ring-inset ring-indigo-400/40"
                : "text-slate-400 hover:text-slate-100",
            )}
          >
            <Icon className="h-4 w-4" aria-hidden="true" />
            <span className={tab === id ? "hidden min-[440px]:inline" : "hidden md:inline"}>{label}</span>
          </button>
        ))}
      </nav>
      </div>
    </header>
  );
}
