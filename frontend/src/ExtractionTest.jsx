import React, {useState} from 'react';
import {request} from './api.js';

function Matches({title, rows, empty}) {
  return <section>
    <h4>{title} ({rows[0]?.total ?? 0})</h4>
    {!rows.length && <p>{empty}</p>}
    {rows.length < rows[0]?.total && <p>Showing the first {rows.length} matches.</p>}
    {rows.map((r,i) => <details key={i} open={i===0}>
      <summary>{r.name && r.level+' / '+r.name+' - '}{r.source} / p. {r.page}</summary>
      {r.name && <p>Umbrella: {r.umbrella} | Parent: {r.parent || 'None'} | Method: {r.method}
        {r.review_required ? ' | Needs review' : ''}</p>}
      <p>{r.excerpt ?? r.evidence}</p>
    </details>)}
  </section>;
}

function Passages({title, rows}) {
  return <>
    <h4>{title} ({rows.length})</h4>
    {rows.map((r,i) => <details key={i} open={i===0}>
      <summary>#{i+1} {r.source || r.chunk_id}
        {(r.page ?? r.metadata?.page) && ' / p. '+(r.page ?? r.metadata.page)}
        {typeof r.score==='number' && ' / score '+r.score.toFixed(4)}</summary>
      <small>{r.chunk_id}</small>
      <div className="reply">{r.text || r.content || JSON.stringify(r)}</div>
    </details>)}
  </>;
}

export default function ExtractionTest({token,onExpired}) {
  const [scheme,setScheme] = useState('');
  const [query,setQuery] = useState('');
  const [local,setLocal] = useState(null);
  const [result,setResult] = useState(null);
  const [busy,setBusy] = useState('');
  const [error,setError] = useState('');
  async function run(event,live) {
    event.preventDefault();
    if(busy) return;
    setError('');
    setBusy(live?'retrieval':'catalogue');
    if(live) setResult(null);
    else setLocal(null);
    try {
      const data = await request('/admin/agent/extraction'+(live?'/retrieve':''), {
        token,method:'POST',body:live?{query:query.trim()}:{scheme:scheme.trim()}
      });
      if(live) setResult(data);
      else {
        setLocal(data);
        setQuery('What benefits does '+data.scheme+' provide and who is eligible?');
        setResult(null);
      }
    } catch(e) {
      if(e.status===401) onExpired();
      else setError(e.message);
    } finally {setBusy('');}
  }
  return <section className="card agent">
    <h3>Individual extraction test</h3>
    <p>Check one scheme at a time. These tests leave chat history, settings and evaluation scores unchanged.</p>
    <form onSubmit={e=>run(e,false)}>
      <label htmlFor="scheme-test">Scheme name or abbreviation</label>
      <div className="agentLine">
        <input id="scheme-test" placeholder="PM Vishwakarma" value={scheme} maxLength={160} disabled={!!busy}
          onChange={e=>{setScheme(e.target.value);setLocal(null);setResult(null);setQuery('');setError('');}}/>
        <button disabled={!!busy||!scheme.trim()}>Check catalogue</button>
      </div>
      <small>Local SQLite search. Try both the full name and the abbreviation. A mention alone cannot establish eligibility.</small>
    </form>
    {local && <>
      <Matches title="Extracted scheme records" rows={local.records} empty="No matching name, umbrella or parent in the extracted metadata."/>
      <Matches title="PDF pages containing this phrase" rows={local.pages} empty="No literal match in indexed page text. Try a different spelling."/>
    </>}
    <form onSubmit={e=>run(e,true)}>
      <label htmlFor="retrieval-test">Standalone policy question</label>
      <textarea id="retrieval-test" value={query} disabled={!!busy} maxLength={1000}
        placeholder="Who is eligible for PM Vishwakarma?" onChange={e=>{setQuery(e.target.value);setResult(null);setError('');}}/>
      <div className="form-footer"><span>Uncached policy retrieval and generation. API charges may apply.</span>
        <button disabled={!!busy||query.trim().length<2}>Test retrieval</button></div>
    </form>
    {busy && <p role="status">Checking {busy}...</p>}
    {error && <p role="alert" className="error">{error}</p>}
    {result && <section>
      <h4>{result.abstained || !result.sources.length ? 'Insufficient cited evidence' : 'Policy answer'}</h4>
      <small>{result.reason} | {result.rag_seconds.toFixed(2)} s | Estimated USD {result.cost_usd.toFixed(5)}</small>
      <div className="reply">{result.content}</div>
      <p>Sources: {result.sources.join(', ') || 'None'}</p>
      <Passages title="Retrieved passages" rows={result.retrieved}/>
      <Passages title="Answer evidence" rows={result.evidence}/>
      <details><summary>Citation validation</summary><pre>{JSON.stringify(result.citation_validation,null,2)}</pre></details>
    </section>}
  </section>;
}
