import React, { useEffect, useState } from 'react';
import { createRoot } from 'react-dom/client';
import Markdown from 'react-markdown';
import { request, publicAnswer, downloadFailureReport, streamChat } from './api.js';
import './chatProgress.css';
import './styles.css';
import { goldenPreset, goldenSets } from './goldenSets.js';
import { retrievalSummary } from './runHistory.js';
import './runHistory.css';
import {appendTurn, chatCommand, readChat, recentContext, saveChat} from './chat.js';
import MetadataReview from './MetadataReview.jsx';
import TracePanel, {PlanningDetails} from './TracePanel.jsx';
import ExtractionTest from './ExtractionTest.jsx';
import AgentPanel from './AgentPanel.jsx';
import { RunTimings, StepTimings } from './Timings.jsx';

const Json = ({ value }) => <pre>{JSON.stringify(value, null, 2)}</pre>;

const progressLabels = new Map([
  ['starting', 'Sending your question…'],
  ['planning', 'Planning the search…'],
  ['searching', 'Searching policy documents…'],
  ['retrying', 'Retrying the search…'],
  ['assessing', 'Checking whether the sources cover your question…'],
  ['replanning', 'Planning a follow-up search for missing details…'],
  ['generating', 'Preparing your answer and citations…'],
]);

function progressLabel({ stage, passages }) {
  if (stage === 'assessing' && Number.isInteger(passages) && passages > 0) {
    return `Checking ${passages} ${passages === 1 ? 'passage' : 'passages'} for supporting evidence…`;
  }
  return progressLabels.get(stage) || 'Working on your question…';
}

function App() {
  const [token, setToken] = useState(null);
  const [login, setLogin] = useState(false);
  const [question, setQuestion] = useState('');
  const [answer, setAnswer] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [chat, setChat] = useState(() => readChat());
  const [sending, setSending] = useState('');
  const [progress, setProgress] = useState({ stage: 'starting' });
  const log = React.useRef(null);
  function resetChat() {
    const empty = {turns: [], expires: 0};
    saveChat(empty);
    setChat(empty);
    setAnswer(null); setQuestion(''); setError('');
  }
  useEffect(() => {
    saveChat(chat);
    if (!chat.expires || busy) return;
    const timer = setTimeout(resetChat, Math.max(0, chat.expires - Date.now()));
    return () => clearTimeout(timer);
  }, [chat, busy]);
  useEffect(() => {
    if (log.current) log.current.scrollTop = log.current.scrollHeight;
  }, [chat, sending, progress, login]);
  async function ask(event) {
    event.preventDefault();
    if (!question.trim() || busy) return;
    const text = question.trim();
    if (chatCommand(text)) return resetChat();
    const turns = chat.expires > Date.now() ? chat.turns : [];
    setBusy(true); setError(''); setAnswer(null); setProgress({ stage: 'starting' }); setSending(text); setQuestion('');
    try {
      const data = await streamChat({ question: text, history: recentContext(turns) }, setProgress, AbortSignal.timeout(180000));
      setAnswer(data);
      setChat(appendTurn(turns, text, publicAnswer(data)));
    } catch (err) { setQuestion(text); setError(err.name === 'TimeoutError' ? 'The assistant timed out. Please try again.' : err.message); }
    finally { setSending(''); setBusy(false); }
  }
  async function logout() {
    try { await request('/admin/logout', { token, method: 'POST' }); }
    catch { /* Local sign-out also works when the server is unavailable. */ }
    setToken(null);
  }
  return <>
    <header><a className="brand" href="/">Knowledge Assistant<span>PUBLIC POLICY KNOWLEDGE BASE</span></a>
      <button className="quiet" onClick={() => token ? logout() : setLogin(!login)}>{token ? 'Sign out' : login ? 'Back to assistant' : 'Admin login'}</button></header>
    <main>
      {login && !token && <Login onSuccess={value => { setToken(value); setLogin(false); }} />}
      {!login && <><section className="intro"><p className="eyebrow">YOUR KNOWLEDGE, WITH CLARITY</p><h1>What would you like<br />to understand?</h1><p>Explore public policies and services through answers grounded in our document collection.</p></section>
        <section className="card publicChat">
          <div className="section-title"><h2>Policy chat</h2>
            <button className="quiet" disabled={busy || !chat.turns.length} onClick={resetChat}>New chat</button>
          </div>
          <div ref={log} className="dialogue" role="log" aria-label="Conversation history">
            {chat.turns.map(({question, answer}, index) => <article key={index}>
              <p className="userTurn">{question}</p>
              <div className="assistantTurn"><p className="eyebrow">ASSISTANT</p><Markdown>{answer}</Markdown></div>
            </article>)}
            {sending && <><p className="userTurn">{sending}</p>
              <p className="chatProgress" role="status" aria-atomic="true">
                {progressLabel(progress)}
              </p></>}
          </div>
          {error && <p className="error" role="alert">{error}</p>}
          <form onSubmit={ask}>
            <label htmlFor="question">{chat.turns.length ? 'Ask a follow-up' : 'Ask a question'}</label>
            <textarea id="question" placeholder={chat.turns.length ? 'What documents do I need?' : 'Who is eligible for PM-KISAN?'}
              disabled={busy} value={question} onChange={e => setQuestion(e.target.value)} required maxLength={10000} />
            <div className="form-footer"><span>Type "clear history" to start over. This tab keeps 10 turns for 30 minutes of inactivity.
              OpenAI plans searches for each turn and uses recent history for follow-ups. Admin diagnostics retain queries for up to 8 hours. Avoid private details.</span>
              <button disabled={busy || !question.trim()}>{busy ? 'Working…' : 'Send'}</button></div>
          </form>
        </section></>}
      {token && <Admin token={token} answer={answer} onExpired={() => { setToken(null); setLogin(true); }} />}
    </main><footer>Knowledge Assistant · Built around your document collection</footer>
  </>;
}

