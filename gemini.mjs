// Gemini usage from Antigravity's conversation databases, which cc-grass does not read.
import { copyFileSync, existsSync, mkdtempSync, readdirSync, rmSync } from "node:fs";
import { homedir, tmpdir } from "node:os";
import { join } from "node:path";

// Standard tier, USD per million tokens: https://aistudio.google.com/docs/pricing (read 2026-12-26).
const rate = (from, input, output, cacheRead, to) => ({ from, ...(to && { to }), input, output, cacheRead, cacheWrite: 0, cacheWrite1h: 0 });
const flash = [rate("2026-01-01", 0.75, 3.75, 0.075, "2026-12-31"), rate("2027-01-01", 1.5, 7.5, 0.15)];
// shortcut: no cache-write price, add it when Google starts charging 1.25x input for Gemini 4 writes on 2027-01-12.
export const geminiPricing = {
  "gemini-4-carbon": [rate("2026-01-01", 4, 20, 0.2)],
  "gemini-4-neon": [rate("2026-01-01", 3, 15, 0.15)],
  "gemini-4-hydrogen": [rate("2026-01-01", 1.5, 7.5, 0.075)],
  "gemini-helium": [rate("2026-01-01", 1.5, 7.5, 0.075)],
  "gemini-3.8-flash": flash,
  "gemini-3.6-flash": flash,
};

function varint(bytes, at) {
  let value = 0;
  for (let scale = 1; ; scale *= 128) {
    if (at >= bytes.length) throw new Error("truncated protobuf");
    const byte = bytes[at++];
    value += (byte & 127) * scale;
    if (byte < 128) return [value, at];
  }
}

/** Protobuf message as a Map of field number to its last value (number, or bytes). */
function fields(bytes) {
  const out = new Map();
  for (let at = 0; at < bytes.length; ) {
    let key, value;
    [key, at] = varint(bytes, at);
    const wire = key & 7;
    if (wire === 0) [value, at] = varint(bytes, at);
    else {
      let size = wire === 1 ? 8 : 4;
      if (wire === 2) [size, at] = varint(bytes, at);
      else if (wire !== 1 && wire !== 5) throw new Error(`unknown protobuf wire type ${wire}`);
      if (at + size > bytes.length) throw new Error("truncated protobuf");
      value = bytes.subarray(at, (at += size));
    }
    out.set(key >>> 3, value);
  }
  return out;
}

/** Drops Antigravity's effort and experiment suffixes: gemini-4-neon-control and gemini-4-neon-high are both gemini-4-neon. */
const baseModel = (id) => id.replace(/(-(control|tiered|low|medium|high|xhigh))+$/, "");

function conversationFiles() {
  const list = (dir) => (existsSync(dir) ? readdirSync(dir) : []);
  const t3 = join(homedir(), ".t3/userdata/providers/antigravity");
  const dirs = [
    ...list(t3).map((account) => join(t3, account, "antigravity-acp/conversations")),
    join(homedir(), ".gemini/antigravity/conversations"),
    join(homedir(), ".gemini/antigravity-cli/conversations"),
  ];
  const byName = new Map(); // one conversation can sit in two folders
  for (const dir of dirs) for (const name of list(dir)) if (name.endsWith(".db")) byName.set(name, join(dir, name));
  return [...byName];
}

/** One { date, model, breakdown } per Gemini response on this machine. */
export async function geminiResponses() {
  const files = conversationFiles();
  if (!files.length) return [];
  const { DatabaseSync } = await import("node:sqlite");
  const temp = mkdtempSync(join(tmpdir(), "grass-gemini-"));
  const out = [];
  try {
    for (const [name, file] of files) {
      // Read a copy: recent rows live in the -wal file, and opening the original would write next to it.
      const copy = join(temp, name);
      let db;
      try {
        copyFileSync(file, copy);
        if (existsSync(`${file}-wal`)) copyFileSync(`${file}-wal`, `${copy}-wal`);
        db = new DatabaseSync(copy);
        const createdAt = db.prepare("SELECT metadata FROM steps WHERE idx = ?");
        const found = [];
        for (const { data } of db.prepare("SELECT data FROM gen_metadata").all()) {
          const row = fields(data);
          const call = row.get(1) && fields(row.get(1));
          if (!call?.get(4) || !call.get(19) || !row.get(2)) continue;
          const model = Buffer.from(call.get(19)).toString();
          if (!model.startsWith("gemini-")) continue;
          const usage = fields(call.get(4));
          const step = createdAt.get(varint(row.get(2), 0)[0]);
          if (!step?.metadata) continue;
          const seconds = fields(fields(step.metadata).get(1)).get(1);
          found.push({
            date: new Date(seconds * 1000).toLocaleDateString("en-CA"),
            model: baseModel(model),
            // Output already includes thinking tokens.
            breakdown: { input: usage.get(2) ?? 0, output: usage.get(3) ?? 0, cacheWrite: 0, cacheWrite1h: 0, cacheRead: usage.get(5) ?? 0 },
          });
        }
        out.push(...found);
      } catch (error) {
        console.error(`skipped Antigravity conversation ${name}: ${error.message}`);
      } finally {
        db?.close();
      }
    }
  } finally {
    rmSync(temp, { recursive: true, force: true });
  }
  return out;
}
