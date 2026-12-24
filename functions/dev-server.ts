import { existsSync, readFileSync } from "node:fs";
import { createServer, type IncomingMessage, type ServerResponse } from "node:http";
import { join } from "node:path";
import { fileURLToPath } from "node:url";
import { parseArgs, parseEnv } from "node:util";
import { createServer as createVite, preview, type Connect } from "vite";
import { MemoryAttempts } from "./attempts.ts";
import { siteHeaders } from "./headers.ts";
import { localUrl } from "./local-url.ts";
import { handleLogin, handleLogout } from "./login.ts";
import { folderStore, handlePrivate } from "./private.ts";
import { handleReview } from "./review.ts";
import { handleWidget } from "./widget.ts";

/** Runs the whole product on this computer: site, public data, owner login and private data. */

const ROOT = fileURLToPath(new URL("..", import.meta.url));
const { values: args } = parseArgs({
  options: { port: { type: "string", default: "5173" }, built: { type: "boolean", default: false } },
});
const port = Number(args.port);
const origin = `http://localhost:${port}`;
// TradingView's script runs on its own origin, so it can't read a Live Mode key.
const widgetPort = port + 1;
const pageHeaders = Object.entries(siteHeaders(`http://localhost:${widgetPort}`));

const envFile = join(ROOT, ".env");
const fromFile = existsSync(envFile)
  ? parseEnv(readFileSync(envFile, "utf8").replace(/^\uFEFF/, ""))
  : {};
const setting = (name: string) => (process.env[name] ?? fromFile[name] ?? "").trim();

const sessionSecret = setting("SESSION_SECRET");
const now = Date.now;
const login = { passwordHash: setting("OWNER_PASSWORD_HASH"), sessionSecret, now, attempts: new MemoryAttempts() };
const owner = { sessionSecret, now, store: folderStore(process.env.S35_PRIVATE_DIR ?? join(ROOT, "private/owner")) };
const review = {
  files: {
    queue: process.env.S35_REVIEW_QUEUE ?? join(ROOT, "data/review/queue.json"),
    answers: join(process.env.S35_REVIEW_DIR ?? join(ROOT, "config"), "review.json"),
    overrides: join(process.env.S35_REVIEW_DIR ?? join(ROOT, "config"), "overrides.json"),
  },
  today: () => new Date().toLocaleDateString("en-CA", { timeZone: "America/New_York" }),
};
const publicData = folderStore(process.env.S35_PUBLIC_DIR ?? join(ROOT, "data/public"));

async function handlePublicData(pathname: string): Promise<Response> {
  const path = /^\/data\/(v0\/(?:sources\/)?[a-z0-9_]+\.json)$/.exec(pathname)?.[1];
  const body = path ? await publicData.read(path) : null;
  if (!body) return new Response(null, { status: 404 });
  return new Response(body, { headers: { "content-type": "application/json", "cache-control": "no-cache" } });
}

async function route(req: Request): Promise<Response | null> {
  const { pathname } = new URL(req.url);
  if (pathname === "/api/login") return handleLogin(req, login);
  if (pathname === "/api/logout") return handleLogout(req);
  if (pathname === "/api/review") return handleReview(req, review);
  if (pathname.startsWith("/api/private/")) return handlePrivate(req, owner);
  if (pathname.startsWith("/data/")) return handlePublicData(pathname);
  if (pathname.startsWith("/api/")) return new Response(null, { status: 404 });
  return null;
}

async function toRequest(req: IncomingMessage, url: URL): Promise<Request> {
  const chunks: Buffer[] = [];
  let size = 0;
  for await (const chunk of req as AsyncIterable<Buffer>) {
    size += chunk.length;
    if (size > 10_000) throw new RangeError("body too large");
    chunks.push(chunk);
  }
  const headers = new Headers();
  for (const [name, value] of Object.entries(req.headers)) {
    if (value !== undefined) headers.set(name, Array.isArray(value) ? value.join(", ") : value);
  }
  const body = chunks.length > 0 ? { body: new Uint8Array(Buffer.concat(chunks)) } : {};
  return new Request(url, { method: req.method ?? "GET", headers, ...body });
}

async function send(response: Response, res: ServerResponse): Promise<void> {
  res.writeHead(response.status, Object.fromEntries(response.headers));
  res.end(Buffer.from(await response.arrayBuffer()));
}

const ours: Connect.NextHandleFunction = (req, res, next) => {
  // A page on another site can point its own name at this computer. Only answer to our name.
  if (req.headers.host !== `localhost:${port}`) {
    res.writeHead(421).end();
    return;
  }
  const url = localUrl(req.url, origin);
  if (!url) {
    res.writeHead(400).end();
    return;
  }
  if (!/^\/(?:api|data)(?:\/|$)/.test(url.pathname)) {
    for (const [name, value] of pageHeaders) res.setHeader(name, value);
    next();
    return;
  }
  toRequest(req, url)
    .then(route)
    .then((response) => send(response ?? new Response(null, { status: 404 }), res))
    .catch((err: unknown) => {
      res.writeHead(err instanceof RangeError ? 413 : 500).end();
    });
};

/** The usual cause is a second `npm run dev`, which deserves a sentence and not a crash report. */
function stopIfTaken(err: NodeJS.ErrnoException): never {
  if (err.code !== "EADDRINUSE") throw err;
  console.error(`Already running, or another program is using port ${port} or ${widgetPort}. Try ${origin}`);
  process.exit(1);
}

createServer((req, res) => {
  const url = localUrl(req.url, `http://localhost:${widgetPort}`);
  const ours = url?.pathname === "/widget" && req.headers.host === url.host;
  void send(ours ? handleWidget(new Request(url), origin) : new Response(null, { status: 404 }), res);
}).on("error", stopIfTaken).listen(widgetPort, "localhost");

const configFile = join(ROOT, "site/vite.config.ts");
if (args.built) {
  const server = await preview({
    configFile,
    root: join(ROOT, "site"),
    preview: { port, host: "localhost", strictPort: true },
    plugins: [{ name: "s35", configurePreviewServer: (s) => void s.middlewares.use(ours) }],
  });
  server.printUrls();
} else {
  const http = createServer().on("error", stopIfTaken);
  const vite = await createVite({
    configFile,
    root: join(ROOT, "site"),
    appType: "spa",
    server: { middlewareMode: true, hmr: { server: http } },
  });
  http.on("request", (req, res) => ours(req, res, () => vite.middlewares(req, res)));
  http.listen(port, "localhost", () => console.log(`Sector 35 Terminal: ${origin}`));
}
