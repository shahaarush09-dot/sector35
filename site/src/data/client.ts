/** Public data. One setting, VITE_DATA_BASE, moves it from the local folder to GitHub Pages. */

const BASE: string = import.meta.env.VITE_DATA_BASE ?? "/data";

export type SourceStatus = {
  id: string;
  source: string;
  state: "fresh" | "stale" | "failed";
  as_of: string | null;
  rows: number;
  reason: string | null;
};
export type Manifest = { run_date: string; finished_at: string; sources: SourceStatus[] };
export type Provenance = { source: string; source_url: string; period: string; known_at: string; fetched_at: string };
export type YieldFile = {
  state: SourceStatus["state"];
  provenance: Provenance | null;
  rows: { date: string; term: string; percent: number }[];
};

async function load<T>(path: string): Promise<T | null> {
  try {
    const res = await fetch(`${BASE}/v0/${path}`, { cache: "no-cache" });
    return res.ok ? ((await res.json()) as T) : null;
  } catch {
    return null;
  }
}

export const loadManifest = () => load<Manifest>("manifest.json");
export const loadRealYields = () => load<YieldFile>("sources/treasury_real_yields.json");
