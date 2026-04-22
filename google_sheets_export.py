"""
Google Sheets 내보내기 모듈
============================
SNS Crawler DB 데이터 → Google Sheets 자동 업로드

설치:
    pip install gspread google-auth

최초 인증 설정:
    python google_sheets_export.py --setup

사용:
    python google_sheets_export.py                  # 전체 데이터 내보내기
    python google_sheets_export.py --platform YouTube
    python google_sheets_export.py --keyword 비건
"""

import sqlite3
import json
import os
import sys
import io
import argparse
from datetime import datetime
from pathlib import Path

# Windows UTF-8 강제 설정
if sys.platform == "win32":
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8", errors="replace")

BASE_DIR   = Path(__file__).parent
DB_FILE    = BASE_DIR / "data" / "results.db"
CREDS_DIR  = BASE_DIR / "data" / "google_creds"
CREDS_DIR.mkdir(parents=True, exist_ok=True)

TOKEN_FILE = CREDS_DIR / "token.json"
SHEET_ID_FILE = CREDS_DIR / "sheet_id.txt"


# ── 인증 ────────────────────────────────────────────────────────────────────
def get_gspread_client():
    """gspread 클라이언트 반환 (OAuth2 — 최초 실행 시 브라우저 로그인)"""
    try:
        import gspread
        from google.oauth2.credentials import Credentials
        from google_auth_oauthlib.flow import InstalledAppFlow
        from google.auth.transport.requests import Request
    except ImportError:
        print("❌ 필요한 패키지가 없습니다. 설치 중...")
        os.system('pip install gspread google-auth google-auth-oauthlib google-auth-httplib2')
        import gspread
        from google.oauth2.credentials import Credentials
        from google_auth_oauthlib.flow import InstalledAppFlow
        from google.auth.transport.requests import Request

    SCOPES = [
        "https://www.googleapis.com/auth/spreadsheets",
        "https://www.googleapis.com/auth/drive.file",
    ]

    creds = None
    client_secret = CREDS_DIR / "client_secret.json"

    # 저장된 토큰 로드
    if TOKEN_FILE.exists():
        creds = Credentials.from_authorized_user_file(str(TOKEN_FILE), SCOPES)

    # 토큰 갱신 또는 새 로그인
    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            if not client_secret.exists():
                print("\n❌ Google OAuth 자격증명 파일이 없습니다.")
                print(f"   다음 경로에 client_secret.json을 저장하세요:")
                print(f"   {client_secret}")
                print("\n📋 설정 방법:")
                print("  1. https://console.cloud.google.com 접속")
                print("  2. APIs & Services → Credentials")
                print("  3. 'OAuth 2.0 Client ID' 생성 (데스크톱 앱)")
                print("  4. JSON 다운로드 → client_secret.json 으로 저장")
                print(f"  5. 저장 위치: {client_secret}")
                return None

            flow = InstalledAppFlow.from_client_secrets_file(str(client_secret), SCOPES)
            creds = flow.run_local_server(port=0)

        # 토큰 저장
        TOKEN_FILE.write_text(creds.to_json(), encoding="utf-8")
        print(f"  ✅ 인증 토큰 저장: {TOKEN_FILE}")

    return gspread.authorize(creds)


# ── DB에서 데이터 읽기 ───────────────────────────────────────────────────────
def fetch_all_posts(platform: str = "", keyword: str = "") -> list[dict]:
    if not DB_FILE.exists():
        print(f"❌ DB 없음: {DB_FILE}")
        return []

    conn = sqlite3.connect(DB_FILE)
    where, params = [], []
    if platform:
        where.append("platform = ?"); params.append(platform)
    if keyword:
        where.append("keyword LIKE ?"); params.append(f"%{keyword}%")
    where_sql = "WHERE " + " AND ".join(where) if where else ""

    rows = conn.execute(
        f"""SELECT platform, type, keyword, post_id, title, author,
                   content, views, likes, comments, url, published, crawled_at
            FROM posts {where_sql}
            ORDER BY crawled_at DESC""",
        params
    ).fetchall()
    conn.close()

    cols = ["플랫폼", "유형", "키워드", "ID", "제목", "작성자",
            "내용", "조회수", "좋아요", "댓글", "URL", "게시일", "수집일"]
    return [dict(zip(cols, r)) for r in rows]


