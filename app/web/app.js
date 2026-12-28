// 멜로우 비교 · 아이폰 화면. 맥미니가 보내 준 자료 한 묶음(D)을 탭별로 그린다.
'use strict';
const $ = s => document.querySelector(s), 요일 = [...'월화수목금토일'], 탭들 = ['지금', '가격', '시간', '조사', '더보기'];
let D = null, tab = 탭들.includes(decodeURIComponent(location.hash.slice(1))) ? decodeURIComponent(location.hash.slice(1)) : '지금';
let live = true, busy = false, run = null, sheet = null, found = [], picked = null;
const S = { 가격: '비교', 시술: '', 날: null, 조사: '상권', 위치: 0, 플랫폼: '카카오톡', 찾기: '', 폄: new Set(), 칸: null };

// ── 글자 다듬기 ──────────────────────────────────────────
const e = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]);
const n = v => v == null ? '-' : Math.round(v).toLocaleString('ko-KR'), won = v => n(v) + '원', span = (a, b) => Math.round(a) === Math.round(b) ? won(a) : `${n(a)}~${won(b)}`;
const when = s => new Date(s.replace(' ', 'T') + '+09:00'), day = s => s ? `${+s.slice(5, 7)}월 ${+s.slice(8, 10)}일` : '', mm = s => +s.slice(0, 2) * 60 + +s.slice(3, 5);
const ago = s => { if (!s) return '기록 없음'; const m = (Date.now() - when(s)) / 6e4; return m < 2 ? '방금' : m < 60 ? `${Math.floor(m)}분 전` : m < 1440 ? `${Math.floor(m / 60)}시간 전` : day(s); };
const act = (name, v = {}) => `data-do="${name}" data-v="${e(JSON.stringify(v))}"`;
const pt = v => Number.isInteger(v) ? v.toFixed(1) : v;
const pill = t => `<span class="pill ${e(t)}">${e(t)}</span>`, url = s => /^https?:\/\//.test(s || '') ? s : '';
const chips = (list, on, name) => `<div class="chips">${list.map(([k, t]) => `<button class="${k === on ? 'on' : ''}" ${act('고르기', { [name]: k })}>${e(t)}</button>`).join('')}</div>`;
const seg = (list, on, name) => `<div class="seg">${list.map(k => `<button class="${k === on ? 'on' : ''}" ${act('고르기', { [name]: k })}>${e(k)}</button>`).join('')}</div>`;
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
  $('#main').innerHTML = x.막힘 === '대기' ? `<div class="card hot"><h3>허용을 기다리고 있습니다</h3><p class="gap">관리자 아이폰의 '지금' 화면에서 <b>허용</b>을 누르면 자동으로 열립니다.</p><p class="dim gap">${e(x.이메일)}</p></div>` : `<div class="card"><p>${x.막힘 === '거절' ? '이 계정은 볼 수 없습니다. 관리자에게 문의해 주세요.' : e(x.막힘)}</p></div>`;
  setTimeout(load, 5000);
}

