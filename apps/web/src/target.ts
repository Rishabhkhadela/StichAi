export function apiTarget(origin: string, path: string, search: string) {
  try {
    const host = new URL(origin);
    if (host.origin !== origin || !["http:", "https:"].includes(host.protocol))
      return;
    if (!/^\/api\/v1\/[a-z0-9_-]+(?:\/[a-z0-9_-]+)*$/i.test(path)) return;
    const target = new URL(path, host);
    target.search = search;
    return target;
  } catch {
    return;
  }
}
