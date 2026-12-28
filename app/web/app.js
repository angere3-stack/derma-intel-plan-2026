// 멜로우 비교 · 아이폰 화면. 맥미니가 보내 준 자료 한 묶음(D)을 탭별로 그린다.
'use strict';
const $ = s => document.querySelector(s), 요일 = [...'월화수목금토일'], 탭들 = ['지금', '가격', '조사', '더보기'];
// 화면에 쓰는 규칙과 자료. 나머지는 기록만 하고 보여 주지 않는다
const 쓰는규칙 = [2, 3, 4, 5, 6, 8], 쓰는자료 = ['홈페이지', '위치'];
const 이름표 = { 지금: '홈', 가격: '가격', 조사: '주변', 더보기: '설정' };
let D = null, tab = 탭들.includes(decodeURIComponent(location.hash.slice(1))) ? decodeURIComponent(location.hash.slice(1)) : '지금';
let live = true, busy = false, run = null, sheet = null, found = [], picked = null;
const S = { 가격: '비교', 거름: '', 시술: '', 날: null, 조사: '강남언니', 위치: 0, 플랫폼: '카카오톡', 찾기: '', 폄: new Set(), 칸: null };

// ── 글자 다듬기 ──────────────────────────────────────────
const e = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]);
const n = v => v == null ? '-' : Math.round(v).toLocaleString('ko-KR'), won = v => n(v) + '원', span = (a, b) => Math.round(a) === Math.round(b) ? won(a) : `${n(a)}~${won(b)}`;
const when = s => new Date(s.replace(' ', 'T') + '+09:00'), day = s => s ? `${+s.slice(5, 7)}월 ${+s.slice(8, 10)}일` : '', mm = s => +s.slice(0, 2) * 60 + +s.slice(3, 5);
const ago = s => { if (!s) return '기록 없음'; const m = (Date.now() - when(s)) / 6e4; return m < 2 ? '방금' : m < 60 ? `${Math.floor(m)}분 전` : m < 1440 ? `${Math.floor(m / 60)}시간 전` : day(s); };
const act = (name, v = {}) => `data-do="${name}" data-v="${e(JSON.stringify(v))}"`;
const pt = v => Number.isInteger(v) ? v.toFixed(1) : v;
const pill = t => `<span class="pill ${e(t)}">${e(t)}</span>`, url = s => /^https?:\/\//.test(s || '') ? s : '';
const chips = (list, on, name) => `<div class="chips">${list.map(([k, t]) => `<button class="${k === on ? 'on' : ''}" ${act('고르기', { [name]: k })}>${e(t)}</button>`).join('')}</div>`;
const seg = (list, on, name) => `<div class="seg">${list.map(([k, t]) => `<button class="${k === on ? 'on' : ''}" ${act('고르기', { [name]: k })}>${e(t)}</button>`).join('')}</div>`;
const more = (id, head, body) => `<details data-id="${e(id)}" ${S.폄.has(id) ? 'open' : ''}><summary>${head}</summary>${body}</details>`;
const field = (label, name, v = '', extra = '') => `<label class="f">${e(label)}<input name="${name}" value="${e(v)}" autocomplete="off" ${extra}></label>`;
const keyCard = (what, text) => `<div class="card"><p>${text}</p><div class="btns"><button class="btn main" ${act('열기', { 창: '인증키' })}>${what} 인증키 넣기</button></div></div>`;
const boss = () => D.나.권한 === '관리', 멜로우 = () => D.병원.find(c => c.병원ID === 'mellow'), 시술이름 = p => (['국산', '앨러간'].includes(p.기준) ? p.기준 + ' ' : '') + p.이름 + (/묶음$/.test(p.기준) ? ' ' + p.기준 : '');

// ── 맥미니와 주고받기 ───────────────────────────────────────
async function call(path, opt) {
  let r;
  try { r = await fetch(path, opt); } catch { throw new Error('맥미니에 연결하지 못했습니다. 테일스케일 앱이 켜져 있는지 확인해 주세요.'); }
  const j = await r.json().catch(() => ({}));
  if (!r.ok) throw Object.assign(new Error(j.안내 || '맥미니가 답하지 못했습니다. 잠시 뒤 다시 눌러 주세요.'), { 막힘: j.막힘, 이메일: j.이메일 });
  return j;
}
const post = (일, v = {}) => call('/api/do', { method: 'POST', headers: { 'Content-Type': 'application/json', 'X-App': 'mellow' }, body: JSON.stringify({ 일, ...v }) });
const T = $('#toast');
function toast(t) { ($('#sheet').open ? $('#sheet') : document.body).append(T); T.textContent = t; T.className = 'on'; clearTimeout(toast.t); toast.t = setTimeout(() => T.className = '', 2500 + t.length * 45); }

async function load() {
  if (busy) return;
  busy = true; $('#fresh').className = 'busy';
  try {
    D = await call('/api/all'); live = true; run = D.조사 && !D.조사.끝 ? D.조사 : run;
    try { localStorage.setItem('last', JSON.stringify(D)); } catch { }
    if (run && !run.끝) watchRun();
  } catch (x) {
    if (x.막힘) { D = null; return waiting(x); }
    live = false;
    if (!D) try { D = JSON.parse(localStorage.getItem('last')); } catch { }
    if (!D) $('#main').innerHTML = `<p class="empty">${e(x.message)}</p><button class="btn main wide" data-do="새로고침">다시 연결</button>`;
  } finally { busy = false; $('#fresh').className = ''; }
  draw();
}
function waiting(x) {
  localStorage.removeItem('last');
  $('#nav').innerHTML = ''; $('#title').textContent = '멜로우 비교'; $('#fresh').textContent = '';
  $('#main').innerHTML = x.막힘 === '대기' ? `<div class="card hot"><h3>허용을 기다리고 있습니다</h3><p class="gap">관리자 아이폰의 '홈' 화면에서 <b>허용</b>을 누르면 자동으로 열립니다.</p><p class="dim gap">${e(x.이메일)}</p></div>` : `<div class="card"><p>${x.막힘 === '거절' ? '이 계정은 볼 수 없습니다. 관리자에게 문의해 주세요.' : e(x.막힘)}</p></div>`;
  setTimeout(load, 5000);
}

