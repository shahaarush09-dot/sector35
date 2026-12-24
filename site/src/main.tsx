import { StrictMode, useCallback, useEffect, useState, type FormEvent, type ReactNode } from "react";
import { createRoot } from "react-dom/client";
import cases from "../../config/probe_cases.json";
import { loadManifest, loadRealYields, type Manifest, type YieldFile } from "./data/client.ts";
import { Health } from "./health.tsx";
import { alpacaSource, openStream, testKey, type Creds, type StreamState } from "./prices/alpaca.ts";
import { clearKey, loadKey, saveKey } from "./prices/key-store.ts";
import { ownerSource } from "./prices/owner.ts";
import { Review } from "./review.tsx";
import { isQuote, tagOf, type NoQuote, type Quote } from "./prices/types.ts";

const LISTED = [cases.etf, cases.nasdaq, cases.nyse, cases.nyse_american, cases.otc_adr, cases.unsupported];
const SYMBOLS = LISTED.map((c) => c.symbol);
// One row per symbol from the start, so nothing below a table moves when prices arrive.
const LOADING: NoQuote[] = SYMBOLS.map((symbol) => ({ symbol, reason: "Loading" }));

const WIDGET_ORIGIN: string =
  import.meta.env.VITE_WIDGET_ORIGIN ?? `http://localhost:${Number(location.port) + 1}`;

const when = (iso: string) =>
  new Date(iso).toLocaleString("en-US", { timeZone: "America/New_York", dateStyle: "medium", timeStyle: "medium" }) + " ET";

function Quotes({ quotes, label }: { quotes: (Quote | NoQuote)[]; label: string }) {
  // Ticks so a price loses its LIVE tag on time, even when nothing new arrives.
  const [now, setNow] = useState(Date.now);
  useEffect(() => {
    const timer = setInterval(() => setNow(Date.now()), 1_000);
    return () => clearInterval(timer);
  }, []);
  return (
    <div className="scroll">
      <table aria-label={label}>
        <thead>
          <tr><th>Symbol</th><th className="number">Price</th><th>Tag</th><th>Time of price</th></tr>
        </thead>
        <tbody>
          {quotes.map((q) =>
            isQuote(q) ? (
              <tr key={q.symbol}>
                <th scope="row">{q.symbol}</th>
                <td className="number">{q.price.toFixed(q.price < 1 ? 4 : 2)}</td>
                <td>{tagOf(q, now)}</td>
                <td>{when(q.at)}</td>
              </tr>
            ) : (
              <tr key={q.symbol}><th scope="row">{q.symbol}</th><td className="number">None</td><td colSpan={2}>{q.reason}</td></tr>
            ),
          )}
        </tbody>
      </table>
    </div>
  );
}