// ── 그리기 ─────────────────────────────────────────────
function draw() {
  if (!D) return;
  const old = (Date.now() - when(D.시각)) / 6e4 > 30, wait = D.대기.length + (D.수가표.대기 ? 1 : 0) + D.사용자.filter(u => u.상태 === '대기').length;
  $('#title').textContent = tab; document.title = `${tab} · 멜로우 비교`;
  $('#fresh').textContent = live ? `${ago(D.시각)} 갱신` : '다시 연결';
  $('#band').hidden = live && !old;
  $('#band').textContent = `맥미니와 연결이 끊겼습니다. ${ago(D.시각)} 자료를 보여 드립니다. 테일스케일 앱이 켜져 있는지 확인해 주세요.`;
  $('#nav').innerHTML = 탭들.map(t => `<button class="${t === tab ? 'on' : ''}" ${act('탭', { 탭: t })} ${t === tab ? 'aria-current="page"' : ''}>${t}${t === '지금' && wait ? `<i>${wait}</i>` : ''}</button>`).join('');
  const 옆 = [...document.querySelectorAll('.chips')].map(c => c.scrollLeft), 위 = $('#main').scrollTop;
  $('#main').innerHTML = V[tab]();
  document.querySelectorAll('.chips').forEach((c, i) => c.scrollLeft = 옆[i] || 0);
  $('#main').scrollTop = 위;
}
const V = {
  지금() {
    const me = 멜로우(), 상 = D.위치.find(p => p.기준)?.상권, 문 = D.병원.filter(c => c !== me && ['진료 중', '점심'].includes(c.지금.상태)).length, 새사람 = D.사용자.filter(u => u.상태 === '대기'), 묶음 = {};
    for (const r of D.대기) (묶음[r.짧은이름] ||= []).push(r);
    return `<div class="tiles">
      <button class="card" ${act('탭', { 탭: '시간' })}><span class="dim">멜로우 ${e(me.지금.상태)}</span><p class="big">${e(me.지금.문구)}</p><span class="dim">${D.공휴일 ? e(D.공휴일) : `주변 ${문}곳 진료 중`}</span></button>
      <button class="card" ${act('탭', { 탭: '조사', 조사: '상권' })}><span class="dim">천호역 지금</span>${상 ? `<p class="big num">${n(상.낮)}~${n(상.높)}명</p><span class="dim">${e(상.혼잡도)} · ${ago(상.시각 + ':00')}</span>` : '<p class="big">준비 전</p><span class="dim">인증키를 넣으면 보입니다</span>'}</button></div>
      ${runCard()}
      ${새사람.map(u => `<div class="card hot"><h3>새 사용자를 허용할까요?</h3><p>${e(u.이름)}</p><p class="dim">${e(u.이메일)}</p><div class="btns"><button class="btn" ${act('사용자', { 이메일: u.이메일, 상태: '거절' })}>거절</button><button class="btn main" ${act('사용자', { 이메일: u.이메일, 상태: '허용' })}>허용</button></div></div>`).join('')}
      ${D.수가표.대기 ? bookWait() : ''}
      ${Object.entries(묶음).map(([이름, rs]) => pending(이름, rs)).join('')}
      <h2>주변과 다른 점</h2>${D.문장.map(sentence).join('') || '<p class="empty">지금은 눈에 띄는 차이가 없습니다.</p>'}`;
  },
  가격() {
    if (S.가격 === '우리 수가표') return seg(['비교', '우리 수가표'], S.가격, '가격') + book();
    const 된 = D.가격.filter(p => p.멜로우 && p.통계), 수 = k => 된.filter(p => p.통계.판정 === k).length, p = D.가격.find(p => p.id === S.시술);
    return seg(['비교', '우리 수가표'], S.가격, '가격') + chips([['', '전체'], ...D.가격.map(p => [p.id, 시술이름(p)])], p ? p.id : '', '시술') + (p ? priceOne(p) : `
      <div class="stats"><div>시술<b>${된.length}개</b></div><div>비쌈<b>${수('비쌈')}개</b></div><div>비슷<b>${된.length - 수('비쌈') - 수('저렴')}개</b></div><div>저렴<b>${수('저렴')}개</b></div></div>
      <p class="dim gap">주변 중간값과 차이가 큰 순서입니다. 모두 VAT 포함이며, 주변은 대부분 이벤트 가격이고 멜로우는 수가표 가격입니다.</p>
      <p class="dim small"><span class="key"></span>멜로우 <span class="key soon"></span>주변 최저~최고</p>
      <div class="list">${[...D.가격].sort((a, b) => (b.통계?.중간차 ?? -1e9) - (a.통계?.중간차 ?? -1e9)).map(priceRow).join('')}</div><button class="btn wide" ${act('열기', { 창: '시술목록' })}>비교할 시술 고르기</button>`);
  },
  시간() {
    const 오늘 = D.요일, d = S.날 ?? 오늘, 시작 = 9 * 60, 끝 = 22 * 60, x = m => (Math.min(Math.max(m, 시작), 끝) - 시작) / (끝 - 시작) * 100, me = 멜로우(), 내 = me.시간[d];
    const 남 = D.병원.filter(c => c !== me && c.시간[d]?.[0]), 늦게 = 내?.[0] ? 남.filter(c => c.시간[d][1] > 내[1]).length : 남.length, 일찍 = 내?.[0] ? 남.filter(c => c.시간[d][0] < 내[0]).length : 0;
    const 지금 = new Date(when(D.시각).getTime() + 9 * 36e5), t = 지금.getUTCHours() * 60 + 지금.getUTCMinutes(), 인구 = D.위치.find(p => p.기준)?.상권?.요일별?.[d]?.slice(9, 22), 많 = Math.max(...(인구 || []).map(v => v || 0), 1);
    const 줄 = c => { const h = c.시간[d], l = c.점심; return `<button class="line ${c === me ? 'me' : ''}" ${act('열기', { 창: '병원', id: c.병원ID })}><span class="who">${e(c.짧은이름)}</span><span class="lane">${h?.[0] ? `<u style="left:${x(mm(h[0]))}%;width:${x(mm(h[1])) - x(mm(h[0]))}%"></u>${l && d < 5 ? `<s style="left:${x(mm(l))}%;width:${x(mm(l.slice(6))) - x(mm(l))}%"></s>` : ''}` : `<em>${h ? '휴진' : '확인 필요'}</em>`}</span></button>`; };
    return `<div class="days">${요일.map((y, i) => `<button class="${i === d ? 'on' : ''}" ${act('고르기', { 날: i })} aria-label="${y}요일">${i === 오늘 ? '오늘' : y}</button>`).join('')}</div>
      <p class="big" style="margin-top:16px">${요일[d]}요일 ${내?.[0] ? `멜로우 ${내[0]}~${내[1]}` : '멜로우 휴진'}</p><p class="dim">${내?.[0] ? `멜로우 마감 뒤에도 진료 ${늦게}곳 · 더 일찍 시작 ${일찍}곳` : `주변은 ${늦게}곳이 진료합니다`}${D.공휴일 && d === 오늘 ? `. 오늘은 ${e(D.공휴일)}이라 다를 수 있습니다` : ''}</p>
      <div class="gantt" style="margin-top:32px"><div class="ticks">${[9, 12, 15, 18, 21].map(h => `<b style="left:${x(h * 60)}%"><span>${h}시</span></b>`).join('')}${d === 오늘 && t > 시작 && t < 끝 ? `<b class="now" style="left:${x(t)}%"></b>` : ''}</div>
      ${[me, ...D.병원.filter(c => c !== me).sort((a, b) => (b.시간[d]?.[1] || '').localeCompare(a.시간[d]?.[1] || ''))].map(줄).join('')}</div>
      <p class="dim small gap"><span class="key"></span>멜로우 <span class="key soon"></span>주변 병원${d === 오늘 ? ' · 빨간 선은 지금' : ''} · 옅은 부분은 점심</p>
      <h2>같은 시간대 천호역 인구</h2>${인구?.some(v => v) ? `<div class="cols" style="height:80px;margin-left:82px">${인구.map((v, i) => `<button class="soon ${S.칸 === 't' + i ? 'pick' : ''}" ${act('고르기', { 칸: 't' + i })} aria-label="${i + 9}시 ${n(v)}명"><div style="height:${(v || 0) / 많 * 100}%"></div></button>`).join('')}</div><p class="dim gap">${S.칸?.[0] === 't' ? `${요일[d]}요일 ${+S.칸.slice(1) + 9}시 평균 ${n(인구[+S.칸.slice(1)])}명` : '막대를 누르면 평균 인구가 보입니다.'} (최근 4주 기록)</p>` : `<p class="dim">천호역 인구 기록이 하루 이상 쌓이면 ${요일[d]}요일 시간대별 평균을 함께 보여 줍니다.</p>`}`;
  },
  조사() { return runCard(true) + `<div class="gap"></div>` + seg(['상권', '위치', '앱'], S.조사, '조사') + ({ 상권: areaView, 위치: placeView, 앱: appView })[S.조사](); },
  더보기() {
    const 창 = [['주간입력', '주간 입력', '친구 수·평점·리뷰 수를 직접 넣기'], ['이력', '변경 이력', `최근 ${D.이력.length}건`], ['엑셀', '엑셀로 내보내기', '내부 참고용'], ['병원목록', '병원 목록', `멜로우와 주변 ${D.병원.length - 1}곳`], ['시술목록', '비교할 시술', `${D.가격.length}개`], ['규칙', '알려 주는 조건', '규칙 8개'],
      ['알림', '아이폰 알림', D.내아이폰 ? '켜짐' : '꺼짐'], ['인증키', '인증키', Object.values(D.열쇠).some(v => v) ? '넣음' : '넣기 전'], ['상태', '연결 상태', D.수집.some(s => s.상태 === '실패') ? '확인 필요' : '정상']];
    if (boss()) 창.splice(6, 0, ['사용자', '보는 사람', `${D.사용자.filter(u => u.상태 === '허용').length}명`]);
    return `<div class="list">${창.map(([k, t, s]) => `<button class="row" style="display:flex" ${act('열기', { 창: k })}><span>${t}</span><span class="dim">${e(s)}</span></button>`).join('')}</div><p class="dim gap">비교 결과는 병원 안에서만 써 주세요. 다른 병원과 비교하는 광고는 의료법 제56조가 금지합니다.</p>`;
  },
};

