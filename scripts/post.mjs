// 명언 쿠키 카드 1장을 골라 페이지 모습 그대로 PNG로 찍고 Threads에 올린다.
//   node scripts/post.mjs --dry-run   : 고르고 찍기만 (토큰 없어도 됨)
//   node scripts/post.mjs             : 찍고, 이미지 push, Threads 게시, 기록
// 환경변수: THREADS_TOKEN, GITHUB_REPOSITORY(owner/repo), CHROME_PATH(선택), BRANCH(기본 main)
import { chromium } from 'playwright-core';
import { readFileSync, writeFileSync, existsSync, mkdirSync } from 'node:fs';
import { execFileSync } from 'node:child_process';
import { createHash } from 'node:crypto';
import { resolve, dirname } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

const ROOT = resolve(dirname(fileURLToPath(import.meta.url)), '..');
const DRY = process.argv.includes('--dry-run');
const PICK = (process.argv.find(a => a.startsWith('--pick=')) || '').slice(7); // 예: q:0, ec:ec_death:0
const API = process.env.THREADS_API || 'https://graph.threads.net/v1.0';
const readJson = f => JSON.parse(readFileSync(resolve(ROOT, f), 'utf8'));
const sleep = ms => new Promise(r => setTimeout(r, ms));
const git = (...a) => execFileSync('git', a, { cwd: ROOT, stdio: 'inherit' });

// 1) 페이지(index.html)에서 카드 한 장만 보여 주는 card.html 만들기
function buildCardPage() {
  let s = readFileSync(resolve(ROOT, 'site/index.html'), 'utf8');
  const mark = 'let shown=[];';
  if (!s.includes(mark)) throw new Error('index.html 구조가 바뀌어 카드 렌더 지점을 찾지 못했어요: ' + mark);
  s = s.replace(mark, mark + 'window.__render=(it)=>{shown=[it];box.innerHTML=render(it,0)};');
  s += `
<style>
html,body{background:var(--bg) !important}
.bar,.notes,.count,.cc .foot,.cc .memo{display:none !important}
.wrap{max-width:none !important;padding:34px 30px 30px !important}
header{margin-bottom:22px !important} header .htxt p{display:none}
.post-tag{text-align:center;color:var(--muted);font-size:.78rem;margin:18px 0 0}
</style>
<script>
window.__show=(key)=>{
  document.documentElement.dataset.theme=window.__theme||'dark';
  const p=key.split(':');
  const it=p[0]==='ec'?{k:p[1],n:+p[2],b:p[1]}:{q:+p[1],b:Q[+p[1]].b};
  window.__render(it);
  if(!document.querySelector('.post-tag')){const t=document.createElement('p');t.className='post-tag';t.textContent='명언 쿠키 · 오늘의 명언';document.querySelector('.wrap').appendChild(t)}
};
window.__cards=()=>{
  const out=[];
  for(const i of Object.keys(CUR)){const x=Q[+i],c=CUR[i],bk=BOOKS[x.b];
    out.push({key:'q:'+i,id:c[0]+'|'+x.q,title:c[0],who:x.w,book:bk.t,author:bk.a})}
  for(const k of Object.keys(EC)) EC[k].forEach((c,n)=>{const bk=BOOKS[k];
    out.push({key:'ec:'+k+':'+n,id:c.t+'|'+c.b,title:c.t,who:c.o.split(' · ').pop(),book:bk.t,author:bk.a})});
  return out;
};
</script>`;
  const out = resolve(ROOT, 'site/card.html');
  writeFileSync(out, s);
  return pathToFileURL(out).href;
}

// 중복 방지용 지문: 번호가 아니라 제목과 문장 내용으로 만든다
const fp = id => createHash('sha256').update(id).digest('hex').slice(0, 16);

function caption(c) {
  const book = c.book.replace(/\s*\(.*\)\s*$/, '');
  const tags = ['#명언', '#오늘의명언', '#책속의한줄'];
  let t = `${c.title}\n\n《${book}》 ${c.author}\n\n${tags.join(' ')}`;
  return t.length > 480 ? t.slice(0, 480) : t;
}

