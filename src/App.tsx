import { clsx } from "clsx";
import { X } from "lucide-react";
import { Activity, useCallback, useEffect, useRef, useState } from "react";
import { Topbar } from "./components/Topbar";
import { api } from "./lib/api";
import type { AppState, TabId, ToastKind, ToastMessage } from "./lib/types";
import { AboutView } from "./views/AboutView";
import { GnomeTweaks } from "./views/GnomeTweaks";
import { ThemesView } from "./views/ThemesView";
import { WallpaperView } from "./views/WallpaperView";

export default function App() {
  const [state, setState] = useState<AppState | null>(null);
  const [error, setError] = useState("");
  const [tab, setTab] = useState<TabId>("themes");
  const [toasts, setToasts] = useState<ToastMessage[]>([]);
  const nextToastId = useRef(1);

  const showToast = useCallback(
    (text: string, kind: ToastKind = "success", duration = 6000) => {
      const id = nextToastId.current++;
      setToasts((current) => [...current.slice(-3), { id, kind, text }]);
      window.setTimeout(
        () => setToasts((current) => current.filter((toast) => toast.id !== id)),
        duration,
      );
    },
    [],
  );

  const refresh = useCallback(async () => {
    try {
      const result = await api<{ state: AppState }>("/api/state");
      setState(result.state);
      setError("");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Falha ao carregar o estado do Vesper.");
    }
  }, []);

  useEffect(() => {
    void refresh();
  }, [refresh]);

  return (
    <div className="flex min-h-full flex-col">
      <Topbar tab={tab} onTab={(next) => {
        setTab(next);
        window.scrollTo(0, 0);
      }} version={state?.app?.version} />
      <main className="mx-auto w-full max-w-6xl flex-1 px-4 pt-6 pb-16">
        {error && !state && (
          <div className="rounded-2xl border border-rose-500/40 bg-rose-500/10 p-5 text-sm text-rose-200">
            <p className="font-medium">Não foi possível carregar o Vesper.</p>
            <p className="mt-1 text-rose-300/80">{error}</p>
            <button
              type="button"
              onClick={() => void refresh()}
              className="mt-3 cursor-pointer rounded-lg border border-rose-400/40 px-3 py-1.5 text-xs font-medium hover:bg-rose-500/20"
            >
              Tentar novamente
            </button>
          </div>
        )}
        {!state && !error && (
          <p className="py-16 text-center text-sm text-slate-500">Carregando estado do sistema…</p>
        )}
        {state && (
          <>
            <Activity mode={tab === "themes" || tab === "catalog" ? "visible" : "hidden"}>
              <ThemesView catalog={tab === "catalog"} state={state} onState={setState} toast={showToast} />
            </Activity>
            <Activity mode={tab === "settings" ? "visible" : "hidden"}>
              <GnomeTweaks state={state} onState={setState} toast={showToast} />
            </Activity>
            <Activity mode={tab === "wallpaper" ? "visible" : "hidden"}>
              <WallpaperView state={state} onState={setState} toast={showToast} />
            </Activity>
          </>
        )}
        {state && tab === "about" && <AboutView state={state} toast={showToast} />}
      </main>

      <div aria-live="polite" className="pointer-events-none fixed top-20 right-4 z-50 flex w-[calc(100%_-_2rem)] max-w-sm flex-col gap-2">
        {toasts.map((toast) => (
          <div
            key={toast.id}
            className={clsx(
              "pointer-events-auto flex items-start gap-2 rounded-xl border py-3 pr-2 pl-4 text-sm shadow-xl backdrop-blur",
              toast.kind === "error"
                ? "border-rose-500/50 bg-rose-950/90 text-rose-100"
                : "border-emerald-500/40 bg-emerald-950/90 text-emerald-100",
            )}
          >
            <span className="min-w-0 flex-1 wrap-anywhere">{toast.text}</span>
            <button
              type="button"
              aria-label="Fechar aviso"
              className="-mt-1 cursor-pointer rounded-lg p-1.5 hover:bg-white/10"
              onClick={() => setToasts((items) => items.filter((item) => item.id !== toast.id))}
            >
              <X className="size-4" aria-hidden="true" />
            </button>
          </div>
        ))}
      </div>
    </div>
  );
}