// ── 지금 탭의 부품 ─────────────────────────────────────────
function runCard(big) {
  const 돌 = run && !run.끝, 표 = { 성공: '✓', 안내: '–', 실패: '!', 진행: '' };
  return `<button class="btn main wide" data-do="조사" ${돌 ? 'disabled' : ''}>${돌 ? '<span class="spin"></span>조사하고 있습니다' : '지금 조사'}</button>
    ${run && (돌 || big || Date.now() - when(run.끝) < 18e4) ? `<div class="card"><div class="row"><h3>${돌 ? '조사 중' : '조사 결과'}</h3><span class="dim">${돌 ? '' : ago(run.끝)}</span></div>${Object.values(run.단계).map(s => `<div class="gap ${s.상태 === '진행' ? 'spin' : ''}">${표[s.상태] ? `<b>${표[s.상태]}</b> ` : ''}${e(s.이름)}${s.내용 ? `<p class="dim">${e(s.내용)}</p>` : ''}</div>`).join('')}</div>`
      : `<p class="dim gap small">상권, 주변 홈페이지, 지정 위치, 유명 앱을 한 번에 확인합니다.${D.지난조사 ? ` 마지막 ${ago(D.지난조사.끝)}` : ''}</p>`}`;
}
function pending(이름, rs) {
  const 한 = rs.length === 1, 문구 = r => r.항목 === '홈페이지 문구', 줄 = l => l.map(s => `<p class="dim small">${e(s)}</p>`).join('');
  const 목록 = r => { const l = r.자료?.목록 || [r.새값]; return 줄(l.slice(0, 5)) + (l.length > 5 ? more('문구' + r.번호, `<span class="small">나머지 ${l.length - 5}건 보기</span>`, 줄(l.slice(5))) : ''); };
  return `<div class="card hot"><div class="row"><h3>${e(이름)} 확인 대기 ${rs.length}건</h3><a class="small" href="${e(url(rs[0].주소))}" target="_blank" rel="noopener">페이지 열기</a></div>
    ${rs.map(r => `<div class="gap"><p>${e(r.항목)}</p>${문구(r) ? 목록(r) : `<p>${r.이전값 ? `${e(r.이전값)} → ` : ''}<b>${e(r.새값)}</b>${r.자료?.여럿 > 1 ? ' <span class="dim small">(여러 가격 중 가장 낮은 값)</span>' : ''}</p>`}${r.자료?.상품 ? `<p class="dim small"><a href="${e(url(r.주소))}" target="_blank" rel="noopener">${e(r.자료.상품)}</a>${r.자료.조건 ? ` · ${e(r.자료.조건)}` : ''}</p>` : ''}
      ${한 ? '' : `<div class="btns" style="margin-top:4px"><button class="btn" ${act('처리', { 번호: [r.번호], 결정: '무시' })}>${문구(r) ? '확인함' : '무시'}</button>${문구(r) ? '' : `<button class="btn" ${act('처리', { 번호: [r.번호], 결정: '반영' })}>반영</button>`}</div>`}</div>`).join('')}
    <div class="btns"><button class="btn" ${act('처리', { 번호: rs.map(r => r.번호), 결정: '무시' })}>${한 ? (문구(rs[0]) ? '확인함' : '무시') : '모두 무시'}</button>${rs.every(문구) ? '' : `<button class="btn main" ${act('처리', { 번호: rs.map(r => r.번호), 결정: '반영' })}>${한 ? '반영' : '모두 반영'}</button>`}</div></div>`;
}
function sentence(s) {
  const on = S.폄.has(s.키);
  return `<div class="card"><button style="width:100%" ${act('펴기', { 키: s.키 })} aria-expanded="${on}"><div class="row">${pill(s.등급)}<span class="dim small">${on ? '접기' : '근거 보기'}</span></div><p style="margin-top:7px">${e(s.문장)}</p></button>
    ${on ? `<div class="why">${s.근거.map(([a, b]) => `<div class="row wrap"><span>${e(a)}</span><span class="num">${e(b)}</span></div>`).join('')}<div class="btns"><button class="btn" ${act('평가', { 규칙: s.규칙, 문장: s.문장, 도움: 0 })}>도움 안 됨</button><button class="btn" ${act('평가', { 규칙: s.규칙, 문장: s.문장, 도움: 1 })}>도움 됨</button><button class="btn main" ${act('탭', { 탭: s.탭 })}>${s.탭} 보기</button></div></div>` : ''}</div>`;
}

