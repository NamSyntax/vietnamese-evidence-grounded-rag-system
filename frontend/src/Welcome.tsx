import { ArrowRight, FileUp, LoaderCircle } from 'lucide-react'

export function Brand() {
  return (
    <div className="brand">
      <img src="/favicon.svg" alt="" />
      VietRAG
    </div>
  )
}

export function Welcome({
  busy,
  choose,
  demo,
}: {
  busy: boolean
  choose: () => void
  demo: () => void
}) {
  return (
    <main className="welcome">
      <header>
        <Brand />
        <span>Hỏi đáp tài liệu tiếng Việt</span>
      </header>
      <div className="entry">
        <div className="entry-copy">
          <h1>
            Hỏi tài liệu.
            <br />
            <em>Xem tận nguồn.</em>
          </h1>
          <p>
            Đặt câu hỏi trên một hay nhiều tệp PDF. Mỗi trích dẫn đưa bạn đến đúng đoạn trên trang gốc.
          </p>
          <div className="entry-actions">
            <button className="primary" onClick={choose} disabled={busy}>
              {busy ? <LoaderCircle className="spin" /> : <FileUp />} Tải PDF lên
            </button>
            <button className="demo" onClick={demo} disabled={busy}>
              Thử tài liệu mẫu <ArrowRight />
            </button>
          </div>
          <small>Kéo thả tệp vào trang này để bắt đầu.</small>
        </div>
        <div className="illustration" aria-hidden="true">
          <div className="sheet back" />
          <div className="sheet middle" />
          <div className="sheet paper">
            <div className="paper-head">
              <span>V</span>
              <span>01</span>
            </div>
            <div className="lines" />
            <div className="lines" />
            <div className="mark">
              <div className="lines" />
            </div>
            <div className="lines" />
            <div className="ribbon" />
          </div>
          <span className="pullquote">“</span>
          <span className="folio">[1]</span>
        </div>
      </div>
    </main>
  )
}
