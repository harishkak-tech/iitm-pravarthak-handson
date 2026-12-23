import React from 'react';
import './timings.css';

const duration = ms => ms < 1000 ? `${Number(ms.toFixed(2))} ms` : `${(ms / 1000).toFixed(2)} s`;
const label = name => name.replaceAll('_', ' ');

export function StepTimings({ timings, diagnostics, judgeSeconds }) {
  const recorded = timings ?? diagnostics?.timings;
  // Older runs saved only the tool and synthesis totals in seconds.
  const steps = recorded ?? (diagnostics?.execution || [])
    .filter(call => Number.isFinite(call.elapsed))
    .map(call => ({name: call.tool, elapsed_ms: call.elapsed * 1000}));
  if (!steps.length && !Number.isFinite(judgeSeconds)) return null;
  return <details className="timings">
    <summary>Processing time by step</summary>
    <small>Step times include the operations listed underneath. Approval waits are excluded.</small>
    {!recorded && <p>Only previously recorded durations are available for this run.</p>}
    <div className="table-wrap"><table>
      <thead><tr><th>Round</th><th>Step or tool</th><th>Duration</th></tr></thead>
      <tbody>{steps.map((item, i) => <React.Fragment key={i}>
        <tr><td>{item.round ?? '—'}</td>
          <th scope="row">{item.step ? `#${item.step} ` : ''}{label(item.name)}</th>
          <td>{duration(item.elapsed_ms)}</td></tr>
        {item.parts?.map((part, j) => <tr key={j} className="timingPart">
          <td></td><td>{part.name}{part.attempt ? ` · attempt ${part.attempt}` : ''}</td>
          <td>{duration(part.elapsed_ms)}</td></tr>)}
      </React.Fragment>)}</tbody>
      {Number.isFinite(judgeSeconds) && <tfoot><tr><td>—</td><th scope="row">Evaluation judge</th>
        <td>{duration(judgeSeconds * 1000)}</td></tr></tfoot>}
    </table></div>
  </details>;
}

export function RunTimings({ rows }) {
  if (!rows?.length) return null;
  return <section className="timings">
    <h3>Processing time across the run</h3>
    <p>Each call counts separately, including retries. Indented operations are included in their
      parent step. Totals can overlap across concurrent questions. The judge runs separately.</p>
    <div className="table-wrap"><table>
      <thead><tr><th>Step or tool</th><th>Calls</th><th>Mean</th><th>P50</th><th>P95</th><th>Total</th></tr></thead>
      <tbody>{rows.map(row => <tr key={JSON.stringify([row.stage,row.part])} className={row.part ? 'timingPart' : ''}>
        <th scope="row">{label(row.part || row.stage)}</th><td>{row.count}</td>
        <td>{duration(row.mean_ms)}</td><td>{duration(row.p50_ms)}</td>
        <td>{duration(row.p95_ms)}</td><td>{duration(row.total_ms)}</td>
      </tr>)}</tbody>
    </table></div>
  </section>;
}
