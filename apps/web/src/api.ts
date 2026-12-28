import { createClient } from "@supabase/supabase-js";
import { useQuery } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { allowed, explain, canDST, type Job, type FileRow } from "./domain";
const url = process.env.NEXT_PUBLIC_SUPABASE_URL,
  key = process.env.NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY;
export const auth =
  url && key && typeof window !== "undefined"
    ? createClient(url, key, {
        auth: {
          flowType: "pkce",
          autoRefreshToken: true,
          persistSession: true,
          detectSessionInUrl: true,
        },
      }).auth
    : null;
export const expire = () => window.dispatchEvent(new Event("expired"));
async function bearer() {
  const session = (await auth?.getSession())?.data.session;
  if (!session) {
    expire();
    throw Error("Please sign in again.");
  }
  return "Bearer " + session.access_token;
}
export class Failure extends Error {
  constructor(
    public code: string,
    public status: number,
    detail?: string,
  ) {
    super(
      explain(code) +
        (detail ? " " + detail[0].toUpperCase() + detail.slice(1) + "." : ""),
    );
  }
}
export async function request<T>(
  path: string,
  body?: unknown,
  method = body === undefined ? "GET" : "POST",
  signal?: AbortSignal,
  idempotency?: string,
  binary = false,
): Promise<T> {
  const headers: Record<string, string> = { Authorization: await bearer() };
  if (body !== undefined) headers["Content-Type"] = "application/json";
  if (idempotency) headers["Idempotency-Key"] = idempotency;
  const timeout = AbortSignal.timeout(30000);
  let response: Response;
  try {
    response = await fetch("/api/v1/" + path, {
      method,
      headers,
      signal: signal ? AbortSignal.any([timeout, signal]) : timeout,
      body: JSON.stringify(body),
      cache: "no-store",
      redirect: "error",
    });
  } catch {
    throw new Failure("NETWORK", 0);
  }
  if (!response.ok) {
    if (response.status === 401) expire();
    const why = await response.json().catch(() => null);
    throw new Failure(why?.code || "NETWORK", response.status, why?.detail);
  }
  return binary ? (response.blob() as Promise<T>) : response.json();
}
export async function pages<T>(path: string, signal: AbortSignal) {
  const items: T[] = [];
  for (;;) {
    const chunk = await request<T[]>(
      path +
        (path.includes("?") ? "&" : "?") +
        "limit=100&offset=" +
        items.length,
      undefined,
      "GET",
      signal,
    );
    items.push(...chunk);
    if (chunk.length < 100) return items;
  }
}
export const read = <T>(p: string, signal: AbortSignal) =>
  request<T>(p, undefined, "GET", signal);
export function useList<T>(p: string, live = false, enabled = true) {
  return useQuery({
    enabled,
    queryKey: [p],
    queryFn: ({ signal }) => pages<T>(p, signal),
    refetchInterval: live
      ? (q) =>
          q.state.error
            ? false
            : (q.state.data as Job[] | undefined)?.some(
                  (j) =>
                    !["FAILED", "CANCELLED", "SUCCEEDED"].includes(j.state),
                )
              ? 3000
              : false
      : false,
  });
}
export function useImage(path?: string, attempt?: number) {
  const [current, set] = useState<{ path: string; url: string }>();
  useEffect(() => {
    if (!path) return;
    const ctrl = new AbortController();
    let url = "";
    request<Blob>(path, undefined, "GET", ctrl.signal, undefined, true)
      .then((b) => {
        if (
          !ctrl.signal.aborted &&
          ["image/png", "image/jpeg"].includes(b.type)
        ) {
          url = URL.createObjectURL(b);
          set({ path, url });
        }
      })
      .catch(() => {
        if (!ctrl.signal.aborted) set({ path, url: "" });
      });
    return () => {
      ctrl.abort();
      if (url) URL.revokeObjectURL(url);
    };
  }, [path, attempt]);
  return current?.path === path ? current?.url : undefined;
}
export async function download(f: FileRow, j: Job, acknowledged = false) {
  if (!allowed(f.name) || (/\.dst$/i.test(f.name) && !canDST(j)))
    throw Error("Download unavailable");
  const b = await request<Blob>(
    "artifacts/" +
      f.id +
      "/download" +
      (acknowledged ? "?acknowledge=unverified-machine-test" : ""),
    undefined,
    "GET",
    undefined,
    undefined,
    true,
  );
  const h = await crypto.subtle.digest("SHA-256", await b.arrayBuffer());
  if (
    Array.from(new Uint8Array(h), (n) => n.toString(16).padStart(2, "0")).join(
      "",
    ) !== f.sha256
  )
    throw Error("Checksum mismatch");
  const a = document.createElement("a");
  a.href = URL.createObjectURL(
    new Blob([b], { type: "application/octet-stream" }),
  );
  a.download = f.name;
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 5000);
}
export async function upload(
  pid: string,
  file: File,
  signal: AbortSignal,
  progress: (n: number) => void,
) {
  const token = await bearer();
  return new Promise<string>((resolve, reject) => {
    const x = new XMLHttpRequest();
    x.open("POST", "/api/v1/projects/" + pid + "/uploads");
    x.setRequestHeader("Authorization", token);
    x.timeout = 60000;
    x.responseType = "json";
    x.upload.onprogress = (e) => {
      if (e.lengthComputable) progress(Math.round((e.loaded * 100) / e.total));
    };
    x.onload = () => {
      if (x.status === 401) expire();
      if (x.status === 201) resolve(x.response.id);
      else reject(new Failure(x.response?.code || "NETWORK", x.status));
    };
    x.onerror = x.ontimeout = () => reject(new Failure("NETWORK", 0));
    x.onabort = () => reject(Error("Upload cancelled"));
    signal.throwIfAborted();
    signal.addEventListener("abort", () => x.abort(), { once: true });
    x.send(file);
  });
}