// ── 그리기 ─────────────────────────────────────────────
function draw() {
  if (!D) return;
  const old = (Date.now() - when(D.시각)) / 6e4 > 30, wait = D.대기.length + (D.수가표.대기 ? 1 : 0) + D.사용자.filter(u => u.상태 === '대기').length;
  $('#title').textContent = 이름표[tab]; document.title = `${이름표[tab]} · 멜로우 비교`;
  $('#fresh').textContent = live ? `${ago(D.시각)} 새로 고침` : '다시 연결';
  $('#band').hidden = live && !old;
  $('#band').textContent = `맥미니와 연결이 끊겼습니다. ${ago(D.시각)} 자료를 보여 드립니다. 테일스케일 앱이 켜져 있는지 확인해 주세요.`;
  $('#nav').innerHTML = 탭들.map(t => `<button class="${t === tab ? 'on' : ''}" ${act('탭', { 탭: t })} ${t === tab ? 'aria-current="page"' : ''}>${이름표[t]}${t === '지금' && wait ? `<i>${wait}</i>` : ''}</button>`).join('');
  const 옆 = [...document.querySelectorAll('.chips')].map(c => c.scrollLeft), 위 = $('#main').scrollTop;
  $('#main').innerHTML = V[tab]();
  document.querySelectorAll('.chips').forEach((c, i) => c.scrollLeft = 옆[i] || 0);
  $('#main').scrollTop = 위;
}
const V = {
  지금() {
    const 새사람 = D.사용자.filter(u => u.상태 === '대기'), 묶음 = {}, 문장 = D.문장.filter(s => 쓰는규칙.includes(s.규칙)), 소식 = 문장.filter(s => s.등급 === '알림'), 나머지 = 문장.filter(s => s.등급 !== '알림');
    for (const r of D.대기) (묶음[r.짧은이름] ||= []).push(r);
    const 할일 = 새사람.map(u => `<div class="card hot"><h3>새 사람이 보게 해 달라고 합니다</h3><p>${e(u.이름)}</p><p class="dim">${e(u.이메일)}</p><div class="btns"><button class="btn" ${act('사용자', { 이메일: u.이메일, 상태: '거절' })}>거절</button><button class="btn main" ${act('사용자', { 이메일: u.이메일, 상태: '허용' })}>허용</button></div></div>`).join('') + (D.수가표.대기 ? bookWait() : '') + Object.entries(묶음).map(([이름, rs]) => pending(이름, rs)).join('');
    return `<p class="dim">멜로우와 천호역 주변 병원 ${D.병원.length - 1}곳을 비교합니다. <button class="link" ${act('열기', { 창: '보는법' })}>보는 법</button></p>
      ${askPrice()}${askUnni()}${askFame()}
      <h2>확인해 주세요</h2>${할일 || '<p class="dim">지금 하실 일은 없습니다.</p>'}
      ${소식.length ? `<h2>새 소식</h2>${소식.map(sentence).join('')}` : ''}
      ${나머지.length ? `<div style="margin-top:22px">${more('나머지', `<span>비교 내용 자세히 보기</span><span class="dim">${나머지.length}개</span>`, 나머지.map(sentence).join(''))}</div>` : ''}
      ${runCard()}`;
  },
  가격() {
    const 위 = seg([['비교', '주변과 비교'], ['우리 수가표', '우리 수가표']], S.가격, '가격'), p = D.가격.find(p => p.id === S.시술);
    if (S.가격 === '우리 수가표') return 위 + book();
    if (p) return priceOne(p);
    const 된 = D.가격.filter(p => p.멜로우 && p.통계), 못 = D.가격.filter(p => !된.includes(p)), 갈래 = p => ['비쌈', '저렴'].includes(p.통계.판정) ? p.통계.판정 : '비슷', 수 = k => 된.filter(p => 갈래(p) === k).length;
    const 줄 = 된.filter(p => !S.거름 || 갈래(p) === S.거름).sort((a, b) => b.통계.중간차 - a.통계.중간차);
    return `${위}<p class="big" style="margin-top:18px">${수('비쌈') ? `시술 ${된.length}개 중 ${수('비쌈')}개가 주변보다 비쌉니다` : 된.length ? '주변보다 비싼 시술이 없습니다' : '아직 비교할 가격이 없습니다'}</p>
      <p class="dim">'주변 보통'은 주변 병원 가격을 싼 순서로 세웠을 때 한가운데 가격입니다. 모두 부가세를 넣은 금액이고, 주변은 대부분 할인 이벤트 가격이라 우리가 실제보다 비싸 보일 수 있습니다.</p>
      ${chips([['', `전체 ${된.length}`], ['비쌈', `비쌈 ${수('비쌈')}`], ['비슷', `비슷함 ${수('비슷')}`], ['저렴', `저렴 ${수('저렴')}`]], S.거름, '거름')}
      <div class="list gap">${줄.map(priceRow).join('') || '<p class="dim">해당하는 시술이 없습니다.</p>'}</div>
      ${못.length && !S.거름 ? `<h2>아직 비교하지 못한 시술</h2><div class="list">${못.map(priceRow).join('')}</div>` : ''}
      <button class="btn wide" ${act('열기', { 창: '시술목록' })}>비교할 시술 바꾸기</button>`;
  },
  조사() { return seg([['강남언니', '강남언니'], ['앱', '후기'], ['위치', '지역']], S.조사, '조사') + ({ 강남언니: unniView, 위치: placeView, 앱: appView })[S.조사](); },
  더보기() {
    const 줄 = (창, t, 설명, 값 = '') => `<button ${act('열기', { 창 })}><div class="row"><h3>${t}</h3><span class="dim small">${e(값)}</span></div><p class="dim small">${설명}</p></button>`, 묶 = (t, ...l) => `<h2>${t}</h2><div class="list">${l.join('')}</div>`;
    return `<div class="list">${줄('보는법', '이 앱 보는 법', '처음이시면 먼저 읽어 보세요')}</div>` +
      묶('직접 적는 것', 줄('주간입력', '친구 수·후기 수 적기', '일주일에 한 번, 병원별 숫자를 옮겨 적습니다'), `<button ${act('탭', { 탭: '가격', 가격: '우리 수가표' })}><h3>우리 수가표 올리기</h3><p class="dim small">가격이 바뀐 달에 PDF를 올립니다</p></button>`) +
      묶('비교하는 대상', 줄('병원목록', '병원', '비교할 병원을 더하거나 정보를 고칩니다', `주변 ${D.병원.length - 1}곳`), 줄('시술목록', '시술', '가격을 비교할 시술을 고릅니다', `${D.가격.length}개`)) +
      묶('알림', 줄('알림', '아이폰 알림', '주변 가격이 바뀌면 아이폰으로 알려 드립니다', D.내아이폰 ? '켜짐' : '꺼짐')) +
      묶('기록', 줄('이력', '지금까지 바뀐 것', '주변 병원 가격과 이벤트가 바뀐 기록', `${D.이력.length}건`)) +
      묶('관리', ...(boss() ? [줄('사용자', '볼 수 있는 사람', '실장님처럼 함께 볼 사람을 정합니다', `${D.사용자.filter(u => u.상태 === '허용').length}명`)] : []), 줄('인증키', '무료 자료 연결', '지역마다 피부과가 몇 곳인지 보려면 한 번 연결합니다', D.열쇠.키_공공 ? '연결함' : '연결 전'), 줄('상태', '자료가 잘 들어오는지', '숫자가 오래됐을 때 확인합니다', D.수집.some(s => 쓰는자료.includes(s.이름) && s.상태 === '실패') ? '확인 필요' : '정상')) +
      `<p class="dim small" style="margin-top:20px">비교 결과는 병원 안에서만 써 주세요. 다른 병원과 비교하는 광고는 의료법 제56조가 금지합니다.</p>`;
  },
};

// ── 홈 화면의 부품 ─────────────────────────────────────────
const ask = (물음, 답, 덧, v, 단추) => `<button class="card ask" ${act('탭', v)}><span class="dim">${물음}</span><p class="big">${답}</p>${덧 ? `<p class="dim">${덧}</p>` : ''}<span class="go">${단추} ›</span></button>`;
const 보통 = s => (s.중간[0] + s.중간[1]) / 2;
function askPrice() {
  const 된 = D.가격.filter(p => p.멜로우 && p.통계), 비 = 된.filter(p => p.통계.판정 === '비쌈').sort((a, b) => b.통계.중간차 - a.통계.중간차), 탑 = 비[0], v = { 탭: '가격', 가격: '비교', 시술: '', 거름: '' };
  if (!된.length) return ask('우리 가격은 비싼 편인가요?', '아직 비교할 가격이 없습니다', '수가표를 올리면 비교를 시작합니다.', { ...v, 가격: '우리 수가표' }, '수가표 올리기');
  return ask('우리 가격은 비싼 편인가요?', 비.length ? `시술 ${된.length}개 중 ${비.length}개가 주변보다 비쌉니다` : '주변보다 비싼 시술이 없습니다', 탑 ? `가장 차이 나는 시술은 ${e(시술이름(탑))}입니다. 우리 ${won(탑.멜로우.값)}, 주변 보통 ${won(보통(탑.통계))}. 주변은 대부분 할인 가격입니다.` : '', v, '시술별 가격 보기');
}
function askFame() {
  const 말 = (이름, 뭐) => { const c = D.채널.find(c => c.이름 === 이름), 나 = c?.목록.find(r => r.병원ID === 'mellow' && r.수 != null), 남 = c?.목록.filter(r => r.병원ID !== 'mellow' && r.수 != null).sort((a, b) => b.수 - a.수)[0]; return 나 && 남 ? { 나, 남, 글: `${뭐}: 우리 ${n(나.수)}${c.단위}, ${e(남.이름)} ${n(남.수)}${c.단위}` } : null; };
  const 카 = 말('카카오톡', '카카오톡 친구'), 구 = 말('구글', '구글 후기'), 첫 = 카 || 구, v = { 탭: '조사', 조사: '앱' };
  if (!첫) return ask('우리는 얼마나 알려져 있나요?', '아직 적은 숫자가 없습니다', '친구 수와 후기 수를 적으면 비교합니다.', v, '인기·후기 보기');
  const 뭐 = 카 ? '카카오톡 친구' : '구글 후기', 배 = 첫.남.수 / Math.max(첫.나.수, 1);
  return ask('우리는 얼마나 알려져 있나요?', 배 > 1.1 ? `${뭐}는 ${e(첫.남.이름)} 쪽이 우리의 ${배.toFixed(배 < 10 ? 1 : 0)}배입니다` : 배 < 0.9 ? `${뭐}는 우리가 가장 많습니다` : `${뭐}는 가장 많은 곳과 비슷합니다`, [카, 구].filter(Boolean).map(x => x.글).join('<br>'), v, '병원별로 보기');
}
function askUnni() {
  const u = D.강남언니;
  return u ? ask('요즘 손님들은 무엇을 많이 찾나요?', `강남언니에서는 ${u.시술.slice(0, 3).map(s => e(s[0])).join(', ')}에 후기가 가장 많습니다`, `일본 손님용 화면은 ${e(u.일본[0][0])}, ${e(u.일본[1][0])} 순서입니다. 앞쪽에 나온 이벤트만 센 것입니다.`, { 탭: '조사', 조사: '강남언니' }, '인기 시술과 할 일 보기') : '';
}
function runCard() {
  const 돌 = run && !run.끝, 표 = { 성공: '✓', 안내: '–', 실패: '!', 진행: '' };
  return `<h2>지금 바로 확인하고 싶다면</h2><p class="dim">평소에는 저절로 확인합니다. 급할 때만 누르세요.${D.지난조사 ? ` 마지막 확인은 ${ago(D.지난조사.끝)}입니다.` : ''}</p><button class="btn wide" data-do="조사" ${돌 ? 'disabled' : ''}>${돌 ? '<span class="spin"></span>확인하고 있습니다' : '지금 다시 확인하기'}</button>
    ${run && (돌 || Date.now() - when(run.끝) < 18e4) ? `<div class="card"><div class="row"><h3>${돌 ? '확인하는 중' : '확인 결과'}</h3><span class="dim">${돌 ? '' : ago(run.끝)}</span></div>${Object.entries(run.단계).filter(([k]) => 쓰는자료.includes(k)).map(([, s]) => `<div class="gap ${s.상태 === '진행' ? 'spin' : ''}">${표[s.상태] ? `<b>${표[s.상태]}</b> ` : ''}${e(s.이름)}${s.내용 ? `<p class="dim">${e(s.내용)}</p>` : ''}</div>`).join('')}</div>` : ''}`;
}
function pending(이름, rs) {
  const 한 = rs.length === 1, 문구 = r => r.항목 === '홈페이지 문구', 줄 = l => l.map(s => `<p class="small">· ${e(s)}</p>`).join(''), 글만 = rs.every(문구);
  const 목록 = r => { const l = r.자료?.목록 || [r.새값]; return 줄(l.slice(0, 5)) + (l.length > 5 ? more('문구' + r.번호, `<span class="small">나머지 ${l.length - 5}건 보기</span>`, 줄(l.slice(5))) : ''); };
  return `<div class="card hot"><h3>${e(이름)} 홈페이지가 바뀌었습니다</h3><p class="dim">${글만 ? '이벤트가 바뀌었을 수 있으니 한번 열어 보세요. 보셨으면 \'봤어요\'를 누르면 사라집니다.' : '새 가격이 맞는지 홈페이지에서 보고 골라 주세요. \'맞아요\'를 눌러야 비교에 들어갑니다.'}</p>
    ${rs.map(r => `<div class="gap">${문구(r) ? 목록(r) : `<p>${e(r.항목)}</p><p>${r.이전값 ? `${e(r.이전값)} → ` : ''}<b>${e(r.새값)}</b>${r.자료?.여럿 > 1 ? ' <span class="dim small">(여러 가격 중 가장 낮은 값)</span>' : ''}</p>`}${r.자료?.상품 ? `<p class="dim small"><a href="${e(url(r.주소))}" target="_blank" rel="noopener">${e(r.자료.상품)}</a>${r.자료.조건 ? ` · ${e(조건말(r.자료.조건))}` : ''}</p>` : ''}
      ${한 ? '' : `<div class="btns" style="margin-top:4px"><button class="btn" ${act('처리', { 번호: [r.번호], 결정: '무시' })}>${문구(r) ? '봤어요' : '아니에요'}</button>${문구(r) ? '' : `<button class="btn" ${act('처리', { 번호: [r.번호], 결정: '반영' })}>맞아요</button>`}</div>`}</div>`).join('')}
    <div class="btns"><a class="btn" href="${e(url(rs[0].주소))}" target="_blank" rel="noopener">홈페이지 열기</a><button class="btn ${글만 ? 'main' : ''}" ${act('처리', { 번호: rs.map(r => r.번호), 결정: '무시' })}>${글만 ? '봤어요' : 한 ? '아니에요' : '모두 아니에요'}</button>${글만 ? '' : `<button class="btn main" ${act('처리', { 번호: rs.map(r => r.번호), 결정: '반영' })}>${한 ? '맞아요' : '모두 맞아요'}</button>`}</div></div>`;
}
const 등급말 = { 뒤처짐: '우리가 부족', 앞섬: '우리가 나음', 비쌈: '우리가 비쌈', 저렴: '우리가 저렴', 알림: '소식' };
function sentence(s) {
  const on = S.폄.has(s.키);
  return `<div class="card"><button style="width:100%" ${act('펴기', { 키: s.키 })} aria-expanded="${on}"><div class="row"><span class="pill ${e(s.등급)}">${등급말[s.등급] || e(s.등급)}</span><span class="dim small">${on ? '접기' : '자세히'}</span></div><p style="margin-top:7px">${e(s.문장)}</p></button>
    ${on ? `<div class="why">${s.근거.map(([a, b]) => `<div class="row wrap"><span>${e(a)}</span><span class="num">${e(b)}</span></div>`).join('')}<div class="btns"><button class="btn" ${act('평가', { 규칙: s.규칙, 문장: s.문장, 도움: 0 })}>도움 안 됨</button><button class="btn" ${act('평가', { 규칙: s.규칙, 문장: s.문장, 도움: 1 })}>도움 됨</button><button class="btn main" ${act('탭', { 탭: s.탭, ...(s.탭 === '조사' ? { 조사: [5, 6].includes(s.규칙) ? '앱' : s.규칙 === 8 ? '위치' : '상권' } : {}) })}>${이름표[s.탭]} 화면 보기</button></div></div>` : ''}</div>`;
}

