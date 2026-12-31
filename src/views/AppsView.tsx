import { useCallback, useEffect, useState } from "react";
import { Button, Card, Note, Pill } from "../components/ui";
import { api } from "../lib/api";
import type { Json, ToastKind } from "../lib/types";

type ShowToast = (text: string, kind?: ToastKind, duration?: number) => void;

export function AppsView({ toast }: { toast: ShowToast }) {
  const [status, setStatus] = useState<Json | null>(null);
  const [busy, setBusy] = useState("");
  const [feedback, setFeedback] = useState("");

  const load = useCallback(
    async (refresh = false) => {
      if (refresh) setBusy("check");
      try {
        const result = await api<Json>(`/api/tweaks/status${refresh ? "?refresh=1" : ""}`);
        setStatus(result);
        setFeedback(result.error ? String(result.error) : "");
      } catch (err) {
        setFeedback(
          err instanceof Error ? err.message : "Não foi possível consultar o GNOME Tweaks.",
        );
      } finally {
        if (refresh) setBusy("");
      }
    },
    [],
  );

  useEffect(() => {
    void load(false);
  }, [load]);

  const update = async (force = false) => {
    setBusy(force ? "rebuild" : "update");
    setFeedback(
      force
        ? "Reconstruindo o AppImage do GNOME Tweaks… isso pode levar até um minuto."
        : "Baixando, reconstruindo e testando o GNOME Tweaks… isso pode levar até um minuto.",
    );
    try {
      const result = await api<Json>("/api/tweaks/update", {
        method: "POST",
        body: force ? { force: true } : {},
      });
      if (result.status) setStatus(result.status);
      const message = String(result.message || "GNOME Tweaks atualizado.");
      setFeedback(message);
      toast(message, "success", 9000);
    } catch (err) {
      const message = err instanceof Error ? err.message : "Falha ao atualizar o GNOME Tweaks.";
      setFeedback(message);
      toast(message, "error", 9000);
    } finally {
      setBusy("");
    }
  };

  const installed = Boolean(status?.installed);
  const updateAvailable = Boolean(status?.update_available);
  const version = status?.shown_version || status?.installed_version || "";

  return (
    <div className="grid gap-4">
      <div>
        <h2 className="text-xl font-semibold tracking-tight">GNOME Tweaks atualizado sem complicação</h2>
        <p className="mt-1 text-sm text-slate-400">
          O Vesper pode baixar, reconstruir e registrar o GNOME Tweaks como AppImage quando o
          pacote do sistema estiver defasado.
        </p>
      </div>

      <Card
        title={status?.name || "GNOME Tweaks"}
        subtitle="Integração opcional — nada é alterado sem você pedir."
        aside={
          <Pill tone={installed ? (updateAvailable ? "warn" : "ok") : "subtle"}>
            {installed ? (updateAvailable ? "Atualização disponível" : "Instalado") : "Não instalado"}
          </Pill>
        }
      >
        <div className="flex flex-wrap items-start gap-4">
          <img
            src="/api/tweaks/icon"
            alt=""
            className="h-14 w-14 rounded-xl border border-slate-800 bg-slate-950/60 p-1.5"
            onError={(event) => {
              (event.currentTarget as HTMLImageElement).style.visibility = "hidden";
            }}
          />
          <div className="grid flex-1 gap-1 text-sm">
            <Note>
              Versão instalada: <strong className="text-slate-200">{version || "—"}</strong>
              {" · "}última disponível:{" "}
              <strong className="text-slate-200">
                {status?.latest_shown_version || status?.latest_version || "—"}
              </strong>
            </Note>
            {status?.last_checked && <Note>Última verificação: {String(status.last_checked)}</Note>}
            {status?.registered === false && installed && (
              <Note tone="warn">Instalado, mas ainda não registrado no menu de aplicativos.</Note>
            )}
            <Note>
              {installed
                ? "O GNOME Tweaks é um aplicativo independente do Vesper."
                : "Instale ou atualize para gerenciar fontes, janelas e extensões pelo GNOME Tweaks."}
            </Note>
          </div>
        </div>

        <div className="mt-4 flex flex-wrap gap-2">
          <Button onClick={() => void load(true)} disabled={Boolean(busy)}>
            {busy === "check" ? "Verificando…" : "Verificar atualizações"}
          </Button>
          <Button variant="primary" onClick={() => void update(false)} disabled={Boolean(busy)}>
            {busy === "update" ? "Atualizando…" : updateAvailable ? "Atualizar" : "Baixar e instalar"}
          </Button>
          <Button onClick={() => void update(true)} disabled={Boolean(busy)}>
            {busy === "rebuild" ? "Reconstruindo…" : "Reconstruir AppImage"}
          </Button>
        </div>
        {feedback && (
          <p className="mt-3 rounded-lg border border-slate-800 bg-slate-950/60 px-3 py-2 text-xs leading-relaxed text-slate-300">
            {feedback}
          </p>
        )}
      </Card>
    </div>
  );
}