function PublicData({ manifest }: { manifest: Manifest | null | undefined }) {
  const [yields, setYields] = useState<YieldFile | null>();
  useEffect(() => {
    void loadRealYields().then(setYields);
  }, []);
  const tenYear = yields?.rows.find((row) => row.term === "10 YR");
  return (
    <section>
      <h2>Public nightly data</h2>
      {manifest === undefined && <p>Loading.</p>}
      {manifest === null && <p>No nightly data here yet. Run <code>npm run data:pull</code>, then reload.</p>}
      {manifest && (
        <>
          <p>Last run <strong data-testid="run-date">{manifest.run_date}</strong>, built {when(manifest.finished_at)}.</p>
          <div className="scroll">
            <table aria-label="Source status">
              <thead><tr><th>Source</th><th>State</th><th>Newest data</th><th className="number">Rows</th><th>Note</th></tr></thead>
              <tbody>
                {manifest.sources.map((s) => (
                  <tr key={s.id}>
                    <th scope="row">{s.source}</th><td>{s.state}</td><td>{s.as_of ?? "None"}</td>
                    <td className="number">{s.rows}</td><td>{s.reason}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
      {tenYear && yields?.provenance && (
        <p>
          10-year Treasury real yield: {tenYear.percent.toFixed(2)}% on {tenYear.date}
          {yields.state === "stale" && " (stale)"}.{" "}
          <a href={yields.provenance.source_url}>{yields.provenance.source}</a>, public by{" "}
          {when(yields.provenance.known_at)}, fetched {when(yields.provenance.fetched_at)}.
        </p>
      )}
    </section>
  );
}

function OpenMode({ off }: { off: string[] | undefined }) {
  return (
    <section>
      <h2>Open Mode: any visitor</h2>
      {off?.includes("tradingview") ? <p>TradingView quotes are switched off.</p> : <Widgets ready={off !== undefined} />}
    </section>
  );
}

/** Waits for the switches, so a provider that was pulled is never contacted. */
function Widgets({ ready }: { ready: boolean }) {
  const theme = matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
  return (
    <>
      <p>DELAYED 15 MIN. Quotes come from TradingView's own widgets. This site never reads them.</p>
      <div className="widgets">
        {LISTED.map((c) => (
          <figure key={c.symbol} style={{ margin: 0 }}>
            <figcaption>{c.tradingview}: {c.why}</figcaption>
            <iframe
              title={`${c.symbol} delayed quote from TradingView`}
              src={ready ? `${WIDGET_ORIGIN}/widget?symbol=${encodeURIComponent(c.tradingview)}&theme=${theme}` : undefined}
              sandbox="allow-scripts allow-same-origin allow-popups allow-popups-to-escape-sandbox"
              loading="lazy"
            />
          </figure>
        ))}
      </div>
    </>
  );
}

const KEY_MESSAGES = {
  ok: "",
  rejected: "Alpaca didn't accept that key. Check that you copied both parts.",
  unreachable: "Couldn't reach Alpaca. Your key wasn't checked. Try again shortly.",
};
const STREAM_MESSAGES: Record<StreamState, string> = {
  connecting: "Connecting to the live feed.",
  live: "Live feed connected.",
  refused: "Alpaca refused the live feed, so prices refresh once a minute. It allows one connection per key, so close any other tab using it.",
  dropped: "The live feed dropped. Reconnecting. Prices still refresh once a minute.",
};

function LiveMode() {
  const [creds, setCreds] = useState<Creds | null>(loadKey);
  const [quotes, setQuotes] = useState<(Quote | NoQuote)[]>(LOADING);
  const [stream, setStream] = useState<StreamState>("connecting");
  const [message, setMessage] = useState("");

  useEffect(() => {
    if (!creds) return;
    let current = true;
    const refresh = () => void alpacaSource(creds).quote(SYMBOLS).then((q) => current && setQuotes(q));
    refresh();
    const timer = setInterval(refresh, 60_000);
    const close = openStream(creds, SYMBOLS, {
      onState: setStream,
      onTrade: (trade) => setQuotes((old) => old.map((q) => (q.symbol === trade.symbol ? trade : q))),
    });
    return () => {
      current = false;
      clearInterval(timer);
      close();
    };
  }, [creds]);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const entered = { id: String(form.get("id")).trim(), secret: String(form.get("secret")).trim() };
    setMessage("Testing the key.");
    const result = await testKey(entered);
    setMessage(KEY_MESSAGES[result]);
    if (result === "ok") {
      saveKey(entered);
      setCreds(entered);
    }
  }

  function forget() {
    clearKey();
    setCreds(null);
    setQuotes(LOADING);
    setMessage("Key forgotten.");
  }

  return (
    <section>
      <h2>Live Mode: a visitor's own Alpaca key</h2>
      {creds ? (
        <>
          <button type="button" onClick={forget}>Forget my key</button>
          <Quotes quotes={quotes} label="Live quotes" />
          <p>Prices come from IEX, one exchange with a small share of trading.</p>
          <p role="status">{STREAM_MESSAGES[stream]}</p>
        </>
      ) : (
        <form onSubmit={submit}>
          <label>Alpaca key ID<input name="id" required autoComplete="off" spellCheck={false} /></label>
          <label>Alpaca secret<input name="secret" type="password" required autoComplete="off" /></label>
          <button type="submit">Test and use this key</button>
        </form>
      )}
      <p role="status">{message}</p>
    </section>
  );
}

const LOGIN_MESSAGES: Record<number, string> = {
  401: "Wrong password.",
  429: "Too many tries. Wait 15 minutes.",
  503: "Owner login isn't set up. Run: npm run owner:password",
};

function OwnerMode() {
  const [quotes, setQuotes] = useState<(Quote | NoQuote)[]>(LOADING);
  const [message, setMessage] = useState("");
  const refresh = useCallback(() => ownerSource().quote(SYMBOLS).then(setQuotes), []);
  useEffect(() => void refresh(), [refresh]);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const res = await fetch("/api/login", {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify({ password: new FormData(form).get("password") }),
    }).catch(() => null);
    form.reset();
    setMessage(res?.ok ? "Logged in." : (LOGIN_MESSAGES[res?.status ?? 0] ?? "Login failed."));
    await refresh();
  }

  async function logout() {
    await fetch("/api/logout", { method: "POST" });
    setMessage("Logged out.");
    await refresh();
  }

  return (
    <section>
      <h2>Owner Mode: Aarush, logged in</h2>
      <Quotes quotes={quotes} label="Owner quotes" />
      <form onSubmit={submit}>
        <label>Owner password<input name="password" type="password" required autoComplete="current-password" /></label>
        <button type="submit">Log in</button>
        <button type="button" onClick={() => void logout()}>Log out</button>
      </form>
      <p role="status">{message}</p>
    </section>
  );
}

function Bench() {
  const [manifest, setManifest] = useState<Manifest | null>();
  useEffect(() => void loadManifest().then(setManifest), []);
  const off = manifest === undefined ? undefined : (manifest?.off ?? []);
  return (
    <>
      <h1>Sector 35 Terminal: Phase 0 test bench</h1>
      <p>Proves that data, hosting and all three price modes work. This isn't the product's design.</p>
      <OpenMode off={off} />
      {off?.includes("alpaca") ? (
        <section>
          <h2>Live Mode: a visitor's own Alpaca key</h2>
          <p>Alpaca prices are switched off.</p>
        </section>
      ) : <LiveMode />}
      <OwnerMode />
      {/* Last, because its height changes when it loads. */}
      <PublicData manifest={manifest} />
    </>
  );
}

const PAGES: Record<string, { title: string; page: () => ReactNode }> = {
  "/": { title: "Test bench", page: () => <Bench /> },
  "/health": { title: "Data Health", page: () => <Health /> },
};
// Saving answers changes files on this computer, so the page only exists here.
if (location.hostname === "localhost") PAGES["/review"] = { title: "Review subsectors", page: () => <Review /> };

const here = PAGES[location.pathname];
document.title = here ? `${here.title} | Sector 35 Terminal` : "Page not found | Sector 35 Terminal";

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <nav aria-label="Pages">
      {Object.entries(PAGES).map(([path, { title }]) => (
        <a key={path} href={path} aria-current={path === location.pathname ? "page" : undefined}>{title}</a>
      ))}
    </nav>
    <main>{here ? here.page() : <h1>There is no page here</h1>}</main>
  </StrictMode>,
);
