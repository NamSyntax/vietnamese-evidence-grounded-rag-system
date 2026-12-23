import { expect, it } from 'vitest'
import type { DocumentInfo, Source } from './api'
import {
  appendTurn,
  copyAnswer,
  emptyWorkspace,
  history,
  reconcile,
  sourcePages,
  switchThread,
  type Turn,
} from './workspace'

const doc: DocumentInfo = {
  id: 'a',
  version: 'v1',
  status: 'ready',
  pages: 3,
  chunks: 1,
  ocr_pages: [],
  warnings: [],
  name: 'Tài liệu A',
  error: null,
}
const evidence: Source = {
  id: 1,
  document_id: doc.id,
  heading: 'Điều 5',
  name: doc.name,
  text: 'Nội dung gốc',
  version: doc.version,
  regions: [2, 2, 3].map((page) => ({ page, rect: [0, 0.1, 0.8, 0.2], ocr: false, label: '' })),
}
const turn: Turn = {
  id: 1,
  query: 'Thời hạn?',
  result: { answer: 'Ba ngày. [1]', status: 'answered', sources: [evidence], trace: {} },
}
const current = appendTurn(reconcile(emptyWorkspace, [doc]), turn)

it('removes both live and archived replies after deletion or replacement', () => {
  const state = appendTurn(switchThread(current), { ...turn, id: 2 })
  for (const docs of [[], [{ ...doc, version: 'v2' }], [{ ...doc, status: 'processing' as const }]]) {
    const next = reconcile(state, docs)
    expect(next.active).toBeNull()
    expect(next.recent).toHaveLength(0)
    expect(next.preview?.turn).toBeUndefined()
  }
})

it('starts a new scope when a second document becomes available, retaining the valid previous chat', () => {
  const next = reconcile(current, [doc, { ...doc, id: 'b' }])
  expect(next.active).toBeNull()
  expect(next.recent).toHaveLength(1)
  expect(switchThread(next, next.recent[0]).excluded).toEqual(['b'])
})

it('limits follow-up requests to three completed question/answer pairs', () => {
  const turns = Array.from({ length: 5 }, (_, i) => ({ ...turn, query: String(i) }))
  const messages = history({ turns, scope: current.active!.scope })
  expect(messages).toHaveLength(6)
  expect(messages[0]).toEqual({ role: 'user', content: '2' })
})

it('deduplicates page numbers without losing cross-page citations on copy', () => {
  expect(sourcePages(evidence)).toEqual([2, 3])
  expect(copyAnswer(turn.result)).toContain('[1] Tài liệu A · Điều 5 · tr. 2, 3')
})
