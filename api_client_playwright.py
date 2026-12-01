""" Collects cars data from OLX """
import argparse
import os
import re
import sys
import time
import numpy as np
import pandas as pd
from bs4 import BeautifulSoup
from playwright.sync_api import Page, sync_playwright
from playwright_stealth import Stealth

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

DATE_PATTERN = re.compile(
    r"(?:Сегодня\s+в\s+\d{1,2}:\d{2}|Вчера\s+в\s+\d{1,2}:\d{2}|\d{1,2}\s+[а-яё]+\s+\d{4}(?:\s+г\.)?)",
    flags=re.IGNORECASE,
)

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
)
BLOCKED_RESOURCES = {"image", "media", "font"}


def parse_listing_page(html: str) -> list[tuple[str, str]]:
    """Get url, creation_date from the main page"""
    soup = BeautifulSoup(html, "html.parser")
    cards = soup.select("div.css-1apmciz")
    items: list[tuple[str, str]] = []

    for card in cards:
        link = card.select_one("a.css-1tqlkj0")
        href = link.get("href") if link else None
        if not href:
            continue

        item_url = href if href.startswith("http") else f"https://www.olx.kz{href}"
        desc_el = card.select_one("div.css-acsxuw")
        desc_text = desc_el.get_text(" ", strip=True) if desc_el else ""

        m = DATE_PATTERN.search(desc_text)
        post_time = m.group(0).strip() if m else ""
        items.append((item_url, post_time))

    return items


def parse_detail_page(html: str, post_time: str) -> dict:
    """Parsing each page for info"""
    soup = BeautifulSoup(html, "html.parser")
    record: dict = {"дата_создания": post_time}

    for p_tag in soup.find_all("p", class_="css-13x8d99"):
        text = p_tag.get_text(" ", strip=True)
        if ":" not in text:
            continue
        col, val = text.split(":", 1)
        col = col.strip().lower().replace(".", "").replace(" ", "_")
        val = val.strip().lower()
        if col:
            record[col] = val

    desc_parts = [d.get_text(" ", strip=True).lower() for d in soup.find_all("div", class_="css-19duwlz")]
    if desc_parts:
        record["описание"] = " ".join(desc_parts)

    return record


def fetch_html(page: Page, url: str, timeout: int = 20, retries: int = 3) -> str | None:
    """Opens pages in browser with retries"""
    for attempt in range(1, retries + 1):
        try:
            resp = page.goto(url, timeout=timeout * 1000, wait_until="domcontentloaded")
            status = resp.status if resp else None
            if status == 200:
                return page.content()
            print(f"{url}, status: {status}, {attempt}/{retries} retries")
        except Exception as exc:
            print(f"{url}, status: {status}, {attempt}/{retries} retries") #To catch 403 errors
        if attempt < retries:
            time.sleep(min(2.0 * attempt, 6.0))

    return None


def collect_records(
    page: Page,
    limit: int | None = None,
    start_page: int = 1,
    max_pages: int = 20,
    base_url_template: str = "https://www.olx.kz/transport/legkovye-avtomobili/alma-ata/?page={page}",
    sleep_min: float = 0.2,
    sleep_max: float = 1.2,
) -> pd.DataFrame:
    """Collect listings

    Args:
        page: Page to make queries to
        limit: Max number of records, None to collect everything
        start_page: Starting page url
        max_pages: Pagination
        base_url_template: Template for each listing's url
        sleep_min / sleep_max: min/max sleeping time
    """
    records: list[dict] = []
    seen_urls: set[str] = set()

    for page_num in range(start_page, start_page + max_pages):
        if limit is not None and len(records) >= limit:
            break

        page_url = base_url_template.format(page=page_num)
        html = fetch_html(page, page_url)
        print(f"goto page {page_num}: {'200 (ok)' if html else 'failed'}")
        if not html:
            continue

        items = parse_listing_page(html)
        if not items:
            break

        for cur_url, post_time in items:
            if limit is not None and len(records) >= limit:
                break
            if cur_url in seen_urls:
                continue
            seen_urls.add(cur_url)

            detail_html = fetch_html(page, cur_url)
            if not detail_html:
                continue

            rec = parse_detail_page(detail_html, post_time)
            records.append(rec)

            pause = float(np.clip(abs(np.random.randn()), sleep_min, sleep_max))
            time.sleep(pause)

        pause_page = float(np.clip(abs(np.random.randn()), sleep_min, sleep_max))
        time.sleep(pause_page)

    return pd.DataFrame(records)


def main() -> None:
    parser = argparse.ArgumentParser(description="Сбор объявлений OLX.kz (Playwright)")
    parser.add_argument("--limit", type=int, default=None, help="сколько записей собрать (например, 5)")
    parser.add_argument("--start-page", type=int, default=1, help="начальная страница")
    parser.add_argument("--max-pages", type=int, default=20, help="максимум страниц каталога")
    parser.add_argument("--out", default="data/Cars_data_olx.csv", help="путь для сохранения CSV")
    parser.add_argument("--headed", action="store_true", help="показывать окно браузера")
    args = parser.parse_args()

    stealth = Stealth()
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=not args.headed)
        context = browser.new_context(
            user_agent=USER_AGENT,
            locale="ru-RU",
            viewport={"width": 1366, "height": 768},
        )
        stealth.use_sync(context)

        page = context.new_page()

        try:
            df = collect_records(
                page,
                limit=args.limit,
                start_page=args.start_page,
                max_pages=args.max_pages,
            )
        finally:
            context.close()
            browser.close()

    out_dir = os.path.dirname(args.out)
    if out_dir:
        os.makedirs(out_dir, exist_ok=True)

    df.to_csv(args.out, index=False, encoding="utf-8-sig")
    print(f"Collected: {len(df)}, cols: {len(df.columns)}")
    print(f"Saved in: {args.out}")


if __name__ == "__main__":
    main()
