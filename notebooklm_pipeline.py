"""
NotebookLM 자동화 파이프라인
=============================
SNS 크롤링 결과 → NotebookLM 노트북 생성 → Audio Overview 자동 생성

사용법:
    python notebooklm_pipeline.py                # 오늘 수집된 데이터 처리
    python notebooklm_pipeline.py --keyword 비건  # 특정 키워드만
    python notebooklm_pipeline.py --platform youtube  # 특정 플랫폼만
    python notebooklm_pipeline.py --audio        # Audio Overview 자동 생성

의존 패키지 설치:
    pip install "notebooklm-py[browser]"
    playwright install chromium
    
최초 1회 로그인:
    notebooklm login
"""

import asyncio
import sqlite3
import argparse
import json
import sys
import io
from datetime import datetime, timedelta
from pathlib import Path

# ── Windows UTF-8 인코딩 강제 설정 ─────────────────────────────────────────────
if sys.platform == "win32":
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8", errors="replace")

# ── 경로 설정 ───────────────────────────────────────────────────────────────
BASE_DIR  = Path(__file__).parent
DB_FILE   = BASE_DIR / "data" / "results.db"
OUT_DIR   = BASE_DIR / "data" / "notebooklm_outputs"
OUT_DIR.mkdir(parents=True, exist_ok=True)


# ── DB에서 크롤링 결과 가져오기 ─────────────────────────────────────────────
def fetch_recent_posts(hours: int = 24, platform: str = "", keyword: str = "",
                       limit: int = 50) -> list[dict]:
    """최근 N시간 내 수집된 포스트를 DB에서 조회"""
    if not DB_FILE.exists():
        print(f"[Pipeline] ❌ DB 파일 없음: {DB_FILE}")
        print("  → SNS Crawler를 먼저 실행하여 데이터를 수집하세요.")
        return []

    conn = sqlite3.connect(DB_FILE)
    cutoff = (datetime.now() - timedelta(hours=hours)).isoformat()

    where = ["crawled_at >= ?"]
    params: list = [cutoff]

    if platform:
        where.append("platform = ?")
        params.append(platform)
    if keyword:
        where.append("keyword LIKE ?")
        params.append(f"%{keyword}%")

    where_sql = "WHERE " + " AND ".join(where)
    rows = conn.execute(
        f"""SELECT platform, keyword, title, author, content, url, views,
                   likes, comments, published
            FROM posts {where_sql}
            ORDER BY crawled_at DESC LIMIT ?""",
        params + [limit]
    ).fetchall()
    conn.close()

    cols = ["platform", "keyword", "title", "author", "content",
            "url", "views", "likes", "comments", "published"]
    return [dict(zip(cols, r)) for r in rows]


# ── URL 목록 추출 (NotebookLM 소스로 사용) ─────────────────────────────────
def extract_urls(posts: list[dict]) -> list[str]:
    """포스트에서 유효한 URL만 추출"""
    seen = set()
    urls = []
    for p in posts:
        url = (p.get("url") or "").strip()
        if url and url.startswith("http") and url not in seen:
            seen.add(url)
            urls.append(url)
    return urls


# ── 텍스트 요약 파일 생성 (URL이 없는 데이터용) ────────────────────────────
def create_summary_text(posts: list[dict], keyword: str = "") -> str:
    """포스트 목록을 텍스트 요약으로 변환 (NotebookLM 텍스트 소스)"""
    _dt = datetime.now()
    now = f"{_dt.year}년 {_dt.month:02d}월 {_dt.day:02d}일"
    title = f"SNS 수집 데이터 요약 — {keyword or '전체'} ({now})"

    lines = [f"# {title}\n"]

    # 플랫폼별 그룹화
    by_platform: dict[str, list] = {}
    for p in posts:
        plat = p.get("platform", "기타")
        by_platform.setdefault(plat, []).append(p)

    for platform, items in by_platform.items():
        lines.append(f"\n## {platform.upper()} ({len(items)}건)\n")
        for i, p in enumerate(items[:20], 1):
            lines.append(f"### {i}. {p.get('title', '제목 없음')}")
            if p.get("author"):
                lines.append(f"- 작성자: {p['author']}")
            if p.get("views"):
                likes = p.get("likes", "")
                comments = p.get("comments", "")
                lines.append(f"- 조회수: {p['views']} | 좋아요: {likes} | 댓글: {comments}")
            if p.get("content"):
                content = p["content"][:300].strip()
                lines.append(f"- 내용: {content}{'...' if len(p['content']) > 300 else ''}")
            if p.get("url"):
                lines.append(f"- URL: {p['url']}")
            lines.append("")

    return "\n".join(lines)


