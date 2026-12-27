// Claude Code usage with each response counted once. Claude Code writes one transcript line per content block, all repeating the response's usage, and cc-grass 0.4.1 adds up every line.
import { createReadStream, existsSync, readdirSync, statSync } from "node:fs";
import { homedir } from "node:os";
import { join } from "node:path";
import { createInterface } from "node:readline";

/** Days before this keep cc-grass's higher count, by the owner's choice (2026-12-27). */
export const countOnceSince = "2026-12-27";

/** One { date, model, breakdown } per Claude response from countOnceSince up to `until`. */
export async function claudeResponses(until, root = join(homedir(), ".claude/projects")) {
  if (!existsSync(root)) return [];
  const from = new Date(`${countOnceSince}T00:00:00`).getTime();
  const byId = new Map();
  for (const name of readdirSync(root, { recursive: true })) {
    const file = join(root, name);
    if (!name.endsWith(".jsonl") || statSync(file).mtimeMs < from) continue;
    for await (const line of createInterface({ input: createReadStream(file), crlfDelay: Infinity })) {
      if (!line.includes('"usage"')) continue;
      let entry;
      try {
        entry = JSON.parse(line);
      } catch {
        continue; // a line still being written
      }
      const { usage, model, id } = entry?.message ?? {};
      const time = Date.parse(entry?.timestamp);
      if (!usage || !model || !(time >= from && time <= until)) continue;
      const breakdown = {
        input: usage.input_tokens ?? 0,
        output: usage.output_tokens ?? 0,
        cacheWrite: usage.cache_creation_input_tokens ?? 0,
        cacheWrite1h: usage.cache_creation?.ephemeral_1h_input_tokens ?? 0,
        cacheRead: usage.cache_read_input_tokens ?? 0,
      };
      const tokens = breakdown.input + breakdown.output + breakdown.cacheWrite + breakdown.cacheRead;
      if (!tokens) continue;
      // Output grows while a response streams, so the largest line is the final one. Resumed sessions copy lines into other files.
      const key = id ? `${id} ${entry.requestId ?? ""}` : Symbol();
      const old = byId.get(key);
      const first = Math.min(time, old?.time ?? time);
      byId.set(key, old && old.tokens >= tokens ? { ...old, time: first } : { time: first, model, breakdown, tokens });
    }
  }
  return [...byId.values()].map(({ time, model, breakdown }) => ({ date: new Date(time).toLocaleDateString("en-CA"), model, breakdown }));
}
