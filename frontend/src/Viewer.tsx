import { useEffect, useRef, useState } from 'react'
import {
  ChevronLeft,
  ChevronRight,
  FileText,
  LoaderCircle,
  Minus,
  Plus,
  RefreshCcw,
  Scan,
  X,
} from 'lucide-react'
import {
  getDocument,
  GlobalWorkerOptions,
  TextLayer,
  type PDFDocumentProxy,
  type RenderTask,
} from 'pdfjs-dist'
import worker from 'pdfjs-dist/build/pdf.worker.min.mjs?url'
import { ApiError, pdf, type DocumentInfo, type Region, type Source } from './api'
import { sourcePages } from './workspace'

GlobalWorkerOptions.workerSrc = worker

interface ViewerProps {
  token: string
  doc: DocumentInfo
  source?: Source
  citationFocus: number
  closeSource: () => void
  onExpired: () => void
}

interface PageProps {
  file: PDFDocumentProxy
  page: number
  zoom: number
  source?: Source
  citationFocus: number
}

function highlight({ rect: [x0, y0, x1, y1] }: Region) {
  return {
    left: x0 * 100 + '%',
    top: y0 * 100 + '%',
    width: (x1 - x0) * 100 + '%',
    height: (y1 - y0) * 100 + '%',
  }
}

function Page({ file, page, zoom, source, citationFocus }: PageProps) {
  const canvas = useRef<HTMLCanvasElement>(null)
  const text = useRef<HTMLDivElement>(null)
  const wrapper = useRef<HTMLDivElement>(null)
  const [width, setWidth] = useState(0)
  const [error, setError] = useState(false)
  const [height, setHeight] = useState(0)
  const size = Math.floor(width * zoom)
  const regions = source?.regions.filter((region) => region.page === page) ?? []

  useEffect(() => {
    const observer = new ResizeObserver(([entry]) => {
      if (entry.contentRect.width) setWidth(entry.contentRect.width)
    })
    observer.observe(wrapper.current!)
    return () => observer.disconnect()
  }, [])

  useEffect(() => {
    if (!size) return
    let obsolete = false
    let render: RenderTask | undefined
    let layer: TextLayer | undefined
    const bitmap = canvas.current!
    const container = text.current!
    const load = async () => {
      const pdfPage = await file.getPage(page)
      if (obsolete) return
      const scale = size / pdfPage.getViewport({ scale: 1 }).width
      const viewport = pdfPage.getViewport({ scale })
      const ratio = Math.min(
        window.devicePixelRatio || 1,
        2,
        Math.sqrt(12_000_000 / (viewport.width * viewport.height)),
      )
      bitmap.width = Math.ceil(viewport.width * ratio)
      bitmap.height = Math.ceil(viewport.height * ratio)
      setHeight(viewport.height)
      render = pdfPage.render({ canvas: bitmap, viewport, transform: [ratio, 0, 0, ratio, 0, 0] })
      await render.promise
      if (obsolete) return
      container.style.setProperty('--total-scale-factor', String(scale * pdfPage.userUnit))
      layer = new TextLayer({ textContentSource: pdfPage.streamTextContent(), container, viewport })
      // A scan may be renderable even when it has no selectable text.
      await layer.render().catch(() => {})
    }
    setError(false)
    load().catch(() => {
      if (!obsolete) setError(true)
    })
    return () => {
      obsolete = true
      render?.cancel()
      layer?.cancel()
      container.replaceChildren()
    }
  }, [file, page, size])

  useEffect(() => {
    const viewer = wrapper.current!
    const target = viewer.querySelector<HTMLElement>('.highlight')
    viewer.scrollTop = target ? Math.max(0, target.offsetTop - viewer.clientHeight / 4) : 0
    viewer.scrollLeft = target ? Math.max(0, target.offsetLeft - viewer.clientWidth / 5) : 0
  }, [height, source, page, citationFocus])

  return (
    <div className="pdf-scroll" ref={wrapper}>
      {error && <p role="alert">Không thể hiển thị trang này.</p>}
      <div
        className="pdf-page"
        style={{ width: size, height, visibility: error ? 'hidden' : 'visible' }}
      >
        <canvas aria-label={'Trang PDF ' + page} ref={canvas} />
        <div className="pdf-text" ref={text} />
        {regions.map((region, i) => (
          <div key={i} aria-hidden="true" className="highlight" style={highlight(region)} />
        ))}
      </div>
    </div>
  )
}

