"""
YouTube Crawler v2 — scrapetube 기반 (더 안정적)
"""
import re
import requests
from datetime import datetime


def crawl_youtube(keywords: list[str], max_results: int = 20, api_key: str = "") -> list[dict]:
    results = []
    for keyword in keywords:
        try:
            items = _search_scrapetube(keyword, max_results)
            if not items:
                # scrapetube 실패 시 직접 HTTP 폴백
                items = _search_http(keyword, max_results)
            results.extend(items)
            print(f"[YouTube] '{keyword}' → {len(items)}건")
        except Exception as e:
            print(f"[YouTube] ERROR '{keyword}': {e}")
    return results


def _search_scrapetube(keyword: str, max_results: int) -> list[dict]:
    """scrapetube 라이브러리 사용 (가장 안정적)"""
    try:
        import scrapetube
        videos = list(scrapetube.get_search(keyword, limit=max_results))
        items = []
        for v in videos:
            vid_id = v.get("videoId", "")
            title = ""
            runs = v.get("title", {}).get("runs", [])
            if runs:
                title = runs[0].get("text", "")
            author = v.get("ownerText", {}).get("runs", [{}])[0].get("text", "") if v.get("ownerText") else ""
            views = v.get("viewCountText", {}).get("simpleText", "") if v.get("viewCountText") else ""
            published = v.get("publishedTimeText", {}).get("simpleText", "") if v.get("publishedTimeText") else ""
            duration = v.get("lengthText", {}).get("simpleText", "") if v.get("lengthText") else ""
            thumb = f"https://img.youtube.com/vi/{vid_id}/hqdefault.jpg" if vid_id else ""

            if not vid_id:
                continue
            items.append({
                "platform":   "YouTube",
                "type":       "video",
                "keyword":    keyword,
                "id":         vid_id,
                "title":      title,
                "author":     author,
                "author_url": "",
                "content":    title,
                "views":      views,
                "likes":      "",
                "comments":   "",
                "url":        f"https://www.youtube.com/watch?v={vid_id}",
                "thumbnail":  thumb,
                "published":  published,
                "duration":   duration,
                "crawled_at": datetime.now().isoformat(),
            })
        return items
    except ImportError:
        raise RuntimeError("scrapetube not installed")
    except Exception as e:
        print(f"[YouTube/scrapetube] {e}")
        return []


def _search_http(keyword: str, max_results: int) -> list[dict]:
    """직접 HTTP 방식 폴백 — YouTube 검색 결과 파싱"""
    import urllib.parse
    url = f"https://www.youtube.com/results?search_query={urllib.parse.quote(keyword)}&hl=ko"
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
        "Accept-Language": "ko-KR,ko;q=0.9,en;q=0.8",
    }
    try:
        resp = requests.get(url, headers=headers, timeout=15)
        # Extract ytInitialData JSON
        match = re.search(r'var ytInitialData = ({.+?});</script>', resp.text)
        if not match:
            return []
        import json
        data = json.loads(match.group(1))
        # Navigate the nested structure
        contents = (data.get("contents", {})
                    .get("twoColumnSearchResultsRenderer", {})
                    .get("primaryContents", {})
                    .get("sectionListRenderer", {})
                    .get("contents", []))
        items = []
        for section in contents:
            for item in section.get("itemSectionRenderer", {}).get("contents", []):
                vr = item.get("videoRenderer", {})
                if not vr:
                    continue
                vid_id = vr.get("videoId", "")
                runs = vr.get("title", {}).get("runs", [])
                title = runs[0]["text"] if runs else ""
                author = (vr.get("ownerText", {}).get("runs", [{}])[0].get("text", "")
                          if vr.get("ownerText") else "")
                views = (vr.get("viewCountText", {}).get("simpleText", "")
                         if vr.get("viewCountText") else "")
                published = (vr.get("publishedTimeText", {}).get("simpleText", "")
                             if vr.get("publishedTimeText") else "")
                duration = (vr.get("lengthText", {}).get("simpleText", "")
                            if vr.get("lengthText") else "")
                if not vid_id:
                    continue
                items.append({
                    "platform":   "YouTube",
                    "type":       "video",
                    "keyword":    keyword,
                    "id":         vid_id,
                    "title":      title,
                    "author":     author,
                    "author_url": "",
                    "content":    title,
                    "views":      views,
                    "likes":      "",
                    "comments":   "",
                    "url":        f"https://www.youtube.com/watch?v={vid_id}",
                    "thumbnail":  f"https://img.youtube.com/vi/{vid_id}/hqdefault.jpg",
                    "published":  published,
                    "duration":   duration,
                    "crawled_at": datetime.now().isoformat(),
                })
                if len(items) >= max_results:
                    break
            if len(items) >= max_results:
                break
        print(f"[YouTube/HTTP] '{keyword}' → {len(items)}건")
        return items
    except Exception as e:
        print(f"[YouTube/HTTP] {e}")
        return []
