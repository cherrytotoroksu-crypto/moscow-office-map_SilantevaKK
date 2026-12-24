from playwright.sync_api import sync_playwright

with sync_playwright() as p:
    browser = p.chromium.launch(channel='chrome', headless=False)
    try:
        page = browser.new_page()
        page.goto('https://stone.ru/catalog/offices', wait_until='domcontentloaded', timeout=60000)
        for offset in ['0', None, '12']:
            result = page.evaluate("""async offset => {
              const q = new URLSearchParams({'filter[direction]':'1,4', 'filter[status]':'1',
                sort:'lots.selling_price', per_page:'12'});
              if (offset !== null) q.set('from', offset);
              const r = await fetch('/api/lots?' + q, {signal: AbortSignal.timeout(20000)});
              const body = await r.text();
              if (!r.ok) return {status:r.status, error:body.slice(0,600)};
              const d = JSON.parse(body);
              return {status:r.status, count:d.data?.length, total:d.meta?.total};
            }""", offset)
            print(offset, result, flush=True)
    finally:
        browser.close()
