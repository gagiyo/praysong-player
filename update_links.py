#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""찬송가 웹앱(index.html)의 645곡 음원 링크를 새로 긁어 갱신한다.

배경
  음원은 티스토리 첨부 CDN(blog.kakaocdn.net)의 '서명 URL'이라
  expires 값(현재 2026-12-31 23:59:59 KST)이 지나면 403이 된다.
  링크는 https://risen.runean.com/entry/찬송가-목록 의 곡 페이지에서 다시 받아야 한다.

사용
  python3 update_links.py --check                # 지금 링크의 만료일·곡 수만 확인 (파일 안 바꿈)
  python3 update_links.py --update               # 645곡 새 링크로 index.html 갱신 (커밋은 안 함)
  python3 update_links.py --update --push        # 갱신 후 git commit + push (GitHub Pages 자동 반영)
  python3 update_links.py --update --numbers 1,2,346   # 일부 곡만 (시험용)
  python3 update_links.py --update --sample 5    # 새 링크 중 5곡을 실제 GET(Range)으로 확인

옵션
  --index PATH   index.html 경로 (기본: 이 스크립트와 같은 폴더)
  --delay SEC    곡 페이지 요청 간격 (기본 0.25초, 서버 예의)
  --repo DIR     git 저장소 경로 (기본: 이 스크립트와 같은 폴더)
  --push         갱신 후 git add/commit/push
  --message MSG  커밋 메시지 지정

종료 코드
  0 성공 · 1 갱신 실패(곡 누락 등) · 2 사용법 오류

참고
  이 사이트의 346장 MP3는 326장과 같은 파일이다(원본 사이트 오류, 2026-12-06 확인).
  링크 갱신은 그대로 되지만 음원 내용은 바뀌지 않는다.