// ── 가격 탭의 부품 ─────────────────────────────────────────
const 차이말 = s => s.판정 === '비쌈' ? s.중간차 >= 100 ? `주변의 ${(1 + s.중간차 / 100).toFixed(1)}배` : `${s.중간차}% 비쌈` : s.판정 === '저렴' ? `${-s.중간차}% 저렴` : s.판정 === '비슷' ? '비슷함' : '부가세 확인 필요';
function priceRow(p) {
  const s = p.통계, m = p.멜로우;
  return `<button ${act('고르기', { 시술: p.id })}><div class="row"><h3>${e(시술이름(p))}</h3>${s && m ? `<span class="pill ${e(s.판정)} nw">${차이말(s)}</span>` : ''}</div>
    <div class="duo num"><span>우리 <b>${m ? won(m.값) : p.끊김 ? '수가표에서 사라짐' : '가격 없음'}</b></span><span>주변 보통 <b>${s ? won(보통(s)) : '모름'}</b></span></div></button>`;
}
// 정가 · 할인율 · 표시 가격 · VAT를 한 줄로. 할인은 정가가 더 비쌀 때만 적는다
function tag(r) {
  const 할인 = r.정가 > r.표시 ? Math.round((1 - r.표시 / r.정가) * 100) : 0, vat = { 별도: '부가세 별도', 포함: '부가세 포함' }[r.VAT] || '부가세 확인 필요';
  const 넣음 = [['마취비', r.마취], ['관리비', r.관리]].filter(([, v]) => v).map(([t, v]) => `<span class="inc ${v === '포함' ? 'yes' : ''}">${t} ${e(v)}</span>`).join('');
  return `<p class="tag num"><span>${r.나 && !r.이벤트 ? '수가표' : '표시 가격'}</span> ${할인 ? `<s>${won(r.정가)}</s> <em>${할인}%</em> ` : ''}<b>${won(r.표시)}</b> <span>${vat}</span></p>${넣음 ? `<p class="incs">${넣음}</p>` : ''}`;
}
const 조건말 = s => (s || '').replace(/\s*\+\s*VAT/g, ' (부가세 별도)');
function priceOne(p) {
  const s = p.통계, m = p.멜로우, 줄 = [...p.목록.map(r => ({ ...r })), ...(m ? [{ ...m, 나: 1, 이름: '멜로우 (우리)', 낮: m.값, 높: m.값, 상태: '진행' }] : [])].sort((a, b) => (a.상태 !== '진행') - (b.상태 !== '진행') || a.낮 - b.낮);
  const 없음 = D.병원.filter(c => c.병원ID !== 'mellow' && !p.목록.some(r => r.병원ID === c.병원ID)), 차 = s && m ? m.값 - 보통(s) : 0;
  return `<button class="back" ${act('고르기', { 시술: '' })}>‹ 시술 목록으로</button><h2 style="margin-top:4px">${e(시술이름(p))}</h2>${p.기준 && !시술이름(p).includes(p.기준) ? `<p class="dim">${e(p.기준)}</p>` : ''}
    ${s && m ? `<div class="card sum"><div class="duo num"><span>우리<b class="big">${won(m.값)}</b></span><span>주변 보통<b class="big">${won(보통(s))}</b></span></div><p class="gap">${s.판정 === '비슷' ? '주변과 비슷합니다.' : s.판정 === '비쌈' || s.판정 === '저렴' ? `우리가 ${won(Math.abs(차))} ${차 > 0 ? '비쌉니다' : '쌉니다'}.` : '부가세가 포함인지 확인해야 비교할 수 있습니다.'} 비교한 ${s.곳 + 1}곳 중 ${s.순위 === 1 ? '가장 비쌉니다' : s.순위 === s.곳 + 1 ? '가장 쌉니다' : `${s.순위}번째로 비쌉니다`}.</p></div>` : ''}
    ${p.끊김 ? `<div class="card hot"><p>새 수가표에서 이 시술을 찾지 못했습니다. 수가표의 어느 항목인지 다시 골라 주세요.</p><div class="btns"><button class="btn main" ${act('열기', { 창: '시술', id: p.id })}>항목 고르기</button></div></div>` : ''}
    <h2>병원별 가격</h2><p class="dim">싼 순서입니다. 큰 글씨는 부가세를 넣어 똑같이 맞춘 금액입니다.</p>
    <div class="list gap">${줄.map(r => `<div class="${r.나 ? 'me' : ''}" style="${r.상태 === '진행' ? '' : 'opacity:.55'}"><div class="row"><h3>${e(r.이름)}</h3><b class="num price">${span(r.낮, r.높)}</b></div>${tag(r)}
      <div class="row"><p class="dim small">${e(r.나 ? [r.이벤트 ? m.근거 : '', 조건말(m.조건)].filter(Boolean).join(' · ') : [r.상태 === '끝남' ? `${day(r.종료)}에 끝난 이벤트` : r.상태 === '예정' ? `${day(r.시작)}부터` : r.상태 === '오래됨' ? '확인한 지 오래됨' : r.종료 ? `${day(r.종료)}까지` : '', 조건말(r.조건), `${day(r.확인일)} 확인`].filter(Boolean).join(' · '))}</p><button class="edit" ${act('열기', { 창: '가격입력', 병원: r.나 ? 'mellow' : r.병원ID, 시술: p.id })} aria-label="${e(r.이름)} 가격 고치기">${r.나 && !r.이벤트 ? '이벤트 가격 넣기' : '고치기'}</button></div></div>`).join('')}</div>
    ${없음.length ? `<p class="dim gap">아직 가격을 모르는 곳: ${없음.map(c => e(c.짧은이름)).join(', ')}</p>` : ''}
    <p class="dim small gap">마취비·관리비 표시가 없으면 아직 확인하지 않은 것입니다. 표시만 하고 금액에는 더하지 않습니다.</p>
    <button class="btn main wide" ${act('열기', { 창: '가격입력', 시술: p.id })}>다른 병원 가격 넣기</button><button class="btn wide" ${act('열기', { 창: '시술', id: p.id })}>이 시술의 비교 기준 바꾸기</button>`;
}
const bookSum = y => [['가격 바뀜', y.변경], ['새 항목', y.추가], ['없어진 항목', y.삭제]].filter(([, l]) => l?.length).map(([t, l]) => more('요약' + t, `<span>${t}</span><span>${l.length}개</span>`, l.slice(0, 80).map(i => `<div class="row" style="padding:4px 0"><span>${e(i.이름)}</span><span class="num nw">${i.이전 ? `${n(i.이전)} → ` : ''}<b>${won(i.가격)}</b></span></div>`).join(''))).join('') + (y.끊김?.length ? `<p class="gap">비교에 쓰던 항목이 사라졌습니다: ${e(y.끊김.join(', '))}. 가격 탭에서 다시 연결해 주세요.</p>` : '');
const bookWait = (b = D.수가표.대기) => `<div class="card hot"><h3>올린 수가표를 확인해 주세요</h3><ul class="gap">${b.요약.확인.map(t => `<li>${e(t)}</li>`).join('')}</ul><p class="dim gap">${e(b.판)} ${e(b.기준일)} · ${b.항목수}개 항목</p>${bookSum(b.요약)}<div class="btns"><button class="btn" ${act('수가표', { 판ID: b.판ID, 결정: '취소' })}>쓰지 않기</button><button class="btn main" ${act('수가표', { 판ID: b.판ID, 결정: '반영' })}>이대로 반영</button></div></div>`;
function bookList() {
  const 말 = S.찾기.replace(/\s/g, '').toLowerCase(), 줄 = D.수가표.항목.filter(i => !말 || i.slice(0, 4).join('').replace(/\s/g, '').toLowerCase().includes(말)), 분류 = [...new Set(줄.map(i => i[0]))];
  const 항목 = list => { let 앞 = ''; return list.map(([, 묶, 이, 구, 가, 비]) => { const 머 = (묶 ? 묶 + ' · ' : '') + 이, t = 머 === 앞 ? '' : `<p style="margin-top:9px">${e(머)}</p>`; 앞 = 머; return `${t}<div class="row dim"><span>${e(구 || '기본')}${비 ? ` · ${e(비)}` : ''}</span><span class="num" style="color:var(--ink)">${won(가)}</span></div>`; }).join('') + '<div class="gap"></div>'; };
  return 분류.map(c => { const l = 줄.filter(i => i[0] === c); return 말 ? `<h3 style="margin-top:14px">${e(c)}</h3>${항목(l)}` : more('분류' + c, `<span>${e(c)}</span><span class="dim">${l.length}개</span>`, 항목(l)); }).join('') || `<p class="empty">${D.수가표.지금 ? '찾는 항목이 없습니다.' : '아직 올린 수가표가 없습니다. PDF를 올리면 멜로우 가격이 비교에 들어갑니다.'}</p>`;
}
function book() {
  const b = D.수가표, g = b.지금;
  return `<label class="btn main wide"><span>수가표 PDF 올리기</span><input id="pdf" type="file" accept="application/pdf,.pdf" class="vh"></label><p class="dim small gap">카카오톡으로 받은 PDF는 '파일에 저장'한 뒤 여기서 고르면 됩니다. 올리면 비교하는 가격도 바로 바뀝니다.</p>
    ${b.대기 ? bookWait() : ''}${g ? `<div class="card"><div class="row"><h3>지금 쓰는 수가표</h3><span class="dim">${e(g.판)}</span></div><p class="dim">${day(g.기준일)} 기준 · ${g.항목수}개 항목 · 부가세 별도</p><p class="dim">${day(g.올린시각)} ${e(g.올린사람)} 등록</p>${bookSum(g.요약 || {})}
    ${b.의심.length ? more('의심', `<span>확인해 볼 가격</span><span>${b.의심.length}개</span>`, `<p class="dim">여러 번 묶음이 1회 가격보다 회당 비쌉니다. 오타인지 확인해 주세요.</p>` + b.의심.map(o => `<p class="gap">${e(o.이름)}</p><div class="row dim small num nw"><span>1회 ${won(o.한번)}</span><span>${e(o.구분)} ${won(o.가격)} (회당 ${won(o.회당)})</span></div>`).join('')) : ''}
    <div class="btns">${b.이전 ? `<button class="btn" ${act('되돌리기', { 판ID: b.이전.판ID })}>이전 판으로 되돌리기</button>` : ''}${b.원본 ? '<a class="btn" href="/api/book.pdf" target="_blank">원본 보기</a>' : ''}</div></div>` : ''}
    <label class="f"><input id="find" type="search" placeholder="시술 이름으로 찾기" value="${e(S.찾기)}" enterkeyhint="search"></label>
    <div class="gap" id="found">${bookList()}</div>`;
}

