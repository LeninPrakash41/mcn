// ── Agents panel: runs, traces, health metrics, and human gates waiting for a decision ──
// Every loop(), graph_run() and agent_eval() your code runs shows up here. A graph that reaches
// a {human: "..."} node waits; approve or reject it here and the run carries on.

let _agentsOpenRun = null
let _agentsData = null

async function refreshAgents(opts = {}) {
  const box = document.getElementById('agents-body')
  const d = await (await apiFetch('/api/agents')).json().catch(() => ({}))
  _agentsBadge(d.success ? d.waiting.length : 0)
  if (!box || (opts.quiet && !box.offsetParent)) { _agentsData = d; return }
  if (!d.success) { box.innerHTML = '<div class="pane-empty">Couldn\'t load agent runs.</div>'; return }
  _agentsData = d
  if (d.hosted) { box.innerHTML = `<div class="pane-empty">${escapeHtml(d.note)}</div>`; return }
  box.innerHTML = _agentsWaiting(d.waiting) + _agentsMetrics(d.metrics) + await _agentsRuns(d.runs)
}

function _agentsBadge(n) {
  const b = document.getElementById('agents-badge')
  if (!b) return
  b.hidden = !n
  b.textContent = n
  b.title = n ? `${n} step${n === 1 ? '' : 's'} waiting for your approval` : ''
}

function _agentsWaiting(waiting) {
  if (!waiting.length) return ''
  return `<div class="pane-label">Waiting for you</div>` + waiting.map(w => `
    <div class="ag-gate">
      <div class="ag-gate-head"><span>${escapeHtml(w.graph)} · ${escapeHtml(w.node)}</span><span>${escapeHtml(w.run_id)}</span></div>
      <div class="ag-gate-msg">${escapeHtml(w.message)}</div>
      ${w.data != null ? `<pre>${escapeHtml(typeof w.data === 'string' ? w.data : JSON.stringify(w.data, null, 2))}</pre>` : ''}
      <div class="cx-actions">
        <button class="btn btn-primary btn-sm" onclick="decideAgentGate('${w.run_id}', true)">Approve</button>
        <button class="btn btn-sm" onclick="decideAgentGate('${w.run_id}', false)">Reject</button>
        <span class="cx-result" id="ag-result-${w.run_id}"></span>
      </div>
    </div>`).join('')
}

function _agentsMetrics(m) {
  if (!m || !m.runs) return ''
  const pct = v => v == null ? '–' : Math.round(v * 100) + '%'
  const tiles = [
    [pct(m.success_rate), 'succeeded'],
    [m.avg_attempts ?? '–', 'attempts per loop'],
    [m.avg_ms == null ? '–' : m.avg_ms + ' ms', 'average time'],
    [`${m.tool_errors}/${m.tool_calls}`, 'tool errors'],
    [m.guardrail_blocks, 'guardrail blocks'],
    [m.fallbacks, 'model fallbacks'],
  ]
  return `<div class="pane-label">Health · last ${m.runs} runs</div><div class="ag-metrics">`
    + tiles.map(([v, l]) => `<div class="ag-metric"><b>${escapeHtml(String(v))}</b><span>${l}</span></div>`).join('')
    + '</div>'
}

function _agentsStatusClass(s) {
  return ['ok', 'done', 'validated'].includes(s) ? 'good'
    : ['waiting', 'needs_approval', 'running'].includes(s) ? 'wait' : 'bad'
}

async function _agentsRuns(runs) {
  if (!runs.length) return '<div class="pane-empty">No agent runs yet. Run code that calls loop(), graph_run() or agent_eval() and each run appears here with every step it took.</div>'
  let trace = ''
  if (_agentsOpenRun) {
    const d = await (await apiFetch('/api/agents/runs/' + _agentsOpenRun)).json().catch(() => ({}))
    trace = d.success ? _agentsTrace(d.run) : '<div class="cx-note">That run is gone from the log.</div>'
  }
  return '<div class="pane-label">Runs</div><div class="ag-runs">' + runs.map(r => {
    const detail = r.kind === 'graph' && r.path ? r.path.join(' → ')
      : r.kind === 'loop' && r.attempts ? `${r.attempts} attempt${r.attempts === 1 ? '' : 's'}`
      : r.kind === 'eval' && r.total ? `${r.passed}/${r.total} passed` : ''
    const open = r.id === _agentsOpenRun
    return `<button class="ag-run ${open ? 'open' : ''}" onclick="toggleAgentRun('${r.id}')" title="${escapeHtml(detail)}">
        <span class="ag-kind">${escapeHtml(r.kind)}</span>
        <span class="ag-name">${escapeHtml(r.name)}${detail ? ` <span class="cx-note">· ${escapeHtml(detail)}</span>` : ''}</span>
        <span class="ag-ms">${r.ms != null ? r.ms + ' ms' : ''}</span>
        <span class="ag-status ${_agentsStatusClass(r.status)}">${escapeHtml(r.status.replace('_', ' '))}</span>
      </button>${open ? trace : ''}`
  }).join('') + '</div>'
}

function _agentsTrace(run) {
  const spans = run.spans || []
  if (!spans.length) return '<div class="ag-trace cx-note">No steps recorded.</div>'
  return '<div class="ag-trace">' + spans.map(s => {
    let d = s.error || s.reason || s.decision || s.output || s.reply || ''
    if (s.type === 'plan' && s.steps) d = s.steps.join('; ')
    if (s.by) d += ` (by ${s.by})`
    return `<div class="ag-span" title="${escapeHtml(String(d))}"><span>${Number(s.at).toFixed(3)}s</span>
      <span class="${s.ok ? 'ok' : 'no'}">${s.ok ? '✓' : '✗'}</span>
      <span>${escapeHtml(s.type)}</span><span class="d">${escapeHtml(s.name)}  ${escapeHtml(String(d))}</span></div>`
  }).join('') + (run.error ? `<pre>${escapeHtml(run.error)}</pre>` : '') + '</div>'
}

function toggleAgentRun(id) {
  _agentsOpenRun = _agentsOpenRun === id ? null : id
  refreshAgents()
}

async function decideAgentGate(runId, approve) {
  const el = document.getElementById('ag-result-' + runId)
  if (el) { el.textContent = approve ? 'Approving…' : 'Rejecting…'; el.className = 'cx-result' }
  const r = await apiFetch('/api/agents/waiting/' + runId, {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ approve })
  })
  const d = await r.json().catch(() => ({}))
  if (!d.success) {
    if (el) { el.textContent = d.error || 'That didn\'t work'; el.className = 'cx-result bad' }
    return
  }
  showToast(d.status === 'waiting' ? 'Done. The run is waiting at its next gate'
    : `${approve ? 'Approved' : 'Rejected'}. The run ${d.status === 'done' ? 'finished' : 'ended: ' + d.status}`,
    d.status === 'failed' ? 'error' : 'success')
  _agentsOpenRun = runId
  await refreshAgents()
}