// ── 가격 탭의 부품 ─────────────────────────────────────────
function priceRow(p) {
  const s = p.통계, m = p.멜로우, 끝 = Math.max(m?.값 || 0, s?.최고[1] || 0) * 1.03, x = v => v / 끝 * 100;
  return `<button ${act('고르기', { 시술: p.id })}><div class="row"><h3>${e(시술이름(p))}</h3>${s?.판정 ? `<span class="nw"><span class="small num">${s.중간차 > 0 ? '+' : ''}${s.중간차}%</span> ${pill(s.판정)}</span>` : '<span class="dim small">비교 전</span>'}</div>
    ${s && m ? `<div class="track"><span style="left:${x(s.최저[0])}%;width:${x(s.최고[1]) - x(s.최저[0])}%"></span><i style="left:${x(m.값)}%"></i></div>` : ''}
    <div class="row dim small num nw"><span>${m ? `멜로우 ${won(m.값)}` : p.끊김 ? '수가표에서 사라진 항목' : '멜로우 가격 없음'}</span><span>${s ? `최저 ${span(...s.최저)}` : '주변 가격 없음'}</span></div></button>`;
}
function priceOne(p) {
  const s = p.통계, m = p.멜로우, 줄 = [...p.목록.map(r => ({ ...r })), ...(m ? [{ 나: 1, 이름: '멜로우', 낮: m.값, 높: m.값, 상태: '진행' }] : [])].sort((a, b) => (a.상태 !== '진행') - (b.상태 !== '진행') || a.낮 - b.낮), 끝 = Math.max(...줄.map(r => r.높), 1);
  const 없음 = D.병원.filter(c => c.병원ID !== 'mellow' && !p.목록.some(r => r.병원ID === c.병원ID));
  return `<h2 style="margin-top:16px">${e(시술이름(p))}</h2><p class="dim">${p.기준 && !시술이름(p).includes(p.기준) ? e(p.기준) + ', ' : ''}VAT 포함, 낮은 순</p>
    ${s && m ? `<div class="stats num"><div>멜로우<b>${n(m.값)}</b></div><div>최저<b>${n(s.최저[0])}</b></div><div>중간<b>${n((s.중간[0] + s.중간[1]) / 2)}</b></div><div>최고<b>${n(s.최고[1])}</b></div></div><p class="gap">${s.곳 + 1}곳 중 ${s.순위 === 1 ? '가장 비쌉니다' : s.순위 === s.곳 + 1 ? '가장 저렴합니다' : `${s.순위}번째로 비쌉니다`}. 주변 중간값보다 ${Math.abs(s.중간차)}% ${s.중간차 >= 0 ? '높습니다' : '낮습니다'}.</p>` : ''}
    ${p.끊김 ? `<div class="card hot"><p>새 수가표에서 이 항목을 찾지 못했습니다. 연결할 항목을 다시 골라 주세요.</p><div class="btns"><button class="btn main" ${act('열기', { 창: '시술', id: p.id })}>항목 고르기</button></div></div>` : ''}
    <div class="list gap">${줄.map(r => `<button class="${r.나 ? 'me' : ''}" style="${r.상태 === '진행' ? '' : 'opacity:.55'}" ${act('열기', { 창: '가격입력', 병원: r.나 ? 'mellow' : r.병원ID, 시술: p.id })}><div class="row"><h3>${e(r.이름)}</h3><b class="num">${span(r.낮, r.높)}</b></div><div class="bar" style="width:${(r.낮 + r.높) / 2 / 끝 * 100}%;margin:5px 0"></div>
      <p class="dim small">${e(r.나 ? m.근거 + ' (VAT 별도)' : [r.상태 === '끝남' ? `${day(r.종료)}에 끝남` : r.상태 === '오래됨' ? '확인한 지 오래됨' : r.종료 ? `${day(r.종료)}까지` : '', r.조건, r.VAT === '미표기' ? 'VAT 확인 필요' : '', `${day(r.확인일)} 확인`].filter(Boolean).join(' · '))}</p></button>`).join('')}</div>
    ${없음.length ? `<p class="dim gap">가격을 못 찾은 곳 ${없음.length}곳: ${없음.map(c => e(c.짧은이름)).join(', ')}</p>` : ''}
    <div class="btns"><button class="btn" ${act('열기', { 창: '시술', id: p.id })}>비교 기준 고치기</button><button class="btn main" ${act('열기', { 창: '가격입력', 시술: p.id })}>가격 넣기</button></div>`;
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
  return `<label class="btn main wide"><span>수가표 PDF 올리기</span><input id="pdf" type="file" accept="application/pdf,.pdf" class="vh"></label><p class="dim small gap">카카오톡으로 받은 PDF는 '파일에 저장'한 뒤 여기서 고르면 됩니다. 올리면 비교 가격까지 바로 바뀝니다.</p>
    ${b.대기 ? bookWait() : ''}${g ? `<div class="card"><div class="row"><h3>지금 쓰는 수가표</h3><span class="dim">${e(g.판)}</span></div><p class="dim">${day(g.기준일)} 기준 · ${g.항목수}개 항목 · VAT 별도</p><p class="dim">${day(g.올린시각)} ${e(g.올린사람)} 등록</p>${bookSum(g.요약 || {})}
    ${b.의심.length ? more('의심', `<span>확인해 볼 가격</span><span>${b.의심.length}개</span>`, `<p class="dim">여러 번 묶음이 1회 가격보다 회당 비쌉니다. 오타인지 확인해 주세요.</p>` + b.의심.map(o => `<p class="gap">${e(o.이름)}</p><div class="row dim small num nw"><span>1회 ${won(o.한번)}</span><span>${e(o.구분)} ${won(o.가격)} (회당 ${won(o.회당)})</span></div>`).join('')) : ''}
    <div class="btns">${b.이전 ? `<button class="btn" ${act('되돌리기', { 판ID: b.이전.판ID })}>이전 판으로 되돌리기</button>` : ''}${b.원본 ? '<a class="btn" href="/api/book.pdf" target="_blank">원본 보기</a>' : ''}</div></div>` : ''}
    <label class="f"><input id="find" type="search" placeholder="시술 이름으로 찾기" value="${e(S.찾기)}" enterkeyhint="search"></label>
    <div class="gap" id="found">${bookList()}</div>`;
}

