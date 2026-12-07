# 찬송가 — 어머님용 새찬송가 645곡 연속재생 웹앱

새찬송가 **1~645장**을 끊김 없이 연속 재생하는 단일 페이지 앱입니다. PC 없이 휴대폰 브라우저에서 바로 열리고, 홈 화면에 추가하면 앱처럼 뜹니다. 재생 위치·모드·목록은 그 기기 브라우저(localStorage)에 저장되어 **꺼도 끊긴 지점부터** 이어 듣습니다.

- **앱 주소**: https://gagiyo.github.io/praysong-player/
- **저장소**: https://github.com/gagiyo/praysong-player
- **호스팅**: GitHub Pages (`main` 브랜치 루트, Jekyll 미사용 — `.nojekyll`)

## 배포 (처음 한 번)

```bash
sh deploy.sh            # 푸시 → GitHub Pages 활성화 → 200·645곡 확인까지
```

저장소가 아직 없으면 사용자가 https://github.com/new 에서 Owner `gagiyo`, name `praysong-player`, **Public**, README 없이 만든 뒤 다시 실행합니다. (Pickle의 GitHub 연결은 앱 설치 토큰이라 개인 계정에 저장소를 새로 만들 권한이 없습니다.)

Pickle 쪽 GitHub 권한에서 두 가지는 사용자가 직접 해야 합니다(앱 설치에 `pages`·`workflows` 권한이 없음):

1. **저장소 접근**: https://github.com/settings/installations/184200689 → Configure → Repository access 에 `praysong-player` 추가 → Save. (없으면 푸시가 `403 Permission ... denied`)
2. **Pages 켜기**: https://github.com/gagiyo/praysong-player/settings/pages → Source: `Deploy from a branch`, Branch `main` / `(root)` → Save. (API로는 `403 Resource not accessible by integration`)

2026-12-07 배포 때 위 두 단계를 거쳐 켰습니다. 이후 갱신 푸시는 Pages가 알아서 다시 빌드합니다.

## 기능

| 기능 | 설명 |
|---|---|
| 연속재생 | 1장부터 645장까지 자동으로 다음 곡 재생 |
| 랜덤 | 무작위 재생, '이전'은 실제로 들었던 곡으로 되돌아감 |
| 목록 | 1~100 … 601~645 구간, 번호·제목 표시, 누르면 바로 재생 |
| 초성 검색 | 제목 초성(ㄱ·ㄴ·ㄷ …)으로 곡 찾기 |
| 이어듣기 | 마지막 곡·재생 위치를 2초마다 저장, 다시 열면 그 지점부터 |
| 잠금화면 | Media Session 지원 — 잠금화면·블루투스 이어폰에서 재생/일시정지 |
| 오프라인 껍데기 | 서비스 워커가 앱 화면(index.html·아이콘)만 캐시 — 음원은 항상 서버에서 스트리밍 |

## 파일

| 파일 | 역할 |
|---|---|
| `index.html` | 앱 전체(화면·로직). 645곡 제목과 음원 링크(`window.EMBEDDED_SONGS`)가 이 파일 안에 들어 있음 |
| `manifest.webmanifest` | 홈 화면 추가용 정보(`start_url`·`scope` 모두 `./` 상대 경로) |
| `sw.js` | 서비스 워커 — 정적 껍데기만 캐시. `blog.kakaocdn.net` 음원은 캐시하지 않음 |
| `icon-180.png` / `icon-192.png` / `icon-512.png` | 홈 화면·앱 아이콘 |
| `update_links.py` | 645곡 음원 링크 갱신 스크립트 |
| `.nojekyll` | GitHub Pages에서 Jekyll 빌드를 끔 |

## ⚠️ 음원 링크 만료 — 매년 12월 31일

음원은 티스토리 첨부 CDN(`blog.kakaocdn.net`)의 **서명 URL**이라 만료일이 있습니다.

- **현재 링크 만료: 2026-12-31 23:59:59 KST** (`expires=1798729199`, 645곡 모두 동일)
- 만료되면 그 주소는 **403**이 되어 재생되지 않습니다.
- 링크는 [risen.runean.com 찬송가 목록](https://risen.runean.com/entry/%EC%B0%AC%EC%86%A1%EA%B0%80-%EB%AA%A9%EB%A1%9D)의 곡 페이지에서 다시 받아 옵니다.

### 확인

```bash
python3 update_links.py --check
```
```
곡 수: 645
서명 URL: 645개
가장 이른 만료: 2026-12-31 23:59:59 KST
남은 기간: 약 25일  ⚠️ 곧 만료 — --update 필요
번호 범위: 1~645
```

### 갱신

```bash
# 1) 새 링크로 index.html 갱신 (645곡 페이지를 차례로 확인, 약 4~5분)
python3 update_links.py --update --sample 3

# 2) 갱신 + 커밋 + 푸시까지 한 번에
python3 update_links.py --update --push

# 시험: 몇 곡만
python3 update_links.py --update --numbers 1,2,346
```

- 새 링크로 바뀐 곡만 교체하고, 곡 제목·순서·나머지 HTML은 그대로 둡니다.
- 링크를 못 받은 곡이 있으면 **예전 링크를 유지한 채** 그 사실을 알리고(종료 코드 1) 푸시하지 않습니다.
- 푸시 후 GitHub Pages가 1~2분 안에 반영합니다. 앱을 다시 열면 새 링크로 재생됩니다.
- **주의**: 원본 사이트가 링크를 새로 발급하지 않으면(`expires` 값이 그대로면) 갱신 스크립트도 같은 링크를 받아 옵니다. 그때는 원본 사이트 쪽 갱신을 기다리거나 다른 음원 출처가 필요합니다.

## 음원 출처와 저작권

- 음원: [risen.runean.com 새찬송가](https://risen.runean.com/entry/%EC%B0%AC%EC%86%A1%EA%B0%80-%EB%AA%A9%EB%A1%9D) 첨부 파일(티스토리 CDN 직링크)
- 이 저장소에는 **음원 파일을 담지 않습니다**(1.6GB). 링크만 담습니다.
- 가정 내 개인 청취용입니다. 공개 재배포·상업적 이용은 하지 마세요.
- 알려진 원본 사이트 오류: 346장(주 예수 우리 구하려) MP3가 326장과 같은 파일입니다(2026-12-06 확인).

## 만든 경위

어머님이 휴대폰에서 찬송가를 들으실 수 있도록 만든 앱입니다. 처음에는 PC에서 `server.py`를 띄워 같은 와이파이로 접속하는 방식이었고(`work/hymn-player`), 이제 주소가 바뀌지 않는 GitHub Pages(`https://gagiyo.github.io/praysong-player/`)로 옮겼습니다.
