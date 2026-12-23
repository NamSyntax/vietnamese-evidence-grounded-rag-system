// @vitest-environment jsdom
import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, it, vi } from 'vitest'
import { CitedAnswer } from './Conversation'

it('only makes references from the final source set interactive, keeping PDF text inert', async () => {
  const pick = vi.fn()
  const source = {
    id: 1,
    document_id: 'a',
    name: 'Sổ tay',
    heading: 'Mục 1',
    version: 'v1',
    text: 'Nguồn',
    regions: [],
  }
  render(
    <CitedAnswer
      pick={pick}
      result={{
        status: 'answered',
        answer: '<em>Trích dẫn</em> [1] [99]',
        sources: [source],
        trace: {},
      }}
    />,
  )
  expect(screen.getAllByRole('button')).toHaveLength(1)
  expect(screen.getByText(/<em>/).querySelector('em')).toBeNull()
  await userEvent.click(screen.getByRole('button', { name: 'Mở nguồn 1 trong Sổ tay' }))
  expect(pick).toHaveBeenCalledWith(source)
})
