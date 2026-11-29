// Source-contract regression tests for late React conversation responses.

import { readFileSync } from "node:fs";
import assert from "node:assert/strict";
import test from "node:test";

const appSource = readFileSync(new URL("../App.tsx", import.meta.url), "utf8");

function sourceBetween(startMarker, endMarker) {
  const start = appSource.indexOf(startMarker);
  assert.notEqual(start, -1, "expected source section was not found");
  const end = appSource.indexOf(endMarker, start);
  assert.notEqual(end, -1, "end of source section was not found");
  return appSource.slice(start, end);
}

test("message refresh discards a response after the active project request changes", () => {
  const refresh = sourceBetween(
    "async function refreshMessages",
    "async function handleSend",
  );

  assert.match(refresh, /expectedSequence/);
  assert.match(refresh, /expectedSequence\s*!==\s*requestSequence\.current/);
  assert.ok(
    refresh.indexOf("expectedSequence !== requestSequence.current") <
      refresh.indexOf("setMessages(history)"),
    "stale history must be rejected before replacing the visible message list",
  );
});

test("stream token callbacks ignore responses from a switched-away project", () => {
  const send = sourceBetween(
    "async function handleSend",
    "function handleComposerKeyDown",
  );

  assert.match(send, /const currentSequence\s*=\s*requestSequence\.current/);
  assert.match(send, /refreshMessages\(\s*currentConversation\s*,\s*currentSequence\s*\)/);
  assert.match(send, /currentSequence\s*!==\s*requestSequence\.current/);
  assert.ok(
    send.indexOf("currentSequence !== requestSequence.current") <
      send.indexOf("setStreamText((previous) => previous + token)"),
    "stale stream tokens must be rejected before appending to the active transcript",
  );
});