// ── 조사 탭의 부품 ─────────────────────────────────────────
function placeView() {
  const p = D.위치.find(p => p.위치ID === S.위치) || D.위치[0], h = p.병원, 바탕 = D.위치.find(p => p.기준), r = x => x.병원?.반경['500'];
  return '<h2>어느 지역을 볼까요?</h2><p class="dim">천호역이 기본입니다. 다른 역을 더하면 피부과가 몇 곳인지 비교합니다.</p>' + chips([...D.위치.map(p => [p.위치ID, p.이름]), ['+', '+ 다른 역 보기']], p.위치ID, '위치') + (!D.열쇠.키_공공 ? keyCard('공공데이터포털', '아직 연결하지 않은 자료입니다. 정부에서 무료로 주는 열쇠(인증키)를 한 번만 넣으면 주변 피부과가 몇 곳인지, 새로 생긴 병원이 있는지 보여 드립니다.') : !h ? `<p class="empty">${e(D.수집.find(s => s.이름 === '위치')?.내용 || "홈에서 '지금 다시 확인하기'를 누르면 채워집니다.")}</p>` : `
    <h2>${e(p.이름)} 주변 피부과</h2><table><tr><th>거리</th><th>피부과 진료</th><th>피부과의원</th><th>1년 안에 개원</th></tr>${Object.entries(h.반경).map(([k, v]) => `<tr class="num"><td>${n(+k)}m 안</td><td>${v.전체}곳</td><td>${v.전문의}곳</td><td>${v.새로}곳</td></tr>`).join('')}</table>
    <p class="dim small gap">'피부과의원'은 피부과 전문의가 연 곳만 쓰는 이름입니다. ${ago(h.시각)} 심평원 자료</p>
    ${!p.기준 && r(바탕) ? `<p class="gap">500m 안 피부과 진료가 ${r(p).전체 === r(바탕).전체 ? `${e(바탕.이름)}과 같습니다` : `${e(바탕.이름)}보다 ${Math.abs(r(p).전체 - r(바탕).전체)}곳 ${r(p).전체 > r(바탕).전체 ? '많습니다' : '적습니다'}`}.</p>` : ''}
    ${more('가까운' + p.위치ID, `<span>가까운 순서로 보기</span><span class="dim">${h.목록.length}곳</span>`, h.목록.slice(0, 60).map(i => `<div class="row wrap" style="padding:6px 0"><span>${e(i.이름)}${i.전문의 ? ' <span class="pill">전문의</span>' : ''}</span><span class="dim num">${n(i.거리)}m</span></div>`).join(''))}`) +
    (D.위치.length > 1 && D.열쇠.키_공공 ? `<h2>지역끼리 비교</h2><table><tr><th>위치</th><th>피부과 진료</th><th>피부과의원</th></tr>${D.위치.map(q => `<tr class="num ${q.기준 ? 'me' : ''}"><td>${q.기준 ? `<b>${e(q.이름)}</b>` : e(q.이름)}</td><td>${r(q)?.전체 ?? '-'}</td><td>${r(q)?.전문의 ?? '-'}</td></tr>`).join('')}</table>` : '') + (p.기준 ? '' : `<div class="btns"><button class="btn" ${act('위치삭제', { 위치ID: p.위치ID })}>이 지역 지우기</button></div>`);
}
const 막대 = (l, 단위) => { const 큰 = Math.max(...l.map(x => x[1]), 1); return `<div class="list">${l.map(([t, v, 덧]) => `<div><div class="row"><span>${e(t)}</span><b class="num nw">${n(v)}${단위}</b></div><div class="bar" style="width:${v / 큰 * 100}%;margin:5px 0"></div>${덧 ? `<p class="dim small">${덧}</p>` : ''}</div>`).join('')}</div>`; };
function unniView() {
  const u = D.강남언니;
  if (!u) return '<p class="empty">아직 정리한 자료가 없습니다.</p>';
  return `<p class="dim gap">강남언니 공개 화면에서 이벤트 ${u.국내수 + u.일본수}개를 읽고 정리했습니다. ${day(u.확인일)} 기준이며 저절로 바뀌지 않습니다.</p>
    <h2>우리 병원이 할 일</h2>${u.할일.map(([t, 글], i) => `<div class="card"><h3>${i + 1}. ${e(t)}</h3><p class="dim gap">${e(글)}</p></div>`).join('')}
    <h2>요즘 많이 찾는 시술</h2><p class="dim">시술마다 맨 앞에 나온 이벤트들의 후기를 더한 숫자입니다. 실제 시술 건수는 공개되지 않아 후기로 가늠합니다.</p>${막대(u.시술.map(([t, v, k, 싼]) => [t, v, `이벤트 ${k}개, 가장 싼 것 ${won(싼)}`]), '개')}
    <h2>손님을 끄는 방법</h2><p class="dim">국내 이벤트 ${u.국내수}개의 제목과 가격에서 센 숫자입니다. 하나가 여러 방법을 쓰기도 합니다.</p>${막대(u.후킹.map(([t, a]) => [t, a, '']), '개')}
    <h2>일본 손님은 무엇을 찾나요?</h2><p class="dim">일본어 첫 화면의 기획전 ${u.일본.length}개를 후기가 많은 순서로 세웠습니다.</p>${막대(u.일본.map(([t, v, k, 중]) => [t, v, `이벤트 ${k}개, 보통 가격 ${won(중)}`]), '개')}<p class="dim small gap">강남언니는 ${u.언어.map(e).join(', ')} 화면이 있습니다. 이 앱은 아직 일본어 화면만 확인했습니다.</p>
    <h2>후기가 많은 이벤트</h2><div class="list">${u.국내.map(r => `<a class="ev" href="${e(url(r.주소))}" target="_blank" rel="noopener"><b>${e(r.제목)}</b><p class="dim small">${e(r.지역)} · 후기 ${n(r.후기)}개${r.평점 ? ` · 별점 ${pt(r.평점)}` : ''}</p><p class="num">${r.정가 ? `<s class="dim">${won(r.정가)}</s> ` : ''}<b>${won(r.가격)}</b></p></a>`).join('')}</div>
    <h2>천호에서는</h2><p>${e(u.이웃.이름)}만 올라와 있습니다. 후기 ${u.이웃.후기}개, 이벤트 ${u.이웃.이벤트}개, 최근 상담 신청 ${u.이웃.상담}명으로 표시됩니다.</p>`;
}
function listView() {
  const 입 = D.입점;
  if (!입) return '';                                                    // 연결이 끊겨 예전에 저장한 자료를 볼 때
  const 글 = v => !v ? '아직 모름' : v.상태 === '없음' ? '없음' : v.이벤트 == null ? '있음' : v.이벤트 ? `있음, 이벤트 ${n(v.이벤트)}개` : '있음, 이벤트 없음', 흐림 = v => v?.오래됨 ? ' (오래됨)' : '';
  return `<h2>강남언니에 병원이 올라와 있나요?</h2><p class="dim">강남언니에서 병원 이름으로 찾아본 결과입니다. 이벤트도 함께 적습니다.</p>${입.앱.slice(0, 1).map((p, i) => {
    const 나 = 입.목록.find(c => c.병원ID === 'mellow')?.값[i], 남 = 입.목록.filter(c => c.병원ID !== 'mellow'), 안 = 남.filter(c => c.값[i]), 있 = 안.filter(c => c.값[i].상태 === '입점');
    return `<div class="card">${more('입점' + p, `<span>${e(p)}<small>${나 || 안.length ? `우리는 ${글(나)} · 주변은 확인한 ${안.length}곳 중 ${있.length}곳 있음` : '아직 확인하지 않았습니다'}</small></span><span class="go">펼치기</span>`,
      `<div class="list">${입.목록.map(c => `<div class="row ${c.병원ID === 'mellow' ? 'me' : ''}" style="display:flex"><h3>${e(c.이름)}</h3><span><span class="dim small">${글(c.값[i])}${흐림(c.값[i])}</span> <button class="edit" ${act('열기', { 창: '입점입력', id: c.병원ID })} aria-label="${e(c.이름)} 입점 고치기">고치기</button></span></div>`).join('')}</div>`)}</div>`; }).join('')}`;
}
function appView() {
  const 있는 = D.채널.filter(c => c.목록.length), 빈 = D.채널.filter(c => !c.목록.length), 판 = 있는.find(c => c.이름 === S.플랫폼) || 있는[0];
  const 무엇 = 판?.이름 === '카카오톡' ? '친구' : '후기', 큰 = Math.max(...(판?.목록 || []).map(r => r.수 || 0), 1), t = 판?.통계;
  return `<h2>친구와 후기가 얼마나 많나요?</h2>${판 ? `${chips(있는.map(c => [c.이름, c.이름 === '카카오톡' ? '카카오톡 친구' : c.이름 + ' 후기']), 판.이름, '플랫폼')}${t ? `<p class="gap">적어 둔 ${t.곳}곳 중 우리가 <b>${t.순위}번째</b>로 많습니다.</p>` : ''}
    <div class="list gap">${판.목록.map(r => `<div class="${r.병원ID === 'mellow' ? 'me' : ''}" style="${r.오래됨 ? 'opacity:.55' : ''}"><div class="row"><h3>${e(r.이름)}${r.병원ID === 'mellow' ? ' (우리)' : ''}</h3><b class="num">${무엇} ${n(r.수)}${판.단위}</b></div><div class="bar" style="width:${(r.수 || 0) / 큰 * 100}%;margin:5px 0"></div><p class="dim small">${[r.평점 ? `별점 ${pt(r.평점)}점${r.만점 ? ` (${r.만점}점 만점)` : ''}` : '', r.증가 ? `4주 동안 ${r.증가.증가 < 0 ? '' : '+'}${n(r.증가.증가)}${판.단위}` : '', `${day(r.확인일)} 확인${r.오래됨 ? ', 새로 적어 주세요' : ''}`].filter(Boolean).join(' · ')}</p></div>`).join('')}</div>` : '<p class="dim">아직 적은 숫자가 없습니다.</p>'}
    ${빈.length ? `<p class="dim small gap">아직 적지 않은 곳: ${빈.map(c => e(c.이름)).join(', ')}</p>` : ''}
    <button class="btn main wide" ${act('열기', { 창: '주간입력' })}>친구 수·후기 수 적기</button><p class="dim small gap">자동으로 가져올 수 있는 공식 방법이 없어, 일주일에 한 번 직접 보고 적습니다.</p>
    ${listView()}`;
}

