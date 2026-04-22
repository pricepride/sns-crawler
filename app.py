"""
SNS Crawler — Flask Backend + Scheduler
=========================================
멀티 플랫폼 SNS 크롤러 서버
- YouTube, Instagram, Twitter/X, TikTok
- APScheduler: 자동 주기적 크롤링
- SQLite DB + CSV/JSON 내보내기
"""
import json
import os
import csv
import sqlite3
import threading
import socket
import sys
from datetime import datetime
from pathlib import Path
from flask import Flask, request, jsonify, send_file
from flask_cors import CORS
from apscheduler.schedulers.background import BackgroundScheduler


# ── Paths ─────────────────────────────────────────────────────────────────────
BASE_DIR    = Path(__file__).parent
CONFIG_FILE = BASE_DIR / "config.json"
DATA_DIR    = BASE_DIR / "data"
DB_FILE     = DATA_DIR / "results.db"
DATA_DIR.mkdir(exist_ok=True)

app = Flask(__name__, static_folder=str(BASE_DIR), static_url_path="")
CORS(app)

# ── Config ────────────────────────────────────────────────────────────────────
def load_config() -> dict:
    with open(CONFIG_FILE, "r", encoding="utf-8") as f:
        return json.load(f)

def save_config(cfg: dict):
    with open(CONFIG_FILE, "w", encoding="utf-8") as f:
        json.dump(cfg, f, ensure_ascii=False, indent=2)

