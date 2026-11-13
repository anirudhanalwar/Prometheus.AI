// Streams the backend's real commentary-engine pipeline (Agent 1 -> Agent 2
// -> sanitize -> filter -> Agent 3, see engines/commentary-engine) over SSE.
// Uses fetch + a ReadableStream reader rather than EventSource, since
// EventSource can't send a POST body.

const API_BASE = import.meta.env.VITE_API_BASE || "http://127.0.0.1:8000";

function parseSseChunk(chunk) {
  // One SSE record: "event: <name>\ndata: <json>\n\n" (possibly split across
  // reader reads — callers accumulate a buffer and only call this once a
  // full "\n\n"-terminated record has arrived).
  const lines = chunk.split("\n");
  let event = "message";
  let data = "";
  for (const line of lines) {
    if (line.startsWith("event:")) event = line.slice(6).trim();
    else if (line.startsWith("data:")) data += line.slice(5).trim();
  }
  return { event, data: data ? JSON.parse(data) : null };
}

// Streams one Gentheus generation request. `onBall` is called once per
// delivery as soon as the backend resolves it (used to drive the rabbit
// race's live progress + agent-conversation feed). Resolves with
// { balls1, balls2 } once the stream completes.
export async function streamGentheusGeneration(payload, { onBall, onInningsDone } = {}) {
  const res = await fetch(`${API_BASE}/api/gentheus/stream`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });

  if (!res.ok || !res.body) {
    throw new Error(`Gentheus stream request failed (${res.status})`);
  }

  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  const balls1 = [];
  const balls2 = [];
  let streamError = null;

  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });

    let sepIdx;
    while ((sepIdx = buffer.indexOf("\n\n")) !== -1) {
      const record = buffer.slice(0, sepIdx);
      buffer = buffer.slice(sepIdx + 2);
      if (!record.trim()) continue;

      const { event, data } = parseSseChunk(record);
      if (event === "ball") {
        const ball = {
          ball_index: data.ball_index,
          over_number: data.over_number,
          ball_in_over: data.ball_in_over,
          batsman_name: data.batsman_name,
          batsman_slot: data.batsman_slot,
          bowler_name: data.bowler_name,
          bowler_slot: data.bowler_slot,
          runs: data.runs,
          is_wicket: data.is_wicket,
          dismissal_type: data.dismissal_type,
          commentary_text: data.commentary_text,
          stages: data.stages,
          flags: data.flags,
        };
        (data.innings === 1 ? balls1 : balls2).push(ball);
        onBall?.(data);
      } else if (event === "innings_done") {
        onInningsDone?.(data.innings);
      } else if (event === "error") {
        streamError = new Error(data?.detail || "Gentheus generation failed");
      }
    }
  }

  if (streamError) throw streamError;
  return { balls1, balls2 };
}