async function api(path, params, method = 'POST') {
  const url = new URL(API + path);
  for (const [k, v] of Object.entries(params)) url.searchParams.set(k, v);
  const r = await fetch(url, { method });
  const j = await r.json();
  if (!r.ok || j.error) throw new Error(`Threads API 오류 ${path}: ${JSON.stringify(j.error || j)}`);
  return j;
}

async function main() {
  const posted = readJson('posted.json');
  const exclude = new Set(readJson('exclude.json'));
  const done = new Set(posted.map(p => p.fp));

  const browser = await chromium.launch({ executablePath: process.env.CHROME_PATH || '/usr/bin/google-chrome', args: ['--no-sandbox'] });
  const page = await browser.newPage({ viewport: { width: 540, height: 900 }, deviceScaleFactor: 2 });
  await page.goto(buildCardPage(), { waitUntil: 'networkidle' });
  const cards = await page.evaluate(() => window.__cards());
  const left = cards.filter(c => !done.has(fp(c.id)) && !exclude.has(c.key) && !exclude.has(fp(c.id)));
  console.log(`카드 ${cards.length}장 중 남은 카드 ${left.length}장`);
  if (!left.length) throw new Error('올릴 카드가 남아 있지 않아요. 책을 추가하거나 posted.json을 비우세요.');
  const card = PICK ? cards.find(c => c.key === PICK) : left[Math.floor(Math.random() * left.length)];
  if (!card) throw new Error('지정한 카드를 찾지 못했어요: ' + PICK);

  await page.evaluate(k => window.__show(k), card.key);
  await page.evaluate(() => document.fonts.ready);
  await page.waitForTimeout(500);
  if (!existsSync(resolve(ROOT, 'images'))) mkdirSync(resolve(ROOT, 'images'));
  const f = fp(card.id), rel = `images/${f}.png`;
  await page.locator('.wrap').screenshot({ path: resolve(ROOT, rel) });
  await browser.close();
  const text = caption(card);
  console.log(`고른 카드: ${card.key} (${card.title})\n${rel}\n---\n${text}\n---`);
  if (DRY) return;

  const token = process.env.THREADS_TOKEN, repo = process.env.GITHUB_REPOSITORY, branch = process.env.BRANCH || 'main';
  if (!token || !repo) throw new Error('THREADS_TOKEN 또는 GITHUB_REPOSITORY가 없어요.');

  // 이미지를 공개 주소에 올리기 (이 저장소의 images 폴더)
  git('add', rel); git('commit', '-m', `이미지: ${card.title}`); git('push', 'origin', 'HEAD:' + branch);
  const imageUrl = `${process.env.RAW_BASE || 'https://raw.githubusercontent.com'}/${repo}/${branch}/${rel}`;
  for (let i = 0; i < 12; i++) { const r = await fetch(imageUrl, { method: 'HEAD' }); if (r.ok) break; await sleep(5000); }

  const { id: container } = await api('/me/threads', { media_type: 'IMAGE', image_url: imageUrl, text, access_token: token });
  await sleep(+(process.env.WAIT_MS || 30000));
  for (let i = 0; i < 20; i++) {
    const s = await api('/' + container, { fields: 'status,error_message', access_token: token }, 'GET');
    if (s.status === 'FINISHED') break;
    if (s.status === 'ERROR' || s.status === 'EXPIRED') throw new Error('이미지 처리 실패: ' + JSON.stringify(s));
    await sleep(10000);
  }
  const { id: postId } = await api('/me/threads_publish', { creation_id: container, access_token: token });
  console.log('게시 완료:', postId);

  posted.push({ fp: f, key: card.key, title: card.title, at: new Date().toISOString(), post: postId });
  writeFileSync(resolve(ROOT, 'posted.json'), JSON.stringify(posted, null, 1) + '\n');
  git('add', 'posted.json'); git('commit', '-m', `게시 기록: ${card.title}`); git('push', 'origin', 'HEAD:' + branch);
}

main().catch(e => { console.error(e.message || e); process.exit(1); });