// ── 조사 탭의 부품 ─────────────────────────────────────────
function areaView() {
  const p = D.위치.find(p => p.기준), a = p?.상권, 실패 = D.수집.find(s => s.이름 === '상권');
  if (!a) return !D.열쇠.키_서울 ? keyCard('서울시', '서울 열린데이터광장의 무료 인증키를 넣으면 천호역 인구, 혼잡도, 카드 결제를 10분마다 보여 줍니다.') : `<p class="empty">${e(실패?.내용 || '첫 자료를 기다리고 있습니다.')}</p>`;
  const 칸 = [...a.하루.map(([h, l, u]) => ({ h, l, u })), ...a.예측.map(([h, l, u, c]) => ({ h, l, u, c, 앞: 1 }))], 큰 = Math.max(...칸.map(c => c.u), 1), 고른 = 칸[S.칸?.[0] === 'a' ? +S.칸.slice(1) : -1], 붐 = a.예측.reduce((m, c) => !m || c[2] > m[2] ? c : m, null);
  const 나이 = ['10세 미만', '10대', '20대', '30대', '40대', '50대', '60대', '70세 이상'], 연 = (a.연령 || []).map(Number), 연큰 = Math.max(...연, 1);
  return `<p class="big" style="font-size:28px;margin-top:16px">${n(a.낮)}~${n(a.높)}명</p><p>${e(p.이름)} 지금 ${pill(a.혼잡도)} <span class="dim">${a.시각.slice(11)} 기준${a.늦음 ? ' · 갱신이 늦어지고 있습니다' : ''}</span></p>
    <p class="gap">${a.평소 && a.평소.주 >= 3 ? `최근 ${a.평소.주}주 같은 요일, 같은 시각 평균(${n(a.평소.평균)}명)보다 ${Math.abs(a.평소.차이)}% ${a.평소.차이 >= 0 ? '많습니다' : '적습니다'}.` : `평소와의 비교는 같은 요일이 3번 쌓인 뒤 시작합니다. 지금 ${a.기록일수}일째 기록 중입니다.`}${붐 ? ` 앞으로 12시간 중 ${+붐[0]}시가 가장 붐빌 것으로 예상됩니다.` : ''}</p>
    <h2>시간대별 인구</h2><p class="dim small"><span class="key"></span>지난 24시간 <span class="key soon"></span>서울시 예측</p>
    <div class="cols">${칸.map((c, i) => `<button class="${c.앞 ? 'soon' : ''} ${S.칸 === 'a' + i ? 'pick' : ''}" ${act('고르기', { 칸: 'a' + i })} aria-label="${+c.h}시 ${n(c.l)}~${n(c.u)}명"><div style="height:${(c.l + c.u) / 2 / 큰 * 100}%"></div></button>`).join('')}</div>
    <div class="axis">${칸.map(c => `<span>${+c.h % 6 ? '' : +c.h + '시'}</span>`).join('')}</div><p class="dim gap">${고른 ? `${+고른.h}시 ${고른.앞 ? '예상' : '평균'} ${n(고른.l)}~${n(고른.u)}명${고른.c ? ` · ${e(고른.c)}` : ''}` : '막대를 누르면 인구가 보입니다.'}</p>
    <h2>누가 있나</h2><div class="stats"><div>여성<b>${e(a.성별?.[1] ?? '-')}%</b></div><div>남성<b>${e(a.성별?.[0] ?? '-')}%</b></div><div>거주자<b>${e(a.거주?.[0] ?? '-')}%</b></div><div>방문자<b>${e(a.거주?.[1] ?? '-')}%</b></div></div>
    ${연.length ? `<div class="gap">${연.map((v, i) => `<div style="display:flex;align-items:center;gap:8px;min-height:28px"><span class="dim small" style="width:68px">${나이[i]}</span><div class="bar me" style="width:${v / 연큰 * 60}%"></div><span class="small num">${v}%</span></div>`).join('')}</div>` : ''}
    <h2>카드 결제</h2>${a.결제 ? `<div class="stats"><div>상권<b>${e(a.결제.수준)}</b></div><div>10분 결제<b>${n(a.결제.건수)}건</b></div><div>금액<b>${n(a.결제.낮 / 1e4)}~${n(a.결제.높 / 1e4)}만원</b></div></div>${a.업종.length ? `<div class="list gap">${a.업종.map(([t, l, c]) => `<div class="row" style="display:flex"><span>${e(t)}</span><span class="dim">${e(l || '')}${c ? ` · ${n(c)}건` : ''}</span></div>`).join('')}</div>` : ''}` : '<p class="dim">이 시각의 결제 자료가 없습니다.</p>'}
    <p class="dim small gap">자료: 서울시 실시간 도시데이터(통신사·신한카드 기반 추정). 10분마다 갱신합니다.</p>`;
}
function placeView() {
  const p = D.위치.find(p => p.위치ID === S.위치) || D.위치[0], h = p.병원, 바탕 = D.위치.find(p => p.기준), r = x => x.병원?.반경['500'];
  return chips([...D.위치.map(p => [p.위치ID, p.이름]), ['+', '+ 위치 추가']], p.위치ID, '위치') + (!D.열쇠.키_공공 ? keyCard('공공데이터포털', '공공데이터포털의 무료 인증키를 넣으면 고른 위치 주변의 피부과 수, 새로 생긴 병원, 상가 업종을 보여 줍니다.') : !h ? `<p class="empty">${e(D.수집.find(s => s.이름 === '위치')?.내용 || "'지금 조사'를 누르면 채워집니다.")}</p>` : `
    <h2>${e(p.이름)} 주변 피부과</h2><table><tr><th>거리</th><th>피부과 진료</th><th>피부과의원</th><th>1년 안에 개원</th></tr>${Object.entries(h.반경).map(([k, v]) => `<tr class="num"><td>${n(+k)}m 안</td><td>${v.전체}곳</td><td>${v.전문의}곳</td><td>${v.새로}곳</td></tr>`).join('')}</table>
    <p class="dim small gap">'피부과의원'은 피부과 전문의가 연 곳만 쓰는 이름입니다. ${ago(h.시각)} 심평원 자료</p>
    ${!p.기준 && r(바탕) ? `<p class="gap">500m 안 피부과 진료가 ${r(p).전체 === r(바탕).전체 ? `${e(바탕.이름)}과 같습니다` : `${e(바탕.이름)}보다 ${Math.abs(r(p).전체 - r(바탕).전체)}곳 ${r(p).전체 > r(바탕).전체 ? '많습니다' : '적습니다'}`}.</p>` : ''}
    ${p.상권 && !p.기준 ? `<h2>지금 인구</h2><p class="big">${n(p.상권.낮)}~${n(p.상권.높)}명 ${pill(p.상권.혼잡도)}</p><p class="dim">${e(p.장소이름)} · ${p.상권.시각.slice(11)} 기준</p>` : ''}
    ${p.상가 ? `<h2>상가 구성 (500m)</h2><div class="stats"><div>전체<b>${n(p.상가.전체)}곳</b></div><div>미용·이용<b>${n(p.상가.미용)}곳</b></div><div>의원<b>${n(p.상가.의원)}곳</b></div><div>약국<b>${n(p.상가.약국)}곳</b></div></div><div class="gap">${p.상가.업종.map(([t, c]) => `<div style="display:flex;align-items:center;gap:8px;min-height:30px"><span class="dim small" style="width:104px">${e(t)}</span><div class="bar me" style="width:${c / p.상가.업종[0][1] * 48}%"></div><span class="small num">${n(c)}</span></div>`).join('')}</div>` : ''}
    ${more('가까운' + p.위치ID, `<span>가까운 순서로 보기</span><span class="dim">${h.목록.length}곳</span>`, h.목록.slice(0, 60).map(i => `<div class="row wrap" style="padding:6px 0"><span>${e(i.이름)}${i.전문의 ? ' <span class="pill">전문의</span>' : ''}</span><span class="dim num">${n(i.거리)}m</span></div>`).join(''))}`) +
    (D.위치.length > 1 && D.열쇠.키_공공 ? `<h2>위치끼리 비교</h2><table><tr><th>위치</th><th>피부과 진료</th><th>피부과의원</th><th>상가</th></tr>${D.위치.map(q => `<tr class="num ${q.기준 ? 'me' : ''}"><td>${q.기준 ? `<b>${e(q.이름)}</b>` : e(q.이름)}</td><td>${r(q)?.전체 ?? '-'}</td><td>${r(q)?.전문의 ?? '-'}</td><td>${q.상가 ? n(q.상가.전체) : '-'}</td></tr>`).join('')}</table>` : '') + (p.기준 ? '' : `<div class="btns"><button class="btn" ${act('위치삭제', { 위치ID: p.위치ID })}>이 위치 지우기</button></div>`);
}
function appView() {
  const 앱 = D.앱.filter(a => a.지금), 판 = D.채널.find(c => c.이름 === S.플랫폼) || D.채널[0], 큰 = Math.max(...판.목록.map(r => r.수 || 0), 1), t = 판.통계, nb = D.네이버;
  return `<h2>유명 피부 앱</h2>${앱.length ? `<table><tr><th>앱</th><th>평점</th><th>평가 수</th><th>순위</th></tr>${앱.map(a => `<tr class="num"><td>${e(a.이름)}<p class="dim small">${e(a.지금.분야)}</p></td><td>${pt(a.지금.평점)}</td><td>${n(a.지금.평가수)}${a.증가 ? `<p class="dim small">4주 +${n(a.증가.증가)}</p>` : ''}</td><td>${a.지금.순위 ? a.지금.순위 + '위' : '100위 밖'}</td></tr>`).join('')}</table><p class="dim small gap">순위는 앱스토어 한국 무료 앱의 같은 분야 순위입니다. ${ago(앱[0].지금.시각)} 확인</p>` : `<p class="dim">${e(D.수집.find(s => s.이름 === '앱')?.내용 || "'지금 조사'를 누르면 채워집니다.")}</p>`}
    <div class="btns"><button class="btn" ${act('열기', { 창: '앱' })}>앱 추가·삭제</button></div>
    <h2>앱별 병원 비교</h2>${chips(D.채널.map(c => [c.이름, c.이름]), 판.이름, '플랫폼')}${t ? `<p class="gap">멜로우는 ${t.곳}곳 중 ${t.순위}위입니다. 평균은 ${n(t.평균)}${판.단위}입니다.</p>` : ''}
    ${판.목록.length ? `<div class="list gap">${판.목록.map(r => `<div class="${r.병원ID === 'mellow' ? 'me' : ''}" style="${r.오래됨 ? 'opacity:.55' : ''}"><div class="row"><h3>${e(r.이름)}</h3><b class="num">${n(r.수)}${판.단위}</b></div><div class="bar" style="width:${(r.수 || 0) / 큰 * 100}%;margin:5px 0"></div><p class="dim small">${[r.평점 ? `평점 ${pt(r.평점)}${r.만점 === 10 ? ' (10점 만점)' : ''}` : '', r.증가 ? `4주 +${n(r.증가.증가)}${판.단위}` : '', `${day(r.확인일)} 확인${r.오래됨 ? ', 새로 넣어 주세요' : ''}`].filter(Boolean).join(' · ')}</p></div>`).join('')}</div>` : `<p class="dim gap">${e(판.이름)}은 아직 입력한 값이 없습니다.</p>`}
    <button class="btn main wide" ${act('열기', { 창: '주간입력' })}>숫자 넣기 (주 1회)</button><p class="dim small gap">앱과 지도는 병원별 숫자를 자동으로 가져가는 공식 방법이 없어, 페이지를 열어 직접 옮겨 적습니다.</p>
    <h2>네이버 블로그</h2>${nb.length ? `<table><tr><th>병원</th><th>최근 4주 새 글</th><th>전체 글</th></tr>${nb.map(r => `<tr class="num ${r.병원ID === 'mellow' ? 'me' : ''}"><td>${r.병원ID === 'mellow' ? `<b>${e(r.이름)}</b>` : e(r.이름)}</td><td>${r.최근글}${r.최근글 >= 100 ? '개 이상' : '개'}</td><td>${n(r.글수)}개</td></tr>`).join('')}</table><p class="dim small gap">'천호 병원이름'으로 찾은 글 수입니다. ${ago(nb[0].시각)} 확인</p>` : `<p class="dim">네이버 인증키(선택)를 넣으면 병원별 블로그 글 수를 자동으로 셉니다.</p>`}`;
}

