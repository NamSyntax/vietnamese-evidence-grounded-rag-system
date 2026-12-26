import { expect, test } from '@playwright/test'

test('one citation spans two pages, then abstains when page two is removed', async ({ page }, info) => {
  const mobile = info.project.name === 'mobile'
  const button = (name: string) => page.getByRole('button', { name, exact: true })
  const question = 'Thư viện giữ sách đã đặt cho bạn đọc trong bao nhiêu giờ?'
  const ask = async () => {
    await page.getByRole('textbox', { name: 'Câu hỏi' }).fill(question)
    await button('Gửi câu hỏi').click()
  }
  const checkPage = async (number: number, phrase: string) => {
    await expect(page.getByLabel('Trang PDF', { exact: true })).toHaveValue(String(number))
    const line = page.locator('.pdf-text').getByText(phrase)
    await expect(line).toBeInViewport()
    // Check the actual text coordinates rather than the presence of any yellow rectangle.
    const box = await line.boundingBox()
    const mark = await page.locator('.pdf-page .highlight').last().boundingBox()
    if (!box || !mark) throw new Error('Missing citation or PDF text layer')
    expect(mark.x).toBeLessThanOrEqual(box.x + box.width / 2)
    expect(mark.x + mark.width).toBeGreaterThanOrEqual(box.x + box.width / 2)
    expect(mark.y).toBeLessThanOrEqual(box.y + box.height / 2)
    expect(mark.y + mark.height).toBeGreaterThanOrEqual(box.y + box.height / 2)
  }

  await page.goto('/')
  await page.locator('input[type=file]').setInputFiles('../data/across-pages.pdf')
  await ask()
  await expect(page.locator('.answer-text')).toContainText('48 giờ')
  await page.locator('.answer-text .cite').click()
  await checkPage(1, 'Thư viện giữ sách đã đặt cho bạn đọc trong')
  await button('Trang 2').click()
  await checkPage(2, '48 giờ kể từ khi gửi thông báo nhận sách.')
  await button('Trang 1').click()
  await checkPage(1, 'Thư viện giữ sách đã đặt cho bạn đọc trong')

  if (mobile) await button('Thư viện').click()
  await page.locator('.file summary').click()
  const chooser = page.waitForEvent('filechooser')
  await button('Thay tài liệu').click()
  await (await chooser).setFiles('../data/first-page.pdf')
  await expect(page.locator('.viewer h2')).toHaveText('first-page.pdf')
  await expect(page.locator('.turn, .evidence, .highlight')).toHaveCount(0)
  await ask()
  await expect(page.locator('.answer-status')).toHaveText('Chưa đủ căn cứ')
  await expect(page.locator('.answer-text')).not.toContainText('48 giờ')
  await expect(page.locator('.cite, .source-list, .evidence, .highlight')).toHaveCount(0)

  if (mobile) await button('Thư viện').click()
  await button('Xóa phiên làm việc').click()
  await button('Xóa').click()
  await expect(button('Thử tài liệu mẫu')).toBeVisible()
})
