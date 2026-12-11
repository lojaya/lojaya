import { existsSync, mkdirSync, readFileSync, readdirSync, writeFileSync } from "node:fs";
import { defaultSinceFor, parseClaudeProjects, renderSvg } from "cc-grass";

const machine = process.argv[2] ?? "";
if (!/^[a-z0-9-]+$/.test(machine)) {
  console.error("usage: node grass.mjs <machine-name>   (lowercase, digits, dashes)");
  process.exit(2);
}

const dir = new URL("./grass/", import.meta.url);
const until = new Date();
const since = defaultSinceFor(until);
const sinceDay = since.toLocaleDateString("en-CA");

/** Writes this machine's per-day token counts to grass/<machine>.json, never lowering a day already recorded (transcripts get deleted). */
async function writeOwnCounts() {
  const file = new URL(`${machine}.json`, dir);
  const days = existsSync(file) ? JSON.parse(readFileSync(file, "utf8")) : {};
  const { buckets } = await parseClaudeProjects({ since, until });
  for (const bucket of buckets.values()) {
    if (bucket.tokens > (days[bucket.date] ?? 0)) days[bucket.date] = bucket.tokens;
  }
  const kept = Object.entries(days)
    .filter(([date]) => date >= sinceDay)
    .sort(([a], [b]) => a.localeCompare(b));
  mkdirSync(dir, { recursive: true });
  writeFileSync(file, JSON.stringify(Object.fromEntries(kept), null, 1) + "\n");
}

/** Sums every grass/*.json into one per-day bucket map for renderSvg. */
function sumAllMachines() {
  const buckets = new Map();
  for (const file of readdirSync(dir).filter((name) => name.endsWith(".json"))) {
    for (const [date, tokens] of Object.entries(JSON.parse(readFileSync(new URL(file, dir), "utf8")))) {
      if (date < sinceDay) continue;
      const bucket = buckets.get(date) ?? {
        date,
        tokens: 0,
        prompts: 0,
        sessionIds: new Set(),
        modelTokens: new Map(),
        modelBreakdown: new Map(),
      };
      bucket.tokens += tokens;
      buckets.set(date, bucket);
    }
  }
  return buckets;
}

await writeOwnCounts();
const buckets = sumAllMachines();
const tokens = [...buckets.values()].reduce((sum, bucket) => sum + bucket.tokens, 0);
writeFileSync(
  new URL("./grass.svg", import.meta.url),
  renderSvg({ buckets, metric: "tokens", since, until, total: { tokens, prompts: 0, sessions: 0 } }),
);
console.log(`grass.svg: ${tokens.toLocaleString("en-US")} tokens from ${readdirSync(dir).length} machine(s)`);