// ── 아래에서 올라오는 창 ──────────────────────────────────────
const 찾는곳 = (c, p) => D.링크.find(l => l[0] === c.병원ID && l[1] === p)?.[2] || D.플랫폼[p].replace('{q}', encodeURIComponent(c.이름.includes('천호') ? c.이름 : c.이름 + ' 천호'));
const W = {
  보는법: () => ['이 앱 보는 법', `<p>멜로우와 천호역 주변 병원을 비교해 주는 앱입니다. 가격과 그래프에서 <b>파란색은 우리(멜로우)</b>, 회색과 검은색은 주변 병원입니다.</p>
    <div class="list gap">${[['홈', '가격, 인기 시술, 후기의 결론과 확인해 주실 일이 나옵니다. 평소에는 여기만 보셔도 됩니다.'], ['가격', '시술마다 우리 가격과 주변 보통 가격을 나란히 보여 줍니다. 시술을 누르면 병원별 가격이 나옵니다.'], ['주변', '강남언니에서 인기 있는 시술과 손님을 끄는 방법, 병원별 후기 수, 지역별 피부과 수를 봅니다.'], ['설정', '숫자를 적거나, 비교할 병원과 알림을 바꿉니다.']].map(([a, b]) => `<div><h3>${a}</h3><p class="dim">${b}</p></div>`).join('')}</div>
    <h2>자주 나오는 말</h2><div class="list">${[['주변 보통', '주변 병원 가격을 싼 순서로 세웠을 때 한가운데 있는 가격입니다. 아주 싸거나 비싼 한 곳에 흔들리지 않습니다.'], ['비쌈 · 저렴 · 비슷함', `주변 보통보다 ${D.규칙.find(r => r.번호 === 2)?.값 ?? 10}% 넘게 비싸면 '비쌈', 그만큼 싸면 '저렴', 그 사이는 '비슷함'입니다.`], ['봤어요 · 맞아요', '주변 병원 홈페이지가 바뀌면 홈에 나옵니다. 확인하고 눌러 주시면 사라집니다.']].map(([a, b]) => `<div><h3>${a}</h3><p class="dim">${b}</p></div>`).join('')}</div>`],
  가격입력(v) {
    const p = D.가격.find(p => p.id === v.시술), r = p.목록.find(r => r.병원ID === v.병원) || (v.병원 === 'mellow' && p.멜로우?.이벤트 ? p.멜로우 : {});
    return ['가격 넣기', `<p>${e(시술이름(p))}</p><form data-send="가격저장"><input type="hidden" name="시술ID" value="${e(p.id)}"><label class="f">병원<select name="병원ID">${D.병원.map(c => `<option value="${e(c.병원ID)}" ${c.병원ID === v.병원 ? 'selected' : ''}>${e(c.짧은이름)}${c.병원ID === 'mellow' ? ' (이벤트 가격)' : ''}</option>`).join('')}</select></label>
      <div class="two">${field('지금 가격 (원)', '이벤트가', r.표시, 'inputmode="numeric" placeholder="예: 9900"')}${field('할인 전 가격 (선택)', '정가', r.정가 || '', 'inputmode="numeric"')}</div><label class="f">부가세<select name="VAT">${[['미표기', '표시가 없음'], ['별도', '부가세 별도'], ['포함', '부가세 포함']].map(([k, t]) => `<option value="${k}" ${k === r.VAT ? 'selected' : ''}>${t}</option>`).join('')}</select></label>
      <div class="two">${[['마취비', '마취'], ['사후관리비', '관리']].map(([t, k]) => `<label class="f">${t}<select name="${k}">${[['', '모름'], ['포함', '가격에 포함'], ['별도', '따로 받음']].map(([a, b]) => `<option value="${a}" ${a === (r[k] || '') ? 'selected' : ''}>${b}</option>`).join('')}</select></label>`).join('')}</div>
      ${field('조건 (선택)', '조건', r.조건, 'placeholder="예: 첫 방문, 카카오톡 친구"')}<div class="two">${field('시작일', '시작일', r.시작, 'type="date"')}${field('종료일', '종료일', r.종료, 'type="date"')}</div><button class="btn main wide">저장</button></form>
      <p class="dim gap">가격을 비우고 저장하면 비교에서 뺍니다. 멜로우를 고르면 수가표 대신 쓸 이벤트 가격이 됩니다.</p>${url(r.출처) ? `<a class="btn wide" href="${e(r.출처)}" target="_blank" rel="noopener">가격이 있는 페이지 열기</a>` : ''}`];
  },
  주간입력(v) {
    const 순 = D.병원.filter(c => c.병원ID === 'mellow' || c.자동확인 || D.채널.some(p => p.목록.some(r => r.병원ID === c.병원ID))), i = Math.min(v.i || 0, 순.length - 1), c = 순[i];
    return [`친구·후기 적기 ${i + 1}/${순.length}`, `<h3 class="big">${e(c.짧은이름)}</h3><p class="dim">아는 칸만 넣으면 됩니다. 비운 칸은 지난 값을 그대로 씁니다.</p><form data-send="채널저장" data-next="${i + 1 < 순.length ? i + 1 : ''}" data-id="${e(c.병원ID)}">
      ${Object.keys(D.플랫폼).map(p => { const r = D.채널.find(x => x.이름 === p)?.목록.find(r => r.병원ID === c.병원ID) || {}, l = 찾는곳(c, p), 지난 = x => x == null ? '' : `placeholder="지난 값 ${e(typeof x === 'number' && x > 99 ? n(x) : x)}"`;
        return `<div style="margin-top:18px"><div class="row"><h3>${e(p)}</h3><a href="${e(l)}" target="_blank" rel="noopener">페이지 열기</a></div>${p === '카카오톡' ? field('친구 수', p + '|친구수', '', `inputmode="numeric" ${지난(r.수)}`) : `<div class="two">${field('별점', p + '|평점', '', `inputmode="decimal" ${지난(r.평점 == null ? null : String(pt(r.평점)))}`)}${field('후기 수', p + '|리뷰수', '', `inputmode="numeric" ${지난(r.수)}`)}</div>`}</div>`; }).join('')}
      <button class="btn main wide">${i + 1 < 순.length ? '저장하고 다음 병원' : '저장하고 마치기'}</button></form>${i + 1 < 순.length ? `<button class="btn wide" ${act('열기', { 창: '주간입력', i: i + 1 })}>건너뛰기</button>` : ''}`];
  },
  입점입력(v) {
    const c = D.병원.find(c => c.병원ID === v.id), 줄 = D.입점.목록.find(x => x.병원ID === v.id);
    return [`${c.짧은이름}, 앱에 있나요?`, `<p class="dim">페이지를 열어 확인한 앱만 고르세요. 고르지 않은 앱은 지난 값이 그대로 남습니다.</p><form data-send="입점저장" data-id="${e(c.병원ID)}">
      ${D.입점.앱.map((p, i) => { const r = 줄.값[i], 지난 = r ? `${r.상태 === '입점' ? '있음' : '없음'}${r.이벤트 != null ? `, 이벤트 ${r.이벤트}개` : ''} (${day(r.확인일)} 확인)` : '확인 안 함';
        return `<div style="margin-top:18px"><div class="row"><h3>${e(p)}</h3><a href="${e(찾는곳(c, p))}" target="_blank" rel="noopener">페이지 열기</a></div><p class="dim small">지금: ${e(지난)}</p><div class="two"><label class="f">이 앱에<select name="${e(p)}|상태"><option value="">그대로 두기</option><option value="입점">앱에 있음</option><option value="없음">앱에 없음</option></select></label>${field('이벤트 수', p + '|이벤트', '', 'inputmode="numeric" placeholder="예: 3"')}</div></div>`; }).join('')}
      <button class="btn main wide">저장</button></form>`];
  },
  이력: () => ['지금까지 바뀐 것', D.이력.length ? `<div class="list">${D.이력.map(r => `<div><div class="row"><h3>${e(r.짧은이름 || '주변 병원')}</h3><span class="dim small">${ago(r.시각)}</span></div><p>${e(r.항목)}</p><p class="dim">${r.이전값 ? `${e(r.이전값)} → ` : ''}${e(r.새값)}</p><p class="dim small">${e(r.상태)}${r.처리자 ? ` · ${e(r.처리자)}` : ''}</p></div>`).join('')}</div>` : '<p class="empty">아직 바뀐 것이 없습니다.</p>'],
  병원목록: () => ['병원 목록', `<div class="list">${D.병원.map(c => `<button ${act('열기', { 창: '병원', id: c.병원ID })}><div class="row"><h3>${e(c.이름)}</h3><span class="dim small">${e(c.묶음)}</span></div><p class="dim">${e(c.주소)}</p><p class="dim small">${c.병원ID === 'mellow' ? '우리 병원' : c.자동확인 ? `홈페이지 자동 확인 · ${c.확인 ? `${ago(c.확인.시각)} ${e(c.확인.결과)}` : '확인 전'}` : '직접 입력'}</p></button>`).join('')}</div><button class="btn wide" ${act('열기', { 창: '병원고치기' })}>병원 추가</button>`],
  병원(v) {
    const c = D.병원.find(c => c.병원ID === v.id);
    return [c.짧은이름, `<p>${e(c.이름)}</p><p class="dim">${e(c.주소)}</p><p class="gap"><b>${e(c.지금.상태)}</b> ${e(c.지금.문구)}</p>${c.메모 ? `<div class="card"><p class="dim small">확인할 것</p><p>${e(c.메모)}</p></div>` : ''}
      <div class="list gap">${요일.map((y, i) => `<div class="row" style="display:flex"><span>${y}요일</span><span class="num">${c.시간[i] ? c.시간[i][0] ? c.시간[i].join('~') : '휴진' : '확인 필요'}</span></div>`).join('')}<div class="row" style="display:flex"><span>점심</span><span>${e(c.점심 || '확인 필요')}</span></div></div><p class="dim small">${day(c.시간확인)} 확인${c.오래됨 ? ' · 오래돼 비교에서 뺐습니다' : ''}</p>
      <div class="btns">${c.전화 ? `<a class="btn" href="tel:${e(c.전화)}">전화</a>` : ''}${url(c.홈페이지 || c.출처) ? `<a class="btn" href="${e(c.홈페이지 || c.출처)}" target="_blank" rel="noopener">페이지 열기</a>` : ''}<button class="btn" ${act('열기', { 창: '병원고치기', id: c.병원ID })}>정보 고치기</button><button class="btn main" ${act('열기', { 창: '시간고치기', id: c.병원ID })}>시간 고치기</button></div>`];
  },
  시간고치기(v) {
    const c = D.병원.find(c => c.병원ID === v.id), l = (c.점심 || '').split('-');
    return [`${c.짧은이름} 시간`, `<form data-send="시간저장" data-id="${e(c.병원ID)}"><p class="dim">쉬는 날은 두 칸을 비워 두세요. 그대로 맞으면 저장만 눌러도 확인일이 오늘로 바뀝니다.</p>${[...요일, '점심'].map((y, i) => { const h = i < 7 ? c.시간[i] || ['', ''] : l; return `<div class="day3"><span>${y}</span><input type="time" name="a${i}" value="${e(h[0] || '')}" aria-label="${y} 시작"><input type="time" name="b${i}" value="${e(h[1] || '')}" aria-label="${y} 마감"></div>`; }).join('')}${field('메모', '메모', c.메모)}<button class="btn main wide">저장</button></form>`];
  },
  병원고치기(v) {
    const c = D.병원.find(c => c.병원ID === v.id) || { 묶음: '미용 의원' };
    return [v.id ? `${c.짧은이름} 정보` : '병원 추가', `<form data-send="병원저장" data-id="${e(v.id || '')}">${v.id ? '' : field('병원 이름', '이름', '', 'placeholder="예: ○○피부과의원"')}<label class="f">묶음<select name="묶음">${(v.id === 'mellow' ? ['우리'] : ['미용 의원', '피부과 전문의']).map(k => `<option ${k === c.묶음 ? 'selected' : ''}>${k}</option>`).join('')}</select></label>${field('주소', '주소', c.주소)}${field('전화', '전화', c.전화, 'inputmode="tel"')}${field('홈페이지', '홈페이지', c.홈페이지, 'type="url" placeholder="https://"')}
      ${v.id === 'mellow' ? '' : `<label class="check gap"><span>홈페이지를 한 시간마다 자동으로 확인</span><input type="checkbox" name="자동확인" ${c.자동확인 ? 'checked' : ''}></label><label class="check"><span>비교에 넣기</span><input type="checkbox" name="비교" checked></label>`}<button class="btn main wide">저장</button></form>`];
  },
  시술목록: () => ['비교할 시술', `<div class="list">${D.가격.map(p => `<button ${act('열기', { 창: '시술', id: p.id })}><h3>${e(시술이름(p))}</h3><p class="dim small">${p.멜로우 ? e(p.멜로우.근거) : p.끊김 ? '수가표에서 항목을 찾지 못함' : '수가표 항목을 고르지 않음'}</p></button>`).join('')}</div><button class="btn wide" ${act('열기', { 창: '시술' })}>시술 추가</button>`],
  시술(v) {
    const p = D.가격.find(p => p.id === v.id) || { 곱: 1 }, 분류 = [...new Set(D.수가표.항목.map(i => i[0]))];
    return [v.id ? '비교 기준 고치기' : '시술 추가', `<form data-send="시술저장" data-id="${e(v.id || '')}">${field('시술 이름', '이름', p.이름, 'placeholder="예: 인모드 1부위"')}<div class="two">${field('분류', '분류', p.분류, 'placeholder="예: 리프팅"')}${field('기준 (선택)', '기준', p.기준, 'placeholder="예: 국산"')}</div>
      <label class="f">우리 수가표 항목<select name="수가표키"><option value="">연결하지 않음</option>${분류.map(g => `<optgroup label="${e(g)}">${D.수가표.항목.filter(i => i[0] === g).map(i => `<option value="${e(i[6])}" ${i[6] === p.수가표키 ? 'selected' : ''}>${e([i[1], i[2], i[3]].filter(Boolean).join(' · '))} ${won(i[4])}</option>`).join('')}</optgroup>`).join('')}</select></label>
      ${field('곱하기 (100샷 가격으로 300샷을 비교하면 3)', '곱', p.곱, 'inputmode="decimal"')}${field('홈페이지에서 찾을 말', '찾는말', p.찾는말, 'placeholder="예: 슈링크 300 !울쎄라"')}<p class="dim small gap">띄어 쓰면 모두 들어 있어야 하고, /는 그중 하나, !는 있으면 뺍니다. 비우면 자동으로 찾지 않습니다.</p>
      ${v.id ? '<label class="check gap"><span>비교에 쓰기</span><input type="checkbox" name="사용" checked></label>' : ''}<button class="btn main wide">저장</button></form>`];
  },
  사용자: () => ['볼 수 있는 사람', `<p class="dim">여기서 허용한 사람만 볼 수 있습니다.</p><div class="list">${D.사용자.map(u => `<div><div class="row"><h3>${e(u.이름 || u.이메일)}</h3><span class="dim small">${e(u.권한 === '관리' ? '관리자' : u.상태)}</span></div><p class="dim small">${e(u.이메일)} · ${u.최근접속 ? `${ago(u.최근접속)} 접속` : '접속 전'}</p>${u.이메일 === D.나.이메일 ? '' : `<div class="btns">${u.상태 === '허용' ? '' : `<button class="btn main" ${act('사용자', { 이메일: u.이메일, 상태: '허용' })}>허용</button>`}<button class="btn" ${act('사용자', { 이메일: u.이메일, 상태: '삭제' })}>삭제</button></div>`}</div>`).join('')}</div>
    <h2>미리 허용하기</h2><form data-send="사용자">${field('테일스케일에 로그인할 이메일', '이메일', '', 'type="email" inputmode="email" autocapitalize="off"')}${field('이름', '이름', '', 'placeholder="예: 실장님"')}<input type="hidden" name="상태" value="허용"><button class="btn main wide">허용 목록에 넣기</button></form>`],
  인증키: () => ['무료 자료 연결', `<p class="dim">모두 무료입니다. 저장하면 바로 시험해 결과를 알려 드립니다.</p>` + [['키_공공', '공공데이터포털', '지역마다 피부과가 몇 곳인지, 새로 생긴 병원이 있는지', 'https://www.data.go.kr/', ['회원가입하고 로그인합니다.', "'건강보험심사평가원_병원정보서비스'와 '소상공인시장진흥공단_상가(상권)정보'를 찾아 각각 '활용신청'을 누릅니다.", "'마이페이지'의 '일반 인증키'를 붙여 넣습니다. Encoding과 Decoding 중 아무거나 됩니다. 승인 뒤 한 시간쯤 걸릴 수 있습니다."]]].map(([k, t, 쓰, 주소, 순서]) => `<form class="card" data-send="키저장" data-id="${k}"><div class="row"><h3>${t}</h3><span class="dim small">${D.열쇠[k] ? '넣음' : '비어 있음'}</span></div>${쓰 ? `<p class="dim">${쓰}</p>` : ''}${순서.length ? `<ol class="small gap">${순서.map(s => `<li>${s}</li>`).join('')}</ol><a href="${주소}" target="_blank" rel="noopener">발급 페이지 열기</a>` : ''}${field('붙여 넣기', '값', '', `placeholder="${D.열쇠[k] ? '바꿀 때만 넣으세요' : ''}" autocapitalize="off" spellcheck="false"`)}<p class="gap" data-out></p><div class="btns"><button class="btn main">저장하고 시험</button></div></form>`).join('')],
  알림() {
    const 앱 = matchMedia('(display-mode: standalone)').matches || navigator.standalone, 된 = 'PushManager' in window && 'serviceWorker' in navigator;
    return ['아이폰 알림', (!앱 && !된 ? `<div class="card hot"><h3>먼저 홈 화면에 추가해 주세요</h3><ol class="gap"><li>사파리 아래쪽 공유 버튼을 누릅니다.</li><li>'홈 화면에 추가'를 누릅니다.</li><li>홈 화면의 '멜로우 비교'로 다시 열어 이 화면에 오면 알림을 켤 수 있습니다.</li></ol></div>` : `<p>주변 병원의 가격이 바뀌거나 이벤트가 끝나갈 때 알려 드립니다.</p><button class="btn main wide" data-do="알림켜기">${D.내아이폰 ? '이 아이폰 다시 등록' : '알림 켜기'}</button>${D.내아이폰 ? `<button class="btn wide" data-do="알림시험">시험 알림 보내기</button><button class="btn wide" data-do="알림해제">알림 끄기</button>` : ''}`) +
      (boss() ? `<h2>조용한 시간</h2><p class="dim">이 시간에 생긴 알림은 아침에 모아 보냅니다.</p><form data-send="설정저장"><div class="two">${field('시작', '조용한시작', D.설정.조용한시작, 'type="time"')}${field('끝', '조용한끝', D.설정.조용한끝, 'type="time"')}</div><button class="btn wide">저장</button></form>` : '')];
  },
  상태: () => ['자료가 잘 들어오는지', `<div class="list">${D.수집.filter(s => 쓰는자료.includes(s.이름)).map(s => `<div><div class="row"><h3>${e(s.이름표)}</h3><span class="dim small">${ago(s.시각)}</span></div><p class="${s.상태 === '실패' ? '' : 'dim'}">${{ 성공: '정상', 안내: '준비 필요', 실패: '문제 있음' }[s.상태]}: ${e(s.내용)}</p>${s.상태 === '실패' && s.성공시각 ? `<p class="dim small">마지막 성공 ${ago(s.성공시각)}</p>` : ''}</div>`).join('') || '<p>아직 조사하지 않았습니다.</p>'}</div><p class="dim gap">맥미니 시각 ${e(D.시각)}</p>`],
  위치: () => ['지역 추가', `<form data-send="위치찾기">${field('역이나 장소 이름', 'q', '', 'placeholder="예: 성수, 잠실, 강남역" enterkeyhint="search"')}<button class="btn main wide">찾기</button></form><button class="btn wide" data-do="내위치">지금 내 위치로 조사</button><div class="list gap" data-out></div><p class="dim small gap">천호역에서 20km 안의 지하철역과 서울 주요 장소를 찾을 수 있습니다.</p>`],
};
function open(v) {
  sheet = v;
  const [t, body] = W[v.창](v), d = $('#sheet');
  d.innerHTML = `<div class="top"><h2>${e(t)}</h2><button data-do="닫기">닫기</button></div>${body}`;
  if (!d.open) d.showModal();
  if (T.className) d.append(T);
  d.scrollTop = 0;
}
const close = () => { sheet = null; $('#sheet').close(); document.body.append(T); };
const again = () => { if (sheet) open(sheet); };                       // 그사이 닫았으면 다시 열지 않는다
const placeHits = l => l.map(h => `<button class="row" style="display:flex" ${act('위치추가', h)}><span>${e(h.이름)}</span><span class="dim small">${e(h.종류)}</span></button>`).join('') || '<p class="dim">찾는 곳이 없습니다. 역 이름으로 다시 찾아 주세요.</p>';

