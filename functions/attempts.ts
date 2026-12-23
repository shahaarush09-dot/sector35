/** Limits password guesses. Phase 8 swaps in a shared store, since functions keep no memory. */

export const MAX_TRIES = 5;
export const WINDOW_MS = 15 * 60 * 1000;

export interface AttemptStore {
  /** Counts a try before the password is checked. False means locked out. */
  take(key: string, now: number): boolean | Promise<boolean>;
  clear(key: string): void | Promise<void>;
}

export class MemoryAttempts implements AttemptStore {
  readonly #tries = new Map<string, { count: number; since: number }>();

  take(key: string, now: number): boolean {
    const entry = this.#tries.get(key);
    if (!entry || now - entry.since > WINDOW_MS) {
      this.#tries.set(key, { count: 1, since: now });
      return true;
    }
    if (entry.count >= MAX_TRIES) return false;
    entry.count += 1;
    return true;
  }

  clear(key: string): void {
    this.#tries.delete(key);
  }
}
