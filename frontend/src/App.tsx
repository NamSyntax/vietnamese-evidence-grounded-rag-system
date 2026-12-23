import { lazy, Suspense, useCallback, useEffect, useRef, useState, type DragEvent } from 'react'
import {
  BookOpen,
  FileText,
  FileUp,
  LoaderCircle,
  MessagesSquare,
  PanelLeft,
  RefreshCcw,
  X,
} from 'lucide-react'
import * as api from './api'
import {
  appendTurn,
  emptyWorkspace,
  history,
  indexing,
  ready,
  reconcile,
  selected,
  switchThread,
} from './workspace'
import { Welcome } from './Welcome'
import Conversation, { type Draft } from './Conversation'
import Library from './Library'

const Viewer = lazy(() => import('./Viewer'))

export default function App() {
  const [token, setToken] = useState('')
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')

  const openSession = useCallback(() => {
    setError('')
    api
      .session()
      .then(setToken)
      .catch((error) => setError(api.errorMessage(error)))
  }, [])
  useEffect(openSession, [openSession])

  const reset = useCallback(
    (message = 'Phiên đã hết hạn. Đã mở một phiên làm việc mới.') => {
      api.forgetSession()
      setNotice(message)
      setToken('')
      openSession()
    },
    [openSession],
  )

  if (!token)
    return (
      <main className="notice">
        {error ? (
          <>
            <span role="alert">{error}</span>
            <button className="secondary" onClick={openSession}>
              <RefreshCcw /> Kết nối lại
            </button>
          </>
        ) : (
          <LoaderCircle className="spin" aria-label="Đang kết nối" />
        )}
      </main>
    )
  return (
    <>
      <Workspace key={token} token={token} reset={reset} notify={setNotice} />
      {notice && (
        <div className="toast" role="status">
          <span>{notice}</span>
          <button className="icon" aria-label="Đóng thông báo" onClick={() => setNotice('')}>
            <X />
          </button>
        </div>
      )}
    </>
  )
}

