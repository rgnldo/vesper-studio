export type ApiOptions = { method?: string; body?: unknown };

export class ApiError extends Error {
  status: number;

  constructor(message: string, status: number) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

/**
 * Cliente da API local do Vesper (mesmos endpoints do servidor Python).
 * Requisições de escrita levam o token CSRF injetado pelo servidor no
 * index.html (`<meta name="csrf-token">`).
 */
export async function api<T = Record<string, any>>(
  path: string,
  options: ApiOptions = {},
): Promise<T> {
  const method = options.method ?? "GET";
  const headers: Record<string, string> = {};
  const init: RequestInit = { method, headers };
  if (method !== "GET") {
    const token =
      document.querySelector<HTMLMetaElement>('meta[name="csrf-token"]')?.content ?? "";
    headers["Content-Type"] = "application/json";
    headers["X-CSRF-Token"] = token;
  }
  if (options.body instanceof File) {
    headers["Content-Type"] = "application/octet-stream";
    init.body = options.body;
  } else if (options.body !== undefined) init.body = JSON.stringify(options.body);

  let response: Response;
  try {
    response = await fetch(path, init);
  } catch {
    throw new ApiError("Não foi possível falar com o servidor local do Vesper.", 0);
  }
  let data: any = null;
  try {
    data = await response.json();
  } catch {
    data = null;
  }
  if (!response.ok || !data || data.ok === false) {
    throw new ApiError(
      data?.error || `Falha na requisição (${response.status}).`,
      response.status,
    );
  }
  return data as T;
}

export function imageUrl(path: string, version?: string | number): string {
  return `/api/image?path=${encodeURIComponent(path)}&v=${version || 0}`;
}

export function thumbUrl(path: string, version?: string | number): string {
  return `/api/thumb?path=${encodeURIComponent(path)}&v=${version || 0}`;
}

export function videoThumbUrl(path: string, version?: string | number): string {
  return `/api/video-thumb?path=${encodeURIComponent(path)}&v=${version || 0}`;
}

export function authorialPreviewUrl(id: string): string {
  return `/api/authorial-themes/preview?id=${encodeURIComponent(id)}`;
}
