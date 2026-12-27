import { existsSync, mkdirSync, readFileSync, readdirSync, writeFileSync } from "node:fs";
import { defaultSinceFor, estimateCost, formatMetricValue, getPricing, parseClaudeProjects, renderHtml, renderSvg } from "cc-grass";
import { claudeResponses, countOnceSince } from "./claude.mjs";
import { geminiPricing, geminiResponses } from "./gemini.mjs";

const machine = process.argv[2] ?? "";
if (!/^[a-z0-9-]+$/.test(machine)) {
  console.error("usage: node grass.mjs <machine-name>   (lowercase, digits, dashes)");
  process.exit(2);
}

const dir = new URL("./grass/", import.meta.url);
const modelsDir = new URL("./models/", dir);
const until = new Date();
const since = defaultSinceFor(until);
const sinceDay = since.toLocaleDateString("en-CA");
const untilDay = until.toLocaleDateString("en-CA");

/** Reads a JSON ledger, or {} when it does not exist yet. */
function readLedger(file) {
  return existsSync(file) ? JSON.parse(readFileSync(file, "utf8")) : {};
}

/** Writes a ledger sorted by date, dropping days before the graph window. */
function writeLedger(file, days) {
  const kept = Object.entries(days)
    .filter(([date]) => date >= sinceDay)
    .sort(([a], [b]) => a.localeCompare(b));
  writeFileSync(file, JSON.stringify(Object.fromEntries(kept), null, 1) + "\n");
}

/** Lists the *.json files of a ledger folder. */
function ledgerFiles(folder) {
  return existsSync(folder) ? readdirSync(folder).filter((name) => name.endsWith(".json")) : [];
}

/** What the same tokens would cost with no caching: every cached token at the full input price. */
function uncachedCost(model, { input, output, cacheWrite, cacheRead }, date) {
  return estimateCost(model, { input: input + cacheWrite + cacheRead, output, cacheWrite: 0, cacheWrite1h: 0, cacheRead: 0 }, date, geminiPricing);
}

/** Takes cc-grass's Claude counts out of the days from countOnceSince on; claudeResponses replaces them. */
function dropRepeatedClaude(buckets) {
  for (const bucket of buckets.values()) {
    if (bucket.date < countOnceSince) continue;
    for (const model of [...bucket.modelTokens.keys()].filter((id) => id.startsWith("claude-"))) {
      bucket.modelTokens.delete(model);
      bucket.modelBreakdown.delete(model);
    }
    bucket.tokens = [...bucket.modelTokens.values()].reduce((a, b) => a + b, 0);
  }
}

/** Adds responses to the day buckets cc-grass parsed. */
function addResponses(buckets, responses) {
  for (const { date, model, breakdown } of responses) {
    if (date < sinceDay || date > untilDay) continue;
    if (!buckets.has(date)) buckets.set(date, { date, tokens: 0, prompts: 0, sessionIds: new Set(), modelTokens: new Map(), modelBreakdown: new Map() });
    const bucket = buckets.get(date);
    const tokens = breakdown.input + breakdown.output + breakdown.cacheWrite + breakdown.cacheRead;
    const sum = bucket.modelBreakdown.get(model) ?? { input: 0, output: 0, cacheWrite: 0, cacheWrite1h: 0, cacheRead: 0 };
    for (const key in sum) sum[key] += breakdown[key];
    bucket.modelBreakdown.set(model, sum);
    bucket.modelTokens.set(model, (bucket.modelTokens.get(model) ?? 0) + tokens);
    bucket.tokens += tokens;
  }
}

/**
 * Records this machine's day totals in grass/<machine>.json and per-model [tokens, usd, usd saved by cache] in grass/models/<machine>.json.
 * A day or model already recorded is never lowered, because old transcripts get deleted. Entries from before the saved figure have only two values; a priced one keeps its usd and gets the saved figure of what is left in the transcripts, scaled to that usd.
 */
