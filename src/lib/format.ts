/** Utilitários puros da interface (testados com Vitest). */

export function formatDuration(seconds: number): string {
  const total = Math.max(0, Math.round(Number.isFinite(seconds) ? seconds : 0));
  const hours = Math.floor(total / 3600);
  const minutes = Math.floor((total % 3600) / 60);
  const secs = total % 60;
  if (hours > 0) return minutes > 0 ? `${hours} h ${minutes} min` : `${hours} h`;
  if (minutes > 0) return secs > 0 ? `${minutes} min ${secs} s` : `${minutes} min`;
  return `${secs} s`;
}

/** Campos de tema (draft) que diferem do estado atual — payload do /api/theme. */
export function themeDiff<T extends object>(
  current: Record<string, string>,
  draft: T,
): Record<string, string> {
  const payload: Record<string, string> = {};
  for (const [field, raw] of Object.entries(draft)) {
    const value = String(raw ?? "");
    if ((current[field] ?? "") !== value) payload[field] = value;
  }
  return payload;
}

/** Minutos -> segundos inteiros (mínimo 60 s), para a rotação de imagens. */
export function minutesToSeconds(value: string | number, fallbackMinutes = 30): number {
  const parsed = typeof value === "number" ? value : Number.parseFloat(value);
  const minutes = Number.isFinite(parsed) && parsed > 0 ? parsed : fallbackMinutes;
  return Math.max(60, Math.round(minutes * 60));
}

export function secondsToMinutes(seconds: number, fallbackMinutes = 30): number {
  const value = Number(seconds);
  if (!Number.isFinite(value) || value <= 0) return fallbackMinutes;
  return Math.round((value / 60) * 10) / 10;
}

/** Filtro de busca simples por nome/pasta/caminho (case-insensitive). */
export function filterBySearch<T extends { name?: string; folder?: string; path?: string }>(
  items: T[],
  query: string,
): T[] {
  const needle = query.trim().toLocaleLowerCase("pt-BR");
  if (!needle) return items;
  return items.filter((item) =>
    [item.name, item.folder, item.path]
      .filter(Boolean)
      .some((value) => String(value).toLocaleLowerCase("pt-BR").includes(needle)),
  );
}

export function basename(path: string): string {
  const parts = String(path ?? "").split(/[\\/]/).filter(Boolean);
  return parts.length ? parts[parts.length - 1] : String(path ?? "");
}
