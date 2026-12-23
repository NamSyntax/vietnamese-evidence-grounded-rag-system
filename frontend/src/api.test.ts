import { describe, expect, it, vi } from 'vitest'
import { readAnswer } from './api'

function stream(input: string) {
  const data = new TextEncoder().encode(input)
  return new ReadableStream<Uint8Array>({
    start(controller) {
      for (const byte of data) controller.enqueue(Uint8Array.of(byte))
      controller.close()
    },
  })
}

describe('answer stream', () => {
  it('joins split Vietnamese characters and handles a final line without a newline', async () => {
    const update = vi.fn()
    const final = { answer: 'Thời hạn [1]', sources: [], status: 'answered', trace: {} }
    const text = [
      { type: 'progress', data: 'Đang kiểm tra' },
      { type: 'content', data: 'Dự thảo' },
      { type: 'final', data: final },
    ]
      .map((event) => JSON.stringify(event))
      .join('\r\n\n')
    expect(await readAnswer(stream(text), update)).toEqual(final)
    expect(update).toHaveBeenCalledTimes(2)
    expect(update).toHaveBeenCalledWith({ type: 'content', data: 'Dự thảo' })
  })

  it.each([
    ['{"type":"content","data":"incomplete"}\n', 'gián đoạn'],
    ['{"type":"error","message":"Dịch vụ dừng"}', 'Dịch vụ dừng'],
    ['{', 'Không đọc được'],
  ])('rejects terminal errors instead of publishing a draft', async (data, message) => {
    await expect(readAnswer(stream(data), vi.fn())).rejects.toThrow(message)
  })
})