# ── 메인 파이프라인 (비동기) ────────────────────────────────────────────────
async def run_pipeline(
    hours: int = 24,
    platform: str = "",
    keyword: str = "",
    limit: int = 50,
    generate_audio: bool = False,
    notebook_title: str = "",
):
    """
    SNS 크롤링 데이터를 NotebookLM에 자동으로 업로드하는 파이프라인
    """
    try:
        from notebooklm import NotebookLMClient
    except ImportError:
        print("❌ notebooklm-py가 설치되지 않았습니다.")
        print("   다음 명령어로 설치하세요:")
        print("   pip install \"notebooklm-py[browser]\"")
        print("   playwright install chromium")
        print("   notebooklm login")
        return

    print(f"\n{'='*55}")
    print(f"  📡 NotebookLM 자동화 파이프라인 시작")
    print(f"{'='*55}")

    # 1. DB에서 데이터 가져오기
    print(f"\n[1/5] 최근 {hours}시간 데이터 조회 중...")
    posts = fetch_recent_posts(hours=hours, platform=platform,
                               keyword=keyword, limit=limit)

    if not posts:
        print("  → 데이터 없음. 크롤러를 먼저 실행하세요.")
        return

    print(f"  ✅ {len(posts)}건의 포스트 발견")

    # 플랫폼별 통계
    from collections import Counter
    stats = Counter(p["platform"] for p in posts)
    for plat, cnt in stats.items():
        print(f"     - {plat}: {cnt}건")

    # 2. URL 추출
    urls = extract_urls(posts)
    print(f"\n[2/5] URL 추출: {len(urls)}개")

    # 3. 요약 텍스트 생성 (저장)
    summary_text = create_summary_text(posts, keyword)
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    summary_file = OUT_DIR / f"sns_summary_{ts}.md"
    summary_file.write_text(summary_text, encoding="utf-8")
    print(f"\n[3/5] 요약 파일 생성: {summary_file.name}")

    # 4. NotebookLM 노트북 생성
    if not notebook_title:
        kw_tag = f" [{keyword}]" if keyword else ""
        plat_tag = f" [{platform}]" if platform else ""
        date_tag = datetime.now().strftime("%Y.%m.%d")
        notebook_title = f"SNS 분석{kw_tag}{plat_tag} — {date_tag}"

    print(f"\n[4/5] NotebookLM 연결 중...")
    print(f"  노트북 제목: {notebook_title}")

    try:
        async with await NotebookLMClient.from_storage() as client:

            # 노트북 생성
            nb = await client.notebooks.create(notebook_title)
            print(f"  ✅ 노트북 생성됨 (ID: {nb.id})")

            # 텍스트 소스 추가 (요약 파일)
            print(f"\n  📄 요약 텍스트 소스 추가 중...")
            await client.sources.add_text(
                nb.id,
                title=f"SNS 수집 데이터 — {datetime.now().strftime('%Y.%m.%d')}",
                content=summary_text,
                wait=True
            )
            print(f"  ✅ 텍스트 소스 추가 완료")

            # URL 소스 추가 (최대 20개)
            url_limit = min(len(urls), 20)
            if url_limit > 0:
                print(f"\n  🔗 URL 소스 추가 중 ({url_limit}개)...")
                added = 0
                for url in urls[:url_limit]:
                    try:
                        await client.sources.add_url(nb.id, url, wait=False)
                        added += 1
                        print(f"  [{added}/{url_limit}] {url[:70]}...")
                    except Exception as e:
                        print(f"  ⚠️ URL 추가 실패: {url[:50]}... ({e})")
                print(f"  ✅ URL {added}개 추가 완료")

            # 5. Audio Overview 생성 (옵션)
            if generate_audio:
                print(f"\n[5/5] 🎙️ Audio Overview 생성 요청 중...")
                instructions = (
                    "이 자료는 SNS에서 수집한 데이터입니다. "
                    "주요 트렌드, 인기 콘텐츠, 핵심 키워드를 중심으로 "
                    "흥미롭고 자연스러운 한국어 대화 형식으로 진행해주세요."
                )
                try:
                    status = await client.artifacts.generate_audio(
                        nb.id, instructions=instructions
                    )
                    print(f"  ✅ 생성 요청 완료 (task_id: {status.task_id})")
                    print(f"  ⏳ 완료 대기 중... (최대 15분, 백그라운드로 계속 진행됩니다)")

                    # 타임아웃 900초(15분)로 늘려서 재시도
                    try:
                        await client.artifacts.wait_for_completion(
                            nb.id, status.task_id, timeout=900
                        )
                        audio_file = OUT_DIR / f"sns_podcast_{ts}.mp3"
                        await client.artifacts.download_audio(nb.id, str(audio_file))
                        print(f"  ✅ Audio Overview 저장: {audio_file.name}")
                    except TimeoutError:
                        # 타임아웃 시 → 나중에 다운로드할 수 있도록 노트북 ID 저장
                        pending_file = OUT_DIR / "audio_pending.json"
                        pending = {
                            "notebook_id": nb.id,
                            "task_id": status.task_id,
                            "requested_at": datetime.now().isoformat(),
                            "audio_path": str(OUT_DIR / f"sns_podcast_{ts}.mp3"),
                        }
                        pending_file.write_text(
                            json.dumps(pending, ensure_ascii=False, indent=2),
                            encoding="utf-8"
                        )
                        print(f"  ⏳ NotebookLM에서 생성 중입니다 (백그라운드 계속 진행)")
                        print(f"  💡 5-10분 후 다음 명령으로 다운로드하세요:")
                        print(f"     python notebooklm_pipeline.py --download-audio")
                except Exception as e:
                    print(f"  ⚠️ Audio 생성 오류: {e}")
            else:
                print(f"\n[5/5] Audio Overview 생략")
                print(f"  💡 팟캐스트 생성: python notebooklm_pipeline.py --audio")

            # 결과 요약 저장
            result = {
                "timestamp": datetime.now().isoformat(),
                "notebook_id": nb.id,
                "notebook_title": notebook_title,
                "posts_count": len(posts),
                "urls_added": min(len(urls), 20),
                "audio_generated": generate_audio,
                "summary_file": str(summary_file),
            }
            result_file = OUT_DIR / f"pipeline_result_{ts}.json"
            # 마지막 노트북 ID 저장 (--download-audio 에서 사용)
            last_nb_file = OUT_DIR / "last_notebook.json"
            last_nb_file.write_text(
                json.dumps({"notebook_id": nb.id, "title": notebook_title,
                             "timestamp": datetime.now().isoformat()},
                            ensure_ascii=False, indent=2),
                encoding="utf-8"
            )
            result_file.write_text(
                json.dumps(result, ensure_ascii=False, indent=2),
                encoding="utf-8"
            )

            print(f"\n{'='*55}")
            print(f"  🎉 파이프라인 완료!")
            print(f"  📓 노트북: {notebook_title}")
            print(f"  🗂️  포스트: {len(posts)}건 | URL: {min(len(urls), 20)}개")
            print(f"  📁 출력 폴더: {OUT_DIR}")
            print(f"{'='*55}\n")

    except FileNotFoundError:
        print("\n❌ NotebookLM 로그인 정보가 없습니다.")
        print("   터미널에서 다음 명령어를 실행하여 로그인하세요:")
        print("   notebooklm login")
    except Exception as e:
        print(f"\n❌ 오류 발생: {e}")
        import traceback
        traceback.print_exc()


