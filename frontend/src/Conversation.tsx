import { useEffect, useRef, useState } from 'react'
import {
  ArrowUp,
  ArrowUpRight,
  Braces,
  Check,
  ChevronsRight,
  Copy,
  History,
  LoaderCircle,
  MessageSquareText,
  Quote,
  Square,
  SquarePen,
  X,
} from 'lucide-react'
import type { Answer, Source } from './api'
import {
  copyAnswer,
  indexing,
  selected,
  sourcePages,
  type Thread,
  type Turn,
  type Workspace,
} from './workspace'

export interface Draft {
  query: string
  progress: string
  text: string
}

interface ConversationProps {
  state: Workspace
  draft: Draft | null
  disabled: boolean
  ask: (query: string) => void
  stop: () => void
  switchChat: (thread?: Thread) => void
  cite: (turn: Turn, source: Source) => void
  openLibrary: () => void
}

const answerLabels = {
  answered: 'Đã trả lời',
  partial: 'Đủ căn cứ một phần',
  abstained: 'Chưa đủ căn cứ',
  clarify: 'Cần làm rõ',
  conflict: 'Nguồn mâu thuẫn',
}

const demoPrompts = [
  'Mỗi năm nhân viên được nghỉ phép bao nhiêu ngày?',
  'Làm việc từ xa cần đăng ký thế nào?',
]

export function CitedAnswer({ result, pick }: { result: Answer; pick: (source: Source) => void }) {
  return (
    <div className="answer-text">
      {result.answer.split(/(\[\d+\])/g).map((part, i) => {
        const index = part.match(/^\[(\d+)\]$/)
        const source = index && result.sources.find((s) => s.id === Number(index[1]))
        if (!source) return part
        return (
          <button
            className="cite"
            key={i}
            title={source.name}
            onClick={() => pick(source)}
            aria-label={'Mở nguồn ' + source.id + ' trong ' + source.name}
          >
            {source.id}
          </button>
        )
      })}
    </div>
  )
}

function Reply({ turn, active, pick }: { turn: Turn; active?: number; pick: (source: Source) => void }) {
  const [copied, setCopied] = useState<boolean | null>(null)
  const { result } = turn
  useEffect(() => {
    if (copied === null) return
    const timer = window.setTimeout(() => setCopied(null), 2200)
    return () => clearTimeout(timer)
  }, [copied])
  async function copy() {
    try {
      await navigator.clipboard.writeText(copyAnswer(result))
      setCopied(true)
    } catch {
      setCopied(false)
    }
  }

  return (
    <article className="turn">
      <div className="bubble">{turn.query}</div>
      <div className="answer-heading">
        <img src="/favicon.svg" alt="" /> VietRAG
        {result.status === 'answered' && result.trace.generator === 'extractive' && (
          <small className="verbatim">Trích nguyên văn</small>
        )}
        {result.status !== 'answered' && (
          <span className="answer-status">{answerLabels[result.status]}</span>
        )}
      </div>
      <CitedAnswer result={result} pick={pick} />
      {result.sources.length > 0 && (
        <div className="source-list">
          <strong>
            <Quote size={14} /> Nguồn trích dẫn
          </strong>
          {result.sources.map((source) => (
            <button
              key={source.id}
              className={source.id === active ? 'current' : ''}
              onClick={() => pick(source)}
            >
              <span className="source-index">{source.id}</span>
              <span className="ellipsis" title={source.name}>
                {source.heading || source.name}
              </span>
              <span className="source-page">Tr. {sourcePages(source).join(', ')}</span>
              <ArrowUpRight size={14} />
            </button>
          ))}
        </div>
      )}
      <div className="actions">
        <button onClick={copy} title="Sao chép kèm nguồn">
          {copied ? <Check /> : <Copy />}
          {copied ? 'Đã sao chép' : copied === false ? 'Không thể sao chép' : 'Sao chép'}
        </button>
        {Object.keys(result.trace).length > 0 && (
          <details>
            <summary>
              <Braces /> Dữ liệu truy xuất
            </summary>
            <pre>{JSON.stringify(result.trace, null, 2)}</pre>
          </details>
        )}
      </div>
    </article>
  )
}

