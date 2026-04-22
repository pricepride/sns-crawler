"""
Twitter/X Crawler v2 — ntscraper + tweepy fallback
"""
from datetime import datetime


def crawl_twitter(keywords: list[str], max_results: int = 20, bearer_token: str = "") -> list[dict]:
    results = []
    for keyword in keywords:
        try:
            if bearer_token:
                items = _tweepy(keyword, max_results, bearer_token)
            else:
                items = _ntscraper(keyword, max_results)
            results.extend(items)
            print(f"[Twitter] '{keyword}' → {len(items)}건")
        except Exception as e:
            print(f"[Twitter] ERROR '{keyword}': {e}")
    return results


def _ntscraper(keyword: str, max_results: int) -> list[dict]:
    try:
        from ntscraper import Nitter
        # Try multiple instances
        instances = [
            "https://nitter.net",
            "https://nitter.privacydev.net",
            "https://nitter.poast.org",
        ]
        scraper = Nitter(log_level=0, skip_instance_check=False)
        tweets_data = scraper.get_tweets(keyword, mode="term", number=min(max_results, 20))
        tweets = tweets_data.get("tweets", [])
        if not tweets:
            print(f"[Twitter/ntscraper] No tweets for '{keyword}'")
            return []
        items = []
        for t in tweets:
            user = t.get("user", {})
            stats = t.get("stats", {})
            items.append({
                "platform":   "Twitter/X",
                "type":       "tweet",
                "keyword":    keyword,
                "id":         t.get("link", "").split("/")[-1],
                "title":      t.get("text", "")[:80],
                "author":     user.get("username", ""),
                "author_url": f"https://twitter.com/{user.get('username', '')}",
                "content":    t.get("text", ""),
                "views":      "",
                "likes":      str(stats.get("likes", "")),
                "comments":   str(stats.get("comments", "")),
                "url":        t.get("link", ""),
                "thumbnail":  "",
                "published":  t.get("date", ""),
                "duration":   "",
                "crawled_at": datetime.now().isoformat(),
            })
        return items
    except Exception as e:
        print(f"[Twitter/ntscraper] {e}")
        return []


def _tweepy(keyword: str, max_results: int, bearer_token: str) -> list[dict]:
    try:
        import tweepy
        client = tweepy.Client(bearer_token=bearer_token, wait_on_rate_limit=True)
        resp = client.search_recent_tweets(
            query=f"{keyword} -is:retweet",
            max_results=min(max_results, 10),
            tweet_fields=["created_at", "public_metrics", "author_id", "text"],
            expansions=["author_id"],
            user_fields=["username"],
        )
        if not resp.data:
            return []
        users = {}
        if resp.includes and resp.includes.get("users"):
            for u in resp.includes["users"]:
                users[u.id] = u
        items = []
        for tweet in resp.data:
            author = users.get(tweet.author_id)
            m = tweet.public_metrics or {}
            items.append({
                "platform":   "Twitter/X",
                "type":       "tweet",
                "keyword":    keyword,
                "id":         str(tweet.id),
                "title":      tweet.text[:80],
                "author":     author.username if author else "",
                "author_url": f"https://twitter.com/{author.username}" if author else "",
                "content":    tweet.text,
                "views":      str(m.get("impression_count", "")),
                "likes":      str(m.get("like_count", "")),
                "comments":   str(m.get("reply_count", "")),
                "url":        f"https://twitter.com/i/web/status/{tweet.id}",
                "thumbnail":  "",
                "published":  tweet.created_at.isoformat() if tweet.created_at else "",
                "duration":   "",
                "crawled_at": datetime.now().isoformat(),
            })
        return items
    except Exception as e:
        print(f"[Twitter/tweepy] {e}")
        return []