function Login({ onSuccess }) {
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  async function submit(event) {
    event.preventDefault(); setBusy(true); setError('');
    const form = new FormData(event.currentTarget);
    try { const data = await request('/admin/login', { method: 'POST', body: Object.fromEntries(form) }); onSuccess(data.token); }
    catch (err) { setError(err.message); }
    finally { setBusy(false); }
  }
  return <section className="card login"><h1>Admin login</h1><p>Manage settings and inspect saved evaluations.</p><form onSubmit={submit}>
    <label htmlFor="username">Username</label><input id="username" name="username" autoComplete="username" defaultValue="admin" required />
    <label htmlFor="password">Password</label><input id="password" name="password" type="password" autoComplete="current-password" required />
    {error && <p className="error" role="alert">{error}</p>}<button disabled={busy}>{busy ? 'Signing in…' : 'Sign in'}</button>
  </form></section>;
}

function Admin({ token, answer, onExpired }) {
  const activeChat = React.useRef(null);
  const [tab, setTab] = useState('Settings and runs');
  const [record, setRecord] = useState(null);
  const [draft, setDraft] = useState(null);
  const [history, setHistory] = useState({ golden_runs: [], runs: [] });
  const [jobs, setJobs] = useState([]);
  const [message, setMessage] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  function handleError(err) { if (err.status === 401) onExpired(); else setError(err.message); }
  const call = (path, options) => request(`/admin${path}`, { token, ...options });
  async function refresh(reload = false) {
    setError('');
    try {
      const [settings, saved, currentJobs] = await Promise.all([call('/settings'), call('/history'), call('/jobs')]);
      setHistory(saved); setJobs(currentJobs);
      if (reload) { setRecord(settings); setDraft(settings.settings); }
    } catch (err) { handleError(err); }
  }
  useEffect(() => {
    let active = true;
    refresh(true);
    const timer = setInterval(async () => {
      try {
        const [current, saved] = await Promise.all([call('/jobs'), call('/history')]);
        if (active) { setJobs(current); setHistory(saved); }
      } catch (err) { if (active) handleError(err); }
    }, 5000);
    return () => { active = false; clearInterval(timer); };
  }, [token]);
  async function save(launch) {
    setBusy(true); setError(''); setMessage('');
    try {
      const saved = await call('/settings', { method: 'PUT', body: { settings: draft, expected_revision: record.revision } });
      setRecord(saved); setDraft(saved.settings); setMessage('Settings saved.');
      if (launch) { await call('/jobs', { method: 'POST', body: { expected_revision: saved.revision } }); setMessage('Settings saved. Evaluation launched.'); }
      await refresh();
    } catch (err) { handleError(err); }
    finally { setBusy(false); }
  }
  async function rejudge(run) {
    const model = record.settings.evaluation.judge_model;
    if (!window.confirm(`Replace the scores and judge explanations for all ${run.summary.total} questions in Run ${run.id}? This cannot be undone. Saved judge settings (${model}) will apply. Live judging incurs API charges. Answers and evidence stay unchanged.`)) return;
    setBusy(true); setError(''); setMessage('');
    try {
      await call(`/runs/${run.id}/rejudge`, { method: 'POST', body: { expected_revision: record.revision } });
      await refresh();
    } catch (err) { handleError(err); }
    finally { setBusy(false); }
  }
  const activeJob = jobs.some(job => ['queued', 'running'].includes(job.status));
  return <section className="admin"><div className="section-title"><div><p className="eyebrow">ADMINISTRATION</p><h2>Workspace</h2></div><button className="quiet" onClick={() => refresh()}>Refresh results</button></div>
    <nav aria-label="Admin sections">{['Settings and runs', 'Agent chat', 'Extraction test', 'Metadata review', 'Retrieval traces', 'Golden evaluations', 'Pipeline runs', 'Answer diagnostics'].map(name => <button key={name} aria-pressed={tab === name} className={tab === name ? 'selected' : 'quiet'} onClick={() => setTab(name)}>{name}</button>)}</nav>
    {tab === 'Metadata review' && <MetadataReview token={token} onExpired={onExpired} />}
    {tab === 'Retrieval traces' && <TracePanel token={token} onExpired={onExpired} />}
    {tab === 'Extraction test' && <ExtractionTest token={token} onExpired={onExpired} />}
    {tab === 'Agent chat' && <AgentPanel activeChat={activeChat} token={token} onExpired={onExpired} />}
    {error && <p role="alert" className="error">{error}</p>}{message && <p role="status" className="success">{message}</p>}
    {tab === 'Settings and runs' && <div className="card"><h3>Saved application settings</h3>{record ? <>
      <p>Revision {record.revision} · Updated by {record.updated_by}. New questions use saved settings.</p>
      <button className="quiet" disabled={busy} onClick={() => refresh(true)}>Reload saved settings</button>
      <form onSubmit={event => { event.preventDefault(); save(event.nativeEvent.submitter.value === 'launch'); }}>
      <p>Edit planning, evidence assessment and HyDE under Agent. Edit the shared answer prompt under RAG → Generation. Restore default changes the draft until you save settings.</p>
      <SettingsEditor key={record.revision} value={draft} onChange={setDraft} schema={record.schema} definitions={record.schema.$defs} />
      <p>Changes to corpus, chunking, embeddings or collection require re-ingestion before evaluation.</p>
      <div className="actions"><button disabled={busy} value="save">Save settings</button><button disabled={busy || activeJob} value="launch">Save and run golden set</button></div>
      </form>
      <RecurringFailures key={record.revision} runs={history.golden_runs} revision={record.revision}
        call={call} onError={handleError} refresh={refresh}
        dirty={JSON.stringify(draft) !== JSON.stringify(record.settings)} blocked={busy || activeJob} />
    </> : <p>Loading settings…</p>}
      <h3>Evaluation jobs</h3>{!jobs.length && <p>No evaluations launched yet.</p>}{jobs.map(job => <details key={job.id} open={job === jobs[0]}><summary>{job.status} · {job.id.slice(0, 8)} · revision {job.settings_revision}</summary>
        <p>{job.completed_questions} / {job.total_questions} questions · Run {job.run_id || 'pending'}</p>{job.total_questions > 0 && <progress value={job.completed_questions} max={job.total_questions} />}{job.error && <p className="error">{job.error}</p>}<Json value={job} /></details>)}
    </div>}
    {tab === 'Golden evaluations' && <RunBrowser runs={history.golden_runs} golden token={token} onError={handleError}
      rejudge={rejudge} blocked={busy || activeJob || !record} jobs={jobs}
      dirty={record && JSON.stringify(draft) !== JSON.stringify(record.settings)} />}
    {tab === 'Pipeline runs' && <RunBrowser runs={history.runs} golden={false} token={token} onError={handleError} />}
    {tab === 'Answer diagnostics' && <>
      <TracePanel token={token} onExpired={onExpired} diagnostics />
      {answer && <details className="card"><summary>Latest public answer in this tab</summary>
        <Markdown>{answer.content}</Markdown><h4>Sources, retrieved chunks, evidence and citations</h4>
        <Json value={answer} /></details>}
    </>}
  </section>;
}

