import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import WaveSurfer from 'wavesurfer.js'
import RegionsPlugin from 'wavesurfer.js/dist/plugins/regions.esm.js'
import { api, fmtTime, parseTime, Project, Segment } from './api'
import { useSegments } from './useHistory'
import Icon from './Icons'

const uid = () => Math.random().toString(16).slice(2, 10)
const COLORS = { ok: 'rgba(90,150,120,0.22)', unc: 'rgba(200,150,40,0.30)', bad: 'rgba(200,80,90,0.30)', sel: 'rgba(90,120,210,0.38)' }

function TimeInput({ value, fmt, onCommit }: { value: number; fmt: string; onCommit: (v: number) => void }) {
  const [txt, setTxt] = useState(fmtTime(value, fmt))
  const [bad, setBad] = useState(false)
  useEffect(() => { setTxt(fmtTime(value, fmt)); setBad(false) }, [value, fmt])
  const commit = () => { const v = parseTime(txt); if (v === null || v < 0) { setBad(true); return } setBad(false); if (Math.abs(v - value) > 0.0005) onCommit(v) }
  return <input className={'time' + (bad ? ' bad' : '')} value={txt} onChange={e => setTxt(e.target.value)} onBlur={commit}
    onKeyDown={e => { if (e.key === 'Enter') { commit(); (e.target as HTMLInputElement).blur() } if (e.key === 'Escape') { setTxt(fmtTime(value, fmt)); (e.target as HTMLInputElement).blur() } }} />
}

interface Props { id: string; tsFormat: string; layout: string; theme: string; live?: { status: string; error?: string; progress?: { fraction: number; message: string } | null }; onProject: (p: Project) => void; refreshKey: number }
const cssv = (n: string) => getComputedStyle(document.documentElement).getPropertyValue(n).trim()
const mmss = (t: number) => `${Math.floor(t / 60)}:${(t % 60).toFixed(1).padStart(4, '0')}`
const confCls = (c: number) => c >= 0.8 ? 'hi' : c >= 0.5 ? 'mid' : 'lo'