# ── Google Sheets 내보내기 ───────────────────────────────────────────────────
def export_to_sheets(platform: str = "", keyword: str = "",
                     spreadsheet_title: str = "") -> str | None:
    """
    DB 데이터를 Google Sheets로 내보내기
    Returns: 스프레드시트 URL 또는 None (실패 시)
    """
    print("\n📊 Google Sheets 내보내기 시작...")

    # 1. 인증
    gc = get_gspread_client()
    if not gc:
        return None

    # 2. 데이터 읽기
    posts = fetch_all_posts(platform, keyword)
    if not posts:
        print("  ⚠️ 내보낼 데이터가 없습니다.")
        return None
    print(f"  ✅ {len(posts)}건 데이터 로드 완료")

    # 3. 스프레드시트 제목
    if not spreadsheet_title:
        ts = datetime.now().strftime("%Y.%m.%d %H:%M")
        plat_tag = f" [{platform}]" if platform else ""
        kw_tag   = f" [{keyword}]" if keyword else ""
        spreadsheet_title = f"SNS 수집 데이터{plat_tag}{kw_tag} — {ts}"

    # 4. 기존 시트 재사용 여부 확인
    existing_id = None
    if SHEET_ID_FILE.exists():
        existing_id = SHEET_ID_FILE.read_text(encoding="utf-8").strip()

    try:
        if existing_id:
            try:
                sh = gc.open_by_key(existing_id)
                print(f"  📎 기존 스프레드시트 재사용: {sh.title}")
            except Exception:
                existing_id = None  # 없으면 새로 생성

        if not existing_id:
            sh = gc.create(spreadsheet_title)
            SHEET_ID_FILE.write_text(sh.id, encoding="utf-8")
            print(f"  ✅ 새 스프레드시트 생성: {spreadsheet_title}")

            # 공유 설정 (링크가 있는 모든 사용자 보기 가능)
            sh.share(None, perm_type='anyone', role='reader')

    except Exception as e:
        print(f"  ❌ 스프레드시트 생성/열기 실패: {e}")
        return None

    # 5. 워크시트 생성 또는 가져오기
    ts_sheet = datetime.now().strftime("%Y-%m-%d %H:%M")
    try:
        ws = sh.add_worksheet(title=ts_sheet, rows=len(posts) + 2, cols=13)
    except Exception:
        try:
            ws = sh.worksheet(ts_sheet)
        except Exception:
            ws = sh.get_worksheet(0)

    # 6. 헤더 + 데이터 쓰기
    headers = list(posts[0].keys()) if posts else []
    rows_to_write = [headers] + [[str(r.get(k, "") or "") for k in headers] for r in posts]

    # 배치 업데이트 (한 번에 전송)
    ws.update(rows_to_write, value_input_option="RAW")
    print(f"  ✅ {len(posts)}행 데이터 업로드 완료")

    # 7. 스타일 적용 (헤더 굵게)
    try:
        ws.format("A1:M1", {
            "textFormat": {"bold": True},
            "backgroundColor": {"red": 0.2, "green": 0.2, "blue": 0.3}
        })
    except Exception:
        pass

    # 8. 결과
    url = f"https://docs.google.com/spreadsheets/d/{sh.id}"
    print(f"\n  🎉 완료!")
    print(f"  🔗 URL: {url}")
    return url


# ── CLI ────────────────────────────────────────────────────────────────────
if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="SNS Crawler → Google Sheets 내보내기")
    parser.add_argument("--platform", default="", help="플랫폼 필터 (youtube/instagram/tiktok/twitter)")
    parser.add_argument("--keyword",  default="", help="키워드 필터")
    parser.add_argument("--title",    default="", help="스프레드시트 제목")
    parser.add_argument("--setup",    action="store_true", help="인증 설정 가이드 출력")
    args = parser.parse_args()

    if args.setup:
        print("\n📋 Google Sheets API 설정 가이드")
        print("=" * 50)
        print("1. https://console.cloud.google.com 접속")
        print("2. 새 프로젝트 생성 (또는 기존 프로젝트 선택)")
        print("3. APIs & Services → Library → 'Google Sheets API' 활성화")
        print("4. APIs & Services → Library → 'Google Drive API' 활성화")
        print("5. APIs & Services → Credentials → + CREATE CREDENTIALS")
        print("   → OAuth 2.0 Client ID → Desktop App 선택")
        print("6. JSON 다운로드 → 파일명을 client_secret.json 으로 변경")
        print(f"7. 저장 위치: {CREDS_DIR / 'client_secret.json'}")
        print("\n설정 완료 후 실행:")
        print("  python google_sheets_export.py")
    else:
        result = export_to_sheets(
            platform=args.platform,
            keyword=args.keyword,
            spreadsheet_title=args.title,
        )
        if result:
            print(f"\n브라우저에서 열기: {result}")