function GoldenSetPicker({ id, value, onChange }) {
  const preset = goldenPreset(value);
  const [custom, setCustom] = useState(preset ? '' : value);
  const [editing, setEditing] = useState(!preset);
  return <div className="field">
    <label htmlFor={id}>Golden set version</label>
    <select id={id} value={editing ? 'custom' : preset.path} onChange={event => {
      const next = event.target.value;
      setEditing(next === 'custom');
      onChange(next === 'custom' ? custom : next);
    }}>
      {goldenSets.map(item => <option key={item.path} value={item.path}>{item.label}</option>)}
      <option value="custom">Custom JSONL path</option>
    </select>
    {editing && <label>Golden set path<input required pattern=".*\S.*" value={value} onChange={event => {
      setCustom(event.target.value);
      onChange(event.target.value);
    }} /></label>}
    <small>V2 changes nine expected answers. For comparable scores, use the same version across runs.</small>
  </div>;
}

const promptFields = {
  'settings.agent.planner_system_prompt': ['Planner system prompt', 'Selects tools and plans the first searches. Enabled tool descriptions are appended automatically.'],
  'settings.agent.assessment_system_prompt': ['Evidence assessment system prompt', 'Checks passage coverage and chooses whether to retrieve more evidence, answer or abstain.'],
  'settings.agent.hyde_system_prompt': ['HyDE system prompt', 'The agent can request a draft only during replanning, when hypothetical retrieval is enabled. The draft is never evidence.'],
  'settings.rag.generation.system_prompt': ['Generation system prompt', 'Controls final answers and citations for both standard RAG and the agent.'],
  'settings.golden.judge_system_prompt': ['Judge system prompt', 'The live judge scores accuracy, groundedness and format from 1 to 4. The offline judge ignores these prompts.'],
  'settings.golden.judge_citation_rubric': ['Judge citation rubric', 'Appended only when Evaluation → Citation grounding is enabled.'],
};

