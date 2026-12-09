export interface Word { start: number; end: number; text: string; prob: number }
export interface Segment { id: string; start: number; end: number; text: string; confidence?: number | null; flags: string[]; words: Word[] }
export interface Summary {
  id: string; name: string; audio_path: string; duration: number; language: string; detected_language?: string
  clip_type: string; detected_type?: string; type_reason: string; model: string; status: string; error?: string
  segment_count: number; uncertain_count: number; manual_transcript_path?: string; progress?: { fraction: number; message: string } | null
}
export interface Project extends Summary { segments: Segment[]; glossary: string[]; manual_report?: any }
export interface Lang { code: string; name: string; script: string }
export interface ModelInfo { name: string; label: string; approx_mb: number; ram_mb: number; installed: boolean; download?: { state: string; done: number; total: number; error?: string } | null }
export interface Config { memory: { available_mb: number; total_mb: number }; best_fit: string | null; languages: Lang[]; models: ModelInfo[]; timestamp_formats: string[]; export_formats: string[]; export_defaults: any; device: string }
export interface Manual { id: string; name: string; rows: number; duration: number }

async function j<T>(r: Response): Promise<T> {
  if (!r.ok) { let m = r.statusText; try { m = (await r.json()).detail || m } catch {} throw new Error(m) }
  return r.json()
}
const post = (u: string, b?: any) => fetch(u, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(b ?? {}) })

export const api = {
  config: () => fetch('/api/config').then(j<Config>),
  projects: () => fetch('/api/projects').then(j<Summary[]>),
  project: (id: string) => fetch(`/api/projects/${id}`).then(j<Project>),
  addPaths: (paths: string[], o: any) => post('/api/projects/paths', { paths, ...o }).then(j<Summary[]>),
  upload: (files: File[], o: any) => { const f = new FormData(); files.forEach(x => f.append('files', x)); Object.entries(o).forEach(([k, v]) => f.append(k, String(v))); return fetch('/api/projects/upload', { method: 'POST', body: f }).then(j<Summary[]>) },
  save: (id: string, body: any) => fetch(`/api/projects/${id}`, { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) }).then(j<any>),
  run: (id: string) => post(`/api/projects/${id}/run`).then(j<any>),
  cancel: (id: string) => post(`/api/projects/${id}/cancel`).then(j<any>),
  del: (id: string) => fetch(`/api/projects/${id}`, { method: 'DELETE' }).then(j<any>),
  downloadModel: (n: string) => post(`/api/models/${n}/download`).then(j<any>),
  glossary: (id: string, f: File) => { const d = new FormData(); d.append('file', f); return fetch(`/api/projects/${id}/glossary`, { method: 'POST', body: d }).then(j<any>) },
  manuals: () => fetch('/api/manuals').then(j<Manual[]>),
  addManuals: (files: File[]) => { const f = new FormData(); files.forEach(x => f.append('files', x)); return fetch('/api/manuals', { method: 'POST', body: f }).then(j<Manual[]>) },
  suggest: () => fetch('/api/pairing/suggest').then(j<{ audio: string; transcript: string; diff: number }[]>),
  pair: (id: string, manual_id: string | null) => post(`/api/projects/${id}/pair`, { manual_id }).then(j<any>),
  exportNext: (id: string, o: any) => post(`/api/projects/${id}/export-next-to-audio`, o).then(j<{ path: string; status: string }>),
}

export async function downloadExport(ids: string[], o: any, names: Record<string, string>) {
  const single = ids.length === 1
  const r = single ? await post(`/api/projects/${ids[0]}/export`, o) : await post('/api/export-zip', { ...o, ids })
  if (!r.ok) throw new Error((await r.json()).detail || 'Export failed')
  const blob = await r.blob()
  const a = document.createElement('a'); a.href = URL.createObjectURL(blob)
  a.download = single ? names[ids[0]].replace(/\.[^.]+$/, '') + '.' + o.kind : 'transcripts.zip'
  a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 5000)
}

export function subscribe(onEvent: (e: any) => void) {
  const es = new EventSource('/api/events')
  es.onmessage = m => onEvent(JSON.parse(m.data))
  return () => es.close()
}

// ---- timestamps (mirror of backend/app/core/timestamps.py) ----
export function fmtTime(t: number, kind: string): string {
  const ms = Math.round(Math.max(0, t) * 1000)
  const h = Math.floor(ms / 3600000), m = Math.floor(ms / 60000) % 60, s = Math.floor(ms / 1000) % 60, x = ms % 1000
  const p = (n: number, w = 2) => String(n).padStart(w, '0')
  switch (kind) {
    case 'HH:MM:SS.mmm': return `${p(h)}:${p(m)}:${p(s)}.${p(x, 3)}`
    case 'H:MM:SS.mmm': return `${h}:${p(m)}:${p(s)}.${p(x, 3)}`
    case 'seconds': return (ms / 1000).toFixed(3)
    default: return `${p(h)}:${p(m)}:${p(s)}:${p(x, 3)}`
  }
}
export function parseTime(s: string): number | null {
  s = s.trim(); if (!s) return null
  if (!s.includes(':')) { const v = parseFloat(s); return isNaN(v) ? null : v }
  const parts = s.split(':')
  try {
    if (parts.length === 4) return +parts[0] * 3600 + +parts[1] * 60 + +parts[2] + +parts[3].padEnd(3, '0').slice(0, 3) / 1000
    if (parts.length === 3) return +parts[0] * 3600 + +parts[1] * 60 + parseFloat(parts[2])
    if (parts.length === 2) return +parts[0] * 60 + parseFloat(parts[1])
  } catch { }
  return null
}
