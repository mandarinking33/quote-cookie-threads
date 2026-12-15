#!/bin/sh
# 명언 쿠키 페이지 원본(프로젝트 폴더)을 이 저장소로 복사한다. 책을 추가한 뒤 실행하고 커밋·푸시.
SRC="${1:-/mnt/project-files/quote-page/v8-2024책}"
for f in index.html data.js curated.js eclipse.js; do cp "$SRC/$f" site/; done
node scripts/post.mjs --dry-run >/dev/null && echo "동기화 완료, 카드 렌더 확인됨" && rm -f images/*.png
