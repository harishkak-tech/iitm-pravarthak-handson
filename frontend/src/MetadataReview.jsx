import React, {useEffect, useState} from 'react';
import {request} from './api.js';
import './metadataReview.css';

const label = entry => entry.proposal?.name && typeof entry.proposal.name==='string'
  ? entry.proposal.name : 'Unnamed proposal';
const string = value => typeof value==='string' ? value : '';
const list = value => Array.isArray(value) ? value.filter(v=>typeof v==='string').join(', ') : '';
const split = value => value.split(',').map(v=>v.trim()).filter(Boolean);

function editable(item) {
  return {name:string(item?.name),level:['primary','component','reference'].includes(item?.level)?item.level:'',
    umbrella:string(item?.umbrella),parent:string(item?.parent),evidence:string(item?.evidence),
    aliases:list(item?.aliases),tags:list(item?.tags)};
}

export default function MetadataReview({token,onExpired}) {
  const [queue,setQueue]=useState([]);
  const [rebuild,setRebuild]=useState(null);
  const [selected,setSelected]=useState(null);
  const [preview,setPreview]=useState(null);
  const [draft,setDraft]=useState({});
  const [suggestions,setSuggestions]=useState(null);
  const [note,setNote]=useState('');
  const [filter,setFilter]=useState('');
  const [history,setHistory]=useState(null);
  const [offset,setOffset]=useState(0);
  const [busy,setBusy]=useState(false);
  const [error,setError]=useState('');
  const [message,setMessage]=useState('');
  const call=(path='',body)=>request('/admin/agent/metadata-review'+path,
    {token,method:body?'POST':'GET',body});

  async function act(work) {
    setBusy(true);setError('');setMessage('');
    try {await work();}
    catch(e) {if(e.status===401) onExpired(); else setError(e.message);}
    finally {setBusy(false);}
  }
  async function refresh() {
    const data=await call('?include_refresh=true');
    setQueue(Array.isArray(data) ? data : data.pending);
    setRebuild(data.refresh ?? null);
    setHistory(null);setSelected(null);setPreview(null);setSuggestions(null);
  }
  useEffect(()=>{act(refresh);},[]);
  const showHistory=start=>act(async()=>{
    const entries=await call('/history?offset='+start);
    setOffset(start);setHistory(entries);
  });
  const open=(entry,page)=>act(async()=>{
    const info=await call('/'+entry.id+(page?'?page='+page:''));
    if(!page) {
      setSelected(entry);setDraft(editable(entry.proposal));setNote('');
    }
    setPreview(info);setSuggestions(null);
  });
  const field=key=>({value:draft[key],onChange:e=>setDraft({...draft,[key]:e.target.value})});
  function decide(action) {
    const approve=action==='approve';
    if(!window.confirm(approve?'Publish this correction and apply it on future builds of this PDF?':
        'Reject this proposal? The same proposal will stay rejected on future builds of this PDF.')) return;
    act(async()=>{
      const primary=draft.level==='primary';
      const item=approve?{...draft,page:preview.page,aliases:split(draft.aliases),tags:split(draft.tags),
        umbrella:primary?null:draft.umbrella,parent:primary?null:parents.some(r=>r.name===draft.parent)?draft.parent:draft.umbrella}:null;
      await call('/'+selected.id+'/decision',{action,item,note});
      setSelected(null);setPreview(null);
      await refresh();
      setMessage(approve?'Correction published.':'Proposal rejected.');
    });
  }
  const visible=queue.filter(r=>[label(r),r.source,r.reason].join(' ').toLowerCase().includes(filter.toLowerCase()));
  const groups=new Map();
  for(const r of visible){
    const p=r.proposal;
    const key=JSON.stringify([r.source,r.reason,p?.name?.toLowerCase?.() || r.id,p?.level,p?.umbrella,p?.parent]);
    if(!groups.has(key)) groups.set(key,[]);
    groups.get(key).push(r);
  }
  const rowButton=r=><button key={r.id} className="quiet" disabled={busy} onClick={()=>open(r)}>
    <strong>{label(r)}</strong><span>{r.reason}</span><small>{r.source} / {r.page?'p. '+r.page:'Page unknown'}</small>
  </button>;
  const roots=preview?.schemes.filter(s=>s.level==='primary')||[];
  const parents=preview?.schemes.filter(s=>s.umbrella===draft.umbrella)||[];
  return <section className="card agent metadataReview">
    <div className="section-title"><h3>Metadata review</h3>
      <button className="quiet" disabled={busy} onClick={()=>act(refresh)}>Refresh</button>
    </div>
    <nav>
      <button className={history?'quiet':'selected'} disabled={busy} onClick={()=>act(refresh)}>Pending ({queue.length})</button>
      <button className={history?'selected':'quiet'} disabled={busy} onClick={()=>showHistory(0)}>Decision history</button>
    </nav>
    {busy && <p role="status">Loading...</p>}
    {error && <p role="alert" className="error">{error}</p>}
    {message && <p role="status" className="success">{message}</p>}
    {history ? <>
      {!history.length && <p>No decisions on this page.</p>}
      {history.map(r=><details key={r.id}>
        <summary>{r.action==='approve'?'Approved':'Rejected'} / {r.source} / {new Date(r.created*1000).toLocaleString()}</summary>
        <p>Reason: {r.reason}</p>
        <p>Reviewer: {r.reviewer} | {r.note || 'No note'}</p>
        <small>PDF SHA-256: {r.digest}</small>
        <pre>{JSON.stringify({original:r.original,correction:r.correction},null,2)}</pre>
      </details>)}
      <div className="agentLine">
        <button disabled={busy||!offset} onClick={()=>showHistory(offset-50)}>Previous</button>
        <button disabled={busy||history.length<50} onClick={()=>showHistory(offset+50)}>Next</button>
      </div>
    </> : !selected ? <>
      {rebuild && <p>Last successful rebuild on {new Date(rebuild.published*1000).toLocaleString()}.
        {' '}{rebuild.cleared} cleared, {rebuild.recurring} flagged again, {rebuild.added} new.</p>}
      <p>Each successful rebuild replaces this queue. Review the source evidence before publishing.</p>
      <input aria-label="Filter proposals" placeholder="Filter by name, document or reason" value={filter} onChange={e=>setFilter(e.target.value)}/>
      {!busy&&!error&&!visible.length && <p>{queue.length?'No matching proposals.':'No pending proposals.'}</p>}
      <small>{visible.length} proposals in {groups.size} groups. Each decision applies to one proposal.</small>
      <div className="reviewQueue">{Array.from(groups,([key,rows])=>rows.length===1
        ? rowButton(rows[0])
        : <details key={key}><summary>{label(rows[0])} ({rows.length}) · {rows[0].reason} · {rows[0].source}</summary>
            {rows.map(rowButton)}
          </details>)}</div>
    </> : <>
      <div className="agentLine"><button className="quiet" disabled={busy} onClick={()=>setSelected(null)}>Back to queue</button>
        <strong>{selected.reason}</strong></div>
      <details><summary>Original proposal</summary><pre>{JSON.stringify(selected.proposal,null,2)}</pre></details>
      <div className="reviewColumns">
        <section>
          <h4>{preview.source}</h4>
          <label>Indexed page
            <select disabled={busy} value={preview.page} onChange={e=>open(selected,e.target.value)}>
              {preview.pages.map(p=><option key={p}>{p}</option>)}
            </select>
          </label>
          <div className="reviewText" tabIndex={0}>{preview.body}</div>
          <button className="quiet" disabled={busy} onClick={()=>{
            if(window.confirm('Send this page and proposal to OpenAI for new suggestions? API charges may apply.'))
              act(async()=>{setSuggestions(await call('/'+selected.id+'/reextract?page='+preview.page,{}));});
          }}>Re-extract this page</button>
          {suggestions && <p>{suggestions.length?'Select a suggestion to replace the draft.':'No source-backed suggestions returned.'}</p>}
          {suggestions?.map((s,i)=><button key={i} className="quiet" disabled={busy} onClick={()=>setDraft(editable(s))}>{s.name} / {s.level}</button>)}
        </section>
        <form onSubmit={e=>{e.preventDefault();decide('approve');}}>
          <fieldset disabled={busy}>
            <legend>Corrected metadata</legend>
            <label>Scheme name<input required minLength={2} maxLength={160} {...field('name')}/></label>
            <label>Classification<select required value={draft.level} onChange={e=>setDraft({...draft,level:e.target.value,parent:'',umbrella:''})}>
              <option value="">Choose a level</option><option value="primary">Primary</option>
              <option value="component">Component</option><option value="reference">Reference</option>
            </select></label>
            {draft.level && draft.level!=='primary' && <>
              <label>Umbrella<select required value={roots.some(r=>r.name===draft.umbrella)?draft.umbrella:''} onChange={e=>setDraft({...draft,umbrella:e.target.value,parent:''})}>
                <option value="">Choose a primary scheme</option>{roots.map(r=><option key={r.name}>{r.name}</option>)}
              </select></label>
              <label>Immediate parent<select {...field('parent')} value={parents.some(r=>r.name===draft.parent)?draft.parent:''}>
                <option value="">Use umbrella</option>{parents.map(r=><option key={r.name}>{r.name}</option>)}
              </select></label>
              {!roots.length && <p>Approve a primary scheme for this document first.</p>}
            </>}
            <label>Evidence from page {preview.page} (exact text, including the name)
              <textarea required maxLength={500} {...field('evidence')}/></label>
            <label>Aliases in evidence (comma-separated)<input {...field('aliases')}/></label>
            <label>Tags (comma-separated)<input {...field('tags')}/></label>
            <label>Decision note<textarea maxLength={1000} value={note} onChange={e=>setNote(e.target.value)}/></label>
            <div className="agentLine"><button>Approve and publish</button>
              <button type="button" className="quiet" onClick={()=>decide('reject')}>Reject</button></div>
          </fieldset>
        </form>
      </div>
    </>}
  </section>;
}