export default function Conversation({
  state,
  draft,
  disabled,
  ask,
  stop,
  switchChat,
  cite,
  openLibrary,
}: ConversationProps) {
  const [query, setQuery] = useState('')
  const previousDocs = useRef(state.docs)
  const area = useRef<HTMLTextAreaElement>(null)
  const scroll = useRef<HTMLDivElement>(null)
  const history = useRef<HTMLDialogElement>(null)
  const scope = selected(state)
  const pending = state.docs.filter(indexing)
  const failed = state.docs.filter((doc) => doc.status === 'failed')
  const turns = state.active?.turns ?? []
  const demo = scope.some((doc) => /sổ tay nhân viên|so[-_ ]tay[-_ ]nhan[-_ ]vien|demo/iu.test(doc.name))
  const canAsk = !disabled && scope.length > 0
  const scopeText = scope.length === 1 ? scope[0].name : scope.length + ' tài liệu'

  // An unsent follow-up can contain text from a retired document.
  useEffect(() => {
    const retired = previousDocs.current.some(
      (prev) => !state.docs.some((doc) => doc.id === prev.id && doc.version === prev.version),
    )
    if (retired) setQuery('')
    previousDocs.current = state.docs
  }, [state.docs])

  useEffect(() => {
    if (scroll.current) scroll.current.scrollTop = scroll.current.scrollHeight
  }, [draft, state.active])

  useEffect(() => {
    if (area.current) {
      area.current.style.height = 'auto'
      area.current.style.height = area.current.scrollHeight + 'px'
    }
  }, [query])

  function send(text: string) {
    if (!canAsk || !text.trim()) return
    setQuery('')
    ask(text.trim())
  }

  return (
    <section className="conversation" aria-label="Hỏi đáp">
      <header className="panel-heading">
        <button
          aria-label="Mở thư viện"
          title="Mở thư viện"
          className="icon expand"
          onClick={openLibrary}
        >
          <ChevronsRight />
        </button>
        <h2>Hỏi đáp</h2>
        <div className="toolbar">
          <button
            className="icon"
            aria-label="Lịch sử"
            title="Lịch sử"
            disabled={disabled}
            onClick={() => history.current?.showModal()}
          >
            <History />
          </button>
          <button
            className="icon"
            aria-label="Cuộc trò chuyện mới"
            title="Cuộc trò chuyện mới"
            disabled={disabled || !turns.length}
            onClick={() => switchChat()}
          >
            <SquarePen />
          </button>
        </div>
      </header>
      <dialog className="history" ref={history}>
        <header>
          <h2>Lịch sử phiên</h2>
          <button className="icon" aria-label="Đóng" onClick={() => history.current?.close()}>
            <X />
          </button>
        </header>
        {!turns.length && !state.recent.length && <p>Chưa có cuộc trò chuyện.</p>}
        {state.active && <div className="current-thread">Đang mở · {turns[0].query}</div>}
        {state.recent.map((thread) => (
          <button
            className="thread"
            key={thread.turns[0].id}
            onClick={() => {
              history.current?.close()
              switchChat(thread)
            }}
          >
            <MessageSquareText /> {thread.turns[0].query}
          </button>
        ))}
        <small>Lịch sử chỉ giữ trong thẻ đang mở, đến khi tải lại trang, thay hoặc xóa tài liệu.</small>
      </dialog>
      <div ref={scroll} className="messages" role="log" aria-live="polite">
        {!turns.length && !draft && (
          <div className="start">
            <div className="start-mark">
              <Quote />
            </div>
            <h2>
              {scope.length
                ? 'Bạn muốn tìm hiểu gì?'
                : pending.length
                  ? 'Đang đọc tài liệu…'
                  : 'Chọn tài liệu để bắt đầu'}
            </h2>
            {!scope.length &&
              (pending.length ? (
                <p>Bạn sẽ có thể đặt câu hỏi sau khi xử lý xong tệp PDF.</p>
              ) : (
                <p>Đánh dấu tệp đã đọc xong trong thư viện để đặt câu hỏi.</p>
              ))}
            {!scope.length && !!failed.length && (
              <button className="danger" onClick={openLibrary}>
                Không đọc được {failed.length} tệp. Xem trong thư viện. <ArrowUpRight size={18} />
              </button>
            )}
            {!!scope.length && (
              <p>
                Hỏi trên <strong>{scopeText}</strong>. Nhấn vào số trích dẫn để kiểm tra đoạn gốc.
              </p>
            )}
            {demo &&
              demoPrompts.map((text) => (
                <button key={text} disabled={!canAsk} onClick={() => send(text)}>
                  {text} <ArrowUpRight size={18} />
                </button>
              ))}
          </div>
        )}
        {turns.map((turn) => (
          <Reply
            key={turn.id}
            turn={turn}
            active={state.preview?.turn === turn.id ? state.preview.source : undefined}
            pick={(source) => cite(turn, source)}
          />
        ))}
        {draft && (
          <div className="turn">
            <div className="bubble">{draft.query}</div>
            <div className="progress" role="status">
              <LoaderCircle size={16} className="spin" />
              {draft.progress}
              {draft.text && ' · Bản nháp'}
            </div>
            <div className="answer-text">{draft.text}</div>
          </div>
        )}
      </div>
      <footer className="composer">
        {scope.some((doc) => doc.status === 'partial') && (
          <p className="warning">Tài liệu có cảnh báo. Xem chi tiết trong thư viện.</p>
        )}
        <form
          onSubmit={(event) => {
            event.preventDefault()
            send(query)
          }}
        >
          <textarea
            ref={area}
            rows={1}
            aria-label="Câu hỏi"
            autoComplete="off"
            spellCheck={false}
            placeholder={turns.length ? 'Hỏi thêm về tài liệu…' : 'Đặt câu hỏi về tài liệu…'}
            value={query}
            maxLength={1500}
            onChange={(event) => setQuery(event.target.value)}
            onKeyDown={(event) => {
              if (event.key === 'Enter' && !event.shiftKey && !event.nativeEvent.isComposing) {
                event.preventDefault()
                send(query)
              }
            }}
          />
          <div className="compose-row">
            <button
              type="button"
              className="scope"
              title={scope.map((doc) => doc.name).join(', ')}
              onClick={openLibrary}
            >
              <MessageSquareText size={14} /> {scope.length} tài liệu đã chọn
            </button>
            {draft ? (
              <button
                type="button"
                className="send"
                aria-label="Dừng trả lời"
                onClick={() => {
                  if (!query) setQuery(draft.query)
                  stop()
                }}
              >
                <Square size={15} fill="currentColor" />
              </button>
            ) : (
              <button className="send" disabled={!canAsk || !query.trim()} aria-label="Gửi câu hỏi">
                <ArrowUp size={19} />
              </button>
            )}
          </div>
        </form>
      </footer>
    </section>
  )
}
