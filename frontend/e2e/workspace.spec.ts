import { readFile } from 'node:fs/promises'
import { expect, test } from '@playwright/test'

// Run against an isolated, live backend with the built UI. No intercepted requests.
test('demo → question → inspect cited page → delete → reload', async ({ page }, info) => {
  const mobile = info.project.name === 'mobile'
  const errors: string[] = []
  page.on('pageerror', (error) => errors.push(error.message))
  await page.goto('/')
  const button = (name: string | RegExp) =>
    page.getByRole('button', { name, exact: typeof name === 'string' })
  await button('Thử tài liệu mẫu').click()
  await button(/Mỗi năm nhân viên/).click()
  await expect(page.locator('.answer-text .cite').first()).toBeVisible()
  await page.locator('.answer-text .cite').first().click()
  const quote = page.locator('.evidence blockquote')
  await expect(quote).not.toBeEmpty()
  const mark = page.locator('.pdf-page .highlight').first()
  await expect(mark).toBeInViewport()
  await expect(page.locator('.pdf-page canvas')).toBeVisible()
  await expect(page.getByRole('alert')).toHaveCount(0)
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true)
  if (mobile) await button('Thư viện').click()
  await page.locator('.file summary').first().click()
  await button('Xóa tài liệu').click()
  await page
    .getByRole('dialog', { name: 'Xóa tài liệu?' })
    .getByRole('button', { name: 'Xóa', exact: true })
    .click()
  await expect(button('Thử tài liệu mẫu')).toBeVisible()
  await page.reload()
  await expect(button('Thử tài liệu mẫu')).toBeVisible()
  await expect(page.locator('.answer-text, .pdf-page, .file')).toHaveCount(0)
  expect(errors).toEqual([])
})

test('replace a cited PDF and reset the session', async ({ page }, info) => {
  const mobile = info.project.name === 'mobile'
  const button = (name: string) => page.getByRole('button', { name, exact: true })
  const document = '../data/handbook.pdf'
  await page.goto('/')
  await page.locator('input[type=file]').setInputFiles(document)
  await page
    .getByRole('textbox', { name: 'Câu hỏi' })
    .fill('Mỗi năm nhân viên được nghỉ phép bao nhiêu ngày?')
  await button('Gửi câu hỏi').click()
  const cite = page.locator('.answer-text .cite').first()
  await expect(cite).toBeVisible()
  await page.getByRole('textbox', { name: 'Câu hỏi' }).fill('Nội dung từ bản cũ')
  await cite.click()
  await expect(page.locator('.highlight').first()).toBeInViewport()
  await button('Trang sau').click()
  await expect(page.getByLabel('Trang PDF', { exact: true })).toHaveValue('2')
  if (mobile) await button('Hỏi đáp').click()
  await cite.click()
  await expect(page.getByLabel('Trang PDF', { exact: true })).toHaveValue('1')
  if (mobile) await button('Thư viện').click()
  await page.locator('.file summary').click()
  const chooser = page.waitForEvent('filechooser')
  await button('Thay tài liệu').click()
  await (
    await chooser
  ).setFiles({ name: 'Sổ tay mới.pdf', mimeType: 'application/pdf', buffer: await readFile(document) })
  if (mobile) await button('Nguồn').click()
  await expect(page.locator('.viewer h2')).toHaveText('Sổ tay mới.pdf')
  await expect(page.locator('.pdf-page canvas')).toBeVisible()
  await expect(page.locator('.answer-text, .highlight, .evidence')).toHaveCount(0)
  await expect(page.locator('textarea')).toHaveValue('')
  if (mobile) await button('Thư viện').click()
  await button('Xóa phiên làm việc').click()
  await button('Xóa').click()
  await expect(button('Thử tài liệu mẫu')).toBeVisible()
})