function SettingsEditor({ value, onChange, path = 'settings', schema, definitions }) {
  return <div className="settings">{Object.entries(value).map(([key, current]) => {
    const id = `${path}.${key}`;
    const label = key.replaceAll('_', ' ');
    const update = next => onChange({ ...value, [key]: next });
    if (id === 'settings.golden.mode') return <div className="field" key={key}>
      <label htmlFor={id}>Evaluation mode</label>
      <select id={id} value={current} onChange={e=>update(e.target.value)}>
        <option value="standard">M2 - Standard RAG</option>
        <option value="agentic">M3 - LangGraph agent</option>
      </select>
      <small>Each M3 question starts a fresh graph and can make multiple paid calls. Approval requests are denied during evaluation.</small>
    </div>;
    if (id === 'settings.golden.golden_path') return <GoldenSetPicker key={key} id={id} value={current} onChange={update} />;
    let field = schema?.properties?.[key] || {};
    if (field.$ref) field = definitions[field.$ref.split('/').at(-1)];
    if (promptFields[id]) {
      const [title, hint] = promptFields[id];
      const citation = key === 'judge_citation_rubric';
      return <div className="field" key={key}>
        <label htmlFor={id}>{title}</label>
        <small>{hint}</small>
        <textarea id={id} rows={citation ? 6 : 12} required value={current} onChange={e => update(e.target.value)} />
        <button type="button" disabled={current === field.default} onClick={() => update(field.default)}>Restore default</button>
      </div>;
    }
    const nullable = field.anyOf?.some(option => option.type === 'null');
    const base = nullable ? field.anyOf.find(option => option.type !== 'null') : field;
    if (current && typeof current === 'object' && !Array.isArray(current) && field.properties) return <details key={key}><summary>{label}</summary><SettingsEditor value={current} onChange={update} path={id} schema={field} definitions={definitions} /></details>;
    return <div className="field" key={key}><label htmlFor={id}>{label}</label>
      {base.enum ? <select id={id} value={current} onChange={e => update(e.target.value)}>{base.enum.map(option => <option key={option}>{option}</option>)}</select>
        : nullable && base.type === 'boolean' ? <select id={id} value={String(current)} onChange={e => update(JSON.parse(e.target.value))}><option value="null">Use environment default</option><option value="false">Live</option><option value="true">Offline</option></select>
        : typeof current === 'boolean' ? <input id={id} type="checkbox" checked={current} onChange={e => update(e.target.checked)} />
        : ['integer', 'number'].includes(base.type) ? <input id={id} type="number" required={!nullable} step={base.type === 'integer' ? 1 : 'any'} value={current ?? ''} placeholder={nullable ? 'Use default / no limit' : ''} onChange={e => update(e.target.value === '' ? null : Number(e.target.value))} />
        : typeof current === 'object' ? <JsonField id={id} value={current} onChange={update} />
        : <textarea id={id} rows={2} value={current} onChange={e => update(e.target.value)} />}</div>;
  })}</div>;
}

