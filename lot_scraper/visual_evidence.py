"""Локальные снимки публичного каталога и текст для проверки пропущенных карточек."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import tempfile
from datetime import datetime
from urllib.parse import urlparse

from playwright.sync_api import sync_playwright

HERE = Path(__file__).resolve().parent

# Текст только тех узлов, которые попадают в текущий экран.
VISIBLE_TEXT = """selector => {
  const root = document.querySelector(selector);
  if (!root) return '';
  const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
  const lines = [];
  for (let node; (node = walker.nextNode());) {
    const text = node.textContent.trim();
    const parent = node.parentElement;
    if (!text || !parent || /^(SCRIPT|STYLE|NOSCRIPT|INPUT|TEXTAREA)$/.test(parent.tagName)) continue;
    const style = getComputedStyle(parent);
    if (style.visibility === 'hidden' || style.display === 'none') continue;
    const range = document.createRange();
    range.selectNodeContents(node);
    if ([...range.getClientRects()].some(r => r.width && r.height && r.bottom > 0 &&
        r.right > 0 && r.top < innerHeight && r.left < innerWidth)) lines.push(text);
  }
  return lines.join('\\n');
}"""


def capture(url, folder, selector='body', more=None, steps=30, headed=False, dismiss=None, inspect=None, close=None):
    if urlparse(url).scheme != 'https':
        raise ValueError('Нужен публичный HTTPS-адрес')
    pages, seen = [], set()
    with sync_playwright() as playwright:
        try:
            browser = playwright.chromium.launch(channel='chrome', headless=not headed)
        except Exception:
            browser = playwright.chromium.launch(headless=not headed)
        try:
            page = browser.new_page(viewport={'width': 1440, 'height': 1000})
            page.goto(url, wait_until='domcontentloaded', timeout=45000)
            page.wait_for_selector(selector, timeout=15000)
            page.wait_for_timeout(1500)
            if dismiss:
                button = page.locator(dismiss).first
                if button.count() and button.is_visible():
                    button.click(timeout=5000)
                    page.locator('[role="dialog"][aria-modal="true"]:visible').first.wait_for(state='hidden', timeout=10000)

            if inspect:
                if not close:
                    raise ValueError('Для просмотра карточек нужен селектор закрытия')
                cards = page.locator(inspect)
                for i in range(min(cards.count(), steps)):
                    card = cards.nth(i)
                    card.scroll_into_view_if_needed(timeout=7000)
                    hook = card.get_attribute('href')
                    card.evaluate('(element) => element.click()')
                    if hook and hook.startswith('#') and hook[1:].isalnum():
                        dialog = page.locator(f'[role="dialog"][data-tooltip-hook="{hook}"]:visible').first
                    else:
                        dialog = page.locator('[role="dialog"]:visible').first
                    dialog.wait_for(state='visible', timeout=10000)
                    page.wait_for_timeout(500)
                    name = f'view-{len(pages) + 1:03d}.png'
                    page.screenshot(path=str(folder / name))
                    pages.append({'image': name, 'url': page.url,
                                  'dom_text': page.evaluate(VISIBLE_TEXT, selector),
                                  'dialog_text': dialog.inner_text(),
                                  'card_index': i})
                    closer = dialog.locator(close).first
                    closer.evaluate('(element) => element.click()')
                    dialog.wait_for(state='hidden', timeout=10000)
                return pages, cards.count() > steps
            stable = 0
            for _ in range(steps):
                text = page.evaluate(VISIBLE_TEXT, selector)
                image = page.screenshot()
                digest = hashlib.sha256(text.encode() + image).hexdigest()
                if digest not in seen:
                    name = f'view-{len(pages) + 1:03d}.png'
                    (folder / name).write_bytes(image)
                    pages.append({'image': name, 'url': page.url, 'dom_text': text})
                    seen.add(digest)
                if more:
                    button = page.locator(more).first
                    if button.count() and button.is_visible() and button.is_enabled():
                        button.click(timeout=5000)
                        page.wait_for_timeout(1500)
                        stable = 0
                        continue
                before = page.evaluate('window.scrollY')
                page.mouse.wheel(0, 750)
                page.wait_for_timeout(1000)
                after = page.evaluate('window.scrollY')
                stable = stable + 1 if before == after else 0
                if stable >= 3:
                    break
            return pages, stable < 3
        finally:
            browser.close()


def recognize(folder):
    if os.name != 'nt':
        raise RuntimeError('Локальное распознавание Windows доступно только в Windows')
    from windows_ocr import recognize_folder
    return recognize_folder(folder)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('url')
    parser.add_argument('--selector', default='body', help='CSS-селектор области текста')
    parser.add_argument('--more', help='CSS-селектор кнопки загрузки следующих карточек')
    parser.add_argument('--steps', type=int, default=30)
    parser.add_argument('--headed', action='store_true')
    parser.add_argument('--dismiss', help='Селектор закрытия начального окна')
    parser.add_argument('--inspect', help='Селектор кнопок просмотра карточек')
    parser.add_argument('--close', help='Селектор закрытия карточки для --inspect')
    parser.add_argument('--no-ocr', action='store_true')
    parser.add_argument('--output', type=Path, default=HERE / 'evidence')
    args = parser.parse_args()
    if args.steps < 1:
        parser.error('--steps должен быть положительным')
    args.output.mkdir(parents=True, exist_ok=True)
    folder = Path(tempfile.mkdtemp(prefix=datetime.now().strftime('%Y%m%d-%H%M%S-'), dir=args.output)).resolve()
    pages, limited = capture(args.url, folder, args.selector, args.more, args.steps, args.headed,
                             args.dismiss, args.inspect, args.close)
    report = {'url': args.url, 'captured_at': datetime.now().isoformat(),
              'step_limit_reached': limited, 'views': pages}
    if not args.no_ocr:
        try:
            report['ocr'] = recognize(folder)
        except (RuntimeError, OSError, ImportError, ValueError) as exc:
            report['ocr_error'] = str(exc)
    (folder / 'report.json').write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(folder)


if __name__ == '__main__':
    main()