async function writeOwnCounts() {
  const cents = (value) => Math.round(value * 100) / 100;
  const totalsFile = new URL(`${machine}.json`, dir);
  const modelsFile = new URL(`${machine}.json`, modelsDir);
  const totals = readLedger(totalsFile);
  const models = readLedger(modelsFile);
  const { buckets } = await parseClaudeProjects({ since, until });
  dropRepeatedClaude(buckets);
  addResponses(buckets, (await claudeResponses(until)).filter(({ model }) => model.startsWith("claude-")));
  addResponses(buckets, await geminiResponses());
  for (const bucket of buckets.values()) {
    if (bucket.tokens > (totals[bucket.date] ?? 0)) totals[bucket.date] = bucket.tokens;
    const day = (models[bucket.date] ??= {});
    for (const [model, breakdown] of bucket.modelBreakdown) {
      const tokens = bucket.modelTokens.get(model) ?? 0;
      const old = day[model];
      if (old && (tokens < old[0] || (tokens === old[0] && (old[1] != null || old[2] != null)))) {
        if (old[2] === undefined && old[1] != null && getPricing(model, bucket.date, geminiPricing)) {
          const usd = estimateCost(model, breakdown, bucket.date, geminiPricing);
          if (usd > 0) old[2] = cents(((uncachedCost(model, breakdown, bucket.date) - usd) * old[1]) / usd);
        }
        continue;
      }
      if (getPricing(model, bucket.date, geminiPricing)) {
        const usd = estimateCost(model, breakdown, bucket.date, geminiPricing);
        day[model] = [tokens, cents(usd), cents(uncachedCost(model, breakdown, bucket.date) - usd)];
      } else {
        day[model] = [tokens, null, null];
      }
    }
    if (!Object.keys(day).length) delete models[bucket.date];
  }
  mkdirSync(modelsDir, { recursive: true });
  writeLedger(totalsFile, totals);
  writeLedger(modelsFile, models);
}

/** Sums every machine's ledgers into per-day buckets for renderSvg, plus per-day model tokens and costs for the HTML chart. */
function sumAllMachines() {
  const buckets = new Map();
  const bucketFor = (date) => {
    if (!buckets.has(date)) {
      buckets.set(date, { date, tokens: 0, prompts: 0, sessionIds: new Set(), modelTokens: new Map(), modelBreakdown: new Map(), costs: {}, saved: 0, savedPartial: false });
    }
    return buckets.get(date);
  };
  for (const file of ledgerFiles(dir)) {
    for (const [date, tokens] of Object.entries(readLedger(new URL(file, dir)))) {
      if (date >= sinceDay) bucketFor(date).tokens += tokens;
    }
  }
  for (const file of ledgerFiles(modelsDir)) {
    for (const [date, day] of Object.entries(readLedger(new URL(file, modelsDir)))) {
      if (date < sinceDay) continue;
      const bucket = bucketFor(date);
      for (const [model, [tokens, usd, saved]] of Object.entries(day)) {
        bucket.saved += saved ?? 0;
        if (saved == null) bucket.savedPartial = true;
        bucket.modelTokens.set(model, (bucket.modelTokens.get(model) ?? 0) + tokens);
        bucket.costs[model] = usd === null || bucket.costs[model] === null ? null : (bucket.costs[model] ?? 0) + usd;
      }
    }
  }
  return buckets;
}

/** Totals, API-price estimate, active days, longest streak and peak day over the graph window. */
function stats(buckets) {
  const days = [...buckets.values()].filter((bucket) => bucket.tokens > 0).sort((a, b) => a.date.localeCompare(b.date));
  let longest = 0;
  let run = 0;
  let previous = null;
  for (const { date } of days) {
    const gap = previous ? Math.round((Date.parse(date) - Date.parse(previous)) / 86_400_000) : 0;
    run = gap === 1 ? run + 1 : 1;
    longest = Math.max(longest, run);
    previous = date;
  }
  const current = previous && Date.parse(untilDay) - Date.parse(previous) <= 86_400_000 ? run : 0;
  const costs = days.flatMap((bucket) => Object.values(bucket.costs));
  const cost = costs.reduce((sum, usd) => sum + (usd ?? 0), 0);
  const peak = days.reduce((best, bucket) => (bucket.tokens > (best?.tokens ?? 0) ? bucket : best), null);
  const saved = days.reduce((sum, bucket) => sum + bucket.saved, 0);
  const savedPartial = days.some((bucket) => bucket.savedPartial);
  return { tokens: days.reduce((sum, bucket) => sum + bucket.tokens, 0), cost, unpriced: costs.includes(null), saved, savedPartial, active: days.length, longest, current, peak };
}