function Workspace({
  token,
  reset,
  notify,
}: {
  token: string
  reset: (message?: string) => void
  notify: (message: string) => void
}) {
  const [state, setState] = useState(emptyWorkspace)
  const [loaded, setLoaded] = useState(false)
  const [busy, setBusy] = useState(false)
  const [draft, setDraft] = useState<Draft | null>(null)
  const [error, setError] = useState('')
  const [pollError, setPollError] = useState('')
  const [dragging, setDragging] = useState(false)
  const [libraryOpen, setLibraryOpen] = useState(false)
  const [panel, setPanel] = useState<'chat' | 'pdf'>('chat')
  const [citationFocus, setCitationFocus] = useState(0)
  const [removeId, setRemoveId] = useState<string>()
  const fileInput = useRef<HTMLInputElement>(null)
  const replaceId = useRef<string | undefined>(undefined)
  const confirm = useRef<HTMLDialogElement>(null)
  const drawer = useRef<HTMLDialogElement>(null)
  const stream = useRef<AbortController | null>(null)
  const poll = useRef<AbortController | null>(null)
  const sidebar = useRef<HTMLElement>(null)
  const nextId = useRef(0)
  const locked = busy || !!draft
  const processing = state.docs.some(indexing)
  const scope = selected(state)
  const viewed =
    state.docs.find((doc) => ready(doc) && doc.id === state.preview?.id) ??
    scope[0] ??
    state.docs.find(ready)
  const turn = state.active?.turns.find((turn) => turn.id === state.preview?.turn)
  const source = turn?.result.sources.find(
    (source) =>
      source.id === state.preview?.source &&
      source.document_id === viewed?.id &&
      source.version === viewed.version,
  )

  const refresh = useCallback(async () => {
    if (poll.current && !poll.current.signal.aborted) return
    const controller = new AbortController()
    poll.current = controller
    try {
      const docs = await api.listDocuments(token, controller.signal)
      if (!controller.signal.aborted) {
        setState((current) => reconcile(current, docs))
        setLoaded(true)
        setPollError('')
      }
    } catch (error) {
      if (controller.signal.aborted) return
      if (error instanceof api.ApiError && error.status === 401) reset()
      else setPollError(api.errorMessage(error))
    } finally {
      if (poll.current === controller) poll.current = null
    }
  }, [token, reset])

  useEffect(() => {
    if (locked) return
    void refresh()
    const timer = window.setInterval(refresh, processing ? 1500 : 30_000)
    const onFocus = () => {
      if (!document.hidden) void refresh()
    }
    document.addEventListener('visibilitychange', onFocus)
    return () => {
      poll.current?.abort()
      window.clearInterval(timer)
      document.removeEventListener('visibilitychange', onFocus)
    }
  }, [refresh, locked, processing])

  useEffect(() => () => stream.current?.abort(), [])

  function openLibrary() {
    if (window.matchMedia('(max-width: 1040px)').matches) setLibraryOpen(true)
    else sidebar.current?.querySelector<HTMLElement>('input:not(:disabled), .file summary')?.focus()
  }

  useEffect(() => {
    if (libraryOpen) drawer.current?.showModal()
    else drawer.current?.close()
  }, [libraryOpen])

  const handleError = (error: unknown) => {
    if (error instanceof api.ApiError && error.status === 401) reset()
    else setError(api.errorMessage(error))
  }

  const mutate = async (action: () => Promise<void>) => {
    if (locked) return
    poll.current?.abort()
    notify('')
    setError('')
    setBusy(true)
    try {
      await action()
    } catch (error) {
      handleError(error)
    } finally {
      setBusy(false)
    }
  }

  const receive = (doc: api.DocumentInfo) => {
    setState((current) =>
      reconcile(
        {
          ...current,
          excluded: current.excluded.filter((id) => id !== doc.id),
        },
        [doc, ...current.docs.filter((d) => d.id !== doc.id)],
      ),
    )
  }

  const addFiles = (files: FileList | null, replace?: string) => {
    if (!files?.length) return
    setLibraryOpen(false)
    setPanel('chat')
    const batch = Array.from(files)
    void mutate(async () => {
      for (const file of batch) {
        if (!file.name.toLowerCase().endsWith('.pdf')) {
          setError('Chỉ hỗ trợ tệp PDF. Đã bỏ qua ' + file.name)
          continue
        }
        receive(await api.upload(token, file, replace))
      }
    })
  }

  function choose(id?: string) {
    replaceId.current = id
    if (!fileInput.current) return
    fileInput.current.multiple = !id
    fileInput.current.click()
  }

  async function ask(query: string) {
    if (locked || !scope.length || stream.current) return
    const controller = new AbortController()
    poll.current?.abort()
    notify('')
    stream.current = controller
    setError('')
    setDraft({ query, text: '', progress: 'Đang tìm nguồn…' })
    try {
      const result = await api.ask(
        token,
        {
          query,
          document_ids: scope.map((doc) => doc.id),
          history: history(state.active),
        },
        controller.signal,
        (event) => {
          setDraft(
            (current) =>
              current &&
              (event.type === 'content'
                ? { ...current, text: current.text + event.data }
                : { ...current, progress: event.data }),
          )
        },
      )
      if (controller.signal.aborted) return
      if (
        !result.sources.every((s) =>
          scope.some((doc) => doc.id === s.document_id && doc.version === s.version),
        )
      )
        throw new Error('Nguồn đã thay đổi trong lúc tìm kiếm. Vui lòng hỏi lại.')
      const id = ++nextId.current
      setState((current) => appendTurn(current, { query, result, id }))
    } catch (error) {
      if (!controller.signal.aborted) handleError(error)
    } finally {
      stream.current = null
      setDraft(null)
    }
  }

  function removeDocument() {
    confirm.current?.close()
    setLibraryOpen(false)
    void mutate(async () => {
      const response = await api.remove(token, removeId)
      const message =
        response.status === 202 ? 'Đã thu hồi quyền truy cập. Máy chủ đang dọn dữ liệu còn lại.' : ''
      if (!removeId) reset(message)
      else {
        notify(message)
        setState((current) =>
          reconcile(
            current,
            current.docs.filter((d) => d.id !== removeId),
          ),
        )
      }
      setPanel('chat')
    })
  }

  const library = (
    <Library
      state={state}
      viewed={viewed?.id}
      locked={locked}
      uploading={busy}
      upload={choose}
      close={() => setLibraryOpen(false)}
      remove={(id) => {
        setRemoveId(id)
        confirm.current?.showModal()
      }}
      demo={() =>
        mutate(async () => {
          setLibraryOpen(false)
          setPanel('chat')
          receive(await api.addDemo(token))
        })
      }
      view={(id) => {
        setState({ ...state, preview: { id } })
        setLibraryOpen(false)
        setPanel('pdf')
      }}
      exclude={(ids) => setState({ ...switchThread(state), excluded: ids })}
    />
  )

  function filesOver(event: DragEvent) {
    event.preventDefault()
    if (event.dataTransfer.types.includes('Files') && loaded && !locked) setDragging(true)
  }

  return (
    <div
      className="app"
      onDragOver={filesOver}
      onDragLeave={(event) => {
        if (!(event.relatedTarget instanceof Node && event.currentTarget.contains(event.relatedTarget)))
          setDragging(false)
      }}
      onDrop={(event) => {
        event.preventDefault()
        setDragging(false)
        if (loaded) addFiles(event.dataTransfer.files)
      }}
    >
      <input
        hidden
        ref={fileInput}
        type="file"
        accept="application/pdf,.pdf"
        onChange={(event) => {
          addFiles(event.target.files, replaceId.current)
          event.target.value = ''
        }}
      />
      {dragging && (
        <div className="dropzone">
          <FileUp /> Thả PDF để thêm vào thư viện
        </div>
      )}
      {(error || pollError) && (
        <div className="toast" role="alert">
          <span>{error || pollError}</span>
          {pollError && <button onClick={refresh}>Thử lại</button>}
          {error && (
            <button className="icon" aria-label="Đóng thông báo" onClick={() => setError('')}>
              <X />
            </button>
          )}
        </div>
      )}
      {!loaded ? (
        <div className="notice">
          <LoaderCircle className="spin" /> Đang kết nối…
        </div>
      ) : !state.docs.length ? (
        <Welcome
          busy={busy}
          choose={choose}
          demo={() => mutate(async () => receive(await api.addDemo(token)))}
        />
      ) : (
        <main className={'workbench ' + panel}>
          <aside className="library" ref={sidebar}>
            {!libraryOpen && library}
          </aside>
          <dialog
            className="library drawer"
            ref={drawer}
            aria-label="Thư viện"
            onClose={() => setLibraryOpen(false)}
          >
            {libraryOpen && library}
          </dialog>
          <div className="mobile-nav">
            <button className="icon" aria-label="Thư viện" onClick={() => setLibraryOpen(true)}>
              <PanelLeft />
            </button>
            <button aria-pressed={panel === 'chat'} onClick={() => setPanel('chat')}>
              <MessagesSquare /> Hỏi đáp
            </button>
            <button aria-pressed={panel === 'pdf'} onClick={() => setPanel('pdf')}>
              <BookOpen /> Nguồn
            </button>
          </div>
          <Conversation
            state={state}
            draft={draft}
            disabled={locked}
            ask={ask}
            stop={() => stream.current?.abort()}
            openLibrary={openLibrary}
            switchChat={(thread) => setState(switchThread(state, thread))}
            cite={(turn, source) => {
              setCitationFocus((value) => value + 1)
              setState({
                ...state,
                preview: { id: source.document_id, turn: turn.id, source: source.id },
              })
              setPanel('pdf')
            }}
          />
          {viewed ? (
            <Suspense
              fallback={
                <div className="viewer notice">
                  <LoaderCircle className="spin" /> Đang mở…
                </div>
              }
            >
              <Viewer
                key={viewed.id + viewed.version}
                doc={viewed}
                source={source}
                token={token}
                onExpired={reset}
                citationFocus={citationFocus}
                closeSource={() => setState({ ...state, preview: { id: viewed.id } })}
              />
            </Suspense>
          ) : (
            <div className="viewer notice">
              {processing ? (
                <>
                  <LoaderCircle className="spin" /> Đang đọc tài liệu…
                </>
              ) : (
                <>
                  <FileText /> Xem lỗi đọc tệp trong thư viện.
                </>
              )}
            </div>
          )}
        </main>
      )}
      <dialog className="confirm" ref={confirm} aria-labelledby="remove-heading">
        <h2 id="remove-heading">{removeId ? 'Xóa tài liệu?' : 'Xóa phiên làm việc?'}</h2>
        <p>
          {removeId ? state.docs.find((d) => d.id === removeId)?.name : 'Tất cả tài liệu'}
          {' và các cuộc trò chuyện liên quan sẽ bị xóa. Bạn không thể hoàn tác thao tác này.'}
        </p>
        <div>
          <button className="secondary" onClick={() => confirm.current?.close()}>
            Hủy
          </button>
          <button className="primary destructive" onClick={removeDocument}>
            Xóa
          </button>
        </div>
      </dialog>
    </div>
  )
}
