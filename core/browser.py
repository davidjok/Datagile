"""Wrapper de Playwright."""
from playwright.async_api import async_playwright
import config


class BrowserSession:
    def __init__(self):
        self.playwright = None
        self.browser    = None
        self.context    = None
        self.page       = None

    async def start(self):
        self.playwright = await async_playwright().start()
        self.browser    = await self.playwright.chromium.launch(
            headless=not config.MODO_VISIBLE
        )
        self.context = await self.browser.new_context()
        self.page    = await self.context.new_page()
        self.page.set_default_timeout(config.TIMEOUT_MS)
        return self.page

    async def close(self):
        if self.browser:
            await self.browser.close()
        if self.playwright:
            await self.playwright.stop()