/** Turns a model id such as claude-opus-5-5 or claude-haiku-4-5-20251001 into "Opus 5.5", and gemini-4-neon into "Gemini 4 Neon"; other ids stay as they are. */
function modelName(id) {
  if (id.startsWith("gemini-")) return id.split("-").map((word) => word[0].toUpperCase() + word.slice(1)).join(" ");
  const m = id.match(/^claude-([a-z]+)-(\d+)(?:-(\d{1,2}))?(?:-\d{8})?$/);
  return m ? `${m[1][0].toUpperCase()}${m[1].slice(1)} ${m[2]}${m[3] ? `.${m[3]}` : ""}` : id;
}

/** Tokens per model name over the window, largest first, plus their sum. */
function modelTotals(buckets) {
  const byName = new Map();
  for (const bucket of buckets.values()) {
    for (const [id, tokens] of bucket.modelTokens) byName.set(modelName(id), (byName.get(modelName(id)) ?? 0) + tokens);
  }
  return { sum: [...byName.values()].reduce((a, b) => a + b, 0), sorted: [...byName].sort((a, b) => b[1] - a[1]) };
}

/** Isometric city of the year: one tower per day, height by tokens, rising on load. */
function skylineSvg(buckets, theme) {
  const c = theme === "dark"
    ? { bg: "#0d1117", border: "#30363d", text: "#c9d1d9", muted: "#8b949e", empty: "#161b22", levels: ["#4a1d05", "#913a05", "#d96a14", "#ff9c47"] }
    : { bg: "#ffffff", border: "#d0d7de", text: "#1f2328", muted: "#57606a", empty: "#ebedf0", levels: ["#ffd9b3", "#ffb066", "#ff8c2a", "#d96a14"] };
  const shade = (hex, k) => `#${[1, 3, 5].map((i) => Math.round(parseInt(hex.slice(i, i + 2), 16) * k).toString(16).padStart(2, "0")).join("")}`;
  const [ux, uy, vx, vy, tall] = [12.4, -2.5, 6, 5, 90];
  const first = Date.parse(`${sinceDay}T00:00:00Z`);
  const offset = new Date(first).getUTCDay();
  const days = Math.round((Date.parse(`${untilDay}T00:00:00Z`) - first) / 86_400_000) + 1;
  const weeks = Math.ceil((days + offset) / 7);
  const [ox, oy] = [24, 60 + tall + weeks * -uy];
  const at = (col, row, lift = 0) => [ox + col * ux + row * vx, oy + col * uy + row * vy - lift];
  const poly = (points, fill, extra = "") => `<polygon points="${points.map(([x, y]) => `${x.toFixed(1)},${y.toFixed(1)}`).join(" ")}" fill="${fill}"${extra}/>`;
  const max = Math.max(...[...buckets.values()].map((bucket) => bucket.tokens), 1);
  const cells = [];
  for (let i = 0; i < days; i++) {
    const date = new Date(first + i * 86_400_000).toISOString().slice(0, 10);
    cells.push({ date, col: Math.floor((i + offset) / 7), row: (i + offset) % 7, tokens: buckets.get(date)?.tokens ?? 0 });
  }
  cells.sort((a, b) => a.row - b.row || b.col - a.col);
  let towers = "";
  let peak = null;
  for (const { date, col, row, tokens } of cells) {
    const h = tokens ? Math.max(2, Math.sqrt(tokens / max) * tall) : 0;
    const base = [at(col, row), at(col + 1, row), at(col + 1, row + 1), at(col, row + 1)];
    if (!h) {
      towers += poly(base, c.empty);
      continue;
    }
    const color = c.levels[Math.min(3, Math.floor((h / tall) * 4))];
    const top = [at(col, row, h), at(col + 1, row, h), at(col + 1, row + 1, h), at(col, row + 1, h)];
    const left = [at(col, row), at(col, row + 1), at(col, row + 1, h), at(col, row, h)];
    const front = [at(col, row + 1), at(col + 1, row + 1), at(col + 1, row + 1, h), at(col, row + 1, h)];
    towers += `<g class="t" style="animation-delay:${(col * 0.02).toFixed(2)}s"><title>${date}: ${formatMetricValue(tokens, "tokens")} tokens</title>`
      + poly(left, shade(color, 0.72)) + poly(front, shade(color, 0.55)) + poly(top, color) + "</g>";
    if (tokens === max) peak = { date, tokens, x: top[0][0] + 9, y: top[0][1] - 8 };
  }
  const height = Math.ceil(at(0, 7)[1] + 16);
  const label = peak ? `<text x="${peak.x.toFixed(1)}" y="${peak.y.toFixed(1)}" fill="${c.text}" font-size="11" text-anchor="middle">peak ${formatMetricValue(peak.tokens, "tokens")} · ${peak.date.slice(5)}</text>` : "";
  return `<svg xmlns="http://www.w3.org/2000/svg" width="762" height="${height}" viewBox="0 0 762 ${height}" font-family='-apple-system,BlinkMacSystemFont,"Segoe UI",Helvetica,Arial,sans-serif'>
<title>Token skyline: one tower per day over the last year, height by tokens</title>
<style>.t{animation:rise .7s cubic-bezier(.2,.8,.2,1) both;transform-box:fill-box;transform-origin:50% 100%}@keyframes rise{from{transform:scaleY(0)}}</style>
<rect width="762" height="${height}" fill="${c.bg}"/>
<text x="8" y="26" fill="${c.text}" font-size="14">Token skyline · one tower per day, height by tokens burned</text>
${towers}
${label}
</svg>
`;
}