# ── DB ────────────────────────────────────────────────────────────────────────
def init_db():
    conn = sqlite3.connect(DB_FILE)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS posts (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            platform    TEXT,
            type        TEXT,
            keyword     TEXT,
            post_id     TEXT,
            title       TEXT,
            author      TEXT,
            author_url  TEXT,
            content     TEXT,
            views       TEXT,
            likes       TEXT,
            comments    TEXT,
            url         TEXT,
            thumbnail   TEXT,
            published   TEXT,
            duration    TEXT,
            crawled_at  TEXT,
            UNIQUE(platform, post_id)
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS crawl_log (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            started_at  TEXT,
            finished_at TEXT,
            status      TEXT,
            summary     TEXT
        )
    """)
    conn.commit()
    conn.close()

def save_posts(posts: list[dict]) -> int:
    if not posts:
        return 0
    conn = sqlite3.connect(DB_FILE)
    saved = 0
    for p in posts:
        try:
            conn.execute("""
                INSERT OR IGNORE INTO posts
                (platform, type, keyword, post_id, title, author, author_url,
                 content, views, likes, comments, url, thumbnail, published, duration, crawled_at)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
            """, (
                p.get("platform",""), p.get("type",""), p.get("keyword",""),
                p.get("id",""), p.get("title",""), p.get("author",""),
                p.get("author_url",""), p.get("content",""), p.get("views",""),
                p.get("likes",""), p.get("comments",""), p.get("url",""),
                p.get("thumbnail",""), p.get("published",""), p.get("duration",""),
                p.get("crawled_at",""),
            ))
            saved += conn.execute("SELECT changes()").fetchone()[0]
        except Exception:
            pass
    conn.commit()
    conn.close()
    return saved

def log_crawl(started: str, finished: str, status: str, summary: str):
    conn = sqlite3.connect(DB_FILE)
    conn.execute(
        "INSERT INTO crawl_log (started_at, finished_at, status, summary) VALUES (?,?,?,?)",
        (started, finished, status, summary)
    )
    conn.commit()
    conn.close()

# ── Crawl logic ───────────────────────────────────────────────────────────────
crawl_status = {"running": False, "last_run": None, "last_summary": ""}

def run_crawl(platforms: list[str] = None):
    global crawl_status
    if crawl_status["running"]:
        print("[Crawler] Already running — skipped")
        return

    crawl_status["running"] = True
    started = datetime.now().isoformat()
    cfg = load_config()
    keywords = cfg.get("keywords", [])
    max_r = cfg.get("max_results_per_platform", 20)
    api = cfg.get("api_keys", {})
    ig_cfg = cfg.get("instagram", {})

    if not keywords:
        crawl_status["running"] = False
        log_crawl(started, datetime.now().isoformat(), "error", "키워드 없음 — config.json의 keywords를 설정하세요")
        return

    if not platforms:
        platforms = ["youtube", "instagram", "twitter", "tiktok"]

    all_posts = []
    errors = []
    counts = {}

    print(f"\n{'='*50}\n[Crawler] 시작 — 키워드: {keywords} | 플랫폼: {platforms}\n{'='*50}")

    # YouTube
    if "youtube" in platforms:
        try:
            from crawlers.youtube import crawl_youtube
            posts = crawl_youtube(keywords, max_r, api.get("youtube_api_key", ""))
            all_posts.extend(posts)
            counts["YouTube"] = len(posts)
            print(f"[Crawler] YouTube: {len(posts)}건")
        except Exception as e:
            msg = f"YouTube: {e}"
            errors.append(msg)
            counts["YouTube"] = 0
            print(f"[Crawler] ERROR {msg}")

    # Instagram
    if "instagram" in platforms:
        try:
            from crawlers.instagram import crawl_instagram
            posts = crawl_instagram(keywords, max_r,
                                    ig_cfg.get("username", ""), ig_cfg.get("password", ""))
            all_posts.extend(posts)
            counts["Instagram"] = len(posts)
            print(f"[Crawler] Instagram: {len(posts)}건")
        except Exception as e:
            msg = f"Instagram: {e}"
            errors.append(msg)
            counts["Instagram"] = 0
            print(f"[Crawler] ERROR {msg}")

    # Twitter/X
    if "twitter" in platforms:
        try:
            from crawlers.twitter import crawl_twitter
            posts = crawl_twitter(keywords, max_r, api.get("twitter_bearer_token", ""))
            all_posts.extend(posts)
            counts["Twitter"] = len(posts)
            print(f"[Crawler] Twitter: {len(posts)}건")
        except Exception as e:
            msg = f"Twitter: {e}"
            errors.append(msg)
            counts["Twitter"] = 0
            print(f"[Crawler] ERROR {msg}")

    # TikTok
    if "tiktok" in platforms:
        try:
            from crawlers.tiktok import crawl_tiktok
            posts = crawl_tiktok(keywords, max_r)
            all_posts.extend(posts)
            counts["TikTok"] = len(posts)
            print(f"[Crawler] TikTok: {len(posts)}건")
        except Exception as e:
            msg = f"TikTok: {e}"
            errors.append(msg)
            counts["TikTok"] = 0
            print(f"[Crawler] ERROR {msg}")

    saved = save_posts(all_posts)
    finished = datetime.now().isoformat()
    total = sum(counts.values())
    summary = f"수집: {total}건 (신규 저장: {saved}건) | {counts}"
    if errors:
        summary += f" | ⚠️ 오류: {' / '.join(errors[:3])}"

    log_crawl(started, finished, "error" if (errors and total == 0) else "ok", summary)
    crawl_status["running"] = False
    crawl_status["last_run"] = finished
    crawl_status["last_summary"] = summary
    print(f"[Crawler] 완료 — {summary}\n{'='*50}\n")


# ── Scheduler ─────────────────────────────────────────────────────────────────
scheduler = BackgroundScheduler()

def start_scheduler():
    cfg = load_config()
    interval = max(cfg.get("schedule_minutes", 60), 5)
    scheduler.add_job(run_crawl, "interval", minutes=interval, id="auto_crawl")
    scheduler.start()
    print(f"[Scheduler] Auto-crawl every {interval} minutes")

# ── API Routes ─────────────────────────────────────────────────────────────────

@app.route("/")
def index():
    return send_file(BASE_DIR / "index.html")

@app.route("/api/status")
def status():
    cfg = load_config()
    conn = sqlite3.connect(DB_FILE)
    total = conn.execute("SELECT COUNT(*) FROM posts").fetchone()[0]
    platform_counts = dict(conn.execute(
        "SELECT platform, COUNT(*) FROM posts GROUP BY platform"
    ).fetchall())
    recent_logs = conn.execute(
        "SELECT started_at, status, summary FROM crawl_log ORDER BY id DESC LIMIT 10"
    ).fetchall()
    conn.close()
    return jsonify({
        "running":        crawl_status["running"],
        "last_run":       crawl_status["last_run"],
        "last_summary":   crawl_status["last_summary"],
        "total_posts":    total,
        "platform_counts": platform_counts,
        "schedule_minutes": cfg.get("schedule_minutes", 60),
        "keywords":       cfg.get("keywords", []),
        "recent_logs":    [{"time": r[0], "status": r[1], "summary": r[2]} for r in recent_logs],
    })

@app.route("/api/crawl", methods=["POST"])
def trigger_crawl():
    data = request.get_json(force=True) or {}
    platforms = data.get("platforms", None)
    threading.Thread(target=run_crawl, args=(platforms,), daemon=True).start()
    return jsonify({"message": "크롤링 시작됨", "platforms": platforms or "all"})

@app.route("/api/results")
def get_results():
    platform = request.args.get("platform", "")
    keyword  = request.args.get("keyword", "")
    page     = int(request.args.get("page", 1))
    per_page = int(request.args.get("per_page", 50))
    offset   = (page - 1) * per_page

    conn = sqlite3.connect(DB_FILE)
    where, params = [], []
    if platform:
        where.append("platform = ?"); params.append(platform)
    if keyword:
        where.append("keyword LIKE ?"); params.append(f"%{keyword}%")
    where_sql = "WHERE " + " AND ".join(where) if where else ""

    total = conn.execute(f"SELECT COUNT(*) FROM posts {where_sql}", params).fetchone()[0]
    rows = conn.execute(
        f"SELECT id, platform, type, keyword, post_id, title, author, "
        f"content, views, likes, comments, url, thumbnail, published, crawled_at "
        f"FROM posts {where_sql} ORDER BY id DESC LIMIT ? OFFSET ?",
        params + [per_page, offset]
    ).fetchall()
    conn.close()

    cols = ["id","platform","type","keyword","post_id","title","author",
            "content","views","likes","comments","url","thumbnail","published","crawled_at"]
    return jsonify({
        "total": total, "page": page, "per_page": per_page,
        "results": [dict(zip(cols, r)) for r in rows]
    })

@app.route("/api/export/csv")
def export_csv():
    platform = request.args.get("platform", "")
    keyword  = request.args.get("keyword", "")
    conn = sqlite3.connect(DB_FILE)
    where, params = [], []
    if platform:
        where.append("platform = ?"); params.append(platform)
    if keyword:
        where.append("keyword LIKE ?"); params.append(f"%{keyword}%")
    where_sql = "WHERE " + " AND ".join(where) if where else ""

    rows = conn.execute(
        f"SELECT platform, type, keyword, post_id, title, author, content, "
        f"views, likes, comments, url, published, crawled_at "
        f"FROM posts {where_sql} ORDER BY id DESC", params
    ).fetchall()
    conn.close()

    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    csv_path = DATA_DIR / f"sns_export_{ts}.csv"
    with open(csv_path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["플랫폼","유형","키워드","ID","제목","작성자","내용",
                    "조회수","좋아요","댓글","URL","게시일","수집일"])
        w.writerows(rows)

    return send_file(csv_path, as_attachment=True,
                     download_name=f"sns_export_{ts}.csv")

@app.route("/api/export/sheets", methods=["POST"])
def export_sheets():
    """Google Sheets로 내보내기 (백그라운드 실행)"""
    data = request.get_json(force=True) or {}
    platform = data.get("platform", "")
    keyword  = data.get("keyword", "")

    def _run():
        try:
            from google_sheets_export import export_to_sheets
            url = export_to_sheets(platform=platform, keyword=keyword)
            print(f"[Sheets] 완료: {url}")
        except Exception as e:
            print(f"[Sheets] 오류: {e}")

    threading.Thread(target=_run, daemon=True).start()
    return jsonify({"message": "Google Sheets 내보내기 시작됨. 터미널 로그를 확인하세요."})

@app.route("/api/export/sheets/status")
def sheets_status():
    """저장된 Sheets URL 반환"""
    from pathlib import Path
    sheet_id_file = BASE_DIR / "data" / "google_creds" / "sheet_id.txt"
    if sheet_id_file.exists():
        sid = sheet_id_file.read_text(encoding="utf-8").strip()
        return jsonify({"url": f"https://docs.google.com/spreadsheets/d/{sid}", "id": sid})
    return jsonify({"url": None})

@app.route("/api/config", methods=["GET","POST"])
def config_api():
    if request.method == "GET":
        cfg = load_config()
        cfg.get("api_keys", {}).pop("twitter_bearer_token", None)  # hide tokens
        return jsonify(cfg)
    else:
        data = request.get_json(force=True)
        cfg = load_config()
        if "keywords" in data:          cfg["keywords"] = data["keywords"]
        if "schedule_minutes" in data:  cfg["schedule_minutes"] = data["schedule_minutes"]
        if "max_results" in data:       cfg["max_results_per_platform"] = data["max_results"]
        if "twitter_token" in data:     cfg["api_keys"]["twitter_bearer_token"] = data["twitter_token"]
        if "ig_user" in data:           cfg["instagram"]["username"] = data["ig_user"]
        if "ig_pass" in data:           cfg["instagram"]["password"] = data["ig_pass"]
        save_config(cfg)
        # Reschedule
        try:
            scheduler.reschedule_job("auto_crawl", trigger="interval",
                                     minutes=max(cfg["schedule_minutes"], 5))
        except Exception:
            pass
        return jsonify({"message": "설정 저장됨"})

@app.route("/api/delete", methods=["POST"])
def delete_data():
    platform = request.get_json(force=True).get("platform", "")
    conn = sqlite3.connect(DB_FILE)
    if platform:
        conn.execute("DELETE FROM posts WHERE platform = ?", (platform,))
    else:
        conn.execute("DELETE FROM posts")
    conn.commit()
    conn.close()
    return jsonify({"message": "삭제 완료"})


if __name__ == "__main__":
    # ── Single-instance guard (포트 중복 실행 방지) ──────────────────────────
    try:
        test_sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        test_sock.bind(("127.0.0.1", 5051))
        test_sock.close()
    except OSError:
        print("[SNS Crawler] 이미 실행 중입니다 (port 5051). 종료합니다.")
        sys.exit(0)

    init_db()
    start_scheduler()

    # ── 시작 즉시 첫 크롤링 (1초 딜레이 후 백그라운드) ────────────────────
    def _first_run():
        import time
        time.sleep(3)
        print("[Crawler] Auto-starting first crawl on launch...")
        run_crawl()

    threading.Thread(target=_first_run, daemon=True).start()

    print("\n" + "="*50)
    print("  SNS Crawler Dashboard → http://localhost:5051")
    print("  키워드:", load_config().get("keywords", []))
    print("="*50 + "\n")
    app.run(debug=False, port=5051, use_reloader=False)