function JsonField({ id, value, onChange }) {
  const [text, setText] = useState(JSON.stringify(value, null, 2));
  const [error, setError] = useState('');
  return <><textarea id={id} value={text} onChange={e => {
    setText(e.target.value);
    try { const parsed = JSON.parse(e.target.value); onChange(parsed); setError(''); e.target.setCustomValidity(''); }
    catch { setError('Enter valid JSON before saving.'); e.target.setCustomValidity('Enter valid JSON before saving.'); }
  }} />{error && <p role="alert" className="error">{error}</p>}</>;
}

function SavedRunDetails({ run }) {
  const kpis = run.summary?.kpis || {};
  const number = (value, suffix = '', digits = 2) => Number.isFinite(value) ? `${value.toFixed(digits)}${suffix}` : 'Not recorded';
  const rates = [ ['Task success', 'task_success'], ['Citation validity', 'citation_validity'],
    ['Correct abstention', 'correct_abstention'], ['False abstention', 'false_abstention'],
    ['Grounded responses', 'grounded_response'], ['Hallucination', 'hallucination'] ];
  if (kpis.execution_failure) rates.push(['Execution failures', 'execution_failure']);
  if (kpis.unanswered) rates.push(['Unanswered answerable questions', 'unanswered']);
  const flatten = (value, prefix = '') => Object.entries(value || {}).flatMap(([key, item]) => {
    const name = prefix ? `${prefix}.${key}` : key;
    return item && typeof item === 'object' && !Array.isArray(item) && Object.keys(item).length
      ? flatten(item, name) : [[name, JSON.stringify(item)]];
  });
  return <section aria-label="Saved run details"><h3>Evaluation KPIs · Run {run.id}</h3>
    <div className="kpi-grid">{rates.map(([label, key]) => <div className="kpi" key={key}><span>{label}</span>
      <strong>{number(kpis[key]?.rate == null ? null : kpis[key].rate * 100, '%', 1)}</strong>
      {kpis[key] && <small>{kpis[key].numerator} / {kpis[key].denominator}</small>}</div>)}
      <div className="kpi"><span>Response latency</span><strong>p50 {number(kpis.latency_p50_seconds, ' s')}</strong><small>p95 {number(kpis.latency_p95_seconds, ' s')}</small></div>
      <div className="kpi"><span>{run.settings?.golden?.mode === 'agentic' ? 'Mean agent cost' : 'Mean generation cost'}</span><strong>{Number.isFinite(kpis.mean_generation_cost_usd) ? `$${kpis.mean_generation_cost_usd.toFixed(6)}` : 'Not recorded'}</strong><small>{kpis.incomplete_cost_rows ? 'Incomplete pricing for ' + kpis.incomplete_cost_rows + ' questions' : 'USD per question'}</small></div>
    </div><p>Latency measure: {kpis.latency_measure || 'Not recorded'}. Missing metrics were not recorded for this run.</p>
    <RunTimings rows={kpis.processing_times} />
    <h3>Settings used · Run {run.id}</h3><p>Saved snapshot from this evaluation.</p>
    <p>Golden set: {run.golden_path} · Corpus: {run.corpus_dir} · Question limit: {run.entry_limit ?? 'All'}</p>
    <div className="table-wrap"><table><thead><tr><th>Setting</th><th>Value</th></tr></thead><tbody>
      {flatten({ settings: run.settings, judge: run.judge_settings }).map(([key, value]) => <tr key={key}><td>{key}</td><td>
        {(key === 'judge.rubric' || promptFields[key])
          ? <details><summary>View saved prompt</summary><pre>{JSON.parse(value)}</pre></details> : value}
      </td></tr>)}
    </tbody></table></div>
    {run.summary?.rag_metrics?.mode && <details><summary>RAGAS metrics · {run.summary.rag_metrics.mode}</summary><Json value={run.summary.rag_metrics} /></details>}
  </section>;
}

