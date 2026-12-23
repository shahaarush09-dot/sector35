import { readFile } from "node:fs/promises";
import { join } from "node:path";
import { sessionFrom } from "./auth.ts";

export interface PrivateStore {
  read(path: string): Promise<Uint8Array<ArrayBuffer> | null>;
}

export interface PrivateDeps {
  sessionSecret: string;
  now: () => number;
  store: PrivateStore;
}

const PREFIX = "/api/private/";
const SAFE_PART = /^[A-Za-z0-9][A-Za-z0-9_=-]*$/;
const SAFE_FILE = /^[A-Za-z0-9][A-Za-z0-9_=-]*\.json$/;

/** Only plain names get through, so no path can climb out of the private folder. */
function safePath(pathname: string): string | null {
  if (!pathname.startsWith(PREFIX)) return null;
  let decoded: string;
  try {
    decoded = decodeURIComponent(pathname.slice(PREFIX.length));
  } catch {
    return null;
  }
  const parts = decoded.split("/");
  const file = parts.pop() ?? "";
  return SAFE_FILE.test(file) && parts.every((part) => SAFE_PART.test(part)) ? decoded : null;
}

export async function handlePrivate(req: Request, deps: PrivateDeps): Promise<Response> {
  const headers = { "cache-control": "no-store" };
  if (!deps.sessionSecret || !sessionFrom(req, deps.now(), deps.sessionSecret)) {
    return new Response(null, { status: 401, headers });
  }
  const path = safePath(new URL(req.url).pathname);
  const body = path && (await deps.store.read(path));
  if (!body) return new Response(null, { status: 404, headers });
  return new Response(body, { headers: { ...headers, "content-type": "application/json" } });
}

export function folderStore(root: string): PrivateStore {
  return {
    async read(path) {
      try {
        return new Uint8Array(await readFile(join(root, path)));
      } catch {
        return null;
      }
    },
  };
}