// ── 누르는 일 ────────────────────────────────────────────
function watchRun() {
  clearTimeout(watchRun.t);
  watchRun.t = setTimeout(async () => { try { run = await call('/api/run'); } catch { } if (run && run.끝) return load(); draw(); watchRun(); }, 1200);
}
const wait = async (el, text, fn) => { const t = el.innerHTML; el.disabled = true; el.innerHTML = `<span class="spin"></span>${text}`; try { return await fn(); } finally { el.disabled = false; el.innerHTML = t; } };
const key8 = s => Uint8Array.from(atob((s + '='.repeat(-s.length & 3)).replace(/-/g, '+').replace(/_/g, '/')), c => c.charCodeAt(0));
const A = {
  새로고침: () => load(),
  탭(v) { tab = v.탭; for (const k of ['조사', '가격', '시술', '거름', '날']) if (k in v) S[k] = v[k]; S.칸 = null; history.replaceState(0, '', '#' + encodeURIComponent(tab)); draw(); $('#main').scrollTop = 0; },
  고르기(v) { if (v.위치 === '+') return open({ 창: '위치' }); if (!('칸' in v)) S.칸 = null; Object.assign(S, v); draw(); if ('시술' in v || '조사' in v || '가격' in v) $('#main').scrollTop = 0; },
  펴기(v) { S.폄.has(v.키) ? S.폄.delete(v.키) : S.폄.add(v.키); draw(); },
  열기: open, 닫기: close,
  async 조사() { run = await post('조사'); draw(); watchRun(); },
  async 처리(v) { await post('처리', v); toast(v.결정 === '반영' ? '반영했습니다. 비교 가격이 바뀌었습니다.' : '확인했습니다.'); load(); },
  async 평가(v) { await post('평가', v); toast('기록했습니다.'); },
  async 사용자(v) { if (v.상태 === '삭제' && !confirm('이 사람이 더는 볼 수 없게 할까요?')) return; await post('사용자', v); toast(v.상태 === '허용' ? '허용했습니다.' : '처리했습니다.'); await load(); again(); },
  async 수가표(v) { await post('수가표', v); toast(v.결정 === '반영' ? '수가표를 반영했습니다.' : '쓰지 않기로 했습니다.'); load(); },
  async 되돌리기(v) { if (!confirm('이전 수가표로 되돌릴까요?')) return; await post('수가표', { ...v, 결정: '반영' }); toast('이전 수가표로 되돌렸습니다.'); load(); },
  async 앱삭제(v) { await post('앱삭제', v); await load(); again(); },
  async 앱추가(v, el) { await wait(el, '넣는 중', () => post('앱추가', v)); await load(); again(); toast('추가했습니다.'); },
  async 위치추가(v, el) { const r = await wait(el, '조사하는 중', () => post('위치추가', v)); close(); toast(r.내용 || '추가했습니다.'); S.조사 = '위치'; await load(); S.위치 = D.위치.at(-1).위치ID; draw(); },
  async 위치삭제(v) { if (!confirm('이 위치를 지울까요?')) return; await post('위치삭제', v); S.위치 = 0; load(); },
  내위치(v, el) {
    if (!navigator.geolocation) return toast('이 기기에서는 위치를 알 수 없습니다.');
    wait(el, '위치를 찾는 중', () => new Promise((ok, no) => navigator.geolocation.getCurrentPosition(p => ok(p.coords), () => no(new Error('위치를 받지 못했습니다. 아이폰 설정에서 사파리의 위치 사용을 허용해 주세요.')), { enableHighAccuracy: true, timeout: 15000 })))
      .then(c => A.위치추가({ 이름: `내 위치 ${new Date().toLocaleTimeString('ko-KR', { hour: '2-digit', minute: '2-digit', hour12: false })}`, 위도: c.latitude, 경도: c.longitude }, el)).catch(x => toast(x.message));
  },
  async 알림켜기(v, el) {
    if (await Notification.requestPermission() !== 'granted') return toast("알림이 꺼져 있습니다. 아이폰 '설정 → 알림 → 멜로우 비교'에서 켜 주세요.");
    await wait(el, '등록하는 중', async () => { const r = await navigator.serviceWorker.ready, s = await r.pushManager.getSubscription() || await r.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: key8(D.알림열쇠) }); toast((await post('알림등록', { 구독: s.toJSON() })).내용); });
    await load(); again();
  },
  async 알림시험() { toast((await post('알림시험')).내용); },
  async 알림해제() { await post('알림해제'); toast('알림을 껐습니다.'); await load(); again(); },
  async 엑셀만들기(v, el) {
    await wait(el, '만드는 중', async () => { const r = await fetch('/api/export.xlsx'); if (!r.ok) throw new Error('파일을 만들지 못했습니다.'); picked = new File([await r.blob()], `멜로우_주변비교_${D.시각.slice(0, 10)}.xlsx`, { type: r.headers.get('Content-Type') }); });
    $('#xl').innerHTML = navigator.canShare?.({ files: [picked] }) ? '<button class="btn main wide" data-do="엑셀보내기">저장하거나 보내기</button>' : `<a class="btn main wide" href="${URL.createObjectURL(picked)}" download="${e(picked.name)}">파일 저장</a>`;
  },
  엑셀보내기: () => navigator.share({ files: [picked] }).catch(() => { }),
};
document.addEventListener('click', async ev => {
  const b = ev.target.closest('[data-do]');
  if (!b || b.disabled) return;
  try { await A[b.dataset.do](b.dataset.v ? JSON.parse(b.dataset.v) : {}, b); } catch (x) { toast(x.message); }
});
document.addEventListener('submit', async ev => {
  ev.preventDefault();
  const f = ev.target, 일 = f.dataset.send, v = Object.fromEntries(new FormData(f)), b = f.querySelector('button:not([type])'), out = f.querySelector('[data-out]') || $('#sheet [data-out]'), id = f.dataset.id;
  for (const c of f.querySelectorAll('input[type=checkbox]')) v[c.name] = c.checked;
  try {
    await wait(b, '저장하는 중', async () => {
      if (일 === '위치찾기') { out.innerHTML = placeHits(await call('/api/places?q=' + encodeURIComponent(v.q))); return; }
      if (일 === '앱찾기') { out.innerHTML = (await call('/api/apps?q=' + encodeURIComponent(v.q))).map(a => `<button class="row" style="display:flex" ${act('앱추가', { 앱ID: a.앱ID, 이름: a.이름 })}><span>${e(a.이름)}</span><span class="dim small">평가 ${n(a.평가수)}</span></button>`).join('') || '<p class="dim">찾는 앱이 없습니다.</p>'; return; }
      if (일 === '키저장') { const r = await post(일, { 이름: id, 값: v.값 }); out.textContent = `${{ 성공: '연결됐습니다.', 안내: '', 실패: '아직 안 됩니다.' }[r.상태]} ${r.내용}`; f.reset(); load(); return; }
      if (일 === '채널저장') { const 값 = {}; for (const [k, x] of Object.entries(v)) { const [p, c] = k.split('|'); (값[p] ||= {})[c] = x; } await post(일, { 병원ID: id, 값 }); await load(); toast('저장했습니다.'); return f.dataset.next ? open({ 창: '주간입력', i: +f.dataset.next }) : close(); }
      if (일 === '입점저장') { const 값 = {}; for (const [k, x] of Object.entries(v)) { const [p, c] = k.split('|'); (값[p] ||= {})[c] = x; } await post(일, { 병원ID: id, 값 }); }
      else if (일 === '시간저장') { const h = i => v['a' + i] && v['b' + i] ? [v['a' + i], v['b' + i]] : null; await post(일, { 병원ID: id, 시간: 요일.map((_, i) => h(i)), 점심: h(7) ? h(7).join('-') : '', 메모: v.메모 }); }
      else await post(일, { ...v, ...(일 === '병원저장' ? { 병원ID: id } : 일 === '시술저장' ? { 시술ID: id } : 일 === '규칙저장' ? { 번호: +id } : {}) });
      toast('저장했습니다.'); await load();
      if (일 === '사용자') again(); else if (!['규칙저장', '설정저장'].includes(일)) close();
    });
  } catch (x) { toast(x.message); }
});
document.addEventListener('change', async ev => {
  if (ev.target.id !== 'pdf' || !ev.target.files[0]) return;
  const b = ev.target.closest('label'), form = new FormData();
  form.append('file', ev.target.files[0]);
  b.firstElementChild.innerHTML = '<span class="spin"></span>수가표를 읽는 중입니다';
  try {
    const r = await call('/api/book', { method: 'POST', headers: { 'X-App': 'mellow' }, body: form });
    await load();
    toast(r.결과 === '같음' ? `지금 수가표와 같은 내용입니다. (${r.항목수}개 항목)` : r.결과 === '반영' ? `${r.항목수}개 항목을 반영했습니다. 가격 바뀜 ${r.요약.변경.length}개, 새 항목 ${r.요약.추가.length}개, 없어진 항목 ${r.요약.삭제.length}개` : '반영하기 전에 확인할 것이 있습니다.');
  } catch (x) { toast(x.message); draw(); }
});
document.addEventListener('input', ev => { if (ev.target.id === 'find') { S.찾기 = ev.target.value; $('#found').innerHTML = bookList(); } });
document.addEventListener('toggle', ev => { const id = ev.target.dataset?.id; if (id) ev.target.open ? S.폄.add(id) : S.폄.delete(id); }, true);
$('#sheet').addEventListener('click', ev => { if (ev.target === $('#sheet')) close(); });