function FailureExport({ runId, token, onError }) {
  const [url, setUrl] = useState('');
  const [error, setError] = useState('');
  const [exporting, setExporting] = useState(false);
  const filename = `golden_run_${runId}_failures.md`;
  useEffect(() => {
    if (url) return () => URL.revokeObjectURL(url);
  }, [url]);
  const link = React.useRef(null);
  useEffect(() => { if (url) link.current?.click(); }, [url]);
  async function prepare() {
    setError('');
    setExporting(true);
    try {
      const blob = await downloadFailureReport(runId, token);
      setUrl(URL.createObjectURL(blob));
    } catch (err) {
      setError(err.message);
      if (err.status === 401) onError(err);
    } finally { setExporting(false); }
  }
  return <div className="actions">
    <button type="button" disabled={exporting} onClick={prepare}>
      {exporting ? 'Preparing report...' : 'Export failed cases'}
    </button>
    {url && <a ref={link} href={url} download={filename}>Download {filename}</a>}
    {error && <span role="alert">{error}</span>}
  </div>;
}

function subsetLabel(run) {
  const match = run.golden_path?.match(/recurring-([0-9-]+)\.jsonl$/);
  return match ? ` · Subset from runs ${match[1].split('-').join(', ')}` : '';
}

function RecurringFailures({ runs, revision, call, onError, refresh, dirty, blocked }) {
  const [ids, setIds] = useState([]);
  const [preview, setPreview] = useState(null);
  const [pending, setPending] = useState(false);
  const [notice, setNotice] = useState('');
  async function submit(launch) {
    setPending(true);
    setNotice('');
    try {
      const body = { run_ids: ids, expected_revision: revision };
      if (launch) body.fingerprint = preview.fingerprint;
      const result = await call(launch ? '/jobs/recurring' : '/jobs/recurring/preview', { method: 'POST', body });
      if (launch) {
        setNotice(`Started a separate evaluation of ${preview.count} questions. Track it under Evaluation jobs.`);
        setPreview(null);
        await refresh();
      } else setPreview(result);
    } catch (err) {
      setPreview(null);
      if (err.status === 401) onError(err);
      else setNotice(err.message);
    } finally { setPending(false); }
  }
  return <details>
    <summary>Rerun recurring failures</summary>
    <p>Choose at least two runs. Only questions that failed in every selected run and still match the saved question and answer key will run.</p>
    {dirty && <p>Save your settings before selecting runs.</p>}
    <div className="settings" style={{maxHeight: 230, overflow: 'auto'}}>
      {runs.map(run => <label key={run.id}>
        <input type="checkbox" checked={ids.includes(run.id)} disabled={dirty || pending || (ids.length >= 20 && !ids.includes(run.id))}
          onChange={e => {
            setIds(e.target.checked ? [...ids, run.id] : ids.filter(id => id !== run.id));
            setPreview(null); setNotice('');
          }} /> Run {run.id}{subsetLabel(run)} · {run.summary?.total ?? '?'} questions · {run.model}
      </label>)}
    </div>
    <div className="actions">
      <button type="button" className="quiet" disabled={dirty || pending || ids.length < 2} onClick={() => submit(false)}>Preview questions ({ids.length} runs)</button>
      {preview?.count > 0 && <button type="button" disabled={dirty || pending || blocked} onClick={() => submit(true)}>Run {preview.count} recurring failures</button>}
    </div>
    {preview && <p role="status">{preview.matched} matching failures. {preview.count} selected after applying the saved question limit. {preview.excluded} removed or changed in the saved golden set.</p>}
    {preview?.count > 0 && <details><summary>Selected questions</summary><ol>{preview.questions.map(q => <li key={q.id}>{q.id} · {q.question}</li>)}</ol></details>}
    <p role="status">{pending ? 'Working…' : notice}</p>
  </details>;
}

