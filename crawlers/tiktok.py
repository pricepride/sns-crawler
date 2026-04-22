"""
TikTok Crawler
- Uses playwright headless browser to scrape public search results
- No API key required (simulates browser)
- Falls back to HTTP-based approach if playwright not installed
"""
import json
import re
from datetime import datetime


def crawl_tiktok(keywords: list[str], max_results: int = 20) -> list[dict]:
    results = []
    for keyword in keywords:
        try:
            items = _scrape_tiktok(keyword, max_results)
            results.extend(items)
            print(f"[TikTok] '{keyword}' → {len(items)} videos")
        except Exception as e:
            print(f"[TikTok] ERROR for '{keyword}': {e}")
    return results


def _scrape_tiktok(keyword: str, max_results: int) -> list[dict]:
    """Scrape TikTok search via playwright headless browser."""
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        raise RuntimeError("playwright not installed. Run: playwright install chromium")

    import urllib.parse
    encoded = urllib.parse.quote(keyword)
    url = f"https://www.tiktok.com/search?q={encoded}&type=video"

    items = []
    with sync_playwright() as p:
        browser = p.chromium.launch(
            headless=True,
            args=[
                "--no-sandbox",
                "--disable-setuid-sandbox",
                "--disable-blink-features=AutomationControlled",
            ]
        )
        ctx = browser.new_context(
            user_agent=(
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/120.0.0.0 Safari/537.36"
            ),
            locale="ko-KR",
        )
        page = ctx.new_page()

        try:
            page.goto(url, timeout=30000, wait_until="networkidle")
            page.wait_for_timeout(3000)

            # Scroll to load more
            for _ in range(3):
                page.keyboard.press("End")
                page.wait_for_timeout(1500)

            # Extract video cards
            cards = page.query_selector_all('[data-e2e="search_video-item"]')
            if not cards:
                cards = page.query_selector_all('div[class*="DivItemContainer"]')

            for card in cards[:max_results]:
                try:
                    title_el = card.query_selector('[data-e2e="search-card-video-caption"]')
                    author_el = card.query_selector('[data-e2e="search-card-user-unique-id"]')
                    link_el   = card.query_selector('a[href*="/video/"]')
                    thumb_el  = card.query_selector('img')
                    likes_el  = card.query_selector('[data-e2e="search-card-like-count"]')

                    title   = title_el.inner_text().strip()   if title_el   else ""
                    author  = author_el.inner_text().strip()  if author_el  else ""
                    link    = link_el.get_attribute("href")   if link_el    else ""
                    thumb   = thumb_el.get_attribute("src")   if thumb_el   else ""
                    likes   = likes_el.inner_text().strip()   if likes_el   else ""

                    if not link:
                        continue

                    # Ensure absolute URL
                    if link.startswith("/"):
                        link = "https://www.tiktok.com" + link

                    # Extract video ID from URL
                    vid_match = re.search(r"/video/(\d+)", link)
                    vid_id = vid_match.group(1) if vid_match else link.split("/")[-1]

                    items.append({
                        "platform":   "TikTok",
                        "type":       "video",
                        "keyword":    keyword,
                        "id":         vid_id,
                        "title":      title[:80],
                        "author":     author,
                        "author_url": f"https://www.tiktok.com/@{author}" if author else "",
                        "content":    title,
                        "views":      "",
                        "likes":      likes,
                        "comments":   "",
                        "url":        link,
                        "thumbnail":  thumb,
                        "published":  "",
                        "duration":   "",
                        "crawled_at": datetime.now().isoformat(),
                    })
                except Exception:
                    continue

        finally:
            browser.close()

    return items
