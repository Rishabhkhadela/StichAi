import type { NextRequest } from "next/server";
import { apiTarget } from "../../../../src/target";
export const dynamic = "force-dynamic";
async function relay(req: NextRequest) {
  const fail = (status: number, code: string) =>
    Response.json(
      { code },
      { status, headers: { "Cache-Control": "no-store" } },
    );
  const url = apiTarget(
    process.env.API_ORIGIN || "http://127.0.0.1:8000",
    req.nextUrl.pathname,
    req.nextUrl.search,
  );
  if (!url) return fail(400, "INVALID_ROUTE");
  const headers = new Headers();
  for (const k of ["authorization", "content-type", "idempotency-key"]) {
    const value = req.headers.get(k);
    if (value) headers.set(k, value);
  }
  const limit = url.pathname.endsWith("/uploads") ? 10485760 : 32768;
  if (Number(req.headers.get("content-length")) > limit)
    return fail(413, "REQUEST_TOO_LARGE");
  const deadline = AbortSignal.any([req.signal, AbortSignal.timeout(30000)]);
  try {
    let body: Blob | undefined;
    if (req.body) {
      const parts: BlobPart[] = [];
      const reader = req.body.getReader();
      const cancel = () => {
        void reader.cancel().catch(() => {});
      };
      deadline.addEventListener("abort", cancel, { once: true });
      let bytes = 0;
      try {
        while (true) {
          const { done, value } = await reader.read();
          if (done) break;
          bytes += value.byteLength;
          if (bytes > limit) {
            cancel();
            return fail(413, "REQUEST_TOO_LARGE");
          }
          parts.push(new Uint8Array(value));
        }
      } finally {
        deadline.removeEventListener("abort", cancel);
      }
      deadline.throwIfAborted();
      body = new Blob(parts);
    }
    const upstream = await fetch(url, {
      method: req.method,
      headers,
      body,
      redirect: "error",
      cache: "no-store",
      signal: deadline,
    });
    const safe = new Headers({
      "Cache-Control": "private, no-store",
      "X-Content-Type-Options": "nosniff",
      "Content-Security-Policy": "sandbox; default-src 'none'",
    });
    for (const k of [
      "content-type",
      "content-disposition",
      "x-request-id",
      "retry-after",
    ]) {
      const value = upstream.headers.get(k);
      if (value) safe.set(k, value);
    }
    return new Response(upstream.body, {
      status: upstream.status,
      headers: safe,
    });
  } catch {
    return fail(deadline.aborted ? 504 : 502, "NETWORK");
  }
}
export { relay as GET, relay as POST, relay as PATCH, relay as DELETE };
