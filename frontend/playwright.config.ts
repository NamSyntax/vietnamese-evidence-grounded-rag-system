import { defineConfig } from '@playwright/test'

export default defineConfig({
  testDir: './e2e',
  timeout: 90_000,
  expect: { timeout: 30_000 },
  use: { baseURL: process.env.BASE_URL ?? 'http://127.0.0.1:8000' },
  projects: [
    { name: 'desktop', use: { viewport: { width: 1366, height: 840 } } },
    { name: 'mobile', use: { viewport: { width: 390, height: 844 }, hasTouch: true, isMobile: true } },
  ],
})
