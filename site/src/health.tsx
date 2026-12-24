import { useEffect, useState } from "react";
import rules from "../../config/placement_rules.json";
import {
  loadCompanies, loadCoverage, loadGaps, loadManifest,
  type Company, type Coverage, type Gap, type Manifest,
} from "./data/client.ts";

/** What the data covers tonight, what changed, and what is missing. */

const NAMES: Record<string, string> = rules.names;
const PILLARS: Record<string, string> = {
  A: "Drugs and biotech", B: "Tools, labs and contract services", C: "Devices", D: "Providers",
  E: "Payers", F: "Health IT", G: "Distribution, pharmacy, real estate and cannabis",
};
const THIN = 5;
const SIZES = ["over $10B", "$2B to $10B", "$300M to $2B", "under $300M"];
const DAY = 86_400_000;

function countBy(rows: Company[], of: (row: Company) => string | null): Map<string, number> {
  const out = new Map<string, number>();
  for (const row of rows) {
    const key = of(row) ?? "Not known";
    out.set(key, (out.get(key) ?? 0) + 1);
  }
  return out;
}

function Counts({ label, rows }: { label: string; rows: [string, number][] }) {
  return (
    <table aria-label={label}>
      <thead><tr><th>{label}</th><th className="number">Companies</th></tr></thead>
      <tbody>{rows.map(([name, n]) => <tr key={name}><th scope="row">{name}</th><td className="number">{n.toLocaleString()}</td></tr>)}</tbody>
    </table>
  );
}

function Subsectors({ placed }: { placed: Company[] }) {
  const all = countBy(placed, (c) => c.address);
  const sure = countBy(placed.filter((c) => c.status === "high"), (c) => c.address);
  return (
    <div className="scroll">
      <table aria-label="Companies by subsector">
        <thead><tr><th>Subsector</th><th className="number">Companies</th><th className="number">Placed with high confidence</th><th>Note</th></tr></thead>
        <tbody>
          {Object.entries(PILLARS).flatMap(([pillar, title]) => [
            <tr key={pillar} className="group"><th colSpan={4}>{title}</th></tr>,
            ...Object.keys(NAMES).filter((address) => address.startsWith(pillar)).map((address) => {
              const n = all.get(address) ?? 0;
              return (
                <tr key={address}>
                  <th scope="row">{address} {NAMES[address]}</th>
                  <td className="number">{n}</td>
                  <td className="number">{sure.get(address) ?? 0}</td>
                  <td>{n === 0 ? "Empty" : n < THIN ? `Thin: fewer than ${THIN} companies` : ""}</td>
                </tr>
              );
            }),
          ])}
        </tbody>
      </table>
    </div>
  );
}

function Changes({ companies, night }: { companies: Company[]; night: string }) {
  const start = companies.reduce((min, c) => (c.first_seen && c.first_seen < min ? c.first_seen : min), "9999");
  const since = new Date(Date.parse(night) - 30 * DAY).toISOString().slice(0, 10);
  // Everyone was "first seen" on the first night, so that night says nothing.
  const added = companies.filter((c) => c.address && c.first_seen && c.first_seen > start && c.first_seen >= since);
  const left = companies.filter((c) => c.left_on && c.left_on >= since).sort((a, b) => b.left_on!.localeCompare(a.left_on!));
  const pending = companies.filter((c) => c.deal_pending);
  const list = (rows: Company[], date: (c: Company) => string | null) =>
    rows.length === 0 ? <p>None.</p> : (
      <ul>{rows.map((c) => <li key={c.key}>{c.name} ({c.ticker}){date(c) ? `, ${date(c)}` : ""}</li>)}</ul>
    );
  return (
    <section>
      <h2>What changed in 30 days</h2>
      <p>The list began on {start}.</p>
      <div className="split">
        <div><h3>Added ({added.length})</h3>{list(added, (c) => `${c.first_seen}${c.checked_by ? "" : ", not checked yet"}`)}</div>
        <div><h3>Left the market ({left.length})</h3>{list(left, (c) => c.left_on)}</div>
        <div><h3>Being bought now ({pending.length})</h3>
          {pending.length === 0 ? <p>None.</p> : (
            <ul>{pending.map((c) => (
              <li key={c.key}>{c.name} ({c.ticker}), <a href={c.deal_url ?? undefined}>{c.deal_terms ?? "terms in the filing"}</a></li>
            ))}</ul>
          )}
        </div>
      </div>
    </section>
  );
}

const GapRows = ({ gaps }: { gaps: Gap[] }) => (
  <div className="scroll">
    <table>
      <thead><tr><th>Name</th><th>Found in</th><th>Why it isn't on the list</th></tr></thead>
      <tbody>
        {gaps.map((g) => (
          <tr key={g.found_in + g.name} className={g.reason ? "" : "none"}>
            <th scope="row">{g.url ? <a href={g.url}>{g.name}</a> : g.name}</th><td>{g.found_in}</td><td>{g.reason || "Nobody knows yet"}</td>
          </tr>
        ))}
      </tbody>
    </table>
  </div>
);

