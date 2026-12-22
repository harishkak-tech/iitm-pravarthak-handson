async function fetchResponse(path, { token, method = 'GET', body, signal } = {}) {
  const response = await fetch(`/api${path}`, {
    method, signal,
    headers: {
      ...(body !== undefined ? { 'Content-Type': 'application/json' } : {}),
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
    },
    body: body !== undefined ? JSON.stringify(body) : undefined,
  });
  if (!response.ok) {
    const data = await response.json().catch(() => ({}));
    const error = new Error(typeof data.detail === 'string' ? data.detail : `Request failed (${response.status}). Please try again.`);
    error.status = response.status;
    throw error;
  }
  return response;
}

export async function request(path, options = {}) {
  const response = await fetchResponse(path, options);
  return options.asBlob ? response.blob() : response.json();
}

export async function streamChat(body, onStatus, signal) {
  const response = await fetchResponse('/chat/stream', { method: 'POST', body, signal });
  const incomplete = 'The assistant returned an incomplete response. Please try again.';
  if (!response.body) throw new Error(incomplete);
  const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
  let pending = '';
  try {
    while (true) {
      const { value, done } = await reader.read();
      const lines = (pending + (value || '')).split('\n');
      pending = done ? '' : lines.pop();
      for (const line of lines) {
        if (!line.trim()) continue;
        let event;
        try { event = JSON.parse(line); } catch { throw new Error(incomplete); }
        if (event?.type === 'status') onStatus(event);
        else if (event?.type === 'error') throw new Error(event.message || incomplete);
        else if (event?.type === 'final' && typeof event.answer?.content === 'string') return event.answer;
        else throw new Error(incomplete);
      }
      if (done) throw new Error(incomplete);
    }
  } finally {
    await reader.cancel().catch(() => {});
  }
}

export async function downloadFailureReport(runId, token) {
  const blob = await request(`/admin/runs/${runId}/failures/report`, { token, asBlob: true });
  if (!blob.size || !/^text\/markdown(?:;|$)/i.test(blob.type)) {
    throw new Error('Expected a Markdown report. Check the API deployment and sign in again.');
  }
  return blob;
}

export function publicAnswer(answer) {
  const known = new Set((answer.sources || []).map(String));
  for (const id of answer.citation_validation?.cited_ids || []) known.add(String(id));
  for (const hit of [...(answer.retrieved || []), ...(answer.evidence || [])]) {
    if (hit.chunk_id) known.add(String(hit.chunk_id));
    if (hit.source) known.add(String(hit.source));
  }
  return answer.content.replace(/[ \t]*\[([^\[\]\n]+)\](?!\()/g, (full, marker) => {
    const value = marker.replace(/^sources:\s*/i, '').trim();
    return known.has(value) || value.split(/[,;]/).every(part => known.has(part.trim())) ? '' : full;
  }).trim();
}
