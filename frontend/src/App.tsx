import { useCallback, useEffect, useRef, useState } from 'react'
import { api, downloadExport, subscribe, Config, Summary, Project, Manual } from './api'
import Review from './Review'
import Icon from './Icons'

declare global { interface Window { gts?: { platform: string; pickFiles: () => Promise<string[]>; pickFolder: () => Promise<string | null>; revealFile: (p: string) => void
  win: { minimize: () => void; toggleMaximize: () => void; close: () => void; isMaximized: () => Promise<boolean>; onState: (cb: (m: boolean) => void) => () => void } } } }

const STATUS: Record<string, string> = { new: 'Not started', queued: 'Queued', running: 'Running', done: 'Done', error: 'Error' }

export default function App() {
  const [cfg, setCfg] = useState<Config | null>(null)
  const [list, setList] = useState<Summary[]>([])
  const [cur, setCur] = useState<string | null>(null)
  const [proj, setProj] = useState<Project | null>(null)
  const [refreshKey, setRefreshKey] = useState(0)
  const [modal, setModal] = useState<null | 'add' | 'export' | 'pair' | 'models'>(null)
  const [err, setErr] = useState('')
  const [ts, setTs] = useState(localStorage.getItem('ts') || 'HH:MM:SS:mmm')
  const [layout, setLayout] = useState(localStorage.getItem('layout') || 'start_end')
  const [sel, setSel] = useState<Set<string>>(new Set())
  const [theme, setTheme] = useState<string>(localStorage.getItem('theme') || 'auto')
  useEffect(() => {
    const mq = window.matchMedia('(prefers-color-scheme: dark)')
    const apply = () => { document.documentElement.dataset.theme = theme === 'auto' ? (mq.matches ? 'dark' : 'light') : theme }
    apply(); localStorage.setItem('theme', theme); mq.addEventListener('change', apply); return () => mq.removeEventListener('change', apply)
  }, [theme])
  const effTheme = theme === 'auto' ? (window.matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light') : theme
  const curRef = useRef<string | null>(null); curRef.current = cur
  useEffect(() => { localStorage.setItem('ts', ts); localStorage.setItem('layout', layout) }, [ts, layout])

  const reloadList = useCallback(() => api.projects().then(setList).catch(e => setErr(String(e))), [])
  const reloadCfg = useCallback(() => api.config().then(setCfg).catch(e => setErr(String(e))), [])
  useEffect(() => { reloadCfg(); reloadList() }, [])
  useEffect(() => subscribe(ev => {
    setList(l => l.map(p => p.id === ev.id ? { ...p, status: ev.status, progress: { fraction: ev.fraction, message: ev.message }, error: ev.status === 'error' ? ev.message : undefined } : p))
    if (ev.status === 'done' || ev.status === 'error') { reloadList(); if (curRef.current === ev.id) setRefreshKey(k => k + 1) }
  }), [])
  // poll model downloads
  const downloading = cfg?.models.some(m => m.download?.state === 'downloading')
  useEffect(() => { if (!downloading) return; const t = setInterval(reloadCfg, 1000); return () => clearInterval(t) }, [downloading])

  const needModel = cfg && !cfg.models.some(m => m.installed)
  const curSummary = list.find(p => p.id === cur)

  return <div className="app">
    <TitleBar theme={theme} setTheme={setTheme} device={cfg?.device} clip={curSummary?.name} />
    <div className="body">
    <aside>
      <div className="side-actions">
        <button className="primary" onClick={() => setModal('add')}><Icon n="plus" />Add audio</button>
        <button onClick={() => setModal('pair')}><Icon n="link" />Pair transcripts</button>
        <button onClick={() => setModal('models')}><Icon n="box" />Models</button>
      </div>
      <div className="queue">
        {list.map(p => <div key={p.id} className={'q ' + (p.id === cur ? 'on ' : '') + p.status} style={{ animationDelay: `${Math.min(list.indexOf(p), 10) * 40}ms` }} onClick={() => setCur(p.id)}>
          <input type="checkbox" checked={sel.has(p.id)} onClick={e => e.stopPropagation()} onChange={e => setSel(s => { const n = new Set(s); e.target.checked ? n.add(p.id) : n.delete(p.id); return n })} />
          <div className="qbody">
            <div className="qname" title={p.audio_path}>{p.name}</div>
            <div className="qsub"><span className="dot" />{STATUS[p.status] ?? p.status}{p.status === 'done' ? ` · ${p.segment_count} seg${p.uncertain_count ? ` · ${p.uncertain_count} uncertain` : ''}` : ''}{p.status === 'running' || p.status === 'queued' ? ` · ${p.progress?.message ?? ''}` : ''}</div>
            {(p.status === 'running' || p.status === 'queued') && <div className="bar"><i style={{ width: Math.round((p.progress?.fraction ?? 0) * 100) + '%' }} /></div>}
            {p.status === 'error' && <div className="qerr" title={p.error}>{p.error}</div>}
          </div>
        </div>)}
        {!list.length && <div className="hint2">No clips yet.<br />Click “Add audio” to begin.</div>}
      </div>
      <div className="side-foot">
        <button disabled={!sel.size} onClick={() => setModal('export')}><Icon n="download" />Export {sel.size || ''} selected…</button>
        <button disabled={!sel.size} onClick={() => { [...sel].forEach(id => api.run(id)); reloadList() }}><Icon n="refresh" />Re-run selected</button>
      </div>
    </aside>
    <main>
      {err && <div className="banner err" onClick={() => setErr('')}>{err}</div>}
      {needModel && <ModelBanner cfg={cfg!} reload={reloadCfg} />}
      {cur && curSummary ? <>
        <ProjectBar key={cur + refreshKey} p={curSummary} proj={proj} cfg={cfg} ts={ts} setTs={setTs} layout={layout} setLayout={setLayout}
          onChange={() => { reloadList(); setRefreshKey(k => k + 1) }} onExport={() => { setSel(new Set([cur])); setModal('export') }}
          onDelete={() => { api.del(cur).then(() => { setCur(null); reloadList() }) }} />
        <Review id={cur} tsFormat={ts} layout={layout} theme={effTheme} live={curSummary ? { status: curSummary.status, error: curSummary.error, progress: curSummary.progress } : undefined} onProject={setProj} refreshKey={refreshKey} />
      </> : <div className="empty big"><div className="hero">{Array.from({ length: 23 }, (_, i) => <i key={i} style={{ height: 16 + (i * 29) % 52, animationDelay: `${-i * 0.09}s` }} />)}</div>
        <div style={{ fontSize: 20, fontWeight: 700, color: 'var(--ink)', marginBottom: 6 }}>Turn audio into timed transcripts</div>
        Select a clip on the left to review it,<br />or <a href="#" onClick={e => { e.preventDefault(); setModal('add') }} style={{ color: 'var(--acc)' }}>add audio files</a> to get started.</div>}
    </main>
    </div>
    {modal === 'add' && cfg && <AddDialog cfg={cfg} onClose={() => setModal(null)} onAdded={r => { setModal(null); reloadList(); if (r[0]) setCur(r[0].id) }} />}
    {modal === 'export' && cfg && <ExportDialog cfg={cfg} ids={[...sel]} list={list} ts={ts} layout={layout} onClose={() => setModal(null)} />}
    {modal === 'pair' && <PairDialog list={list} onClose={() => { setModal(null); reloadList() }} />}
    {modal === 'models' && cfg && <ModelsDialog cfg={cfg} reload={reloadCfg} onClose={() => setModal(null)} />}
  </div>
}

function TitleBar({ theme, setTheme, device, clip }: { theme: string; setTheme: (f: (t: string) => string) => void; device?: string; clip?: string }) {
  const g = window.gts, mac = g?.platform === 'darwin'
  const [max, setMax] = useState(false)
  useEffect(() => { if (!g) return; g.win.isMaximized().then(setMax); return g.win.onState(setMax) }, [])
  return <header className={'titlebar' + (mac ? ' mac' : '') + (g ? ' electron' : '')} onDoubleClick={() => g?.win.toggleMaximize()}>
    <div className="tb-left">
      <div className="logo"><svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="#fff" strokeWidth="3" strokeLinecap="round"><path d="M4 10v4M9 6v12M14 9v6M19 11v2" /></svg></div>
      <span className="tb-title">GTS Transcriber<span className="tb-sub">Private · runs on this computer</span></span>
    </div>
    <div className="tb-center">{clip ? <b>{clip}</b> : ''}</div>
    <div className="tb-right">
      <span className="pill"><Icon n="cpu" s={11} /> {device === 'cuda' ? 'GPU' : 'CPU'}</span>
      <button className="tb-btn" title={`Theme: ${theme} — click to change`} onClick={() => setTheme(t => t === 'auto' ? 'dark' : t === 'dark' ? 'light' : 'auto')}><Icon n={theme === 'dark' ? 'moon' : theme === 'light' ? 'sun' : 'auto'} /></button>
      {g && !mac && <div className="wc">
        <button title="Minimize" onClick={() => g.win.minimize()}><Icon n="minimize" s={14} /></button>
        <button title={max ? 'Restore' : 'Maximize'} onClick={() => g.win.toggleMaximize()}><Icon n={max ? 'restore' : 'maximize'} s={13} /></button>
        <button className="close" title="Close" onClick={() => g.win.close()}><Icon n="x" s={14} /></button>
      </div>}
    </div>
  </header>
}

function ModelBanner({ cfg, reload }: { cfg: Config; reload: () => void }) {
  const dl = cfg.models.find(m => m.download?.state === 'downloading')
  const [pick, setPick] = useState('small')
  return <div className="banner">
    <b>First-time setup:</b> a speech model must be downloaded once (about {cfg.models.find(m => m.name === pick)?.approx_mb} MB). After that the app works fully offline.
    {dl ? <ProgressBar done={dl.download!.done} total={dl.download!.total} label={`Downloading ${dl.name}`} /> : <>
      <select value={pick} onChange={e => setPick(e.target.value)}>{cfg.models.map(m => <option key={m.name} value={m.name}>{m.label}</option>)}</select>
      <button className="primary" onClick={() => api.downloadModel(pick).then(reload)}><Icon n="download" />Download</button></>}
    {cfg.models.find(m => m.download?.state === 'error') && <div className="qerr">Download failed: {cfg.models.find(m => m.download?.state === 'error')!.download!.error}</div>}
  </div>
}
function ProgressBar({ done, total, label }: { done: number; total: number; label: string }) {
  const pct = Math.min(100, Math.round(done / Math.max(1, total) * 100))
  return <div className="dl"><div className="bar big"><i style={{ width: pct + '%' }} /></div><small>{label} — {(done / 1e6).toFixed(0)} / {(total / 1e6).toFixed(0)} MB ({pct}%)</small></div>
}

function ModelsDialog({ cfg, reload, onClose }: { cfg: Config; reload: () => void; onClose: () => void }) {
  return <Modal title="Speech models" onClose={onClose}>
    <p>Models are stored on this computer. Larger = more accurate but slower. Use “Small” on slow computers.</p>
    {cfg.models.map(m => <div key={m.name} className="row">
      <div style={{ flex: 1 }}><b>{m.name}</b> — {m.label}<br /><small>~{m.approx_mb} MB</small></div>
      {m.installed ? <span className="ok">Installed ✓</span> : m.download?.state === 'downloading' ? <ProgressBar done={m.download.done} total={m.download.total} label="Downloading" /> :
        <button onClick={() => api.downloadModel(m.name).then(reload)}>Download</button>}
    </div>)}
  </Modal>
}

function AddDialog({ cfg, onClose, onAdded }: { cfg: Config; onClose: () => void; onAdded: (r: Summary[]) => void }) {
  const installed = cfg.models.filter(m => m.installed)
  const [language, setLanguage] = useState('auto'), [clip_type, setType] = useState('auto')
  const [model, setModel] = useState(cfg.best_fit ?? installed[installed.length - 1]?.name ?? 'small')
  const sel = cfg.models.find(m => m.name === model), tight = !!sel && sel.ram_mb > cfg.memory.available_mb
  const [busy, setBusy] = useState(false), [err, setErr] = useState('')
  const opts = { language, clip_type, model }
  const go = async (fn: () => Promise<Summary[]>) => { setBusy(true); setErr(''); try { onAdded(await fn()) } catch (e: any) { setErr(e.message); setBusy(false) } }
  return <Modal title="Add audio" onClose={onClose}>
    <div className="grid2">
      <label>Language<select value={language} onChange={e => setLanguage(e.target.value)}><option value="auto">Auto-detect</option>{cfg.languages.map(l => <option key={l.code} value={l.code}>{l.name}</option>)}</select></label>
      <label>Clip type<select value={clip_type} onChange={e => setType(e.target.value)}><option value="auto">Auto-detect</option><option value="word_list">Word list</option><option value="passage">Passage</option></select></label>
      <label>Model<select value={model} onChange={e => setModel(e.target.value)}>{cfg.models.map(m => <option key={m.name} value={m.name} disabled={!m.installed}>{m.label}{m.installed ? '' : ' — not downloaded'}</option>)}</select></label>
    </div>
    <p><small>Free memory now: {(cfg.memory.available_mb / 1000).toFixed(1)} GB · {sel?.name} needs about {((sel?.ram_mb ?? 0) / 1000).toFixed(1)} GB</small></p>
    {tight && <div className="banner err">Not enough free memory for “{model}” right now — it would be refused (or crash). Close other apps, or pick a smaller model{cfg.best_fit ? ` such as “${cfg.best_fit}”` : ''}.</div>}
    <p><small>Language is per clip — don’t trust document headings. You can change language, type and model later and re-run.</small></p>
    {window.gts ? <div className="row">
      <button className="primary" disabled={busy || !installed.length} onClick={() => go(async () => { const f = await window.gts!.pickFiles(); return f.length ? api.addPaths(f, opts) : [] })}>Choose audio files…</button>
      <button disabled={busy || !installed.length} onClick={() => go(async () => { const f = await window.gts!.pickFolder(); return f ? api.addPaths([f], opts) : [] })}>Choose a folder…</button>
    </div> : <div className="row">
      <label className="filebtn primary">Choose audio files…<input type="file" multiple accept="audio/*,.wav,.mp3,.m4a" hidden onChange={e => e.target.files?.length && go(() => api.upload([...e.target.files!], opts))} /></label>
      <label className="filebtn">Choose a folder…<input type="file" hidden {...({ webkitdirectory: '' } as any)} onChange={e => e.target.files?.length && go(() => api.upload([...e.target.files!].filter(f => /\.(wav|mp3|m4a|flac|ogg|aac)$/i.test(f.name)), opts))} /></label>
    </div>}
    {!installed.length && <div className="banner err">Download a model first (Models button).</div>}
    {busy && <p>Adding…</p>}{err && <div className="banner err">{err}</div>}
  </Modal>
}

function ProjectBar({ p, proj, cfg, ts, setTs, layout, setLayout, onChange, onExport, onDelete }: any) {
  const [busy, setBusy] = useState(false)
  const upd = async (body: any, rerun: boolean) => {
    if (rerun && p.segment_count && !confirm('Re-running replaces the current transcript, including your edits. Continue?')) return
    await api.save(p.id, body); if (rerun) await api.run(p.id); onChange()
  }
  const gl = useRef<HTMLInputElement>(null)
  return <div className="projbar">
    <label>Language<select value={p.language} onChange={e => upd({ language: e.target.value }, true)}><option value="auto">Auto{p.detected_language ? ` (${p.detected_language})` : ''}</option>{cfg?.languages.map((l: any) => <option key={l.code} value={l.code}>{l.name}</option>)}</select></label>
    <label>Type<select value={p.clip_type} onChange={e => upd({ clip_type: e.target.value }, true)}><option value="auto">Auto{p.detected_type ? ` (${p.detected_type.replace('_', ' ')})` : ''}</option><option value="word_list">Word list</option><option value="passage">Passage</option></select></label>
    <label>Model<select value={p.model} onChange={e => upd({ model: e.target.value }, true)}>{cfg?.models.map((m: any) => <option key={m.name} value={m.name} disabled={!m.installed}>{m.name} · ~{(m.ram_mb / 1000).toFixed(1)} GB RAM</option>)}</select></label>
    <label>Timestamps<select value={ts} onChange={e => setTs(e.target.value)}>{cfg?.timestamp_formats.map((f: string) => <option key={f}>{f}</option>)}</select></label>
    <label>Layout<select value={layout} onChange={e => setLayout(e.target.value)}><option value="start_end">Start – End</option><option value="start_only">Start only</option></select></label>
    <input ref={gl} type="file" hidden accept=".txt,.csv" onChange={async e => { const f = e.target.files?.[0]; if (f) { setBusy(true); await api.glossary(p.id, f); setBusy(false); if (confirm('Glossary loaded. Re-run now to use it?')) upd({}, true) } }} />
    <button onClick={() => gl.current?.click()} disabled={busy}><Icon n="book" />Glossary</button>
    {p.manual_transcript_path && <button onClick={async () => { await api.pair(p.id, null); onChange() }}>Unpair transcript</button>}
    {(p.status === 'running' || p.status === 'queued') ? <button onClick={() => api.cancel(p.id)}><Icon n="stop" />Cancel</button> : <button onClick={() => upd({}, true)}><Icon n="refresh" />Re-run</button>}
    <span style={{ flex: 1 }} />
    <button className="primary" onClick={onExport}><Icon n="download" />Export</button>
    <button className="danger" onClick={() => confirm('Remove this clip from the app? (The audio file itself is not deleted.)') && onDelete()}>Remove</button>
  </div>
}

function ExportDialog({ cfg, ids, list, ts, layout, onClose }: { cfg: Config; ids: string[]; list: Summary[]; ts: string; layout: string; onClose: () => void }) {
  const [kind, setKind] = useState('txt'), [timestamp_format, setTsF] = useState(ts), [lay, setLay] = useState(layout)
  const [wordlist_mode, setWl] = useState('per_word'), [passage_mode, setPm] = useState('sentence'), [mark, setMark] = useState(true)
  const [msg, setMsg] = useState(''), [conflict, setConflict] = useState<string[]>([])
  const o = { kind, timestamp_format, layout: lay, wordlist_mode, passage_mode, mark_uncertain: mark }
  const names = Object.fromEntries(list.map(p => [p.id, p.name]))
  const next = async (overwrite: boolean, only?: string[]) => {
    const res: string[] = [], ex: string[] = []
    for (const id of only ?? ids) { try { const r = await api.exportNext(id, { ...o, overwrite }); (r.status === 'exists' ? ex : res).push(r.status === 'exists' ? id : r.path) } catch (e: any) { res.push(`${names[id]}: ${e.message}`) } }
    setMsg(res.length ? 'Saved:\n' + res.join('\n') : ''); setConflict(ex)
  }
  return <Modal title={`Export ${ids.length} clip${ids.length > 1 ? 's' : ''}`} onClose={onClose}>
    <div className="grid2">
      <label>Format<select value={kind} onChange={e => setKind(e.target.value)}>{cfg.export_formats.map(f => <option key={f} value={f}>{f.toUpperCase()}</option>)}</select></label>
      <label>Timestamp format<select value={timestamp_format} onChange={e => setTsF(e.target.value)}>{cfg.timestamp_formats.map(f => <option key={f}>{f}</option>)}</select></label>
      <label>Layout<select value={lay} onChange={e => setLay(e.target.value)}><option value="start_end">Start – End</option><option value="start_only">Start only</option></select></label>
      <label>Word lists<select value={wordlist_mode} onChange={e => setWl(e.target.value)}><option value="per_word">One row per word</option><option value="per_clip">One row per clip (comma-separated)</option></select></label>
      <label>Passages<select value={passage_mode} onChange={e => setPm(e.target.value)}><option value="sentence">One row per sentence</option><option value="word">One row per word</option></select></label>
      <label className="chk"><input type="checkbox" checked={mark} onChange={e => setMark(e.target.checked)} /> Mark uncertain segments with [?]</label>
    </div>
    <div className="row">
      <button className="primary" onClick={() => downloadExport(ids, o, names).catch(e => setMsg(e.message))}>Download {ids.length > 1 ? 'ZIP' : kind.toUpperCase()}</button>
      <button onClick={() => next(false)}>Save next to audio file{ids.length > 1 ? 's' : ''}</button>
    </div>
    {msg && <pre className="msg">{msg}</pre>}
    {conflict.length > 0 && <div className="banner err">A file already exists next to: {conflict.map(i => names[i]).join(', ')}. Existing files are never overwritten silently.
      <button onClick={() => next(true, conflict)}>Overwrite them</button></div>}
  </Modal>
}

function PairDialog({ list, onClose }: { list: Summary[]; onClose: () => void }) {
  const [manuals, setManuals] = useState<Manual[]>([]), [sug, setSug] = useState<Record<string, { m: string; diff: number }>>({})
  const [choice, setChoice] = useState<Record<string, string>>({}), [busy, setBusy] = useState(false)
  const refresh = async () => { const m = await api.manuals(); setManuals(m); const s = await api.suggest(); const o: any = {}; s.forEach(x => o[x.audio] = { m: x.transcript, diff: x.diff }); setSug(o) }
  useEffect(() => { refresh() }, [])
  const audios = list.filter(p => p.duration)
  const apply = async () => { setBusy(true); for (const [pid, mid] of Object.entries(choice)) if (mid) await api.pair(pid, mid); setBusy(false); onClose() }
  return <Modal title="Pair manual transcripts with audio" onClose={onClose} wide>
    <p>Upload DOCX/TXT transcripts, then match each to its audio. Clip numbers in a document may not match the audio order, so the app suggests matches by <b>duration</b> — check them before applying.</p>
    <label className="filebtn">Add transcripts (DOCX / TXT)…<input type="file" multiple hidden accept=".docx,.txt" onChange={async e => { if (e.target.files?.length) { await api.addManuals([...e.target.files]); refresh() } }} /></label>
    <table className="pair"><thead><tr><th>Audio</th><th>Length</th><th>Transcript</th></tr></thead><tbody>
      {audios.map(p => { const s = sug[p.id]; return <tr key={p.id}><td>{p.name}</td><td>{p.duration.toFixed(1)}s</td><td>
        <select value={choice[p.id] ?? (p.manual_transcript_path ? 'current' : '')} onChange={e => setChoice(c => ({ ...c, [p.id]: e.target.value }))}>
          <option value="">{p.manual_transcript_path ? '(currently paired)' : '— none —'}</option>
          {manuals.map(m => <option key={m.id} value={m.id}>{m.name} · {m.duration ? m.duration.toFixed(1) + 's' : 'no timing'} · {m.rows} rows{s?.m === m.id ? '  ★ suggested' : ''}</option>)}
        </select>
        {s && !choice[p.id] && <button onClick={() => setChoice(c => ({ ...c, [p.id]: s.m }))}>Use suggestion (Δ{s.diff}s)</button>}
      </td></tr> })}
    </tbody></table>
    <div className="row"><button className="primary" disabled={busy || !Object.values(choice).some(Boolean)} onClick={apply}>Pair & re-process</button><button onClick={onClose}>Close</button></div>
  </Modal>
}

function Modal({ title, children, onClose, wide }: { title: string; children: any; onClose: () => void; wide?: boolean }) {
  useEffect(() => { const h = (e: KeyboardEvent) => e.key === 'Escape' && onClose(); window.addEventListener('keydown', h); return () => window.removeEventListener('keydown', h) }, [])
  return <div className="overlay" onMouseDown={e => e.target === e.currentTarget && onClose()}><div className={'modal' + (wide ? ' wide' : '')}>
    <div className="mh"><b>{title}</b><button onClick={onClose}>✕</button></div>{children}</div></div>
}
