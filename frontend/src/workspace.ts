import type { Answer, DocumentInfo, Question, Source } from './api'

export interface Turn {
  id: number
  query: string
  result: Answer
}

export interface Thread {
  scope: Array<{ id: string; version: string }>
  turns: Turn[]
}

export interface Workspace {
  docs: DocumentInfo[]
  excluded: string[]
  active: Thread | null
  recent: Thread[]
  preview: { id: string; turn?: number; source?: number } | null
}

export const emptyWorkspace: Workspace = {
  docs: [],
  excluded: [],
  active: null,
  recent: [],
  preview: null,
}

export const ready = (doc: DocumentInfo) => doc.status === 'ready' || doc.status === 'partial'
export const indexing = (doc: DocumentInfo) => doc.status === 'processing' || doc.status === 'queued'

export function selected(state: Workspace) {
  return state.docs.filter((doc) => ready(doc) && !state.excluded.includes(doc.id))
}

export function history(thread: Thread | null): Question['history'] {
  return (
    thread?.turns.slice(-3).flatMap(({ query, result }) => [
      { role: 'user' as const, content: query.slice(0, 4000) },
      { role: 'assistant' as const, content: result.answer.slice(0, 4000) },
    ]) ?? []
  )
}

export function switchThread(state: Workspace, next: Thread | null = null): Workspace {
  const all = state.active ? [state.active, ...state.recent] : state.recent
  const source = next?.turns.at(-1)?.result.sources[0]
  return {
    ...state,
    recent: all.filter((thread) => thread !== next).slice(0, 20),
    active: next,
    excluded: next
      ? state.docs.filter((doc) => !next.scope.some((s) => s.id === doc.id)).map((d) => d.id)
      : state.excluded,
    preview:
      next && source
        ? { id: source.document_id, turn: next.turns.at(-1)?.id, source: source.id }
        : state.preview && { id: state.preview.id },
  }
}

// Retire the entire conversation, including any uncited claims, on a version change.
export function reconcile(state: Workspace, docs: DocumentInfo[]): Workspace {
  const current = (thread: Thread) =>
    thread.scope.every(({ id, version }) =>
      docs.some((doc) => doc.id === id && doc.version === version && ready(doc)),
    )
  const next = {
    ...state,
    docs,
    excluded: state.excluded.filter((id) => docs.some((doc) => doc.id === id)),
    recent: state.recent.filter(current),
    active: state.active && current(state.active) ? state.active : null,
  }
  if (!next.active && next.preview?.turn) next.preview = { id: next.preview.id }
  if (!docs.some((doc) => doc.id === next.preview?.id && ready(doc))) next.preview = null
  if (next.active && next.active.scope.length !== selected(next).length) return switchThread(next)
  return next
}

export function appendTurn(state: Workspace, turn: Turn): Workspace {
  const source = turn.result.sources[0]
  const scope = selected(state).map(({ id, version }) => ({ id, version }))
  return {
    ...state,
    active: { scope, turns: [...(state.active?.turns ?? []), turn] },
    preview: source
      ? { id: source.document_id, turn: turn.id, source: source.id }
      : state.preview && { id: state.preview.id },
  }
}

export function sourcePages(source: Source) {
  return Array.from(new Set(source.regions.map((region) => region.page)))
}

export function copyAnswer(result: Answer) {
  const refs = result.sources.map((source) => {
    const pages = sourcePages(source)
    return (
      '[' +
      source.id +
      '] ' +
      [source.name, source.heading, pages.length && 'tr. ' + pages.join(', ')]
        .filter(Boolean)
        .join(' · ')
    )
  })
  return [result.answer, refs.join('\n')].filter(Boolean).join('\n\n')
}