function Missing({ coverage, gaps }: { coverage: Coverage[]; gaps: Gap[] }) {
  const funds = gaps.filter((g) => g.reason && g.found_in.startsWith("fund"));
  const sponsors = gaps.filter((g) => g.reason && !g.found_in.startsWith("fund"));
  const unknown = gaps.filter((g) => !g.reason);
  return (
    <section>
      <h2>Is anyone missing?</h2>
      <p>Every holding of 12 healthcare funds and every sponsor of an active Phase 2 or 3 trial is looked up on the list.</p>
      <div className="scroll">
        <table aria-label="Check against funds and sponsors">
          <thead><tr><th>Checked against</th><th className="number">Names</th><th className="number">On the list</th></tr></thead>
          <tbody>
            {coverage.map((c) => (
              <tr key={c.found_in}><th scope="row"><a href={c.url}>{c.found_in}</a></th><td className="number">{c.expected.toLocaleString()}</td><td className="number">{c.on_list.toLocaleString()}</td></tr>
            ))}
          </tbody>
        </table>
      </div>
      <p data-testid="unexplained"><strong>{unknown.length} with no reason.</strong></p>
      {unknown.length > 0 && <GapRows gaps={unknown} />}
      <details><summary>{funds.length} fund holdings left off, with the reason</summary><GapRows gaps={funds} /></details>
      <details><summary>{sponsors.length.toLocaleString()} trial sponsors left off, with the reason</summary><GapRows gaps={sponsors} /></details>
    </section>
  );
}

function Sources({ manifest }: { manifest: Manifest }) {
  return (
    <div className="scroll">
      <table aria-label="Source status">
        <thead><tr><th>Source</th><th>State</th><th>As of</th><th className="number">Rows</th><th>Problem</th></tr></thead>
        <tbody>
          {manifest.sources.map((s) => (
            <tr key={s.id} className={s.state === "fresh" ? "" : "none"}>
              <th scope="row">{s.source}</th><td>{s.state}</td><td>{s.as_of ?? "Never"}</td><td className="number">{s.rows.toLocaleString()}</td><td>{s.reason ?? ""}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

type Loaded = { manifest: Manifest | null; companies: Company[] | null; gaps: Gap[] | null; coverage: Coverage[] | null };

export function Health() {
  const [data, setData] = useState<Loaded>();
  useEffect(() => {
    void Promise.all([loadManifest(), loadCompanies(), loadGaps(), loadCoverage()]).then(([manifest, companies, gaps, coverage]) =>
      // A source that failed on its first night has a file with no rows. That isn't "zero companies".
      setData({
        manifest,
        companies: companies?.provenance ? companies.rows : null,
        gaps: gaps?.provenance ? gaps.rows : null,
        coverage: coverage?.provenance ? coverage.rows : null,
      }),
    );
  }, []);
  if (!data) return <><h1>Data Health</h1><p role="status">Loading</p></>;
  const { manifest, companies, gaps, coverage } = data;
  const now = companies?.filter((c) => !c.left_on) ?? [];
  const placed = now.filter((c) => c.address);
  const checked = (who: string | null) => placed.filter((c) => (c.checked_by ?? null) === who).length;
  const unchecked = checked(null);
  const count = (status: Company["status"]) => now.filter((c) => c.status === status).length;
  const takenOut = now.filter((c) => c.status === "corrected" && !c.address).length;
  const sized = countBy(placed, (c) => c.size);
  return (
    <>
      <h1>Data Health</h1>
      {manifest ? (
        <>
          <p>Research through <strong data-testid="run-date">{manifest.run_date}</strong>.</p>
          <Sources manifest={manifest} />
        </>
      ) : <p>No nightly data here yet. Run: npm run data:pull</p>}
      {companies ? (
        <>
          <section>
            <h2>Companies</h2>
            <p>
              <strong data-testid="placed">{placed.length.toLocaleString()}</strong> healthcare companies have a subsector.{" "}
              {count("no subsector yet")} more are healthcare but file no report the rules can read, so they have none yet.{" "}
              {count("one weak clue")} have a single weak clue, such as one device record, and are probably not healthcare.
              {takenOut > 0 && ` ${takenOut.toLocaleString()} ${takenOut === 1 ? "was taken out by hand, because healthcare isn't its main business." : "were taken out by hand, because healthcare isn't their main business."}`}
            </p>
            <p data-testid="checked">
              Claude checked {checked("Claude").toLocaleString()} of them and Aarush checked {checked("Aarush").toLocaleString()}.{" "}
              {unchecked === 1 ? "1 hasn't been checked, so its subsector isn't final."
                : unchecked > 0 && `${unchecked.toLocaleString()} haven't been checked, so their subsectors aren't final.`}
            </p>
            <Subsectors placed={placed} />
          </section>
          <section>
            <h2>Where they trade, and how large they are</h2>
            <p>Size is the value of shares held by outsiders, from each company's last annual report. It can be over a year old, and foreign companies don't state it.</p>
            <div className="split">
              <Counts label="Exchange" rows={[...countBy(placed, (c) => c.exchange)].sort((a, b) => b[1] - a[1])} />
              <Counts label="Size" rows={[...SIZES, "Not known"].map((s) => [s, sized.get(s) ?? 0])} />
            </div>
          </section>
          <Changes companies={companies} night={manifest?.run_date ?? new Date().toISOString().slice(0, 10)} />
        </>
      ) : <p>The company list hasn't been published yet.</p>}
      {gaps && coverage && <Missing coverage={coverage} gaps={gaps} />}
    </>
  );
}
