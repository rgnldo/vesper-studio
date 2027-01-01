import { useCallback, useMemo, useRef, useState } from "react";
import type { AppState, ToastKind } from "./types";

type ShowToast = (text: string, kind?: ToastKind, duration?: number) => void;
type ActionResult = { state?: AppState; message?: string };

/*
 * Ordem das respostas de estado.
 *
 * Uma leitura periódica (/api/state) que começou antes de uma ação terminar
 * traz um estado antigo; se ela chegasse depois, desfaria visualmente a ação.
 * Cada requisição recebe um número; respostas de ações sempre valem e
 * invalidam as leituras que já estavam em andamento.
 */
let issued = 0;
let applied = 0;

export function beginRefresh(): number {
  return ++issued;
}

export function acceptRefresh(seq: number): boolean {
  if (seq <= applied) return false;
  applied = seq;
  return true;
}

export function markMutationApplied(): void {
  applied = ++issued;
}

/** Só para testes. */
export function resetStateOrdering(): void {
  issued = 0;
  applied = 0;
}

/**
 * Ações da interface com estado "pendente" por chave. Duas ações diferentes
 * podem rodar ao mesmo tempo sem que uma apague o indicador da outra, e
 * cliques repetidos na mesma chave são ignorados enquanto ela roda.
 */
export function useActions(onState: (state: AppState) => void, toast: ShowToast) {
  const inflight = useRef(new Set<string>());
  const [pending, setPending] = useState<ReadonlySet<string>>(() => new Set());

  const run = useCallback(
    async (
      key: string,
      loader: () => Promise<ActionResult>,
      fallback: string,
      after?: (result: ActionResult) => void,
    ): Promise<boolean> => {
      if (inflight.current.has(key)) return false;
      inflight.current.add(key);
      setPending(new Set(inflight.current));
      try {
        const result = await loader();
        if (result.state) {
          markMutationApplied();
          onState(result.state);
        }
        after?.(result);
        toast(result.message || fallback, "success", 8000);
        return true;
      } catch (err) {
        toast(err instanceof Error ? err.message : fallback, "error", 10000);
        return false;
      } finally {
        inflight.current.delete(key);
        setPending(new Set(inflight.current));
      }
    },
    [onState, toast],
  );

  return useMemo(
    () => ({
      run,
      /** Chaves em andamento. */
      keys: [...pending],
      /** A chave exata está rodando? */
      isPending: (key: string) => pending.has(key),
      /** Alguma chave com este prefixo está rodando? */
      anyPending: (prefix = "") => [...pending].some((key) => key.startsWith(prefix)),
    }),
    [run, pending],
  );
}

/**
 * Rascunho como "edições por cima do estado do servidor": quando o servidor
 * muda (outra ação, atualização periódica), os campos não editados acompanham
 * e salvar envia só o que o usuário realmente alterou.
 */
export function useDraft<T extends object>(base: T) {
  const [edits, setEdits] = useState<Partial<T>>({});
  const changes: Partial<T> = {};
  for (const [key, value] of Object.entries(edits) as [keyof T, T[keyof T]][]) {
    if (!Object.is(base[key], value)) changes[key] = value;
  }
  const draft = { ...base, ...changes } as T;
  const set = useCallback(<K extends keyof T>(field: K, value: T[K]) => {
    setEdits((prev) => ({ ...prev, [field]: value }));
  }, []);
  const discard = useCallback(() => setEdits({}), []);
  return { draft, changes, dirty: Object.keys(changes).length > 0, set, discard };
}