export default function Review({ id, tsFormat, layout, theme, live, onProject, refreshKey }: Props) {
  const { segs, set, reset, undo, redo, canUndo, canRedo } = useSegments()
  const [proj, setProj] = useState<Project | null>(null)
  const [sel, setSel] = useState<string | null>(null)
  const [onlyUnc, setOnlyUnc] = useState(false)
  const [save, setSave] = useState<'saved' | 'saving' | 'dirty'>('saved')
  const [zoom, setZoom] = useState(40)
  const [playing, setPlaying] = useState(false)
  const [ready, setReady] = useState(false)
  const [clock, setClock] = useState(0)
  const [wfError, setWfError] = useState('')
  const [retry, setRetry] = useState(0)
  const st = live?.status ?? proj?.status, pr = live?.progress ?? proj?.progress
  const showWave = !!proj && st !== 'running' && st !== 'queued' && st !== 'error'   // the .wave container only exists then
  const wsEl = useRef<HTMLDivElement>(null)
  const ws = useRef<WaveSurfer | null>(null)
  const regions = useRef<any>(null)
  const segsRef = useRef<Segment[]>([]); segsRef.current = segs
  const selRef = useRef<string | null>(null); selRef.current = sel
  const playUntil = useRef<number | null>(null)
  const suppress = useRef(false)
  const loaded = useRef(false)
  const dirty = useRef(false)
  const rowEls = useRef<Record<string, HTMLTableRowElement | null>>({})

  // ---- load project ----
  useEffect(() => {
    let live = true; loaded.current = false; setReady(false)
    api.project(id).then(p => { if (!live) return; setProj(p); onProject(p); reset(p.segments); setSel(p.segments[0]?.id ?? null); loaded.current = true; dirty.current = false; setSave('saved') })
    return () => { live = false }
  }, [id, refreshKey])

  // ---- autosave (debounced) ----
  useEffect(() => {
    if (!loaded.current) return
    if (!dirty.current) { dirty.current = true; return }   // first run after load
    setSave('dirty')
    const t = setTimeout(() => { setSave('saving'); api.save(id, { segments: segs }).then(() => setSave('saved')).catch(() => setSave('dirty')) }, 800)
    return () => clearTimeout(t)
  }, [segs])

  // ---- waveform: server-computed peaks => draws instantly; audio streams in behind it ----
  useEffect(() => {
    if (!showWave || !wsEl.current || !proj) return
    setWfError('')
    let w: WaveSurfer | null = null, dead = false
    ;(async () => {
      let pk: { duration: number; peaks: number[] } | null = null
      try { pk = await fetch(`/api/projects/${id}/peaks`).then(r => r.ok ? r.json() : null) } catch { }
      if (dead || !wsEl.current) return
      const reg = RegionsPlugin.create()
      w = WaveSurfer.create({
        container: wsEl.current, url: `/api/projects/${id}/audio`, height: 130, normalize: false,
        waveColor: cssv('--wave'), progressColor: cssv('--prog'), cursorColor: cssv('--cursor'), cursorWidth: 2,
        barWidth: 2, barGap: 1, barRadius: 1, minPxPerSec: zoom, plugins: [reg],
        ...(pk ? { peaks: [Float32Array.from(pk.peaks)], duration: pk.duration } : {}),
      })
      ws.current = w; regions.current = reg
      if (pk) setReady(true)               // peaks are enough to draw + place regions
      w.on('ready', () => setReady(true))
      w.on('error', (e: any) => { setWfError(String(e?.message || e)); setReady(true) })
      w.on('play', () => setPlaying(true)); w.on('pause', () => setPlaying(false))
      w.on('timeupdate', t => { setClock(t); if (playUntil.current !== null && t >= playUntil.current) { w!.pause(); playUntil.current = null } })
      w.on('interaction', () => setClock(w!.getCurrentTime()))
      reg.on('region-clicked', (r: any, e: MouseEvent) => { e.stopPropagation(); setSel(r.id); playSeg(r.id) })
      reg.on('region-updated', (r: any) => {
        if (suppress.current) return
        const s = segsRef.current.find(x => x.id === r.id)
        if (s && (Math.abs(s.start - r.start) > 0.001 || Math.abs(s.end - r.end) > 0.001))
          set(a => a.map(x => x.id === r.id ? { ...x, start: +r.start.toFixed(3), end: +r.end.toFixed(3), flags: x.flags.filter(f => f !== 'uncertain') } : x), 'drag' + r.id)
      })
    })()
    return () => { dead = true; w?.destroy(); ws.current = null; regions.current = null; setReady(false) }
  }, [proj?.id, showWave, retry])

  useEffect(() => {   // re-colour on theme change
    ws.current?.setOptions({ waveColor: cssv('--wave'), progressColor: cssv('--prog'), cursorColor: cssv('--cursor') })
  }, [theme, ready])

  useEffect(() => { if (ready) ws.current?.zoom(zoom) }, [zoom, ready])

  // ---- sync regions with segments ----
  useEffect(() => {
    const reg = regions.current; if (!reg || !ready) return
    suppress.current = true
    const existing: Record<string, any> = {}; reg.getRegions().forEach((r: any) => existing[r.id] = r)
    const ids = new Set(segs.map(s => s.id))
    Object.keys(existing).forEach(k => { if (!ids.has(k)) existing[k].remove() })
    for (const s of segs) {
      const color = s.id === sel ? COLORS.sel : s.flags.includes('unclear') ? COLORS.bad : s.flags.includes('uncertain') ? COLORS.unc : COLORS.ok
      const r = existing[s.id]
      if (!r) reg.addRegion({ id: s.id, start: s.start, end: Math.max(s.end, s.start + 0.01), color, drag: false, resize: true, content: s.text.slice(0, 24) })
      else {
        if (Math.abs(r.start - s.start) > 0.0005 || Math.abs(r.end - s.end) > 0.0005) r.setOptions({ start: s.start, end: Math.max(s.end, s.start + 0.01) })
        r.setOptions({ color, content: s.text.slice(0, 24) })
      }
    }
    suppress.current = false
  }, [segs, sel, ready])

  const playSeg = useCallback((sid: string) => {
    const s = segsRef.current.find(x => x.id === sid); if (!s || !ws.current) return
    playUntil.current = s.end; ws.current.setTime(s.start); ws.current.play()
  }, [])
  const toggle = () => { playUntil.current = null; ws.current?.playPause() }

  // ---- editing operations ----
  const patch = (sid: string, p: Partial<Segment>, key?: string) => set(a => a.map(s => s.id === sid ? { ...s, ...p } : s), key)
  const setTimes = (sid: string, p: { start?: number; end?: number }) => {
    const dur = proj?.duration ?? 1e9
    set(a => a.map(s => { if (s.id !== sid) return s; const st = Math.min(p.start ?? s.start, dur), en = Math.min(p.end ?? s.end, dur); return en > st ? { ...s, start: st, end: en } : s }))
  }
  const del = (sid: string) => { const i = segs.findIndex(s => s.id === sid); set(a => a.filter(s => s.id !== sid)); const n = segs[i + 1] ?? segs[i - 1]; setSel(n?.id ?? null) }
  const add = () => {
    const t = ws.current?.getCurrentTime() ?? 0, dur = proj?.duration ?? t + 1
    const ns: Segment = { id: uid(), start: +t.toFixed(3), end: +Math.min(t + 0.6, dur).toFixed(3), text: '', flags: [], words: [] }
    set(a => [...a, ns].sort((x, y) => x.start - y.start)); setSel(ns.id)
  }
  const split = () => {
    const t = ws.current?.getCurrentTime() ?? 0
    const s = segs.find(x => t > x.start + 0.02 && t < x.end - 0.02 && (x.id === sel || true))
    const target = (sel && segs.find(x => x.id === sel && t > x.start + 0.02 && t < x.end - 0.02)) || s
    if (!target) return
    const w1 = target.words.filter(w => (w.start + w.end) / 2 < t), w2 = target.words.filter(w => (w.start + w.end) / 2 >= t)
    const t1 = w1.length && w2.length ? w1.map(w => w.text).join(' ') : target.text, t2 = w1.length && w2.length ? w2.map(w => w.text).join(' ') : ''
    const a: Segment = { ...target, end: +t.toFixed(3), text: t1, words: w1 }
    const b: Segment = { ...target, id: uid(), start: +t.toFixed(3), text: t2, words: w2 }
    set(arr => arr.flatMap(x => x.id === target.id ? [a, b] : [x])); setSel(b.id)
  }
  const merge = () => {
    const i = segs.findIndex(s => s.id === sel); if (i < 0 || i >= segs.length - 1) return
    const a = segs[i], b = segs[i + 1]
    const m: Segment = { ...a, end: b.end, text: [a.text, b.text].filter(Boolean).join(' '), words: [...a.words, ...b.words], flags: [...new Set([...a.flags, ...b.flags])] }
    set(arr => arr.flatMap(x => x.id === a.id ? [m] : x.id === b.id ? [] : [x]))
  }
  const visible = useMemo(() => onlyUnc ? segs.filter(s => s.flags.includes('uncertain') || s.flags.includes('unclear') || !s.text.trim()) : segs, [segs, onlyUnc])
  const move = (d: number) => {
    const list = visible; const i = list.findIndex(s => s.id === sel); const n = list[Math.max(0, Math.min(list.length - 1, i + d))]
    if (n) { setSel(n.id); playSeg(n.id); rowEls.current[n.id]?.scrollIntoView({ block: 'nearest' }) }
  }
  const focusText = (sid: string) => setTimeout(() => (document.querySelector(`[data-text="${sid}"]`) as HTMLInputElement)?.focus(), 0)

  // ---- keyboard ----
  useEffect(() => {
    const h = (e: KeyboardEvent) => {
      const inInput = (e.target as HTMLElement)?.tagName === 'INPUT' || (e.target as HTMLElement)?.tagName === 'SELECT'
      const mod = e.ctrlKey || e.metaKey
      if (mod && e.key.toLowerCase() === 'z') { e.preventDefault(); e.shiftKey ? redo() : undo(); return }
      if (mod && e.key.toLowerCase() === 'y') { e.preventDefault(); redo(); return }
      if (mod && e.key === 'Enter') { e.preventDefault(); if (sel) playSeg(sel); return }
      if (e.altKey && e.key === 'ArrowDown') { e.preventDefault(); move(1); return }
      if (e.altKey && e.key === 'ArrowUp') { e.preventDefault(); move(-1); return }
      if (e.key === 'Escape' && inInput) { (e.target as HTMLElement).blur(); return }
      if (inInput) {
        if (e.key === 'Enter' && (e.target as HTMLElement).dataset.text) { e.preventDefault(); const i = visible.findIndex(s => s.id === sel); const n = visible[i + 1]; if (n) { setSel(n.id); playSeg(n.id); focusText(n.id) } }
        return
      }
      if (e.code === 'Space') { e.preventDefault(); toggle() }
      else if (e.key === 'ArrowDown' || e.key === 'j') { e.preventDefault(); move(1) }
      else if (e.key === 'ArrowUp' || e.key === 'k') { e.preventDefault(); move(-1) }
      else if (e.key === 'Enter' || e.key === 'e') { e.preventDefault(); if (sel) focusText(sel) }
      else if (e.key === 'r') { if (sel) playSeg(sel) }
      else if (e.key === 's') split()
      else if (e.key === 'm') merge()
      else if (e.key === 'a') add()
      else if (e.key === 'Delete') { if (sel) del(sel) }
    }
    window.addEventListener('keydown', h); return () => window.removeEventListener('keydown', h)
  })

  if (!proj) return <div className="empty"><div className="spin" />Loading…</div>
  if (st === 'running' || st === 'queued') {
    const pct = Math.round((pr?.fraction ?? 0) * 100)
    return <div className="empty big"><div className="hero">{Array.from({ length: 17 }, (_, i) => <i key={i} style={{ height: 20 + (i * 37) % 50, animationDelay: `${-i * 0.11}s` }} />)}</div>
      <b>{pct}%</b> · {pr?.message || (st === 'queued' ? 'Waiting in queue' : 'Starting…')}
      <div className="bar big" style={{ width: 280, margin: '14px auto 0' }}><i style={{ width: pct + '%' }} /></div></div>
  }
  if (st === 'error') return <div className="empty big"><div className="errbox"><Icon n="alert" s={22} /><b>This clip could not be processed</b>
    <p>{live?.error || proj.error}</p><small>Change the model in the top bar (Small or Medium use far less memory), then press Re-run.</small></div></div>
  const two = layout === 'start_end'
  return <div className="review">
    <div className="toolbar">
      <button className="play" onClick={toggle} title="Space"><Icon n={playing ? 'pause' : 'play'} fill />{playing ? 'Pause' : 'Play'}</button>
      <span className="clock">{mmss(clock)} / {mmss(proj.duration)}</span>
      <button onClick={() => sel && playSeg(sel)} disabled={!sel} title="R / Ctrl+Enter"><Icon n="refresh" />Segment</button>
      <span className="sep" />
      <button className="icon" onClick={undo} disabled={!canUndo} title="Undo (Ctrl+Z)"><Icon n="undo" /></button>
      <button className="icon" onClick={redo} disabled={!canRedo} title="Redo (Ctrl+Shift+Z)"><Icon n="redo" /></button>
      <span className="sep" />
      <button onClick={split} title="S — split at playhead"><Icon n="split" />Split</button>
      <button onClick={merge} title="M — merge with next" disabled={!sel}><Icon n="merge" />Merge</button>
      <button onClick={add} title="A — add at playhead"><Icon n="plus" />Add</button>
      <button className="danger" onClick={() => sel && del(sel)} disabled={!sel} title="Delete"><Icon n="trash" />Delete</button>
      <span className="sep" />
      <label className="chk"><input type="checkbox" checked={onlyUnc} onChange={e => setOnlyUnc(e.target.checked)} /><Icon n="filter" s={14} /> Uncertain only <span className="tag">{segs.filter(s => s.flags.includes('uncertain') || s.flags.includes('unclear')).length}</span></label>
      <label className="chk">Zoom <input type="range" min={10} max={300} value={zoom} onChange={e => setZoom(+e.target.value)} /></label>
      <span className={'saved ' + save} key={save}><Icon n={save === 'saved' ? 'check' : 'upload'} s={13} />{save === 'saved' ? 'Saved' : save === 'saving' ? 'Saving…' : 'Unsaved'}</span>
    </div>
    <div className="wave" ref={wsEl}>{!ready && <div className="skeleton">{Array.from({ length: 90 }, (_, i) => <b key={i} style={{ height: 14 + Math.abs(Math.sin(i * 1.7) * 70) + (i % 5) * 4, animationDelay: `${-i * 0.04}s` }} />)}<span>Loading waveform…</span></div>}
      {wfError && <div className="wferr">Couldn’t load the audio ({wfError}). <button onClick={() => setRetry(r => r + 1)}>Retry</button></div>}</div>
    <div className="meta">
      <b style={{ color: 'var(--ink)' }}>{proj.name}</b><span className="tag">{proj.detected_type?.replace('_', ' ')}</span><span className="tag">{proj.detected_language}</span><span>{proj.duration.toFixed(1)}s</span><small title={proj.type_reason}>why: {proj.type_reason}</small>
      {proj.manual_report && <span className={proj.manual_report.text_unchanged ? 'ok' : 'warn'}> · manual transcript: {proj.manual_report.text_unchanged ? 'text verified unchanged ✓' : '⚠ TEXT DIFFERS from original'}{proj.manual_report.count_mismatch ? ` · ⚠ ${proj.manual_report.words} words vs ${proj.manual_report.regions} audio regions` : ''}{proj.manual_report.match_ratio !== undefined ? ` · ${Math.round(proj.manual_report.match_ratio * 100)}% words aligned to audio` : ''}</span>}
    </div>
    <div className="tablewrap">
      <table>
        <thead><tr><th>#</th><th>Start</th>{two && <th>End</th>}<th className="textcol">Transcript</th><th>Conf.</th><th></th></tr></thead>
        <tbody>
          {visible.map(s => {
            const idx = segs.indexOf(s)
            const cls = (s.id === sel ? 'sel ' : '') + (s.flags.includes('unclear') ? 'bad' : s.flags.includes('uncertain') ? 'unc' : '')
            return <tr key={s.id} style={{ ['--i' as any]: Math.min(idx, 14) }} ref={el => { rowEls.current[s.id] = el }} className={cls} onClick={() => { setSel(s.id) }}>
              <td className="num">{idx + 1}</td>
              <td><TimeInput value={s.start} fmt={tsFormat} onCommit={v => setTimes(s.id, { start: v })} /></td>
              {two && <td><TimeInput value={s.end} fmt={tsFormat} onCommit={v => setTimes(s.id, { end: v })} /></td>}
              <td className="textcol"><input data-text={s.id} className="txt" value={s.text} lang={proj.detected_language}
                onFocus={() => setSel(s.id)} onChange={e => patch(s.id, { text: e.target.value, flags: s.flags.filter(f => f !== 'uncertain' && f !== 'unclear'), words: [] }, 'text' + s.id)} /></td>
              <td className="conf">{s.confidence != null && <span className={'confpill ' + confCls(s.confidence)}>{Math.round(s.confidence * 100)}%</span>}</td>
              <td className="act"><button className="icon" title="Play (R)" onClick={e => { e.stopPropagation(); setSel(s.id); playSeg(s.id) }}><Icon n="play" s={13} fill /></button><button className="icon" title="Delete" onClick={e => { e.stopPropagation(); del(s.id) }}><Icon n="x" s={13} /></button></td>
            </tr>
          })}
          {!visible.length && <tr><td colSpan={6} className="empty">{onlyUnc ? 'Nothing uncertain — all clear ✨' : 'No segments. Use + Add at the playhead.'}</td></tr>}
        </tbody>
      </table>
    </div>
    <div className="hint"><kbd>Space</kbd> play · <kbd>↑</kbd><kbd>↓</kbd> / <kbd>J</kbd><kbd>K</kbd> prev/next · <kbd>Enter</kbd> edit text · <kbd>R</kbd> replay · <kbd>S</kbd> split · <kbd>M</kbd> merge · <kbd>A</kbd> add · <kbd>Del</kbd> delete · <kbd>Ctrl</kbd>+<kbd>Z</kbd> undo · drag region edges to retime </div>
  </div>
}
