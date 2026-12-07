#!/bin/sh
# 찬송가 앱을 GitHub Pages로 올리는 스크립트 (반복 실행해도 안전).
#
#   sh deploy.sh            # 저장소가 이미 있을 때: 푸시 + Pages 활성화 + 접속 확인
#   sh deploy.sh --create   # 저장소 생성부터 시도 (GitHub App에 Administration 권한 필요)
#
# 저장소: gagiyo/praysong-player · 사이트: https://gagiyo.github.io/praysong-player/
set -eu

REPO="gagiyo/praysong-player"
SITE="https://gagiyo.github.io/praysong-player/"
DIR=$(cd "$(dirname "$0")" && pwd)
EXPECT=645

need_repo_help() {
  cat >&2 <<'MSG'
저장소를 만들 수 없습니다 (GitHub App 설치 토큰으로는 사용자 계정 저장소 생성이 막힘:
createRepository / POST /user/repos → 403 Resource not accessible by integration).

가장 확실한 해결: 사용자가 https://github.com/new 에서
  Owner gagiyo · Repository name praysong-player · Public
  README/.gitignore/license 추가 없이 Create
만든 뒤 이 스크립트를 다시 실행하면 푸시·Pages 활성화·접속 확인까지 진행합니다.

(앱 설치에 Administration 권한을 더해도 개인 계정 저장소 생성은 OAuth 사용자 토큰이
필요해 안 될 수 있습니다. 조직 저장소라면 Administration: write 로 동작합니다.)
MSG
}

if ! gh repo view "$REPO" >/dev/null 2>&1; then
  if [ "${1:-}" = "--create" ]; then
    echo "저장소 생성 시도: $REPO"
    if ! gh repo create "$REPO" --public --description "어머님용 새찬송가 645곡 연속재생 웹앱"; then
      need_repo_help
      exit 3
    fi
  else
    need_repo_help
    exit 3
  fi
fi

cd "$DIR"

if [ ! -d .git ]; then
  git init -q
  git symbolic-ref HEAD refs/heads/main
fi
git add -A
if ! git diff --cached --quiet; then
  git -c user.name="gagiyo" -c user.email="gagiyo@users.noreply.github.com" \
      commit -q -m "찬송가 웹앱 GitHub Pages 배포 (645곡)"
  echo "커밋 생성"
fi

if git remote get-url origin >/dev/null 2>&1; then
  git remote set-url origin "https://github.com/$REPO.git"
else
  git remote add origin "https://github.com/$REPO.git"
fi

echo "푸시: main → $REPO"
git push -u origin main

echo "GitHub Pages 활성화"
if gh api "repos/$REPO/pages" >/dev/null 2>&1; then
  gh api -X PUT "repos/$REPO/pages" -f build_type=legacy \
     -f 'source[branch]=main' -f 'source[path]=/' >/dev/null && echo "  기존 Pages 설정 갱신"
else
  if gh api -X POST "repos/$REPO/pages" -f build_type=legacy \
       -f 'source[branch]=main' -f 'source[path]=/' >/dev/null 2>&1; then
    echo "  Pages 새로 활성화"
  else
    echo "  ⚠️ Pages API 활성화 실패 — 저장소 Settings → Pages에서 Source를 'Deploy from a branch / main / (root)'로 직접 설정해야 합니다." >&2
  fi
fi

echo "접속 확인: $SITE (최대 3분)"
i=0
while [ $i -lt 36 ]; do
  i=$((i + 1))
  body=$(curl -s --max-time 20 "$SITE" || true)
  code=$(curl -s -o /dev/null -w '%{http_code}' --max-time 20 "$SITE" || true)
  if [ "$code" = "200" ] && [ "$(printf '%s' "$body" | grep -o '"no": [0-9]*' | wc -l)" -ge "$EXPECT" ]; then
    echo "  ✅ HTTP $code · 곡 $(printf '%s' "$body" | grep -o '"no": [0-9]*' | wc -l)개 확인 (${i}회차)"
    exit 0
  fi
  echo "  … ${i}회차: HTTP ${code:-실패}"
  sleep 5
done

echo "  ⚠️ 3분 안에 확인되지 않았습니다. Actions/Pages 빌드 상태를 확인하세요: https://github.com/$REPO/actions" >&2
exit 4