/** Thin segmented model-mix bar plus a one-line legend, as SVG elements to drop under the grass (models under 2% fold into Other). */
function modelStrip(buckets, theme, y) {
  const c = theme === "dark"
    ? { text: "#c9d1d9", muted: "#7d8590", slots: ["#338ced", "#e76624", "#00a888", "#d28e05"], other: "#6e7681" }
    : { text: "#1f2328", muted: "#57606a", slots: ["#257de0", "#f47230", "#00b894", "#f2a600"], other: "#8c959f" };
  const { sum, sorted } = modelTotals(buckets);
  if (!sum) return "";
  const named = sorted.filter(([, tokens], i) => i < c.slots.length && tokens / sum >= 0.02);
  const rest = sum - named.reduce((a, [, tokens]) => a + tokens, 0);
  const parts = [...named.map(([name, tokens], i) => ({ name, tokens, fill: c.slots[i] })), ...(rest > 0 ? [{ name: "Other", tokens: rest, fill: c.other }] : [])];
  const pct = (tokens) => `${((tokens / sum) * 100).toFixed(tokens / sum < 0.1 ? 1 : 0)}%`;
  const [x0, x1, gap] = [24, 738, 2];
  const usable = x1 - x0 - gap * (parts.length - 1);
  let x = x0;
  let legendX = x0 + 50;
  let out = `<text x="${x0}" y="${y + 30}" fill="${c.muted}" font-size="12">Models</text>`;
  for (const part of parts) {
    const w = (part.tokens / sum) * usable;
    const text = `${part.name} ${pct(part.tokens)}`;
    out += `<rect x="${x.toFixed(1)}" y="${y}" width="${w.toFixed(1)}" height="8" rx="4" fill="${part.fill}"><title>${part.name}: ${formatMetricValue(part.tokens, "tokens")} tokens, ${pct(part.tokens)}</title></rect>`;
    out += `<rect x="${legendX}" y="${y + 21}" width="10" height="10" rx="2" fill="${part.fill}"/><text x="${legendX + 15}" y="${y + 30}" fill="${c.text}" font-size="12">${text}</text>`;
    legendX += 15 + text.length * 6.6 + 18;
    x += w + gap;
  }
  return out;
}

