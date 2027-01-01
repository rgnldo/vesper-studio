import { useState } from "react";
import { Button, Card, ConfirmAction, Note, PageHeader, Pill } from "../components/ui";
import { api } from "../lib/api";
import type { AppState, ToastKind } from "../lib/types";

type ShowToast = (text: string, kind?: ToastKind, duration?: number) => void;

const FEATURES = [
  "Papéis de parede estáticos, rotação por intervalo ou a cada login e biblioteca de imagens",
  "Papel de parede vivo (Live Core) com vídeo, pausa, volume e integração com a tela de bloqueio",
  "Tela de login (GDM) com imagem estática preparada a partir do vídeo, do papel atual ou da biblioteca",
  "Temas do Shell, GTK 4/libadwaita, ícones e cursor, com verificação de compatibilidade do Shell",
  "Temas autorais Vesper (Nord, Catppuccin, Liquid Glass) gerados a partir do CSS padrão do Shell",
  "Blur my Shell embutido com preset da configuração atual",
];

export function AboutView({ state, toast }: { state: AppState; toast: ShowToast }) {
  const app = state.app ?? {};
  const [busy, setBusy] = useState(false);

  const uninstall = async () => {
    setBusy(true);
    try {
      const result = await api<{ message?: string }>("/api/app/uninstall", { method: "POST", body: {} });
      toast(result.message || "Desinstalação iniciada.", "success", 9000);
    } catch (err) {
      toast(err instanceof Error ? err.message : "Falha ao desinstalar.", "error", 9000);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="grid grid-cols-1 gap-5 md:grid-cols-2">
      <PageHeader
        title="Sobre o Vesper"
        description="Versão, recursos, créditos, privacidade e remoção da instalação."
      />
      <Card
        wide
        title={
          <span className="flex items-center gap-3">
            <img
              src="/static/icon.svg"
              alt="Logo do Vesper"
              className="h-11 w-11 rounded-xl shadow-lg shadow-indigo-950/50 ring-1 ring-slate-700/70"
            />
            <span className="flex items-center gap-2 text-lg">
              Vesper
              <span className="rounded-full border border-indigo-400/40 bg-indigo-500/15 px-2 py-0.5 text-xs font-semibold text-indigo-200">
                v{String(app.version ?? "?")}
              </span>
            </span>
          </span>
        }
        subtitle="Estúdio de aparência para GNOME e Bluefin. O servidor aceita apenas conexões locais."
        aside={<Pill>GNOME · Bluefin</Pill>}
      >
        <ul className="grid grid-cols-1 gap-2 text-sm text-slate-300 sm:grid-cols-2">
          {FEATURES.map((feature) => (
            <li key={feature} className="flex gap-2">
              <span className="mt-2 h-1.5 w-1.5 shrink-0 rounded-full bg-indigo-400" />
              {feature}
            </li>
          ))}
        </ul>
      </Card>

      <Card
        title="Instalar e remover"
        subtitle="O AppImage pode ser atualizado baixando um novo release e mantendo o arquivo anterior como reserva."
      >
        <div className="grid gap-2">
          <Note>
            Projeto independente, baseado no snapshot do Bluefin Live Studio 1.0.11; créditos e
            licenças em NOTICE.md (GPL-3.0-or-later).
          </Note>
          {app.installed ? (
            <ConfirmAction danger question="Desinstalar o Vesper?"
              detail="O servidor local será encerrado e os arquivos da instalação por script serão removidos."
              action="Desinstalar" disabled={busy} onConfirm={() => void uninstall()}>
              {(request) => (
                <div className="flex flex-wrap items-center gap-2 pt-1">
                  <Button variant="danger" onClick={(event) => request(event.currentTarget)} disabled={busy}>
                    {busy ? "Removendo…" : "Desinstalar Vesper"}
                  </Button>
                  <Note>Instalação por script detectada neste sistema.</Note>
                </div>
              )}
            </ConfirmAction>
          ) : (
            <Note>Instalação via AppImage: para remover, apague o AppImage e a pasta de dados do usuário.</Note>
          )}
        </div>
      </Card>

      <Card title="Dados e privacidade" subtitle="Onde ficam as preferências e os arquivos gerados.">
        <div className="grid gap-2 text-xs leading-relaxed text-slate-400">
          <code className="rounded bg-slate-950/70 px-2 py-1">~/.config/vesper-studio</code>
          <code className="rounded bg-slate-950/70 px-2 py-1">~/.local/share/vesper-studio</code>
          <code className="rounded bg-slate-950/70 px-2 py-1">~/.local/state/vesper-studio</code>
          <Note>
            O Catálogo baixa pacotes do GNOME-Look (pling.com); a Seleção do Vesper baixa os temas
            curados do GitHub. Nada é enviado: só o item escolhido é baixado.
          </Note>
          <Note>
            Temas autorais gerados em ~/.local/share/themes; presets e backups em ~/.local/state.
          </Note>
        </div>
      </Card>
    </div>
  );
}