# ── Audio 다운로드 (생성 완료 후 별도 실행) ───────────────────────────────
async def download_pending_audio():
    """이전에 요청한 Audio Overview가 완료되었으면 다운로드"""
    try:
        from notebooklm import NotebookLMClient
    except ImportError:
        print("❌ notebooklm-py 미설치"); return

    # pending 파일 확인
    pending_file = OUT_DIR / "audio_pending.json"
    last_nb_file  = OUT_DIR / "last_notebook.json"

    source_file = pending_file if pending_file.exists() else last_nb_file
    if not source_file.exists():
        print("❌ 다운로드할 Audio 정보가 없습니다.")
        print("   먼저 실행: python notebooklm_pipeline.py --audio")
        return

    info = json.loads(source_file.read_text(encoding="utf-8"))
    nb_id = info.get("notebook_id")
    audio_path = info.get("audio_path",
                          str(OUT_DIR / f"sns_podcast_{datetime.now().strftime('%Y%m%d_%H%M%S')}.mp3"))

    print(f"\n🎵 Audio Overview 다운로드 시도...")
    print(f"   노트북 ID: {nb_id}")

    async with await NotebookLMClient.from_storage() as client:
        try:
            # 최대 5분 대기
            if "task_id" in info:
                print(f"   완료 확인 중 (최대 5분 대기)...")
                await client.artifacts.wait_for_completion(nb_id, info["task_id"], timeout=300)

            await client.artifacts.download_audio(nb_id, audio_path)
            print(f"  ✅ 다운로드 완료: {Path(audio_path).name}")

            # pending 파일 제거
            if pending_file.exists():
                pending_file.unlink()
        except TimeoutError:
            print("  ⏳ 아직 생성 중입니다. 몇 분 후 다시 시도하세요.")
        except Exception as e:
            print(f"  ❌ 오류: {e}")
            print("  💡 NotebookLM 웹에서 직접 다운로드: https://notebooklm.google.com")


