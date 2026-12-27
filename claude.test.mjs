import assert from "node:assert/strict";
import { mkdirSync, mkdtempSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import test from "node:test";
import { claudeResponses } from "./claude.mjs";

const line = (id, output, timestamp = "2026-12-27T12:00:00Z") =>
  JSON.stringify({ type: "assistant", timestamp, requestId: `r-${id}`, message: { id, model: "claude-opus-5-6", usage: { input_tokens: 1, output_tokens: output, cache_read_input_tokens: 100 } } });

test("counts a response once across lines and files, at its final size", async () => {
  const root = mkdtempSync(join(tmpdir(), "grass-claude-"));
  mkdirSync(join(root, "a/subagents"), { recursive: true });
  writeFileSync(join(root, "a/one.jsonl"), [line("x", 5), line("x", 9), line("y", 2), line("old", 7, "2026-12-20T12:00:00Z"), '{"usage"'].join("\n"));
  writeFileSync(join(root, "a/subagents/copy.jsonl"), line("x", 9));
  const found = await claudeResponses(Date.parse("2026-12-28T00:00:00Z"), root);
  assert.deepEqual(found.map(({ breakdown }) => breakdown.output).sort(), [2, 9]);
  assert.equal(found[0].breakdown.cacheRead, 100);
});