export default function Viewer({
  token,
  doc,
  source,
  closeSource,
  onExpired,
  citationFocus,
}: ViewerProps) {
  const [file, setFile] = useState<PDFDocumentProxy>()
  const [failed, setFailed] = useState(false)
  const [attempt, retry] = useState(0)
  const [page, setPage] = useState(1)
  const [zoom, setZoom] = useState(1)
  const [pageInput, setPageInput] = useState('1')
  const pages = source && sourcePages(source)
  const region = source?.regions.find((r) => r.page === page)

  useEffect(() => {
    const controller = new AbortController()
    let task: ReturnType<typeof getDocument> | undefined
    setFailed(false)
    const open = async () => {
      const data = await pdf(token, doc, controller.signal)
      if (controller.signal.aborted) return
      const assets = new URL('/assets/pdfjs/', window.location.href).href
      task = getDocument({
        data,
        cMapUrl: assets + 'cmaps/',
        cMapPacked: true,
        iccUrl: assets + 'iccs/',
        standardFontDataUrl: assets + 'standard_fonts/',
        wasmUrl: assets + 'wasm/',
      })
      const result = await task.promise
      if (!controller.signal.aborted) setFile(result)
    }
    open().catch((error) => {
      if (controller.signal.aborted) return
      if (error instanceof ApiError && error.status === 401) onExpired()
      else setFailed(true)
    })
    return () => {
      controller.abort()
      void task?.destroy()
    }
    // Parent keys the viewer by document ID and version, not by polling snapshots.
  }, [token, doc.id, doc.version, attempt, onExpired])

  useEffect(() => {
    if (source?.regions.length) setPage(source.regions[0].page)
  }, [source, citationFocus])

  useEffect(() => {
    setPageInput(String(page))
  }, [page])

  function selectPage() {
    const n = Number(pageInput)
    if (file && Number.isInteger(n) && n >= 1 && n <= file.numPages) setPage(n)
    else setPageInput(String(page))
  }

  return (
    <section className="viewer" aria-label="Tài liệu gốc">
      <header className="panel-heading">
        <FileText size={18} />
        <h2 className="ellipsis" title={doc.name}>
          {doc.name}
        </h2>
        <span className="version" title={String(doc.version)}>
          Bản {String(doc.version).slice(0, 6)}
        </span>
      </header>
      {source && (
        <aside className="evidence">
          <div>
            <span className="source-index">{source.id}</span>
            <strong className="ellipsis">{source.heading || 'Trích dẫn'}</strong>
            {region?.ocr && <small>OCR</small>}
            <button className="icon" aria-label="Đóng trích dẫn" onClick={closeSource}>
              <X />
            </button>
          </div>
          <blockquote>{source.text}</blockquote>
          {!!pages?.length && (
            <div className="page-list">
              {pages.map((p) => (
                <button
                  key={p}
                  aria-current={page === p ? 'page' : undefined}
                  onClick={() => setPage(p)}
                >
                  Trang {p}
                </button>
              ))}
              {region?.label && region.label !== String(page) && !/^(19|20)\d\d$/.test(region.label) && (
                <small>Trang in {region.label}</small>
              )}
            </div>
          )}
        </aside>
      )}
      {file ? (
        <>
          <div className="pdf-tools">
            <button
              className="icon"
              aria-label="Trang trước"
              onClick={() => setPage(page - 1)}
              disabled={page === 1}
            >
              <ChevronLeft />
            </button>
            <input
              aria-label="Trang PDF"
              inputMode="numeric"
              value={pageInput}
              onChange={(event) => setPageInput(event.target.value)}
              onFocus={(event) => event.target.select()}
              onBlur={selectPage}
              onKeyDown={(event) => {
                if (event.key === 'Enter') event.currentTarget.blur()
              }}
            />
            <span>/ {file.numPages}</span>
            <button
              className="icon"
              aria-label="Trang sau"
              onClick={() => setPage(page + 1)}
              disabled={page >= file.numPages}
            >
              <ChevronRight />
            </button>
            <div className="toolbar">
              <button
                className="icon"
                aria-label="Thu nhỏ"
                disabled={zoom <= 0.5}
                onClick={() => setZoom(zoom - 0.25)}
              >
                <Minus />
              </button>
              <span>{Math.round(zoom * 100)}%</span>
              <button
                className="icon"
                aria-label="Phóng to"
                disabled={zoom >= 3}
                onClick={() => setZoom(zoom + 0.25)}
              >
                <Plus />
              </button>
              <button
                className="icon"
                title="Vừa chiều rộng"
                aria-label="Vừa chiều rộng"
                onClick={() => setZoom(1)}
              >
                <Scan />
              </button>
            </div>
          </div>
          <Page
            key={page}
            file={file}
            page={page}
            zoom={zoom}
            source={source}
            citationFocus={citationFocus}
          />
        </>
      ) : failed ? (
        <div className="notice" role="alert">
          Không thể mở PDF.
          <button className="secondary" onClick={() => retry(attempt + 1)}>
            <RefreshCcw /> Thử lại
          </button>
        </div>
      ) : (
        <div className="notice" role="status">
          <LoaderCircle className="spin" /> Đang mở PDF…
        </div>
      )}
    </section>
  )
}