# ── Flask Hook — SNS Crawler의 크롤링 완료 후 자동 호출용 ──────────────────
def trigger_pipeline_after_crawl(posts: list[dict]):
    """
    app.py의 run_crawl() 함수 마지막에 이 함수를 호출하면
    크롤링 완료 시 자동으로 NotebookLM에 업로드됩니다.
    """
    import threading
    def _run():
        asyncio.run(run_pipeline(hours=1, generate_audio=False))
    threading.Thread(target=_run, daemon=True).start()
    print("[Pipeline] NotebookLM 업로드 백그라운드 시작...")


# ── CLI 진입점 ─────────────────────────────────────────────────────────────
if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="SNS Crawler → NotebookLM 자동화 파이프라인")
    parser.add_argument("--hours",          type=int,  default=24, help="최근 몇 시간 데이터 (기본: 24)")
    parser.add_argument("--platform",       type=str,  default="", help="플랫폼 필터")
    parser.add_argument("--keyword",        type=str,  default="", help="키워드 필터")
    parser.add_argument("--limit",          type=int,  default=50, help="최대 포스트 수 (기본: 50)")
    parser.add_argument("--audio",          action="store_true",   help="Audio Overview 생성 요청")
    parser.add_argument("--download-audio", action="store_true",   help="완료된 Audio Overview 다운로드")
    parser.add_argument("--title",          type=str,  default="", help="노트북 제목")
    args = parser.parse_args()

    if args.download_audio:
        # Audio 다운로드만 단독 실행
        asyncio.run(download_pending_audio())
    else:
        asyncio.run(run_pipeline(
            hours=args.hours,
            platform=args.platform,
            keyword=args.keyword,
            limit=args.limit,
            generate_audio=args.audio,
            notebook_title=args.title,
        ))
