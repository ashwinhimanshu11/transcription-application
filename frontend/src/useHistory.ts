import { useCallback, useRef, useState } from 'react'
import type { Segment } from './api'

/** Segments state with undo/redo. `set(next, coalesceKey)` merges rapid edits with the same key (typing). */
export function useSegments() {
  const [segs, setSegs] = useState<Segment[]>([])
  const past = useRef<Segment[][]>([]), future = useRef<Segment[][]>([])
  const lastKey = useRef<{ k: string; t: number } | null>(null)
  const [, bump] = useState(0)
  const reset = useCallback((s: Segment[]) => { past.current = []; future.current = []; lastKey.current = null; setSegs(s); bump(x => x + 1) }, [])
  const set = useCallback((upd: (s: Segment[]) => Segment[], key?: string) => {
    setSegs(cur => {
      const now = Date.now()
      const coalesce = key && lastKey.current && lastKey.current.k === key && now - lastKey.current.t < 1200
      if (!coalesce) { past.current.push(cur); if (past.current.length > 200) past.current.shift() }
      lastKey.current = key ? { k: key, t: now } : null
      future.current = []
      return upd(cur)
    }); bump(x => x + 1)
  }, [])
  const undo = useCallback(() => { setSegs(cur => { const p = past.current.pop(); if (!p) return cur; future.current.push(cur); return p }); lastKey.current = null; bump(x => x + 1) }, [])
  const redo = useCallback(() => { setSegs(cur => { const f = future.current.pop(); if (!f) return cur; past.current.push(cur); return f }); lastKey.current = null; bump(x => x + 1) }, [])
  return { segs, set, reset, undo, redo, canUndo: past.current.length > 0, canRedo: future.current.length > 0 }
}
