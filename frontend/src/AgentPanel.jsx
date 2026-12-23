import React, {useEffect, useState} from 'react';
import {request} from './api.js';
import {chatCommand} from './chat.js';
import './agent.css';
import {PlanningDetails} from './TracePanel.jsx';
import {StepTimings} from './Timings.jsx';
import ChatInput from './ChatInput.jsx';

const labels = {
  discover_schemes:'Scheme discovery', calculate_benefit:'Benefit calculator',
  policy:'Retrieve document passages', search_government_web:'Government search', find_nearby_services:'Nearby services'
};
const metrics = {task_success:'Task success', grounded:'Grounded', hallucination:'Hallucination',
  retrieval_hit:'Retrieval hits', tool_success:'Tool success', escalation:'Escalation',
  cost_usd_per_query:'USD / query', p50_seconds:'Median seconds', p95_seconds:'P95 seconds'};
const pretty = (key,n) => n == null ? '—' : key.includes('seconds') ? n.toFixed(3) :
  key.includes('cost') ? n.toFixed(5) : (100*n).toFixed(1)+'%';

export default function AgentPanel({token,onExpired,activeChat}) {
  const [data,setData] = useState(null);
  const [sid,setSid] = useState(()=>crypto.randomUUID());
  const [conversation,setConversation] = useState({context:{},messages:[]});
  const [question,setQuestion] = useState('');
  const [last,setLast] = useState(null);
  const [error,setError] = useState('');
  const [busy,setBusy] = useState(false);
  const [memory,setMemory] = useState(true);
  const [enabled,setEnabled] = useState(null);
  const [report,setReport] = useState(null);
  const [catalogue,setCatalogue] = useState([]);
  const [filter,setFilter] = useState('');
  const [view,setView] = useState('Conversation');
  const call = (path='',method='GET',body)=>request('/admin/agent'+path,{token,method,body});
  async function action(fn){
    setBusy(true); setError('');
    try {await fn()} catch(e){if(e.status===401) onExpired(); else setError(e.message)}
    finally {setBusy(false)}
  }
  async function load(id){
    const next=await call();
    const selected=next.pending?.conversation || id || activeChat.current || next.conversations[0]?.sid || sid;
    const history=await call('/sessions/'+selected);
    activeChat.current=selected;
    setData(next);
    setSid(selected);
    setConversation(history);
  }
  useEffect(()=>{action(()=>load())},[]);
  const active=data?.conversations.find(c=>c.sid===sid);
  useEffect(()=>{
    if(!active || busy) return;
    const timer=setTimeout(()=>{setLast(null);action(()=>load(sid))},Math.max(1000,active.expires*1000-Date.now()+500));
    return ()=>clearTimeout(timer);
  },[active,busy,sid]);
  const pending=data?.pending;
  const tools=enabled ?? data?.tools ?? [];
  async function startChat(clear=false){
    const fresh=crypto.randomUUID();
    if(clear) await call('/sessions/'+sid,'DELETE');
    activeChat.current=fresh;
    setSid(fresh);
    setConversation({context:{},messages:[]});
    setQuestion('');
    setLast(null);
    await load(fresh);
  }
  async function submit(approval){
    const command=!pending && chatCommand(question);
    if(command) return startChat(command==='clear');
    const response=pending ? await call('/review/'+pending.ticket,'POST',{approve:approval})
      : await call('/ask','POST',{question,conversation:sid,memory,enabled:tools});
    setLast({...response,question:pending ? last?.question : question});
    setQuestion('');
    await load(sid);
  }
  const choose=id=>action(async()=>{setLast(null);setQuestion('');await load(id)});
  const recent=memory?conversation.messages:[];
  const showLast=last?.answer && (!memory || recent.at(-1)?.[1]!==last.answer);
  return <div className="agent card">
    <div className="section-title"><h3>Policy agent</h3>
      <button className="quiet" disabled={busy} onClick={()=>action(()=>load(sid))}>Refresh</button></div>
    <nav>{['Conversation','Run metrics','Scheme catalogue'].map(v=>
      <button key={v} className={view===v?'selected':'quiet'} disabled={busy} onClick={()=>action(async()=>{
        setView(v); if(v==='Scheme catalogue') setCatalogue(await call('/catalogue'))
      })}>{v}</button>)}</nav>
    {error && <p role="alert" className="error">{error}</p>}
    {busy && <p role="status">Working…</p>}
    {data && view==='Conversation' && <>
      <div className="agentLine">
        <select aria-label="Conversation" disabled={busy||!!pending} value={sid} onChange={e=>choose(e.target.value)}>
          {!data.conversations.some(c=>c.sid===sid)&&<option value={sid}>New conversation</option>}
          {data.conversations.map(c=><option key={c.sid} value={c.sid}>{c.title?.slice(0,55)} · {c.sid.slice(0,6)}</option>)}
        </select>
        <button className="quiet" disabled={busy||!!pending} onClick={()=>action(()=>startChat())}>+ New chat</button>
        <button className="quiet" disabled={busy||!!pending||(!active&&!last)} onClick={()=>action(async()=>{
          if(window.confirm('Delete this conversation and its context?')){
            await startChat(true)
          }
        })}>Clear history</button>
      </div>
      <details><summary>Tools, planner and memory</summary>
        <fieldset disabled={busy||!!pending}>
          <span>OpenAI selects tools for each request.</span>
          <label><input type="checkbox" checked={memory} onChange={e=>{setMemory(e.target.checked);setLast(null)}}/> Session memory</label>
          {data.tools.map(t=><label key={t}><input type="checkbox" checked={tools.includes(t)}
            onChange={e=>setEnabled(e.target.checked?[...tools,t]:tools.filter(x=>x!==t))}/> {labels[t]}</label>)}
        </fieldset>
        <small>Keys visible to server · {Object.entries(data.providers).map(([k,v])=>k+': '+(v?'present':'missing')).join(' · ')}</small>
        <p>Model planning sends the request and recent context to OpenAI. Policy retrieval may also use a paid model. Use fictional data only.</p>
        <pre>{JSON.stringify(memory?conversation.context:{},null,2)}</pre>
      </details>
      {!recent.length&&!last&&<p>Try “List schemes for urban youth” or “Components of Mission Shakti”.</p>}
      {recent.map(([q,a],i)=><div key={i}><p className="bubble">{q}</p><div className="reply">{a}</div></div>)}
      {showLast && <>{last.question && <p className="bubble">{last.question}</p>}<div className="reply">{last.answer}</div></>}
      {last && <aside><small>{last.planner} · {last.plan.map(t=>labels[t]).join(' → ')} · {last.status}</small>
        <PlanningDetails planning={last.planning}/>
        <StepTimings timings={last.timings}/>
        {last.sources?.length>0&&<details><summary>Sources ({last.sources.length})</summary>{last.sources.map(s=><div key={s}>{s}</div>)}</details>}
        {last.id && <Review key={last.id} busy={busy} save={body=>action(async()=>{
          await call('/runs/'+last.id,'PUT',body);await load(sid);setView('Run metrics')
        })}/>}</aside>}
      {pending ? <div className="gate"><strong>Review {labels[pending.request.tool]}</strong>
        <p>{pending.request.reason} · routing confidence {pending.request.confidence}</p>
        <pre>{JSON.stringify(pending.request.arguments,null,2)}</pre>
        <div className="agentLine"><button disabled={busy} onClick={()=>action(()=>submit(true))}>Approve this step</button>
        <button disabled={busy} className="quiet" onClick={()=>action(()=>submit(false))}>Reject</button></div></div> :
      <form onSubmit={e=>{e.preventDefault();action(()=>submit())}}>
        <ChatInput aria-label="Agent question" placeholder="Ask a question or follow up…" maxLength={1000} disabled={busy}
          value={question} onChange={e=>setQuestion(e.target.value)}/>
        <div className="form-footer"><span>Enter to send · Shift+Enter for a new line. Type "clear history" or "new chat". {memory?'Last 10 turns · 30 min inactivity limit':'Memory off'}</span></div></form>}
    </>}
    {data&&view==='Run metrics'&&<>
      <details><summary>Offline evaluation</summary>
        <p>Run ten local checks for discovery, calculation, approval and security. These are separate from live run metrics.</p>
        <button disabled={busy} onClick={()=>action(async()=>setReport(await call('/evaluate','POST')))}>Run offline checks</button>
        {report&&<><h4>{report.rows.filter(r=>r.passed).length} of {report.rows.length} checks passed</h4>
        {report.rows.map(r=><div key={r.question}><strong>{r.passed?'Pass':'Fail'}</strong> ? {r.question} ? {r.elapsed.toFixed(3)} s</div>)}</>}
      </details>
      <p>Last {data.runs.length} turns this login · {data.runs.filter(r=>r.passed!=null).length} reviewed. Unrated measures and unknown costs show a dash. Approval wait time is excluded.</p>
      <div className="kpi-grid">{Object.entries(metrics).map(([k,label])=>
        <div key={k} className="kpi"><small>{label}</small><strong>{pretty(k,data.metrics[k])}</strong></div>)}</div>
      <div className="scroll"><table><thead><tr>{['Time','Planner','Status','Tools OK','Seconds','Review'].map(x=><th key={x}>{x}</th>)}</tr></thead>
      <tbody>{data.runs.map(r=><tr key={r.id}><td>{new Date(r.created*1000).toLocaleTimeString()}</td>
        <td>{r.planner||'—'}</td><td>{r.status}</td><td>{r.ok}/{r.calls}</td><td>{r.elapsed.toFixed(3)}</td><td>{r.passed==null?'—':r.passed?'Pass':'Fail'}</td></tr>)}</tbody></table></div>
    </>}
    {view==='Scheme catalogue'&&<>
      <div className="agentLine"><input aria-label="Filter schemes" placeholder="Search schemes, levels or tags" value={filter} onChange={e=>setFilter(e.target.value)}/>
      <button disabled={busy} onClick={()=>action(async()=>{
        if(window.confirm('Rebuild the catalogue? By default PDF text will go to OpenAI and API charges may apply. Run only when ingestion is idle.')){
          await call('/catalogue','POST');setCatalogue(await call('/catalogue'))
        }
      })}>Rebuild metadata</button></div>
      <p>{catalogue.length} candidate records · Verify against the cited page before use.</p>
      {catalogue.filter(r=>JSON.stringify(r).toLowerCase().includes(filter.toLowerCase())).map((r,i)=>
        <details key={i}><summary>{r.level} · {r.parent && r.parent+' → '}{r.name}</summary>
          <p>{r.source} · p. {r.page} · {r.tags}</p>{r.evidence}</details>)}
    </>}
  </div>
}

function Review({busy,save}){
  return <details><summary>Review this response</summary><form onSubmit={e=>{
    e.preventDefault();const values=new FormData(e.currentTarget);
    save(Object.fromEntries([...values].map(([k,v])=>[k,v===''?null:v==='yes'])))
  }}>
    {Object.entries({passed:'Task successful',grounded:'Grounded',hallucinated:'Hallucination present',hit:'Expected source retrieved'}).map(([key,label])=>
      <label key={key}>{label} <select name={key} required={key==='passed'}><option value="">Unrated</option><option value="yes">Yes</option><option value="no">No</option></select></label>)}
    <button disabled={busy}>Save review</button></form></details>
}