// ── 아래에서 올라오는 창 ──────────────────────────────────────
const W = {
  가격입력(v) {
    const p = D.가격.find(p => p.id === v.시술), r = p.목록.find(r => r.병원ID === v.병원) || {};
    return ['가격 넣기', `<p>${e(시술이름(p))}</p><form data-send="가격저장"><input type="hidden" name="시술ID" value="${e(p.id)}"><label class="f">병원<select name="병원ID">${D.병원.map(c => `<option value="${e(c.병원ID)}" ${c.병원ID === v.병원 ? 'selected' : ''}>${e(c.짧은이름)}${c.병원ID === 'mellow' ? ' (이벤트 가격)' : ''}</option>`).join('')}</select></label>
      <div class="two">${field('가격 (원)', '이벤트가', r.표시, 'inputmode="numeric" placeholder="예: 9900"')}${field('정가 (선택)', '정가', r.정가 || '', 'inputmode="numeric"')}</div><label class="f">VAT<select name="VAT">${[['미표기', '표시가 없음'], ['별도', 'VAT 별도'], ['포함', 'VAT 포함']].map(([k, t]) => `<option value="${k}" ${k === r.VAT ? 'selected' : ''}>${t}</option>`).join('')}</select></label>
      ${field('조건 (선택)', '조건', r.조건, 'placeholder="예: 첫 방문, 카카오톡 친구"')}<div class="two">${field('시작일', '시작일', r.시작, 'type="date"')}${field('종료일', '종료일', r.종료, 'type="date"')}</div><button class="btn main wide">저장</button></form>
      <p class="dim gap">가격을 비우고 저장하면 비교에서 뺍니다. 멜로우를 고르면 수가표 대신 쓸 이벤트 가격이 됩니다.</p>${url(r.출처) ? `<a class="btn wide" href="${e(r.출처)}" target="_blank" rel="noopener">가격이 있는 페이지 열기</a>` : ''}`];
  },
  주간입력(v) {
    const 순 = D.병원.filter(c => c.병원ID === 'mellow' || c.자동확인 || D.채널.some(p => p.목록.some(r => r.병원ID === c.병원ID))), i = Math.min(v.i || 0, 순.length - 1), c = 순[i];
    return [`주간 입력 ${i + 1}/${순.length}`, `<h3 class="big">${e(c.짧은이름)}</h3><p class="dim">아는 칸만 넣으면 됩니다. 비운 칸은 지난 값을 그대로 씁니다.</p><form data-send="채널저장" data-next="${i + 1 < 순.length ? i + 1 : ''}" data-id="${e(c.병원ID)}">
      ${Object.entries(D.플랫폼).map(([p, 주소]) => { const r = D.채널.find(x => x.이름 === p)?.목록.find(r => r.병원ID === c.병원ID) || {}, l = D.링크.find(l => l[0] === c.병원ID && l[1] === p)?.[2] || 주소.replace('{q}', encodeURIComponent(c.이름.includes('천호') ? c.이름 : c.이름 + ' 천호')), 지난 = x => x == null ? '' : `placeholder="지난 값 ${e(typeof x === 'number' && x > 99 ? n(x) : x)}"`;
        return `<div style="margin-top:18px"><div class="row"><h3>${e(p)}</h3><a href="${e(l)}" target="_blank" rel="noopener">페이지 열기</a></div>${p === '카카오톡' ? field('친구 수', p + '|친구수', '', `inputmode="numeric" ${지난(r.수)}`) : `<div class="two">${field('평점', p + '|평점', '', `inputmode="decimal" ${지난(r.평점 == null ? null : String(pt(r.평점)))}`)}${field('리뷰 수', p + '|리뷰수', '', `inputmode="numeric" ${지난(r.수)}`)}</div>`}</div>`; }).join('')}
      <button class="btn main wide">${i + 1 < 순.length ? '저장하고 다음 병원' : '저장하고 마치기'}</button></form>${i + 1 < 순.length ? `<button class="btn wide" ${act('열기', { 창: '주간입력', i: i + 1 })}>건너뛰기</button>` : ''}`];
  },
  이력: () => ['변경 이력', D.이력.length ? `<div class="list">${D.이력.map(r => `<div><div class="row"><h3>${e(r.짧은이름 || '주변 병원')}</h3><span class="dim small">${ago(r.시각)}</span></div><p>${e(r.항목)}</p><p class="dim">${r.이전값 ? `${e(r.이전값)} → ` : ''}${e(r.새값)}</p><p class="dim small">${e(r.상태)}${r.처리자 ? ` · ${e(r.처리자)}` : ''}</p></div>`).join('')}</div>` : '<p class="empty">아직 바뀐 것이 없습니다.</p>'],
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
  규칙: () => ['알려 주는 조건', D.규칙.map(r => `<form class="card" data-send="규칙저장" data-id="${r.번호}"><h3>${e(r.이름)}</h3><p class="dim">${e(r.설명)}</p>${r.값 == null ? '' : `<label class="f">조건<span style="display:flex;align-items:center;gap:10px"><input name="값" value="${e(r.값)}" inputmode="decimal" style="width:96px"> ${e(r.단위)}</span></label>`}<div class="two"><label class="check"><span>사용</span><input type="checkbox" name="사용" ${r.사용 ? 'checked' : ''}></label><label class="check"><span>아이폰 알림</span><input type="checkbox" name="알림" ${r.알림 ? 'checked' : ''}></label></div>
      ${r.평가 ? `<p class="dim small">도움 됨 ${r.평가.도움}번 / 평가 ${r.평가.전체}번${r.평가.전체 >= 5 && r.평가.도움 * 2 < r.평가.전체 ? '. 절반이 안 되니 조건을 고치거나 꺼 주세요' : ''}</p>` : ''}<div class="btns"><button class="btn">저장</button></div></form>`).join('')],
  사용자: () => ['보는 사람', `<p class="dim">여기서 허용한 사람만 볼 수 있습니다.</p><div class="list">${D.사용자.map(u => `<div><div class="row"><h3>${e(u.이름 || u.이메일)}</h3><span class="dim small">${e(u.권한 === '관리' ? '관리자' : u.상태)}</span></div><p class="dim small">${e(u.이메일)} · ${u.최근접속 ? `${ago(u.최근접속)} 접속` : '접속 전'}</p>${u.이메일 === D.나.이메일 ? '' : `<div class="btns">${u.상태 === '허용' ? '' : `<button class="btn main" ${act('사용자', { 이메일: u.이메일, 상태: '허용' })}>허용</button>`}<button class="btn" ${act('사용자', { 이메일: u.이메일, 상태: '삭제' })}>삭제</button></div>`}</div>`).join('')}</div>
    <h2>미리 허용하기</h2><form data-send="사용자">${field('테일스케일에 로그인할 이메일', '이메일', '', 'type="email" inputmode="email" autocapitalize="off"')}${field('이름', '이름', '', 'placeholder="예: 실장님"')}<input type="hidden" name="상태" value="허용"><button class="btn main wide">허용 목록에 넣기</button></form>`],
  인증키: () => ['인증키', `<p class="dim">모두 무료입니다. 저장하면 바로 시험해 결과를 알려 드립니다.</p>` + [['키_서울', '서울 열린데이터광장', '천호역 인구·혼잡도·카드 결제', 'https://data.seoul.go.kr/', ['회원가입하고 로그인합니다.', "'나의 화면'에서 '인증키 신청'을 누릅니다.", "'일반 인증키'를 신청하면 바로 나오는 키를 붙여 넣습니다."]],
    ['키_공공', '공공데이터포털', '위치별 피부과 수, 새로 생긴 병원, 상가 구성', 'https://www.data.go.kr/', ['회원가입하고 로그인합니다.', "'건강보험심사평가원_병원정보서비스'와 '소상공인시장진흥공단_상가(상권)정보'를 찾아 각각 '활용신청'을 누릅니다.", "'마이페이지'의 '일반 인증키'를 붙여 넣습니다. Encoding과 Decoding 중 아무거나 됩니다. 승인 뒤 한 시간쯤 걸릴 수 있습니다."]],
    ['키_네이버ID', '네이버 Client ID (선택)', '병원별 블로그 글 수', 'https://developers.naver.com/apps/', ["'애플리케이션 등록'에서 '검색'과 '데이터랩(검색어트렌드)'을 고릅니다.", '나온 Client ID를 여기에, Client Secret은 아래 칸에 넣습니다.']], ['키_네이버비밀', '네이버 Client Secret (선택)', '', '', []]].map(([k, t, 쓰, 주소, 순서]) => `<form class="card" data-send="키저장" data-id="${k}"><div class="row"><h3>${t}</h3><span class="dim small">${D.열쇠[k] ? '넣음' : '비어 있음'}</span></div>${쓰 ? `<p class="dim">${쓰}</p>` : ''}${순서.length ? `<ol class="small gap">${순서.map(s => `<li>${s}</li>`).join('')}</ol><a href="${주소}" target="_blank" rel="noopener">발급 페이지 열기</a>` : ''}${field('붙여 넣기', '값', '', `placeholder="${D.열쇠[k] ? '바꿀 때만 넣으세요' : ''}" autocapitalize="off" spellcheck="false"`)}<p class="gap" data-out></p><div class="btns"><button class="btn main">저장하고 시험</button></div></form>`).join('')],
  알림() {
    const 앱 = matchMedia('(display-mode: standalone)').matches || navigator.standalone, 된 = 'PushManager' in window && 'serviceWorker' in navigator;
    return ['아이폰 알림', (!앱 && !된 ? `<div class="card hot"><h3>먼저 홈 화면에 추가해 주세요</h3><ol class="gap"><li>사파리 아래쪽 공유 버튼을 누릅니다.</li><li>'홈 화면에 추가'를 누릅니다.</li><li>홈 화면의 '멜로우 비교'로 다시 열어 이 화면에 오면 알림을 켤 수 있습니다.</li></ol></div>` : `<p>주변 병원의 가격이 바뀌거나 이벤트가 끝나갈 때 알려 드립니다.</p><button class="btn main wide" data-do="알림켜기">${D.내아이폰 ? '이 아이폰 다시 등록' : '알림 켜기'}</button>${D.내아이폰 ? `<button class="btn wide" data-do="알림시험">시험 알림 보내기</button><button class="btn wide" data-do="알림해제">알림 끄기</button>` : ''}`) +
      (boss() ? `<h2>조용한 시간</h2><p class="dim">이 시간에 생긴 알림은 아침에 모아 보냅니다.</p><form data-send="설정저장"><div class="two">${field('시작', '조용한시작', D.설정.조용한시작, 'type="time"')}${field('끝', '조용한끝', D.설정.조용한끝, 'type="time"')}</div><button class="btn wide">저장</button></form>` : '')];
  },
  상태: () => ['연결 상태', `<div class="list">${D.수집.map(s => `<div><div class="row"><h3>${e(s.이름표)}</h3><span class="dim small">${ago(s.시각)}</span></div><p class="${s.상태 === '실패' ? '' : 'dim'}">${{ 성공: '정상', 안내: '준비 필요', 실패: '문제 있음' }[s.상태]}: ${e(s.내용)}</p>${s.상태 === '실패' && s.성공시각 ? `<p class="dim small">마지막 성공 ${ago(s.성공시각)}</p>` : ''}</div>`).join('') || '<p>아직 조사하지 않았습니다.</p>'}</div><p class="dim gap">맥미니 시각 ${e(D.시각)}</p>`],
  엑셀: () => ['엑셀로 내보내기', `<p>가격 비교, 진료시간, 친구·리뷰 기록, 수가표, 상권 기록, 변경 이력을 엑셀 파일 하나로 만듭니다. 엑셀 2016에서도 열립니다.</p><div id="xl"><button class="btn main wide" data-do="엑셀만들기">파일 만들기</button></div>`],
  앱: () => ['앱 추가·삭제', `<div class="list">${D.앱.map(a => `<div class="row" style="display:flex;align-items:center"><span>${e(a.이름)}</span><button class="btn" ${act('앱삭제', { 앱ID: a.앱ID })}>빼기</button></div>`).join('')}</div><form data-send="앱찾기">${field('앱 이름으로 찾기', 'q', '', 'placeholder="예: 모두닥" enterkeyhint="search"')}<button class="btn wide">찾기</button></form><div class="list gap" data-out></div>`],
  위치: () => ['위치 추가', `<form data-send="위치찾기">${field('역이나 장소 이름', 'q', '', 'placeholder="예: 성수, 잠실, 강남역" enterkeyhint="search"')}<button class="btn main wide">찾기</button></form><button class="btn wide" data-do="내위치">지금 내 위치로 조사</button><div class="list gap" data-out></div><p class="dim small gap">천호역에서 20km 안의 지하철역 310곳과 서울시 실시간 장소 121곳을 찾을 수 있습니다.</p>`],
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
  탭(v) { tab = v.탭; if (v.조사) S.조사 = v.조사; S.칸 = null; history.replaceState(0, '', '#' + encodeURIComponent(tab)); draw(); $('#main').scrollTop = 0; },
  고르기(v) { if (v.위치 === '+') return open({ 창: '위치' }); if (!('칸' in v)) S.칸 = null; Object.assign(S, v); draw(); },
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
      if (일 === '시간저장') { const h = i => v['a' + i] && v['b' + i] ? [v['a' + i], v['b' + i]] : null; await post(일, { 병원ID: id, 시간: 요일.map((_, i) => h(i)), 점심: h(7) ? h(7).join('-') : '', 메모: v.메모 }); }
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
