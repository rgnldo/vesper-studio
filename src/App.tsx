import { clsx } from "clsx";
import { X } from "lucide-react";
import { Activity, useCallback, useEffect, useRef, useState } from "react";
import { Topbar } from "./components/Topbar";
import { acceptRefresh, beginRefresh } from "./lib/actions";
import { api } from "./lib/api";
import type { AppState, TabId, ToastKind, ToastMessage } from "./lib/types";
import { AboutView } from "./views/AboutView";
import { GnomeTweaks } from "./views/GnomeTweaks";
import { ThemesView } from "./views/ThemesView";
import { WallpaperView } from "./views/WallpaperView";

/** Intervalo da atualização automática enquanto a janela está visível. */
const REFRESH_MS = 20000;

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
    const seq = beginRefresh();
    try {
      const result = await api<{ state: AppState }>("/api/state");
      // Uma ação concluída depois que esta leitura começou já trouxe um
      // estado mais novo: não o sobrescreve.
      if (acceptRefresh(seq)) setState(result.state);
      setError("");
      return true;
    } catch (err) {
      setError(err instanceof Error ? err.message : "Falha ao carregar o estado do Vesper.");
      return false;
    }
  }, []);

  useEffect(() => {
    void refresh();
    // O estado muda fora do Vesper (Configurações, extensões, rotação, relogin):
    // atualiza ao voltar para a janela e periodicamente enquanto ela é visível.
    const onFocus = () => {
      if (document.visibilityState === "visible") void refresh();
    };
    const timer = window.setInterval(onFocus, REFRESH_MS);
    window.addEventListener("focus", onFocus);
    document.addEventListener("visibilitychange", onFocus);
    return () => {
      window.clearInterval(timer);
      window.removeEventListener("focus", onFocus);
      document.removeEventListener("visibilitychange", onFocus);
    };
  }, [refresh]);

  const dismiss = (id: number) => setToasts((items) => items.filter((item) => item.id !== id));
  const renderToast = (toast: ToastMessage) => (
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
        onClick={() => dismiss(toast.id)}
      >
        <X className="size-4" aria-hidden="true" />
      </button>
    </div>
  );

  return (
    <div className="flex min-h-full flex-col">
      <a
        href="#conteudo"
        className="sr-only z-50 rounded-lg bg-indigo-500 px-3 py-2 text-sm text-white focus:not-sr-only focus:fixed focus:top-3 focus:left-3"
      >
        Pular para o conteúdo
      </a>
      <Topbar
        tab={tab}
        onTab={(next) => {
          setTab(next);
          window.scrollTo(0, 0);
        }}
        version={state?.app?.version}
      />
      <main id="conteudo" className="mx-auto w-full max-w-6xl flex-1 px-4 pt-6 pb-16">
        {error && !state && (
          <div role="alert" className="rounded-2xl border border-rose-500/40 bg-rose-500/10 p-5 text-sm text-rose-200">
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
          <p className="py-16 text-center text-sm text-slate-400">Carregando estado do sistema…</p>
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
              <WallpaperView state={state} onState={setState} toast={showToast} onRefresh={refresh} />
            </Activity>
          </>
        )}
        {state && tab === "about" && <AboutView state={state} toast={showToast} />}
      </main>

      <div className="pointer-events-none fixed top-20 right-4 z-50 flex w-[calc(100%_-_2rem)] max-w-sm flex-col gap-2">
        {/* Erros são anunciados imediatamente; confirmações, sem interromper. */}
        <div role="alert" className="flex flex-col gap-2">
          {toasts.filter((toast) => toast.kind === "error").map(renderToast)}
        </div>
        <div role="status" aria-live="polite" className="flex flex-col gap-2">
          {toasts.filter((toast) => toast.kind !== "error").map(renderToast)}
        </div>
      </div>
    </div>
  );
}