function RunHistory({ runs, golden }) {
  return <div className="table-wrap"><table className="run-history" aria-label="Run history">
    <thead><tr>
      <th>Run</th><th>Started</th><th>Model</th><th>Pass rate</th>
      {golden && <><th>Retrieval</th><th>Top K</th><th>RRF K</th><th>Reranking</th>
        <th>Query rewrite</th><th>Hypothetical retrieval</th><th>Context budget</th></>}
    </tr></thead>
    <tbody>{runs.map(run => {
      const r = retrievalSummary(run);
      const rate = run.summary?.pass_rate;
      return <tr key={run.id}>
        <th scope="row">{run.id}{golden && subsetLabel(run) && <small title={subsetLabel(run)}>Subset</small>}</th>
        <td><time dateTime={run.started_at} title={run.started_at}>{run.started_at?.slice(0, 10)}<br />{run.started_at?.slice(11, 19)}</time></td>
        <td>{run.model}{golden && <small>{run.settings?.golden?.mode ?? "Mode unrecorded"}</small>}</td>
        <td>{rate == null ? '—' : `${(rate * 100).toFixed(1)}%`}
          {run.summary?.total != null && <small>{run.summary.total} cases</small>}</td>
        {golden && <>
          <td>{r.strategy}</td><td>{r.topK}</td><td>{r.rrfK}</td>
          <td title={run.settings?.rag?.retrieval?.rerank_model}>{r.rerank}</td>
          <td>{r.rewrite}</td><td>{r.hypothetical}</td><td>{r.budget}</td>
        </>}
      </tr>;
    })}</tbody>
  </table></div>;
}