await writeOwnCounts();
const buckets = sumAllMachines();
const s = stats(buckets);
const dollars = (value, partial) => (value >= 1000 ? `$${(value / 1000).toFixed(1)}k` : `$${Math.round(value)}`) + (partial ? "+" : "");
const usd = dollars(s.cost, s.unpriced);
const saved = dollars(s.saved, s.savedPartial);
/** The two header lines; **marks** the numbers to set in bold. */
const headerLines = [
  `**${formatMetricValue(s.tokens, "tokens")}** tokens · **≈${usd}** at API prices · **≈${saved}** saved by cache`,
  `**${s.active}** active days · 🔥 **${s.current}**-day streak${s.current >= s.longest ? "" : ` (best **${s.longest}**)`}`,
];
const bold = (line, open, close) => line.replace(/\*\*(.+?)\*\*/g, (_, number) => open + number + close);
const header = headerLines.map((line) => bold(line, "", "")).join(" · ");
const headerSvg = headerLines.map((line, i) => `<tspan x="381" y="${2 + i * 22}">${bold(line, '<tspan font-weight="700">', "</tspan>")}</tspan>`).join("");
const headerHtml = headerLines.map((line) => bold(line, "<b>", "</b>")).join("<br>");
const total = { tokens: s.tokens, prompts: 0, sessions: 0 };
const pop = `<style>[data-date]{animation:pop .4s ease-out both;transform-box:fill-box;transform-origin:center}@keyframes pop{from{opacity:0;transform:scale(.3)}}</style>`;
/** The grass with model strip and fade-in. Keep the header one <text>: the interactive page hides it by position and shows headerHtml instead. */
const svg = (theme) =>
  renderSvg({ buckets, metric: "tokens", since, until, theme, header, total })
    .replace('width="762" height="220" viewBox="0 0 762 220"', 'width="747" height="274.5" viewBox="7.5 -20 747 274.5"')
    .replace('<rect width="762" height="220"', '<rect y="-20" width="762" height="282"')
    .replace(/<text x="8" y="26"([^>]*)>[^<]*<\/text>/, (_, attrs) => `<text text-anchor="middle"${attrs}>${headerSvg}</text>`)
    .replace('<rect x="8" y="40" width="746" height="172"', '<rect x="8" y="40" width="746" height="214"')
    .replace(/<\/svg>\s*$/, `${modelStrip(buckets, theme, 204)}\n${pop}\n</svg>\n`)
    .replace(/<rect x="(\d+)"(?=[^>]*data-date)/g, (rect, x) => `${rect} style="animation-delay:${((x - 52) * 0.0012).toFixed(3)}s"`);

mkdirSync(new URL("./assets/", import.meta.url), { recursive: true });
writeFileSync(new URL("./assets/grass.svg", import.meta.url), svg("dark"));
writeFileSync(new URL("./assets/grass-light.svg", import.meta.url), svg("light"));
mkdirSync(new URL("./docs/grass/", import.meta.url), { recursive: true });
const models = modelTotals(buckets);
writeFileSync(
  new URL("./docs/grass.json", import.meta.url),
  JSON.stringify({
    header,
    tokens: s.tokens,
    usd,
    saved,
    active: s.active,
    current: s.current,
    longest: s.longest,
    peak: s.peak && { date: s.peak.date, tokens: s.peak.tokens },
    machines: ledgerFiles(dir).length,
    models: models.sorted.slice(0, 5).map(([name, tokens]) => ({ name, share: Math.round((tokens / models.sum) * 1000) / 10 })),
  }, null, 1) + "\n",
);
writeFileSync(
  new URL("./docs/grass/index.html", import.meta.url),
  renderHtml(`${svg("dark")}\n<style>#cc-grass-section{max-width:min(100%,749px)}#cc-grass-title{text-align:center;line-height:22px}#cc-grass-scroll > svg{margin-top:-60px}.skyline{margin-top:16px}.skyline svg{display:block;width:747px;height:auto}</style>\n<div class="skyline">${skylineSvg(buckets, "dark")}</div>`, {
    theme: "dark",
    title: "Iksandi's tokens burned",
    chartData: [...buckets.values()]
      .filter((bucket) => bucket.modelTokens.size > 0)
      .sort((a, b) => a.date.localeCompare(b.date))
      .map((bucket) => ({ date: bucket.date, models: Object.fromEntries(bucket.modelTokens), costs: bucket.costs })),
    chartSince: sinceDay,
    chartUntil: untilDay,
  })
    .replace('id="cc-grass-title"></div>', () => `id="cc-grass-title">${headerHtml}</div>`)
    .replace("if(t)document.getElementById('cc-grass-title').textContent=t.textContent;", ""),
);
console.log(`${header} | peak ${s.peak?.date} | ${ledgerFiles(dir).length} machine(s)`);
