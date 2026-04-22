"""
Instagram Crawler
- Uses instaloader (no API key needed for public data)
- Crawls hashtags and public profiles
- Optional login for more data
"""
import instaloader
from datetime import datetime


def _get_loader(username: str = "", password: str = "") -> instaloader.Instaloader:
    L = instaloader.Instaloader(
        download_pictures=False,
        download_videos=False,
        download_video_thumbnails=False,
        save_metadata=False,
        quiet=True,
    )
    if username and password:
        try:
            L.login(username, password)
            print(f"[Instagram] Logged in as {username}")
        except Exception as e:
            print(f"[Instagram] Login failed: {e} — using anonymous mode")
    return L


def crawl_instagram(
    keywords: list[str],
    max_results: int = 20,
    username: str = "",
    password: str = "",
) -> list[dict]:
    results = []
    L = _get_loader(username, password)

    for keyword in keywords:
        # Strip # if present
        tag = keyword.lstrip("#").replace(" ", "").lower()
        try:
            items = _crawl_hashtag(L, tag, max_results)
            results.extend(items)
            print(f"[Instagram] #{tag} → {len(items)} posts")
        except Exception as e:
            print(f"[Instagram] ERROR for #{tag}: {e}")

    return results


def _crawl_hashtag(L: instaloader.Instaloader, tag: str, max_results: int) -> list[dict]:
    items = []
    try:
        hashtag = instaloader.Hashtag.from_name(L.context, tag)
        for i, post in enumerate(hashtag.get_posts()):
            if i >= max_results:
                break
            try:
                items.append({
                    "platform":   "Instagram",
                    "type":       "post",
                    "keyword":    f"#{tag}",
                    "id":         str(post.mediaid),
                    "title":      post.caption[:80] if post.caption else "",
                    "author":     post.owner_username,
                    "author_url": f"https://www.instagram.com/{post.owner_username}/",
                    "content":    post.caption or "",
                    "views":      str(post.video_view_count) if post.is_video else "",
                    "likes":      str(post.likes),
                    "comments":   str(post.comments),
                    "url":        f"https://www.instagram.com/p/{post.shortcode}/",
                    "thumbnail":  post.url,
                    "published":  post.date_utc.isoformat(),
                    "duration":   "",
                    "crawled_at": datetime.now().isoformat(),
                })
            except Exception:
                continue
    except Exception as e:
        raise RuntimeError(f"Hashtag #{tag} failed: {e}")
    return items