function RunBrowser({ runs, golden, token, onError, jobs, rejudge, blocked, dirty }) {
  const [selected, setSelected] = useState('');
  const [rows, setRows] = useState([]);
  const [search, setSearch] = useState('');
  const [status, setStatus] = useState('All');
  const [loading, setLoading] = useState(false);
  const runId = selected || (runs[0]?.id ? String(runs[0].id) : '');
  const run = runs.find(item => String(item.id) === runId);
  const stamp = run?.judge_settings?.rejudged_at;
  const job = jobs?.find(item => String(item.run_id) === runId);
  useEffect(() => {
    if (!runId) return;
    const controller = new AbortController();
    setRows([]); setLoading(true);
    request(`/admin/runs/${runId}?golden=${golden}`, { token, signal: controller.signal }).then(setRows).catch(err => { if (err.name !== 'AbortError') onError(err); }).finally(() => { if (!controller.signal.aborted) setLoading(false); });
    return () => controller.abort();
  }, [runId, golden, token, stamp]);
  if (!runs.length) return <div className="card"><p>No saved runs yet. Completed evaluations appear here automatically.</p></div>;
  const filtered = rows.filter(row => JSON.stringify(row).toLowerCase().includes(search.toLowerCase()) && (!golden || status === 'All' || Boolean(row.pass_fail) === (status === 'Passed')));
  return <div className="card"><h3>Run history</h3>
    <RunHistory runs={runs} golden={golden} />
    <label htmlFor={`run-${golden}`}>Inspect run</label><select id={`run-${golden}`} value={runId} onChange={e => setSelected(e.target.value)}>{runs.map(item => <option key={item.id} value={item.id}>Run {item.id} {golden && (item.settings?.golden?.mode ?? "mode unrecorded")} · {item.model} · {item.started_at}</option>)}</select>
    {golden && run && subsetLabel(run) && <p>Recurring failures{subsetLabel(run)}. Scores cover this subset only.</p>}
    {golden && run && <React.Fragment key={`${runId}-${stamp || 'original'}`}>
      <button type="button" disabled={blocked || dirty} onClick={() => rejudge(run)}>Re-evaluate with Judge</button>
      <p>Uses saved judge settings and replaces scores for this run. {dirty && 'Save your settings first.'}</p>
      {job && ['queued', 'running'].includes(job.status) && <p role="status">Re-evaluation {job.status} - {job.completed_questions} / {job.total_questions} questions. Existing scores remain until completion.</p>}
      {job?.status === 'failed' && <p role="alert" className="error">{job.error}</p>}
      {stamp && <p role="status">Last re-evaluated {new Date(stamp).toLocaleString()} - {run.judge_settings.use_fake ? 'Offline judge' : run.judge_settings.model}</p>}
      <SavedRunDetails run={run} />
      <FailureExport runId={runId} token={token} onError={onError} />
    </React.Fragment>}
    <details><summary>Full saved run JSON</summary><Json value={run} /></details>
    <label htmlFor={`search-${golden}`}>Search questions, answers or judge reasoning</label><input id={`search-${golden}`} value={search} onChange={e => setSearch(e.target.value)} />
    {golden && <><label htmlFor="result-status">Result status</label><select id="result-status" value={status} onChange={e => setStatus(e.target.value)}>{['All', 'Failed', 'Passed'].map(item => <option key={item}>{item}</option>)}</select></>}
    <p aria-live="polite">{loading ? 'Loading results…' : `Showing ${filtered.length} of ${rows.length} results`}</p>{filtered.map((row, index) => <details key={row.id ?? index}><summary>{golden ? (row.pass_fail ? 'Passed · ' : 'Failed · ') : ''}{row.question || row.text || row.id}</summary><Markdown>{row.answer_text || row.content || ''}</Markdown><StepTimings diagnostics={row.agent_diagnostics} judgeSeconds={row.judge_seconds}/><PlanningDetails planning={row.agent_diagnostics?.planning}/><details><summary>Full result JSON</summary><Json value={row} /></details></details>)}
  </div>;
}

createRoot(document.getElementById('root')).render(<App />);
