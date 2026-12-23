import React, {useState, useEffect} from 'react';
import {request} from './api.js';
import {StepTimings} from './Timings.jsx';

export function PlanningDetails({planning}) {
  if (!planning?.proposals && !planning?.failure) return null;
  const {proposals = [], enabled_tools = [], failure, issue} = planning;
  return <details open={!!failure}>
    <summary>{failure ? 'Planning failed' : 'Proposed plan'} · {proposals.length} proposed</summary>
    <p>These are model proposals before validation. Only tool calls confirm execution.</p>
    {enabled_tools.length > 0 && <p>Enabled tools: {enabled_tools.join(', ')}</p>}
    {issue && <p>Invalid response structure ({issue}). Raw output withheld.</p>}
    {proposals.map((p,i) => <div key={i}>
      <strong>Step {p.index + 1} · {p.tool}</strong>
      {p.confidence != null && <small> / {Math.round(p.confidence * 100)}% confidence</small>}
      <pre>{JSON.stringify(p.arguments, null, 2)}</pre>
    </div>)}
    {failure && <><strong>{failure.error}</strong> {failure.reason}
      <ul>{failure.fields?.map(({field, type}, i) => <li key={i}>
        <code>{field}</code> — {type}
        {field.endsWith('discover_schemes.terms') && type === 'value_error' &&
          <p>Each keyword must contain 2 to 32 letters (A-Z) or digits. Spaces and punctuation are rejected.</p>}
      </li>)}</ul>
    </>}
  </details>;
}

function Calls({events}) {
  const calls=events.filter(e=>e.stage==='TOOL_CALL');
  if(!calls.length) return <p>No tools invoked.</p>;
  return <>
    <h4>Tool calls in execution order</h4>
    {calls.map(call=>{
      const response=events.find(e=>e.stage==='TOOL_RESPONSE' && e.order===call.order);
      return <details key={call.order} open>
        <summary>#{call.order} {call.tool} / attempt {call.attempt} / {response?.outcome || 'Pending'}
          {response && ' / '+response.elapsed_ms+' ms'}</summary>
        <strong>Parameters</strong>
        <pre>{JSON.stringify(call.parameters,null,2)}</pre>
        <strong>Tool response</strong>
        <div className="reply">{response?.error || response?.response || 'No response recorded'}</div>
        {response?.truncated && <small>Preview limited to 1,000 characters.</small>}
        {response?.sources?.length>0 && <p>Sources: {response.sources.join(', ')}</p>}
      </details>;
    })}
  </>;
}

function Stage({event}) {
  const {stage, ms, hits, steps, ...info} = event;
  return <li>
    <h4>{stage} <small>+{ms} ms</small></h4>
    {steps && <ol>{steps.map((s,i)=><li key={i}>
      <strong>{s.tool}</strong> ({Math.round(s.confidence*100)}% confidence)
      <div>{JSON.stringify(s.arguments)}</div>
    </li>)}</ol>}
    {Object.entries(info).map(([key,value])=><div key={key}>
      <small>{key.replaceAll('_',' ')} </small>
      {value==null ? 'Unavailable' : typeof value==='object' ? JSON.stringify(value) : String(value)}
    </div>)}
    {hits?.map(h=><details key={h.rank}>
      <summary>#{h.rank} {h.source} {h.page ? 'p. '+h.page : ''} / {h.kept?'Selected':'Excluded'}</summary>
      <small>{h.chunk} | Score {h.score ?? '-'} | Rerank {h.rerank ?? '-'}</small>
      <p>{h.excerpt}</p>
    </details>)}
  </li>;
}

export default function TracePanel({token,onExpired,diagnostics=false}) {
  const [rows,setRows] = useState([]);
  const [active,setActive] = useState(null);
  const [events,setEvents] = useState([]);
  const [busy,setBusy] = useState(false);
  const [filter,setFilter] = useState('');
  const [error,setError] = useState('');
  async function load(row) {
    setBusy(true); setError('');
    try {
      const result=await request('/admin/agent/traces'+(row?'/'+row.id:''),{token});
      if(row) setEvents(result);
      else setRows(result);
      setActive(row);
    } catch(e) { if(e.status===401) onExpired(); else setError(e.message); }
    finally {setBusy(false);}
  }
  useEffect(()=>{load(null)},[]);
  const proposed = events.find(e => e.stage === 'Proposed plan');
  const failure = events.find(e => e.stage === 'Planning failed');
  const matches=rows.filter(r=>[r.id,r.question,r.channel,r.status].join(' ').toLowerCase().includes(filter.toLowerCase()));
  return <section className="card agent">
    <div className="section-title"><h3>{diagnostics ? 'Recent answer diagnostics' : 'Retrieval traces'}</h3>
      <button disabled={busy} onClick={()=>load(null)}>{active?'Back to traces':'Refresh'}</button>
    </div>
    {error && <p role="alert">{error}</p>}
    {busy && <p role="status">Loading traces...</p>}
    {active ? <>
      <h4>{active.question}</h4>
      <p>{active.channel} / {active.status} / {active.elapsed.toFixed(2)} s</p>
      <small>Trace ID {active.id}</small>
      <StepTimings timings={events.filter(event => event.stage === 'Processing time')}/>
      <PlanningDetails planning={{...proposed, failure}}/>
      {diagnostics && !proposed && <p>No pre-validation proposal recorded for this request.</p>}
      <Calls events={events}/>
      <h4>Timeline</h4>
      <ol>{events.filter(event => event.stage !== 'Processing time').map((event,i)=><Stage event={event} key={i}/>)}</ol>
      <details><summary>JSON log</summary><pre>{JSON.stringify(events,null,2)}</pre></details>
    </> : <>
      <p>Latest 100 traces from public requests, M3 golden runs and this admin session within eight hours.</p>
      <input aria-label="Filter traces" placeholder="Search by question, trace ID, channel or status"
        value={filter} onChange={e=>setFilter(e.target.value)}/>
      {!busy && !matches.length && <p>No matching traces. Ask a question, then refresh.</p>}
      {matches.map(r=><div key={r.id} className="agentLine">
        <button className="quiet" disabled={busy} onClick={()=>load(r)}>Inspect</button>
        <small>{new Date(r.created*1000).toLocaleString()} / {r.channel} / {r.status} / {r.elapsed.toFixed(2)} s</small>
        <strong>{r.question}</strong>
      </div>)}
    </>}
  </section>;
}
