import { useEffect, useRef, useState, type FormEvent } from "react";
import rules from "../../config/placement_rules.json";
import { needsCheck, score, type Answer } from "./score.ts";

/** Aarush checks subsectors here. Answers are saved into config/ on this computer. */

const NAMES: Record<string, string> = rules.names;
const OUT = "out";

type Item = {
  key: string;
  name: string;
  ticker: string;
  address: string | null;
  confidence: string;
  reasons: string[];
  runner_up: string | null;
  filing_url: string | null;
  random: boolean;
  suggestion: { address: string | null; why: string } | null;
};
type Answers = Record<string, Answer>;

const say = (address: string | null) => (address ? `${address} ${NAMES[address]}` : "Not healthcare");
const percent = (x: number) => `${(100 * x).toFixed(0)}%`;

function Card({ item, before, save }: { item: Item; before: Answer | undefined; save: (answer: string | null, reason: string) => Promise<boolean> }) {
  const [busy, setBusy] = useState(false);
  const title = useRef<HTMLHeadingElement>(null);
  // Moves a keyboard or screen reader user to the next company after each answer.
  useEffect(() => title.current?.focus(), []);

  async function send(answer: string | null, reason: string) {
    setBusy(true);
    if (!(await save(answer, reason))) setBusy(false);
  }
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const answer = String(form.get("address"));
    void send(answer === OUT ? null : answer, String(form.get("reason")));
  }

  const { suggestion } = item;
  return (
    <article className="card" aria-label="Company to check">
      <h2 ref={title} tabIndex={-1}>{item.name} ({item.ticker})</h2>
      {before && before.shown !== item.address && (
        <p>{before.by} checked this as {say(before.answer)}. The rules have changed their answer since.</p>
      )}
      {item.address ? (
        <>
          <p>The rules say <strong>{say(item.address)}</strong>, with {item.confidence === "high" ? "high confidence" : "low confidence"}.</p>
          <ul>{item.reasons.map((reason) => <li key={reason}>{reason}</li>)}</ul>
          {item.runner_up && <p>Second choice: {say(item.runner_up)}</p>}
        </>
      ) : (
        <p>The rules can't place it: {item.reasons[0] ?? "no reason recorded"}.</p>
      )}
      {item.filing_url && <p><a href={item.filing_url} target="_blank" rel="noreferrer">Read the filing</a></p>}
      {suggestion && (
        <p>Claude suggests <strong>{say(suggestion.address)}</strong>: {suggestion.why}. This is from general knowledge, not a filing, so check it.</p>
      )}
      {item.address && <button type="button" disabled={busy} onClick={() => void send(item.address, "")}>Right</button>}
      <form onSubmit={submit}>
        <label>{item.address ? "Or change it to" : "Subsector"}
          <select name="address" required defaultValue={suggestion ? (suggestion.address ?? OUT) : ""}>
            <option value="" disabled>Choose one</option>
            {Object.keys(NAMES).filter((a) => a !== item.address).map((a) => <option key={a} value={a}>{say(a)}</option>)}
            <option value={OUT}>Not healthcare, take it out</option>
          </select>
        </label>
        <label className="wide">Why
          <input name="reason" required maxLength={500} autoComplete="off" />
        </label>
        <button type="submit" disabled={busy}>Save</button>
      </form>
    </article>
  );
}

export function Review() {
  const [queue, setQueue] = useState<Item[]>();
  const [answers, setAnswers] = useState<Answers>({});
  const [skipped, setSkipped] = useState<string[]>([]);
  const [again, setAgain] = useState<string | null>(null);
  const [message, setMessage] = useState("Loading");

  useEffect(() => {
    fetch("/api/review")
      .then(async (res) => {
        if (!res.ok) return setMessage((await res.text()) || "The review list couldn't be read.");
        const body = (await res.json()) as { queue: Item[]; answers: Answers };
        setQueue(body.queue);
        setAnswers(body.answers);
        setMessage("");
      })
      .catch(() => setMessage("The review list couldn't be read. Is npm run dev still running?"));
  }, []);

  if (!queue) return <><h1>Review subsectors</h1><p role="status">{message}</p></>;

  const waiting = queue.filter((item) => needsCheck(item, answers));
  // Skipped ones come back last, the longest-skipped first.
  const later = skipped.flatMap((key) => waiting.filter((item) => item.key === key));
  const next = queue.find((item) => item.key === again) ?? waiting.find((item) => !skipped.includes(item.key)) ?? later[0];
  const got = score(Object.values(answers));
  const none = waiting.filter((item) => !item.address).length;
  const rest = waiting.length - none;

  async function save(item: Item, answer: string | null, reason: string): Promise<boolean> {
    const res = await fetch("/api/review", {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify({ key: item.key, answer, reason }),
    }).catch(() => null);
    if (!res?.ok) {
      setMessage(`${item.name} was not saved. Try again.`);
      return false;
    }
    setAnswers((all) => ({ ...all, [item.key]: { shown: item.address, answer, random: item.random, by: "Aarush" } }));
    setAgain(null);
    setMessage(`Saved ${item.name} as ${say(answer)}.`);
    return true;
  }

  const byModel = got ? got.checked - got.byPerson : 0;
  const done = queue.filter((item) => !needsCheck(item, answers));
  return (
    <>
      <h1>Review subsectors</h1>
      <p data-testid="left">
        {none} with no subsector and {rest} {rest === 1 ? "other" : "others"} are waiting for a check.
      </p>
      <p data-testid="score">
        {got
          ? `On the random sample, the rules were right ${got.right} of ${got.checked} times. The true rate is likely between ${percent(got.low)} and ${percent(got.high)}.` +
            (byModel ? ` Claude judged ${byModel} of these and no person has checked them.` : "")
          : "The score appears once you check a company from the random 100."}
      </p>
      <p role="status">{message}</p>
      {next ? (
        <>
          <Card key={next.key} item={next} before={answers[next.key]} save={(answer, reason) => save(next, answer, reason)} />
          <button type="button" onClick={() => { setAgain(null); setSkipped((all) => [...all.filter((k) => k !== next.key), next.key]); }}>Skip for now</button>
        </>
      ) : <p>Every one has an answer.</p>}
      <details>
        <summary>{done.length} answered</summary>
        <ul>{done.map((item) => (
          <li key={item.key}>
            {item.name}: {say(answers[item.key]!.answer)}{answers[item.key]!.by === "Claude" && " (judged by Claude)"}{" "}
            <button type="button" onClick={() => setAgain(item.key)}>Change</button>
          </li>
        ))}</ul>
      </details>
    </>
  );
}
