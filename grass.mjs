import { mkdirSync, readFileSync, readdirSync, writeFileSync } from "node:fs";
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

/** Writes this machine's per-day token counts for the graph window to grass/<machine>.json. */
async function writeOwnCounts() {
  const { buckets } = await parseClaudeProjects({ since, until });
  const days = [...buckets.values()]
    .filter((bucket) => bucket.tokens > 0 && bucket.date >= sinceDay)
    .sort((a, b) => a.date.localeCompare(b.date))
    .map((bucket) => [bucket.date, bucket.tokens]);
  mkdirSync(dir, { recursive: true });
  writeFileSync(new URL(`${machine}.json`, dir), JSON.stringify(Object.fromEntries(days), null, 1) + "\n");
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