"""

from __future__ import annotations

import argparse
import datetime as dt
import html
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/120 Safari/537.36")
LIST_URL = "https://risen.runean.com/entry/%EC%B0%AC%EC%86%A1%EA%B0%80-%EB%AA%A9%EB%A1%9D"
TOTAL = 645
KST = dt.timezone(dt.timedelta(hours=9))
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))


# ── 네트워크 ────────────────────────────────────────────────────────────
def get(url: str, timeout: int = 30, headers: dict | None = None) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": UA, **(headers or {})})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def get_text(url: str, timeout: int = 30) -> str:
    return get(url, timeout=timeout).decode("utf-8", "replace")


def entry_links() -> dict[int, str]:
    """목록 페이지 → {곡번호: 곡 페이지 URL}"""
    body = get_text(LIST_URL)
    out: dict[int, str] = {}
    for m in re.finditer(r'href="(https://risen\.runean\.com/entry/[^"#]+)"', body):
        url = html.unescape(m.group(1))
        decoded = urllib.parse.unquote(url)
        hit = re.search(r"찬송가-?(\d{1,3})장", decoded)
        if hit:
            out.setdefault(int(hit.group(1)), url)
    return out


def parse_page(body: str) -> dict:
    """곡 페이지 → {'title': 제목, 'mp3': 서명 URL 또는 None}"""
    mp3 = None
    for m in re.finditer(
        r'<figure class="fileblock".*?<a href="([^"]+)".*?<span class="name">([^<]+)</span>',
        body,
        re.S,
    ):
        href = html.unescape(m.group(1))
        if m.group(2).lower().strip().endswith(".mp3"):
            mp3 = href
            break
    if not mp3:
        a = re.search(r'<source src="([^"]+)"', body)
        if a:
            mp3 = html.unescape(a.group(1))
    t = re.search(r"<title>([^<]*)</title>", body)
    title = html.unescape(t.group(1)).strip() if t else ""
    title = re.sub(r"^\[찬송가\s*\d+장\]\s*", "", title)
    title = re.sub(r"\s*#.*$", "", title).strip()
    return {"title": title, "mp3": mp3}


def expires_of(url: str) -> int | None:
    m = re.search(r"[?&]expires=(\d+)", url or "")
    return int(m.group(1)) if m else None


def fmt_expiry(ts: int | None) -> str:
    if not ts:
        return "알 수 없음"
    return dt.datetime.fromtimestamp(ts, KST).strftime("%Y-%m-%d %H:%M:%S KST")


def verify(url: str) -> str:
    """실제로 받아지는지 Range GET(1바이트)으로 확인. HEAD는 CDN이 404를 준다."""
    try:
        data = get(url, timeout=20, headers={"Range": "bytes=0-0"})
        return f"OK ({len(data)}바이트 수신)"
    except urllib.error.HTTPError as e:
        return f"HTTP {e.code}"
    except Exception as e:  # noqa: BLE001
        return f"오류 {e!r}"


# ── index.html 안의 EMBEDDED_SONGS ─────────────────────────────────────
ARRAY_RE = re.compile(r"window\.EMBEDDED_SONGS\s*=\s*")


def _array_end(text: str, start: int) -> int:
    """start가 가리키는 '['부터 짝이 맞는 ']' 다음 위치(문자열·이스케이프 고려)."""
    assert text[start] == "["
    depth = 0
    in_str = False
    esc = False
    i = start
    while i < len(text):
        ch = text[i]
        if in_str:
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == '"':
                in_str = False
        else:
            if ch == '"':
                in_str = True
            elif ch == "[":
                depth += 1
            elif ch == "]":
                depth -= 1
                if depth == 0:
                    return i + 1
        i += 1
    raise ValueError("EMBEDDED_SONGS 배열의 끝을 찾지 못했습니다")


def read_songs(path: str) -> list[dict]:
    text = open(path, encoding="utf-8").read()
    m = ARRAY_RE.search(text)
    if not m:
        raise ValueError(f"{path}에서 window.EMBEDDED_SONGS를 찾지 못했습니다")
    start = text.index("[", m.start())
    end = _array_end(text, start)
    return json.loads(text[start:end])


def write_songs(path: str, songs: list[dict]) -> None:
    text = open(path, encoding="utf-8").read()
    m = ARRAY_RE.search(text)
    if not m:
        raise ValueError(f"{path}에서 window.EMBEDDED_SONGS를 찾지 못했습니다")
    start = text.index("[", m.start())
    end = _array_end(text, start)
    payload = json.dumps(songs, ensure_ascii=False)
    new = text[:start] + payload + text[end:]
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(new)
    os.replace(tmp, path)


# ── 작업 ────────────────────────────────────────────────────────────────
def crawl(links: dict[int, str], numbers: set[int] | None, delay: float) -> tuple[dict[int, dict], list[int]]:
    got: dict[int, dict] = {}
    missing: list[int] = []
    todo = [n for n in sorted(links) if numbers is None or n in numbers]
    for k, no in enumerate(todo, 1):
        try:
            rec = parse_page(get_text(links[no]))
        except Exception as e:  # noqa: BLE001
            print(f"  ! {no}장 페이지 오류: {e!r}", file=sys.stderr)
            rec = {"title": "", "mp3": None}
        if rec["mp3"]:
            got[no] = rec
        else:
            missing.append(no)
        if k % 50 == 0 or k == len(todo):
            print(f"  … {k}/{len(todo)}", file=sys.stderr)
        time.sleep(delay)
    return got, missing


def cmd_check(index_path: str) -> int:
    songs = read_songs(index_path)
    stamps = [expires_of(s.get("url", "")) for s in songs]
    stamps = [t for t in stamps if t]
    print(f"곡 수: {len(songs)}")
    print(f"서명 URL: {len(stamps)}개")
    if stamps:
        soonest = min(stamps)
        print(f"가장 이른 만료: {fmt_expiry(soonest)}")
        left = dt.datetime.fromtimestamp(soonest, KST) - dt.datetime.now(KST)
        days = left.days
        print(f"남은 기간: 약 {days}일" + ("  ⚠️ 곧 만료 — --update 필요" if days < 30 else ""))
    nos = sorted({s.get("no") for s in songs if s.get("no") is not None})
    print(f"번호 범위: {nos[0]}~{nos[-1]}" if nos else "번호 없음")
    gap = sorted(set(range(1, TOTAL + 1)) - set(nos))
    if gap:
        print(f"빠진 번호 {len(gap)}개: {gap[:20]}{' …' if len(gap) > 20 else ''}")
    return 0


def cmd_update(index_path: str, numbers: set[int] | None, delay: float, sample: int) -> int:
    old = read_songs(index_path)
    old_by_no = {s.get("no"): s for s in old}
    print(f"기존 곡 수: {len(old)}")

    print("목록 페이지에서 곡 페이지 주소를 가져오는 중…", file=sys.stderr)
    links = entry_links()
    print(f"곡 페이지 {len(links)}개", file=sys.stderr)
    if not links:
        print("곡 페이지를 하나도 찾지 못했습니다. 사이트 구조가 바뀌었는지 확인하세요.", file=sys.stderr)
        return 1

    got, missing = crawl(links, numbers, delay)
    print(f"새 링크 확보: {len(got)}곡" + (f", 실패 {len(missing)}곡: {missing[:20]}" if missing else ""))
    if not got:
        print("새 링크를 하나도 얻지 못해 index.html을 바꾸지 않았습니다.", file=sys.stderr)
        return 1

    stamps = [expires_of(r["mp3"]) for r in got.values()]
    stamps = [t for t in stamps if t]
    if stamps:
        print(f"새 링크 만료: {fmt_expiry(min(stamps))}")

    if sample > 0:
        print(f"표본 {sample}곡 실제 수신 확인:")
        picks = [n for n in sorted(got)]
        step = max(1, len(picks) // sample)
        for no in picks[::step][:sample]:
            print(f"  {no}장: {verify(got[no]['mp3'])}")

    songs = []
    changed = 0
    for s in old:
        no = s.get("no")
        if no in got:
            new_song = dict(s)
            if new_song.get("url") != got[no]["mp3"]:
                new_song["url"] = got[no]["mp3"]
                changed += 1
            if not new_song.get("title") and got[no]["title"]:
                new_song["title"] = got[no]["title"]
            songs.append(new_song)
        else:
            songs.append(s)
    # 기존에 없던 번호가 새로 생기면 뒤에 붙인다(정렬 유지)
    have = {s.get("no") for s in songs}
    for no in sorted(got):
        if no not in have:
            songs.append({"no": no, "title": got[no]["title"], "url": got[no]["mp3"]})
    songs.sort(key=lambda s: (s.get("no") is None, s.get("no")))

    if changed == 0 and len(songs) == len(old):
        print("바뀐 링크가 없습니다. index.html 그대로 둡니다.")
        return 0

    write_songs(index_path, songs)
    print(f"index.html 갱신 완료 — 링크 {changed}개 교체, 총 {len(songs)}곡 ({index_path})")
    if missing:
        print(f"⚠️ 링크를 못 받은 곡 {len(missing)}개는 예전 링크를 유지했습니다: {missing[:20]}")
        return 1
    return 0


def git_publish(repo: str, message: str | None) -> int:
    if message is None:
        message = "찬송가 음원 링크 갱신 " + dt.datetime.now(KST).strftime("%Y-%m-%d")
    steps = [
        ["git", "-C", repo, "add", "-A"],
        ["git", "-C", repo, "commit", "-m", message],
        ["git", "-C", repo, "push", "origin", "HEAD:main"],
    ]
    for cmd in steps:
        print("$ " + " ".join(cmd))
        p = subprocess.run(cmd, capture_output=True, text=True)
        if p.stdout.strip():
            print(p.stdout.strip())
        if p.returncode != 0:
            err = p.stderr.strip()
            if cmd[3] == "commit" and "nothing to commit" in (p.stdout + err):
                print("커밋할 변경 없음 — 푸시만 시도합니다.")
                continue
            print(err, file=sys.stderr)
            return p.returncode
    print("푸시 완료 — GitHub Pages가 1~2분 안에 새 링크로 반영됩니다.")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description="찬송가 웹앱의 645곡 서명 URL을 새로 긁어 index.html을 갱신한다.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    ap.add_argument("--check", action="store_true", help="만료일·곡 수만 확인하고 끝낸다")
    ap.add_argument("--update", action="store_true", help="index.html을 새 링크로 갱신한다")
    ap.add_argument("--push", action="store_true", help="갱신 후 git commit/push")
    ap.add_argument("--index", default=os.path.join(SCRIPT_DIR, "index.html"))
    ap.add_argument("--repo", default=SCRIPT_DIR)
    ap.add_argument("--delay", type=float, default=0.25, help="곡 페이지 요청 간격(초)")
    ap.add_argument("--numbers", default="", help="쉼표로 구분한 곡 번호(시험용)")
    ap.add_argument("--sample", type=int, default=0, help="새 링크 중 실제 수신 확인할 곡 수")
    ap.add_argument("--message", default=None, help="커밋 메시지")
    args = ap.parse_args(argv)

    if not (args.check or args.update):
        ap.print_help()
        return 2
    if not os.path.exists(args.index):
        print(f"index.html이 없습니다: {args.index}", file=sys.stderr)
        return 2

    numbers = None
    if args.numbers.strip():
        try:
            numbers = {int(x) for x in args.numbers.replace(" ", "").split(",") if x}
        except ValueError:
            print("--numbers 형식이 잘못되었습니다. 예: --numbers 1,2,346", file=sys.stderr)
            return 2

    rc = 0
    if args.check:
        rc = cmd_check(args.index)
    if args.update:
        rc = cmd_update(args.index, numbers, args.delay, args.sample)
        if args.push and rc == 0:
            rc = git_publish(args.repo, args.message)
        elif args.push:
            print("갱신이 완전하지 않아 푸시하지 않았습니다.", file=sys.stderr)
    return rc


if __name__ == "__main__":
    sys.exit(main())
