import {
  AlertTriangle,
  ChevronDown,
  Eye,
  FileUp,
  LoaderCircle,
  LogOut,
  Plus,
  RefreshCcw,
  Trash2,
  X,
} from 'lucide-react'
import type { DocumentInfo } from './api'
import { Brand } from './Welcome'
import { indexing, ready, selected, type Workspace } from './workspace'

interface LibraryProps {
  state: Workspace
  locked: boolean
  uploading: boolean
  upload: (id?: string) => void
  remove: (id?: string) => void
  view: (id: string) => void
  exclude: (ids: string[]) => void
  close: () => void
  demo: () => void
  viewed?: string
}

function DocumentStatus({ doc }: { doc: DocumentInfo }) {
  if (doc.status === 'failed') return <small className="danger">Không đọc được</small>
  if (indexing(doc))
    return (
      <small>
        <LoaderCircle className="spin" size={13} /> {doc.status === 'queued' ? 'Đang chờ' : 'Đang đọc…'}
      </small>
    )
  return (
    <small>
      {doc.pages} trang {doc.ocr_pages.length > 0 && '· OCR'}
      {doc.status === 'partial' && <span className="warning">Đọc một phần</span>}
    </small>
  )
}

export default function Library({
  state,
  locked,
  uploading,
  upload,
  remove,
  view,
  exclude,
  close,
  demo,
  viewed,
}: LibraryProps) {
  const count = selected(state).length
  const all = count === state.docs.filter(ready).length

  return (
    <>
      <div className="library-head">
        <Brand />
        <button className="icon library-close" aria-label="Đóng thư viện" onClick={close}>
          <X />
        </button>
      </div>
      <div className="library-controls">
        <button className="primary" onClick={() => upload()} disabled={locked}>
          {uploading ? <LoaderCircle className="spin" /> : <Plus />} Thêm tài liệu
        </button>
        <div className="scope-heading">
          <h2>
            Thư viện <span>{state.docs.length}</span>
          </h2>
          <button
            disabled={locked || !state.docs.some(ready)}
            onClick={() => exclude(all ? state.docs.filter(ready).map((d) => d.id) : [])}
          >
            {all ? 'Bỏ chọn' : 'Chọn hết'}
          </button>
        </div>
      </div>
      <div className="files">
        {state.docs.map((doc) => {
          const checked = ready(doc) && !state.excluded.includes(doc.id)
          const pending = indexing(doc)
          return (
            <article key={doc.id} className={'file' + (viewed === doc.id ? ' viewed' : '')}>
              <div className="file-heading">
                <input
                  type="checkbox"
                  disabled={locked || !ready(doc)}
                  checked={checked}
                  aria-label={'Hỏi trên ' + doc.name}
                  onChange={() =>
                    exclude(
                      checked
                        ? [...state.excluded, doc.id]
                        : state.excluded.filter((id) => id !== doc.id),
                    )
                  }
                />
                <button
                  className="file-title"
                  disabled={!ready(doc)}
                  title={doc.name}
                  onClick={() => view(doc.id)}
                >
                  <span>{doc.name}</span>
                  <DocumentStatus doc={doc} />
                </button>
              </div>
              <details>
                <summary>
                  <ChevronDown size={13} /> Chi tiết
                </summary>
                <div className="file-details">
                  {doc.chunks > 0 && (
                    <span>
                      {doc.chunks} đoạn · Bản {String(doc.version).slice(0, 8)}
                    </span>
                  )}
                  {!!doc.ocr_pages.length && <span>OCR trang {doc.ocr_pages.join(', ')}</span>}
                  {doc.error && <span className="danger">{doc.error}</span>}
                  {doc.warnings.map((warning, index) => (
                    <span className="warning" key={index}>
                      <AlertTriangle size={13} /> {warning}
                    </span>
                  ))}
                  {ready(doc) && (
                    <button onClick={() => view(doc.id)}>
                      <Eye /> Mở PDF
                    </button>
                  )}
                  {!pending && (
                    <button disabled={locked} onClick={() => upload(doc.id)}>
                      {doc.status === 'failed' ? <RefreshCcw /> : <FileUp />}
                      {doc.status === 'failed' ? 'Chọn lại tệp' : 'Thay tài liệu'}
                    </button>
                  )}
                  <button className="danger" disabled={locked} onClick={() => remove(doc.id)}>
                    <Trash2 /> {pending ? 'Hủy và xóa' : 'Xóa tài liệu'}
                  </button>
                </div>
              </details>
              {doc.error && (
                <p role="alert" className="danger file-error">
                  {doc.error}
                </p>
              )}
            </article>
          )
        })}
      </div>
      <div className="library-footer">
        <button disabled={locked} onClick={demo}>
          <FileUp /> Thêm tài liệu mẫu
        </button>
        <button disabled={locked} onClick={() => remove()}>
          <LogOut /> Xóa phiên làm việc
        </button>
      </div>
    </>
  )
}