// ── 계속 새로 고치기: 열 때, 돌아올 때, 보고 있는 동안 1분마다 ───────────────
document.addEventListener('visibilitychange', () => { if (!document.hidden) load(); });
setInterval(() => { if (!document.hidden && document.activeElement?.id !== 'find') load(); }, 60000);
if ('serviceWorker' in navigator) {
  navigator.serviceWorker.register('/sw.js');
  navigator.serviceWorker.addEventListener('message', ev => { if (ev.data?.tab) A.탭({ 탭: ev.data.tab }); });
}
load();

// 키보드가 닫히거나 화면 크기가 바뀌면, 아이폰이 밀어 올린 화면을 제자리로 돌린다
const settle = () => setTimeout(() => { if (!document.activeElement?.matches('input, textarea, select')) scrollTo(0, 0); }, 120);
addEventListener('focusout', settle);
addEventListener('resize', settle);
addEventListener('pageshow', settle);
visualViewport?.addEventListener('resize', settle);

// 보통 아이폰은 위 여백이 62 이하다. 그보다 크면 시계가 오른쪽 구석에 있는 화면으로 본다
const probe = document.body.appendChild(document.createElement('div'));
probe.style.cssText = 'position:fixed;top:0;width:0;height:env(safe-area-inset-top);visibility:hidden';
const corner = () => document.documentElement.classList.toggle('corner', probe.offsetHeight > 68);
corner(); new ResizeObserver(corner).observe(probe);
addEventListener('resize', corner); addEventListener('pageshow', corner);
