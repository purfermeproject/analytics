"use client";
import useSWR, { type SWRConfiguration } from "swr";
import { accessToken } from "./supabase";

export const API_URL = (process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000").replace(/\/$/, "");

export class ApiError extends Error {
  status: number;
  detail: unknown;
  constructor(status: number, message: string, detail?: unknown) {
    super(message);
    this.status = status;
    this.detail = detail;
  }
}

async function headers(extra?: HeadersInit): Promise<Headers> {
  const h = new Headers(extra);
  const token = await accessToken();
  if (token) h.set("Authorization", `Bearer ${token}`);
  return h;
}

function messageOf(body: unknown, fallback: string): string {
  if (body && typeof body === "object" && "detail" in body) {
    const d = (body as { detail: unknown }).detail;
    if (typeof d === "string") return d;
    if (d && typeof d === "object" && "message" in d) return String((d as { message: unknown }).message);
    if (Array.isArray(d)) return d.map((x) => x?.msg ?? String(x)).join("; ");
  }
  return fallback;
}

export async function api<T = unknown>(path: string, init: RequestInit = {}): Promise<T> {
  const isForm = init.body instanceof FormData;
  const h = await headers(init.headers);
  if (init.body && !isForm && !h.has("Content-Type")) h.set("Content-Type", "application/json");
  const res = await fetch(`${API_URL}${path}`, { ...init, headers: h });
  const text = await res.text();
  const body = text ? (() => { try { return JSON.parse(text); } catch { return text; } })() : null;
  if (!res.ok) {
    const detail = body && typeof body === "object" && "detail" in body ? (body as { detail: unknown }).detail : body;
    throw new ApiError(res.status, messageOf(body, `Request failed (${res.status})`), detail);
  }
  return body as T;
}

export const post = <T = unknown>(path: string, body?: unknown) =>
  api<T>(path, { method: "POST", body: body instanceof FormData ? body : JSON.stringify(body ?? {}) });
export const put = <T = unknown>(path: string, body?: unknown) => api<T>(path, { method: "PUT", body: JSON.stringify(body ?? {}) });
export const del = <T = unknown>(path: string) => api<T>(path, { method: "DELETE" });

export function useApi<T = any>(path: string | null, config?: SWRConfiguration) {
  return useSWR<T, ApiError>(path, (p: string) => api<T>(p), { revalidateOnFocus: false, keepPreviousData: true, ...config });
}

/** Upload with progress (fetch has no upload progress events). */
export async function uploadWithProgress(path: string, form: FormData, onProgress: (pct: number) => void): Promise<any> {
  const token = await accessToken();
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    xhr.open("POST", `${API_URL}${path}`);
    if (token) xhr.setRequestHeader("Authorization", `Bearer ${token}`);
    xhr.upload.onprogress = (e) => e.lengthComputable && onProgress(Math.round((e.loaded / e.total) * 100));
    xhr.onload = () => {
      let body: any = null;
      try { body = JSON.parse(xhr.responseText); } catch { body = xhr.responseText; }
      if (xhr.status >= 200 && xhr.status < 300) resolve(body);
      else if (xhr.status === 413) reject(new ApiError(413, "File too large for the server (max about 4 MB per upload). Upload the reports one by one, or split the ZIP.", body));
      else reject(new ApiError(xhr.status, messageOf(body, `Upload failed (${xhr.status})`), body));
    };
    xhr.onerror = () => reject(new ApiError(0, "Network error — is the API running?"));
    xhr.send(form);
  });
}

/** Download a file from an authenticated endpoint (GET, or POST with a form). */
export async function download(path: string, fallbackName = "export", form?: FormData) {
  const res = await fetch(`${API_URL}${path}`, form ? { method: "POST", body: form, headers: await headers() } : { headers: await headers() });
  if (!res.ok) {
    let msg = `Export failed (${res.status})`;
    try { msg = messageOf(await res.json(), msg); } catch { /* ignore */ }
    throw new ApiError(res.status, msg);
  }
  const cd = res.headers.get("Content-Disposition") || "";
  const name = /filename="?([^"]+)"?/.exec(cd)?.[1] || fallbackName;
  const blob = await res.blob();
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = name;
  a.click();
  URL.revokeObjectURL(a.href);
}
