#!/usr/bin/env python3
"""Fetch HTML behind JS challenges (AWS WAF / GoCache and similar) with a real browser.

Used only when a direct curl_cffi request returns a challenge page. One browser
session is reused for many URLs. Soft-fails if Playwright or Chrome is missing,
so the rest of the pipeline can continue.
"""
from __future__ import annotations

import _paths  # noqa: E402
import json
import re
import sys
from pathlib import Path

CHALLENGE_RE = re.compile(
    r'gokuProps|token\.awswaf\.com|AwsWafIntegration|awsWafCookieDomainList|'
    r'id=["\']challenge-container["\']|challenge\.js|'
    r'cdn-cgi/challenge|cf-challenge-running|__cf_chl|'
    r'just a moment\.{0,3}|attention required|checking your browser|'
    r'one moment, please|please verify you are (?:a )?human|'
    r'why have i been blocked|px-captcha|_pxAppId|'
    r'akamaighost|access to this page has been denied',
    re.I,
)

TITLE_RE = re.compile(r'<title[^>]*>([^<]*)</title>', re.I)
CHALLENGE_TITLE_RE = re.compile(
    r'just a moment|one moment|um momento|un momento|einen moment|'
    r'juste un instant|attention required|checking your browser|'
    r'access denied|access to this page has been denied|verify you are',
    re.I,
)

WAF_LIST = Path((_paths.ROOT_S + '/data/waf_browser_shops.json'))


def is_challenge(html: str, status: int | None = None) -> bool:
    """True for a JS/WAF interstitial, not for a normal page that merely sits on Cloudflare."""
    text = html or ''
    title = ''
    m = TITLE_RE.search(text)
    if m:
        title = m.group(1) or ''
    if CHALLENGE_TITLE_RE.search(title):
        return True
    if CHALLENGE_RE.search(text) and (len(text) < 20000 or (status and status in (202, 401, 403, 429, 503))):
        return True
    if status in (202, 403) and any(s in text.lower() for s in (
        'awswaf', 'javascript is disabled', 'challenge-platform', 'captcha',
        'bezpečnostní systémy', 'security systems', 'potvrďte, že jste',
    )):
        return True
    if status in (202, 401, 403) and len(text) < 2000 and 'access denied' in text.lower():
        return True
    return False


def load_waf_shop_ids() -> set:
    """Shop ids that should always use the browser fallback on a full pass."""
    if not WAF_LIST.exists():
        return set()
    try:
        data = json.loads(WAF_LIST.read_text())
    except Exception:
        return set()
    ids = set()
    for row in data.get('shops') or []:
        if isinstance(row, str):
            ids.add(row)
        elif isinstance(row, dict) and row.get('id'):
            ids.add(row['id'])
    ids.update(data.get('ids') or [])
    return ids


class BrowserSession:
    def __init__(self, timeout=45):
        self.timeout = timeout
        self._pw = None
        self._browser = None
        self._context = None
        self._page = None
        self.error = ''

    def __enter__(self):
        self.start()
        return self

    def __exit__(self, exc_type, exc, tb):
        self.close()
        return False

    def start(self) -> bool:
        if self._page:
            return True
        try:
            from playwright.sync_api import sync_playwright
        except Exception as e:
            self.error = f'playwright-import: {e}'
            return False
        try:
            self._pw = sync_playwright().start()
            args = [
                '--no-sandbox',
                '--disable-dev-shm-usage',
                '--disable-blink-features=AutomationControlled',
            ]
            try:
                self._browser = self._pw.chromium.launch(channel='chrome', headless=True, args=args)
            except Exception:
                self._browser = self._pw.chromium.launch(headless=True, args=args)
            self._context = self._browser.new_context(
                locale='en-US',
                viewport={'width': 1280, 'height': 900},
                user_agent=(
                    'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
                    '(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36'
                ),
            )
            self._page = self._context.new_page()
            return True
        except Exception as e:
            self.error = f'playwright-launch: {e}'
            self.close()
            return False

    def get(self, url: str, timeout: int | None = None) -> str:
        """Return page HTML, waiting out a WAF challenge when needed. Empty on failure."""
        if not self._page and not self.start():
            return ''
        t = (timeout or self.timeout) * 1000
        try:
            self._page.goto(url, wait_until='domcontentloaded', timeout=t)
            self._wait_out_challenge(t)
            html = self._page.content() or ''
            if is_challenge(html):
                # one more reload after the token cookie should be set
                try:
                    self._page.wait_for_timeout(1500)
                    self._page.reload(wait_until='domcontentloaded', timeout=t)
                    self._wait_out_challenge(t)
                    html = self._page.content() or ''
                except Exception:
                    pass
            if is_challenge(html):
                return ''
            return html
        except Exception as e:
            self.error = f'get {url}: {e}'
            return ''

    def get_text(self, url: str, timeout: int | None = None) -> str:
        """GET a URL (sitemap/XML/API) using the browser's cookie jar."""
        if not self._page and not self.start():
            return ''
        t = (timeout or self.timeout) * 1000
        try:
            resp = self._context.request.get(url, timeout=t)
            body = resp.text() if resp else ''
            if is_challenge(body, getattr(resp, 'status', None)):
                # solve via a real navigation first, then retry
                self.get(url, timeout=timeout)
                resp = self._context.request.get(url, timeout=t)
                body = resp.text() if resp else ''
            if is_challenge(body, getattr(resp, 'status', None)):
                return ''
            return body or ''
        except Exception as e:
            self.error = f'get_text {url}: {e}'
            return ''

    def _wait_out_challenge(self, timeout_ms: int) -> None:
        try:
            self._page.wait_for_function(
                """() => {
                    const html = document.documentElement ? document.documentElement.innerHTML : '';
                    const title = (document.title || '').toLowerCase();
                    const challenged = html.includes('gokuProps') || html.includes('AwsWafIntegration')
                        || !!document.getElementById('challenge-container')
                        || !!document.querySelector('#cf-challenge-running, .cf-challenge, #px-captcha, #challenge-running')
                        || title.includes('just a moment')
                        || title.includes('one moment')
                        || title.includes('um momento')
                        || title.includes('un momento')
                        || title.includes('einen moment')
                        || title.includes('juste un instant')
                        || title.includes('checking your browser')
                        || title.includes('attention required')
                        || title.includes('access to this page has been denied');
                    const titled = (document.title || '').trim().length > 0;
                    const shop = !!document.querySelector('.item-product, .product-name, .product-list, #content, main, .product');
                    return !challenged && (titled || shop);
                }""",
                timeout=min(timeout_ms, 40000),
            )
            self._page.wait_for_load_state('domcontentloaded', timeout=10000)
        except Exception:
            pass

    def close(self) -> None:
        for obj, fn in (
            (self._context, 'close'),
            (self._browser, 'close'),
            (self._pw, 'stop'),
        ):
            if not obj:
                continue
            try:
                getattr(obj, fn)()
            except Exception:
                pass
        self._page = self._context = self._browser = self._pw = None


def fetch_pages(urls, timeout=45) -> dict:
    """Fetch many URLs in one browser session. Values are HTML (or '')."""
    out = {}
    with BrowserSession(timeout=timeout) as sess:
        if not sess._page:
            print(f'waf_browser: {sess.error}', file=sys.stderr)
            return {u: '' for u in urls}
        for u in urls:
            out[u] = sess.get(u)
    return out
