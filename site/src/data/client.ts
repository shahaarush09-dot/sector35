/** Public data. One setting, VITE_DATA_BASE, moves it from the local folder to GitHub Pages. */

const BASE: string = import.meta.env.VITE_DATA_BASE ?? "/data";

export type SourceStatus = {
  id: string;
  source: string;
  state: "fresh" | "stale" | "failed" | "off";
  as_of: string | null;
  rows: number;
  reason: string | null;
};
export type Manifest = { run_date: string; finished_at: string; sources: SourceStatus[]; off?: string[] };
export type Provenance = { source: string; source_url: string; period: string; known_at: string; fetched_at: string };
export type Table<Row> = { state: SourceStatus["state"]; as_of: string | null; provenance: Provenance | null; rows: Row[] };
export type YieldFile = Table<{ date: string; term: string; percent: number }>;
export type Company = {
  key: string;
  name: string;
  ticker: string;
  exchange: string | null;
  address: string | null;
  status: "high" | "review" | "corrected" | "no subsector yet" | "one weak clue" | "exposure only" | "gone";
  checked_by?: "Claude" | "Aarush" | null;
  size: string | null;
  first_seen: string | null;
  deal_pending: boolean;
  deal_terms: string | null;
  deal_url: string | null;
  left_on: string | null;
};
export type Gap = { name: string; found_in: string; reason: string; url: string };
export type Coverage = { found_in: string; expected: number; on_list: number; url: string };

async function load<T>(path: string): Promise<T | null> {
  try {
    const res = await fetch(`${BASE}/v0/${path}`, { cache: "no-cache" });
    return res.ok ? ((await res.json()) as T) : null;
  } catch {
    return null;
  }
}

export const loadManifest = () => load<Manifest>("manifest.json");
export const loadCompanies = () => load<Table<Company>>("sources/companies.json");
export const loadGaps = () => load<Table<Gap>>("sources/gaps.json");
export const loadCoverage = () => load<Table<Coverage>>("sources/coverage.json");
export const loadRealYields = () => load<YieldFile>("sources/treasury_real_yields.json");
