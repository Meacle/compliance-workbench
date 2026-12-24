const { createApp, reactive, ref, computed, watch, onMounted, nextTick, h } = Vue;

const ICONS = {
  'file-text': '<path d="M14.5 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V7.5L14.5 2z"/><polyline points="14 2 14 8 20 8"/><line x1="8" y1="13" x2="16" y2="13"/><line x1="8" y1="17" x2="13" y2="17"/>',
  'tag': '<path d="M12.586 2.586A2 2 0 0 0 11.172 2H4a2 2 0 0 0-2 2v7.172a2 2 0 0 0 .586 1.414l8.704 8.704a2.426 2.426 0 0 0 3.42 0l6.58-6.58a2.426 2.426 0 0 0 0-3.42z"/><circle cx="7.5" cy="7.5" r=".5" fill="currentColor"/>',
  'clipboard': '<rect x="8" y="2" width="8" height="4" rx="1"/><path d="M16 4h2a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2h2"/><path d="M9 12h6"/><path d="M9 16h4"/>',
  'book': '<path d="M4 19.5v-15A2.5 2.5 0 0 1 6.5 2H20v20H6.5a2.5 2.5 0 0 1 0-5H20"/>',
  'sliders': '<line x1="4" y1="6" x2="20" y2="6"/><line x1="4" y1="12" x2="20" y2="12"/><line x1="4" y1="18" x2="20" y2="18"/><circle cx="9" cy="6" r="2" fill="currentColor"/><circle cx="15" cy="12" r="2" fill="currentColor"/><circle cx="10" cy="18" r="2" fill="currentColor"/>',
  'settings': '<circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 1 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 0 1-4 0v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 1 1-2.83-2.83l.06-.06A1.65 1.65 0 0 0 4.68 15a1.65 1.65 0 0 0-1.51-1H3a2 2 0 0 1 0-4h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 1 1 2.83-2.83l.06.06A1.65 1.65 0 0 0 9 4.68a1.65 1.65 0 0 0 1-1.51V3a2 2 0 0 1 4 0v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 1 1 2.83 2.83l-.06.06A1.65 1.65 0 0 0 19.4 9c.26.6.85 1 1.51 1H21a2 2 0 0 1 0 4h-.09a1.65 1.65 0 0 0-1.51 1z"/>',
  'clock': '<circle cx="12" cy="12" r="10"/><polyline points="12 6 12 12 16 14"/>',
  'upload': '<path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><polyline points="17 8 12 3 7 8"/><line x1="12" y1="3" x2="12" y2="15"/>',
  'refresh': '<path d="M21 12a9 9 0 0 0-9-9 9.75 9.75 0 0 0-6.74 2.74L3 8"/><path d="M3 3v5h5"/><path d="M3 12a9 9 0 0 0 9 9 9.75 9.75 0 0 0 6.74-2.74L21 16"/><path d="M16 16h5v5"/>',
  'download': '<path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><polyline points="7 10 12 15 17 10"/><line x1="12" y1="15" x2="12" y2="3"/>',
  'copy': '<rect x="9" y="9" width="13" height="13" rx="2"/><path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"/>',
  'plus': '<line x1="12" y1="5" x2="12" y2="19"/><line x1="5" y1="12" x2="19" y2="12"/>',
  'x': '<line x1="18" y1="6" x2="6" y2="18"/><line x1="6" y1="6" x2="18" y2="18"/>',
  'check': '<polyline points="20 6 9 17 4 12"/>',
  'arrow-left': '<line x1="19" y1="12" x2="5" y2="12"/><polyline points="12 19 5 12 12 5"/>',
  'arrow-right': '<line x1="5" y1="12" x2="19" y2="12"/><polyline points="12 5 19 12 12 19"/>',
  'search': '<circle cx="11" cy="11" r="8"/><line x1="21" y1="21" x2="16.65" y2="16.65"/>',
  'image': '<rect x="3" y="3" width="18" height="18" rx="2"/><circle cx="8.5" cy="8.5" r="1.5"/><polyline points="21 15 16 10 5 21"/>',
  'table': '<rect x="3" y="3" width="18" height="18" rx="2"/><line x1="3" y1="9" x2="21" y2="9"/><line x1="3" y1="15" x2="21" y2="15"/><line x1="9" y1="3" x2="9" y2="21"/>',
  'chevron-down': '<polyline points="6 9 12 15 18 9"/>',
  'chevron-left': '<polyline points="15 18 9 12 15 6"/>',
  'chevron-right': '<polyline points="9 18 15 12 9 6"/>',
  'rotate-ccw': '<path d="M3 12a9 9 0 1 0 3-6.7L3 8"/><path d="M3 3v5h5"/>',
  'activity': '<polyline points="22 12 18 12 15 21 9 3 6 12 2 12"/>',
  'square': '<rect x="5" y="5" width="14" height="14" rx="2"/>',
  'message-square': '<path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"/>',
  'mail': '<rect x="2" y="4" width="20" height="16" rx="2"/><path d="m22 7-8.97 5.7a1.94 1.94 0 0 1-2.06 0L2 7"/>',
  'eye': '<path d="M2 12s3-7 10-7 10 7 10 7-3 7-10 7-10-7-10-7Z"/><circle cx="12" cy="12" r="3"/>',
  'zoom-in': '<circle cx="11" cy="11" r="8"/><line x1="21" y1="21" x2="16.65" y2="16.65"/><line x1="11" y1="8" x2="11" y2="14"/><line x1="8" y1="11" x2="14" y2="11"/>',
  'zoom-out': '<circle cx="11" cy="11" r="8"/><line x1="21" y1="21" x2="16.65" y2="16.65"/><line x1="8" y1="11" x2="14" y2="11"/>',
  'sun': '<circle cx="12" cy="12" r="4"/><path d="M12 2v2"/><path d="M12 20v2"/><path d="m4.93 4.93 1.41 1.41"/><path d="m17.66 17.66 1.41 1.41"/><path d="M2 12h2"/><path d="M20 12h2"/><path d="m6.34 17.66-1.41 1.41"/><path d="m19.07 4.93-1.41 1.41"/>',
  'moon': '<path d="M12 3a6 6 0 0 0 9 9 9 9 0 1 1-9-9Z"/>',
  'send': '<line x1="22" y1="2" x2="11" y2="13"/><polygon points="22 2 15 22 11 13 2 9 22 2"/>',
  'alert-triangle': '<path d="m21.73 18-8-14a2 2 0 0 0-3.48 0l-8 14A2 2 0 0 0 4 21h16a2 2 0 0 0 1.73-3Z"/><line x1="12" y1="9" x2="12" y2="13"/><line x1="12" y1="17" x2="12.01" y2="17"/>',
  'download-cloud': '<path d="M4 14.899A7 7 0 1 1 15.71 8h1.79a4.5 4.5 0 0 1 2.5 8.242"/><path d="M12 12v9"/><path d="m8 17 4 4 4-4"/>',
  'trash': '<polyline points="3 6 5 6 21 6"/><path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"/>',
  'cpu': '<rect x="4" y="4" width="16" height="16" rx="2"/><rect x="9" y="9" width="6" height="6"/><line x1="9" y1="1" x2="9" y2="4"/><line x1="15" y1="1" x2="15" y2="4"/><line x1="9" y1="20" x2="9" y2="23"/><line x1="15" y1="20" x2="15" y2="23"/><line x1="20" y1="9" x2="23" y2="9"/><line x1="20" y1="14" x2="23" y2="14"/><line x1="1" y1="9" x2="4" y2="9"/><line x1="1" y1="14" x2="4" y2="14"/>',
  'link': '<path d="M10 13a5 5 0 0 0 7.54.54l3-3a5 5 0 0 0-7.07-7.07l-1.72 1.71"/><path d="M14 11a5 5 0 0 0-7.54-.54l-3 3a5 5 0 0 0 7.07 7.07l1.71-1.71"/>',
  'lock': '<rect x="3" y="11" width="18" height="11" rx="2" ry="2"/><path d="M7 11V7a5 5 0 0 1 10 0v4"/>',
  'unlock': '<rect x="3" y="11" width="18" height="11" rx="2" ry="2"/><path d="M7 11V7a5 5 0 0 1 9.9-1"/>',
  'flag': '<path d="M4 15s1-1 4-1 5 2 8 2 4-1 4-1V3s-1 1-4 1-5-2-8-2-4 1-4 1z"/><line x1="4" y1="22" x2="4" y2="15"/>',
  'crosshair': '<circle cx="12" cy="12" r="10"/><line x1="22" y1="12" x2="18" y2="12"/><line x1="6" y1="12" x2="2" y2="12"/><line x1="12" y1="6" x2="12" y2="2"/><line x1="12" y1="22" x2="12" y2="18"/>',
  'shield-alert': '<path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/><line x1="12" y1="8" x2="12" y2="12"/><line x1="12" y1="16" x2="12.01" y2="16"/>',
  'scan': '<path d="M3 7V5a2 2 0 0 1 2-2h2"/><path d="M17 3h2a2 2 0 0 1 2 2v2"/><path d="M21 17v2a2 2 0 0 1-2 2h-2"/><path d="M7 21H5a2 2 0 0 1-2-2v-2"/><line x1="7" y1="12" x2="17" y2="12"/>',
  'lightbulb': '<path d="M15 14c.2-1 .7-1.7 1.5-2.5 1-.9 1.5-2.2 1.5-3.5A6 6 0 0 0 6 8c0 1 .2 2.2 1.5 3.5.7.7 1.3 1.5 1.5 2.5"/><path d="M9 18h6"/><path d="M10 22h4"/>',
  'ruler': '<path d="M21.3 15.3a2.4 2.4 0 0 1 0 3.4l-2.6 2.6a2.4 2.4 0 0 1-3.4 0L2.7 8.7a2.41 2.41 0 0 1 0-3.4l2.6-2.6a2.41 2.41 0 0 1 3.4 0Z"/><path d="m14.5 12.5 2-2"/><path d="m11.5 9.5 2-2"/><path d="m8.5 6.5 2-2"/><path d="m17.5 15.5 2-2"/>',
};

const UiIcon = {
  props: { name: String, cls: { type: String, default: 'w-4 h-4' } },
  render() {
    return h('svg', {
      class: `${this.cls} shrink-0`,
      viewBox: '0 0 24 24',
      fill: 'none',
      stroke: 'currentColor',
      'stroke-width': 1.65,
      'stroke-linecap': 'round',
      'stroke-linejoin': 'round',
      innerHTML: ICONS[this.name] || '',
    });
  },
};

const STATUS = {
  PASS: { label: '已包含', mlabel: '符合', cls: 'bg-emerald-50 text-emerald-800 border-emerald-200 dark-badge-pass', dot: 'bg-emerald-600', row: '' },
  PARTIAL: { label: '部分包含', mlabel: '不完整', cls: 'bg-amber-50 text-amber-800 border-amber-200 dark-badge-partial', dot: 'bg-amber-500', row: 'row-partial' },
  FAIL: { label: '未包含', mlabel: '不符合', cls: 'bg-red-50 text-red-700 border-red-200 dark-badge-fail', dot: 'bg-red-600', row: 'row-fail' },
  NA: { label: '待确认', mlabel: '不适用', cls: 'bg-zinc-100 text-zinc-600 border-zinc-200 dark-badge-na', dot: 'bg-zinc-400', row: '' },
};
const MANUAL_OPTS = [
  { k: 'PASS', label: '符合' },
  { k: 'FAIL', label: '不符合' },
  { k: 'PARTIAL', label: '不完整' },
  { k: 'NA', label: '不适用' },
];
const RECTIFY_STATUS = {
  FIXED: { label: '已按要求整改', cls: 'bg-emerald-50 text-emerald-800 border-emerald-200 dark-badge-pass', dot: 'bg-emerald-600', row: '' },
  PARTIALLY_FIXED: { label: '部分整改', cls: 'bg-amber-50 text-amber-800 border-amber-200 dark-badge-partial', dot: 'bg-amber-500', row: 'row-partial' },
  NOT_FIXED: { label: '未整改', cls: 'bg-red-50 text-red-700 border-red-200 dark-badge-fail', dot: 'bg-red-600', row: 'row-fail' },
};

async function api(url, opt = {}) {
  const o = { ...opt };
  if (o.body && !(o.body instanceof FormData)) {
    o.headers = { 'Content-Type': 'application/json' };
    o.body = JSON.stringify(o.body);
  }
  let r;
  try { r = await fetch(url, o); } catch (e) {
    throw new Error('无法连接到本地服务，请确认 start.bat 黑色窗口没有被关闭');
  }
  let data = null;
  try { data = await r.json(); } catch (e) { /* 非 JSON 响应 */ }
  if (!r.ok) {
    const d = data && data.detail;
    throw new Error(typeof d === 'string' ? d : (d ? '请求参数有误，请检查输入' : `请求失败（${r.status}）`));
  }
  return data;
}

async function streamSSE(url, body, onEvent) {
  let r;
  try {
    r = await fetch(url, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    });
  } catch (e) {
    throw new Error('无法连接到本地服务，请确认 start.bat 黑色窗口没有被关闭');
  }
  if (!r.ok) {
    let data = null;
    try { data = await r.json(); } catch (e) {}
    const d = data && data.detail;
    throw new Error(typeof d === 'string' ? d : `请求失败（${r.status}）`);
  }
  const reader = r.body.getReader();
  const decoder = new TextDecoder('utf-8');
  let buf = '';
  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buf += decoder.decode(value, { stream: true });
    let idx;
    while ((idx = buf.indexOf('\n\n')) !== -1) {
      const chunk = buf.slice(0, idx);
      buf = buf.slice(idx + 2);
      let event = 'message', dataStr = '';
      for (const line of chunk.split(/\r?\n/)) {
        if (line.startsWith('event:')) event = line.slice(6).trim();
        else if (line.startsWith('data:')) dataStr += line.slice(5).trim();
      }
      if (dataStr) {
        try { onEvent(event, JSON.parse(dataStr)); } catch (e) {}
      }
    }
  }
}

function parseRange(text, total) {
  let t = (text || '').trim();
  if (!t) return { count: total };
  t = t.replace(/[，、；;]/g, ',').replace(/[–—~～]/g, '-').replace(/\s/g, '');
  const pages = new Set();
  for (const part of t.split(',').filter(Boolean)) {
    const m = part.match(/^(\d+)(?:-(\d+))?$/);
    if (!m) return { error: `格式无法识别：“${part}”` };
    let a = +m[1], b = +(m[2] || m[1]);
    if (a > b) [a, b] = [b, a];
    if (a < 1 || b > total) return { error: `“${part}”超出范围（共 ${total} 页）` };
    for (let i = a; i <= b; i++) pages.add(i);
  }
  return { count: pages.size };
}

function escHtml(s) {
  return String(s || '').replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
}

function extractPageNumbers(text) {
  const s = String(text || '');
  const found = new Set();
  const patterns = [
    /\[?\b[Pp]\.?\s*(\d{1,4})\b\]?/g,
    /第\s*(\d{1,4})\s*(?:[-~–—至]\s*(\d{1,4})\s*)?页/g,
    /\b[Pp]age\s*\.?\s*(\d{1,4})\b/g,
  ];
  for (const re of patterns) {
    let m;
    while ((m = re.exec(s)) !== null) {
      const p1 = parseInt(m[1], 10);
      if (p1 >= 1 && p1 <= 2000) found.add(p1);
      if (m[2]) {
        const p2 = parseInt(m[2], 10);
        if (p2 >= 1 && p2 <= 2000 && p2 !== p1) found.add(p2);
      }
    }
  }
  return Array.from(found).sort((a, b) => a - b).slice(0, 8);
}

function renderChatMarkdown(text) {
  const raw = String(text || '');
  const html = window.marked ? marked.parse(raw) : `<p>${escHtml(raw).replace(/\n/g, '<br>')}</p>`;
  return html.replace(/\[P\.?(\d{1,4})\]/gi, (_, p) =>
    `<button type="button" class="page-chip" data-page="${p}" title="点击预览第 ${p} 页原图">P.${p}</button>`
  );
}

function escHtmlPreserveSpaces(s) {
  return escHtml(s)
    .replace(/\t/g, '&nbsp;&nbsp;&nbsp;&nbsp;')
    .replace(/^ +/gm, m => '&nbsp;'.repeat(m.length))
    .replace(/ {2,}/g, m => ' ' + '&nbsp;'.repeat(m.length - 1));
}

function normalizeMatchText(s) {
  return String(s || '')
    .replace(/[\u2018\u2019]/g, "'")
    .replace(/[\u201C\u201D]/g, '"')
    .replace(/[\u2013\u2014]/g, '-')
    .replace(/\u00a0/g, ' ');
}

function findSpanInText(text, normText, needle) {
  needle = (needle || '').trim();
  if (!needle) return null;
  const searchIn = (hay, nd) => {
    let i = hay.indexOf(nd);
    if (i !== -1) return [i, i + nd.length];
    i = hay.toLowerCase().indexOf(nd.toLowerCase());
    if (i !== -1) return [i, i + nd.length];
    const tokens = nd.split(/\s+/).filter(Boolean);
    const tryTokens = (toks, optTrailPunct = false) => {
      if (!toks.length) return null;
      const esc = toks.map(t => t.replace(/[.*+?^${}()|[\]\\]/g, '\\$&'));
      const pat = esc.join('\\s+') + (optTrailPunct ? '[.;:,]?' : '');
      const m = new RegExp(pat, 'i').exec(hay);
      return m ? [m.index, m.index + m[0].length] : null;
    };
    const candidates = tokens.length >= 5 ? [tokens, tokens.slice(1)] : [tokens];
    for (const toks of candidates) {
      const hit = tryTokens(toks, false);
      if (hit) return hit;
    }
    for (const toks of candidates) {
      const stripped = toks.slice();
      const last = stripped[stripped.length - 1].replace(/[.;:,]+$/, '');
      if (last && last !== stripped[stripped.length - 1]) {
        stripped[stripped.length - 1] = last;
        const hit = tryTokens(stripped, true);
        if (hit) return hit;
      }
    }
    return null;
  };
  return searchIn(text, needle) || searchIn(normText, normalizeMatchText(needle));
}

function formatIssueNote(item) {
  const st = item._st || item.manual_status || item.status;
  const label = st === 'FAIL' ? '不符合' : '不完整';
  let gap = (item.gap_analysis || '').trim();
  if (!gap || ((item.status === 'PASS' || item.status === 'NA') && /^(满足要求|符合要求|符合|适用性待确认)[。.]?$/.test(gap))) {
    const req = (item.requirement_cn || '').trim();
    gap = req ? `人工复核判定为${label}（要求：${req}）` : `人工复核判定为${label}，请核查补充`;
  }
  return { st, label, gap };
}

function buildHighlightedStd(fullText, issues) {
  const text = (fullText || '').replace(/\r\n?/g, '\n').trim();
  if (!text) return { previewHtml: '', emailHtml: '', plainText: '' };

  const normText = normalizeMatchText(text);
  const rawLines = text.split('\n');
  const lines = [];
  let offset = 0;
  for (let li = 0; li < rawLines.length; li++) {
    const body = rawLines[li];
    lines.push({ start: offset, end: offset + body.length, body, notes: [] });
    offset += body.length + 1;
  }
  const lineIndexAt = charIdx => {
    for (let li = 0; li < lines.length; li++) {
      if (charIdx <= lines[li].end) return li;
    }
    return lines.length - 1;
  };

  const marks = new Array(text.length).fill(null);
  const matched = [];
  const unmatched = [];
  const list = issues || [];

  list.forEach((x, idx) => {
    const st = x._st || x.manual_status || x.status;
    if (st !== 'FAIL' && st !== 'PARTIAL') return;
    const span = findSpanInText(text, normText, x.standard_text);
    if (span) matched.push({ span, item: x, st, idx });
    else unmatched.push(x);
  });

  // FAIL 优先级高于 PARTIAL
  for (const st of ['PARTIAL', 'FAIL']) {
    for (const m of matched) {
      if (m.st !== st) continue;
      for (let k = m.span[0]; k < m.span[1]; k++) marks[k] = st;
    }
  }

  matched.sort((a, b) => (a.span[0] - b.span[0]) || (a.idx - b.idx));
  for (const m of matched) {
    const endLine = lineIndexAt(Math.max(m.span[0], m.span[1] - 1));
    const note = formatIssueNote(m.item);
    const exists = lines[endLine].notes.some(n => n.st === note.st && n.gap === note.gap);
    if (!exists) lines[endLine].notes.push(note);
  }

  const EMAIL_FONT = "Calibri,'Microsoft YaHei',Arial,sans-serif";
  const PREVIEW_NOTE_FONT = "-apple-system,BlinkMacSystemFont,'PingFang SC','Microsoft YaHei',sans-serif";

  const renderHighlight = (segHtml, st, forEmail) => {
    const bg = forEmail ? 'background:yellow;background-color:#ffff00;mso-highlight:yellow;' : 'background-color:#fef08a;mso-highlight:yellow;';
    const color = st === 'FAIL' ? (forEmail ? '#c0392b' : '#991b1b') : (forEmail ? '#b45309' : '#92400e');
    return `<span style="${bg}color:${color};font-weight:bold;"><b>${segHtml}</b></span>`;
  };

  const renderNote = (note, forEmail) => {
    const color = note.st === 'FAIL' ? (forEmail ? '#c0392b' : '#b91c1c') : '#b45309';
    if (forEmail) {
      return `<p style="margin:0 0 6pt 0;padding:0;line-height:1.5;font-family:${EMAIL_FONT};font-size:10pt;color:${color};">&nbsp;&nbsp;→ <span style="color:${color};font-weight:bold;"><b>【${note.label}】差异/缺失说明：</b></span>${escHtml(note.gap)}</p>`;
    }
    return `<p style="margin:0 0 7px 0;padding:0;line-height:1.6;color:${color};font-family:${PREVIEW_NOTE_FONT};">&nbsp;&nbsp;→ <b>【${note.label}】差异/缺失说明：</b>${escHtml(note.gap)}</p>`;
  };

  const previewParts = [];
  const emailParts = [];
  const plainParts = [];

  for (const line of lines) {
    const { start, body, notes } = line;
    let pLine = '';
    let eLine = '';
    if (body.length) {
      let i = 0;
      while (i < body.length) {
        const mk = marks[start + i];
        let j = i + 1;
        while (j < body.length && marks[start + j] === mk) j++;
        const seg = escHtmlPreserveSpaces(body.slice(i, j));
        if (mk) {
          pLine += renderHighlight(seg, mk, false);
          eLine += renderHighlight(seg, mk, true);
        } else {
          pLine += seg;
          eLine += seg;
        }
        i = j;
      }
    }
    const pMargin = notes.length ? '0 0 2px 0' : '0 0 4px 0';
    const eMargin = notes.length ? '0 0 2pt 0' : '0 0 4pt 0';
    previewParts.push(`<p style="margin:${pMargin};padding:0;line-height:1.65;">${pLine || '&nbsp;'}</p>`);
    emailParts.push(`<p style="margin:${eMargin};padding:0;line-height:1.5;font-family:${EMAIL_FONT};font-size:10.5pt;color:#222222;">${eLine || '&nbsp;'}</p>`);
    plainParts.push(body);

    for (const note of notes) {
      previewParts.push(renderNote(note, false));
      emailParts.push(renderNote(note, true));
      plainParts.push(`  → 【${note.label}】差异/缺失说明：${note.gap}`);
    }
  }

  if (unmatched.length) {
    const headText = '（以下不符合/不完整条款未能自动匹配到上方原文，附列于此：）';
    previewParts.push(`<p style="margin:10px 0 4px 0;padding:0;line-height:1.6;color:#64748b;font-family:${PREVIEW_NOTE_FONT};"><b>${headText}</b></p>`);
    emailParts.push(`<p style="margin:8pt 0 4pt 0;padding:0;line-height:1.5;font-family:${EMAIL_FONT};font-size:10pt;color:#5d6d7e;"><b>${headText}</b></p>`);
    plainParts.push('', headText);
    for (const x of unmatched) {
      const note = formatIssueNote(x);
      const rawClause = ((x.clause ? `[${x.clause}] ` : '') + (x.standard_text || x.requirement_cn || '')).trim();
      const seg = escHtmlPreserveSpaces(rawClause);
      previewParts.push(`<p style="margin:0 0 2px 0;padding:0;line-height:1.65;">${renderHighlight(seg, note.st, false)}</p>`);
      emailParts.push(`<p style="margin:0 0 2pt 0;padding:0;line-height:1.5;font-family:${EMAIL_FONT};font-size:10.5pt;color:#222222;">${renderHighlight(seg, note.st, true)}</p>`);
      plainParts.push(rawClause);
      previewParts.push(renderNote(note, false));
      emailParts.push(renderNote(note, true));
      plainParts.push(`  → 【${note.label}】差异/缺失说明：${note.gap}`);
    }
  }

  const emailBodyHtml = emailParts.join('');
  return {
    previewHtml: previewParts.join(''),
    emailBodyHtml,
    emailHtml: `<div style="font-family:${EMAIL_FONT};font-size:10.5pt;color:#222222;line-height:1.5;">${emailBodyHtml}</div>`,
    plainText: plainParts.join('\n'),
  };
}

function buildCombinedHighlightedStd(order, manualRec, labelRec) {
  const sections = [
    manualRec ? { title: '说明书', rec: manualRec } : null,
    labelRec ? { title: '标签', rec: labelRec } : null,
  ].filter(Boolean);
  if (!order || !sections.length) return { previewHtml: '', emailHtml: '', plainText: '' };

  const EMAIL_FONT = "Calibri,'Microsoft YaHei',Arial,sans-serif";
  const PREVIEW_HEAD_FONT = "-apple-system,BlinkMacSystemFont,'PingFang SC','Microsoft YaHei',sans-serif";
  const project = (order.project || '').trim() || sections.map(s => (s.rec.project || '').trim()).find(Boolean) || '';
  const topLine = `【单号】${order.order_no}` + (project ? `    【样品型号】${project}` : '');

  const previewParts = [
    `<p style="margin:0 0 10px 0;padding:0;line-height:1.6;color:#18181b;font-family:${PREVIEW_HEAD_FONT};font-size:13px;"><b>${escHtmlPreserveSpaces(topLine)}</b></p>`,
  ];
  const emailParts = [
    `<p style="margin:0 0 8pt 0;padding:0;line-height:1.5;font-family:${EMAIL_FONT};font-size:11pt;color:#1f3864;"><b>${escHtmlPreserveSpaces(topLine)}</b></p>`,
  ];
  const plainParts = [topLine];

  const cnNums = ['一', '二'];
  sections.forEach((sec, idx) => {
    const rec = sec.rec;
    const roundNo = rec.round || 1;
    const stdName = (rec.standard_name || '').trim();
    const secHead = `========== ${cnNums[idx]}、${sec.title}标准原文（${stdName ? stdName + ' · ' : ''}第 ${roundNo} 轮）==========`;
    if (idx > 0) {
      previewParts.push('<p style="margin:0 0 6px 0;padding:0;line-height:1.5;">&nbsp;</p>');
      emailParts.push(`<p style="margin:0 0 6pt 0;padding:0;line-height:1.5;font-family:${EMAIL_FONT};font-size:10.5pt;">&nbsp;</p>`);
      plainParts.push('');
    }
    previewParts.push(`<p style="margin:${idx > 0 ? '4px' : '0'} 0 6px 0;padding:0;line-height:1.6;color:#1f3864;font-family:${PREVIEW_HEAD_FONT};"><b>${escHtml(secHead)}</b></p>`);
    emailParts.push(`<p style="margin:${idx > 0 ? '4pt' : '0'} 0 6pt 0;padding:0;line-height:1.5;font-family:${EMAIL_FONT};font-size:10.5pt;color:#1f3864;"><b>${escHtml(secHead)}</b></p>`);
    plainParts.push('', secHead);

    const items = rec.result?.items;
    if (!Array.isArray(items)) {
      const msg = '（该轮次为非结构化输出，请查看 Word 报告或进入对应轮次查看原输出）';
      previewParts.push(`<p style="margin:0 0 6px 0;padding:0;line-height:1.6;color:#92400e;font-family:${PREVIEW_HEAD_FONT};">${msg}</p>`);
      emailParts.push(`<p style="margin:0 0 6pt 0;padding:0;line-height:1.5;font-family:${EMAIL_FONT};font-size:10pt;color:#b45309;">${msg}</p>`);
      plainParts.push(msg);
      return;
    }
    const issues = items.filter(x => {
      const st = x.manual_status || x.status;
      return st === 'FAIL' || st === 'PARTIAL';
    });
    const sub = buildHighlightedStd(rec.standard_content, issues);
    if (sub.previewHtml) {
      previewParts.push(sub.previewHtml);
      emailParts.push(sub.emailBodyHtml);
      plainParts.push(sub.plainText);
    } else {
      const emptyMsg = '（该记录未保存标准原文内容，请查看 Word 报告）';
      previewParts.push(`<p style="margin:0 0 6px 0;padding:0;line-height:1.6;color:#64748b;font-family:${PREVIEW_HEAD_FONT};">${emptyMsg}</p>`);
      emailParts.push(`<p style="margin:0 0 6pt 0;padding:0;line-height:1.5;font-family:${EMAIL_FONT};font-size:10pt;color:#5d6d7e;">${emptyMsg}</p>`);
      plainParts.push(emptyMsg);
    }
  });

  return {
    previewHtml: previewParts.join(''),
    emailHtml: `<div style="font-family:${EMAIL_FONT};font-size:10.5pt;color:#222222;line-height:1.5;">${emailParts.join('')}</div>`,
    plainText: plainParts.join('\n'),
  };
}

async function copyRichToClipboard(emailHtml, plainText, targetEl = null) {
  if (!emailHtml) return false;
  let copied = false;
  // 优先通过 copy 事件写入原始 HTML，保留 Outlook/Word 专用的 mso-highlight 与逐行 <p> 结构，并兼容非 HTTPS 局域网环境
  const onCopy = (e) => {
    if (!e.clipboardData) return;
    e.preventDefault();
    e.clipboardData.setData('text/html', emailHtml);
    e.clipboardData.setData('text/plain', plainText);
    copied = true;
  };
  let tempEl = null;
  let el = targetEl;
  if (!el) {
    tempEl = document.createElement('div');
    tempEl.style.cssText = 'position:fixed;left:-9999px;top:0;opacity:0;pointer-events:none;';
    tempEl.textContent = plainText || ' ';
    document.body.appendChild(tempEl);
    el = tempEl;
  }
  document.addEventListener('copy', onCopy);
  try {
    const r = document.createRange();
    r.selectNodeContents(el);
    const sel = window.getSelection();
    sel.removeAllRanges();
    sel.addRange(r);
    document.execCommand('copy');
    sel.removeAllRanges();
  } catch (_) {
    // 交由下方 ClipboardItem 回退
  } finally {
    document.removeEventListener('copy', onCopy);
    if (tempEl && tempEl.parentNode) tempEl.parentNode.removeChild(tempEl);
  }
  if (!copied && navigator.clipboard && window.ClipboardItem) {
    try {
      await navigator.clipboard.write([new ClipboardItem({
        'text/html': new Blob([emailHtml], { type: 'text/html' }),
        'text/plain': new Blob([plainText], { type: 'text/plain' }),
      })]);
      copied = true;
    } catch (_) {}
  }
  return copied;
}

function buildBilingualEmail(rec, items, includePartial = true) {
  const targets = items.filter(x => x._st === 'FAIL' || (includePartial && x._st === 'PARTIAL'));
  const orderNo = rec.order_no || 'N/A';
  const proj = rec.project || 'N/A';
  const stdName = rec.standard_name || 'Applicable Standard';
  const catCn = rec.category === 'manual' ? '产品使用说明书' : '产品标签/铭牌';
  const catEn = rec.category === 'manual' ? 'User Manual / Instructions for Use' : 'Product Marking / Label';

  const subject = `[Rectification Notice / 合规整改通知] ${orderNo} - ${proj} (${stdName})`;

  const cnLines = [
    '尊敬的客户，您好：',
    '',
    `针对贵司送检单号 ${orderNo}（样品型号：${proj}）所提交的${catCn}，我司实验室已依据标准 ${stdName} 完成条款合规核查。`,
    `本次共检出 ${targets.length} 项需补充或确认整改的条款，请对照以下缺失点及标准原文进行修订，并于修订完成后反馈新版文件以供复核：`,
    '',
  ];
  const enLines = [
    'Dear Client,',
    '',
    `Following our compliance review of the submitted ${catEn} for Order No. ${orderNo} (Model / Sample: ${proj}) against ${stdName}, ${targets.length} item(s) require rectification or clarification prior to final approval. Please revise the documentation accordingly and provide the updated version for re-verification:`,
    '',
  ];

  targets.forEach((x, idx) => {
    const stCn = x._st === 'FAIL' ? '不符合（未包含）' : '不完整 / 需确认';
    const stEn = x._st === 'FAIL' ? 'Non-Compliant (Missing)' : 'Incomplete / Clarification Required';
    cnLines.push(`${idx + 1}. 条款 ${x.clause} [${stCn}]`);
    cnLines.push(`   - 缺失/整改说明：${x.gap_analysis || x.requirement_cn}`);
    if (x.location && x.location !== '未找到') cnLines.push(`   - 当前定位：${x.location}`);
    if (x.standard_text) cnLines.push(`   - 标准原文要求：\n     ${x.standard_text.replace(/\n/g, '\n     ')}`);
    if (x.suggested_copy) cnLines.push(`   - 推荐合规英文参考措辞 (Suggested Compliant Wording)：\n     ${x.suggested_copy.replace(/\n/g, '\n     ')}`);
    cnLines.push('');

    enLines.push(`${idx + 1}. Clause ${x.clause} [${stEn}]`);
    enLines.push(`   - Finding: ${x.gap_analysis || x.requirement_cn}`);
    if (x.standard_text) enLines.push(`   - Standard Requirement (Verbatim):\n     ${x.standard_text.replace(/\n/g, '\n     ')}`);
    if (x.suggested_copy) enLines.push(`   - Suggested Compliant Wording:\n     ${x.suggested_copy.replace(/\n/g, '\n     ')}`);
    enLines.push('');
  });

  if (!targets.length) {
    cnLines.push('本次核查未发现不符合或待整改条款。', '');
    enLines.push('No non-compliant or incomplete items were identified during this review.', '');
  }

  cnLines.push('如有任何疑问，欢迎随时与本实验室联系。', '此致', 'SGS 轻工产品合规检测团队', '', '------------------------------------------------------------', '');
  enLines.push('Should you have any questions, please feel free to contact our laboratory team.', 'Best regards,', 'Hardlines Compliance Testing Team');

  const plain = [...cnLines, ...enLines].join('\n');

  const hasSuggested = targets.some(x => (x.suggested_copy || '').trim());
  const rowsHtml = targets.map((x, idx) => {
    const isFail = x._st === 'FAIL';
    const badgeBg = isFail ? '#fee2e2' : '#fef3c7';
    const badgeFg = isFail ? '#b91c1c' : '#a16207';
    const stText = isFail ? '不符合 / Missing' : '不完整 / Incomplete';
    const sugCell = hasSuggested
      ? `<td style="border:1px solid #d4d4d8;padding:6px 8px;font-family:Calibri,Arial,sans-serif;background:#eff6ff;color:#1e3a8a;vertical-align:top;white-space:pre-wrap;">${escHtml(x.suggested_copy || '-')}</td>`
      : '';
    return `<tr>
      <td style="border:1px solid #d4d4d8;padding:6px 8px;text-align:center;vertical-align:top;">${idx + 1}</td>
      <td style="border:1px solid #d4d4d8;padding:6px 8px;font-family:Consolas,monospace;vertical-align:top;white-space:nowrap;">${escHtml(x.clause)}</td>
      <td style="border:1px solid #d4d4d8;padding:6px 8px;vertical-align:top;"><span style="background:${badgeBg};color:${badgeFg};padding:2px 6px;border-radius:3px;font-weight:600;font-size:12px;">${stText}</span></td>
      <td style="border:1px solid #d4d4d8;padding:6px 8px;vertical-align:top;">${escHtml(x.gap_analysis || x.requirement_cn)}</td>
      <td style="border:1px solid #d4d4d8;padding:6px 8px;font-family:Calibri,Arial,sans-serif;background:#fefce8;vertical-align:top;white-space:pre-wrap;">${escHtml(x.standard_text || '')}</td>
      ${sugCell}
    </tr>`;
  }).join('');

  const sugTh = hasSuggested
    ? `<th style="border:1px solid #18181b;padding:6px 8px;text-align:left;">Suggested Compliant Wording / 推荐合规英文参考措辞</th>`
    : '';
  const html = `<div style="font-family:'Microsoft YaHei',Calibri,Arial,sans-serif;font-size:13px;color:#18181b;line-height:1.6;">
    <p>尊敬的客户，您好：</p>
    <p>针对贵司送检单号 <b>${escHtml(orderNo)}</b>（样品型号：${escHtml(proj)}）所提交的${escHtml(catCn)}，我司实验室已依据标准 <b>${escHtml(stdName)}</b> 完成条款合规核查。本次共检出 <b>${targets.length}</b> 项需补充或确认整改的条款，请对照下表进行修订并反馈新版文件以供复核：</p>
    <p style="color:#3f3f46;">Dear Client,<br>Following our compliance review of the submitted ${escHtml(catEn)} for Order No. <b>${escHtml(orderNo)}</b> (Model: ${escHtml(proj)}) against <b>${escHtml(stdName)}</b>, please address the following <b>${targets.length}</b> item(s) and provide the revised document for re-verification:</p>
    ${targets.length ? `<table style="border-collapse:collapse;width:100%;font-size:12px;margin:12px 0;">
      <thead><tr style="background:#18181b;color:#ffffff;">
        <th style="border:1px solid #18181b;padding:6px 8px;width:36px;">#</th>
        <th style="border:1px solid #18181b;padding:6px 8px;text-align:left;width:100px;">Clause / 条款</th>
        <th style="border:1px solid #18181b;padding:6px 8px;text-align:left;width:130px;">Status / 判定</th>
        <th style="border:1px solid #18181b;padding:6px 8px;text-align:left;">Gap / 缺失说明</th>
        <th style="border:1px solid #18181b;padding:6px 8px;text-align:left;">Standard Requirement (Verbatim) / 标准原文</th>
        ${sugTh}
      </tr></thead>
      <tbody>${rowsHtml}</tbody>
    </table>` : '<p style="color:#15803d;font-weight:600;">无不符合或待整改条款 / No non-compliant items identified.</p>'}
    <p>如有任何疑问，欢迎随时联系。<br>Best regards,<br>Hardlines Compliance Testing Team</p>
  </div>`;

  return { subject, plain, html, count: targets.length };
}

const ResultView = {
  template: '#tpl-result',
  props: ['rec', 'inOrder'],
  emits: ['notify', 'updated', 'openOrder', 'openPdf', 'openChat', 'openEmail', 'unlockClause', 'saveRule'],
  setup(props, { emit }) {
    const filter = ref('ALL');
    const manualStatuses = ref([]);
    const reviewed = ref(false);
    const dirty = ref(false);
    const saving = ref(false);
    const redFlagOpen = ref(true);
    function syncFromRec() {
      const arr = props.rec?.result?.items || [];
      manualStatuses.value = arr.map(x => x.manual_status || x.status);
      reviewed.value = !!props.rec?.result?.reviewed;
      dirty.value = false;
      filter.value = 'ALL';
      redFlagOpen.value = true;
    }
    watch(() => props.rec?.id, syncFromRec, { immediate: true });
    function onManualChange(idx, val) {
      manualStatuses.value[idx] = val;
      if (reviewed.value) dirty.value = true;
    }
    const reportReady = computed(() => !props.rec?.result || (reviewed.value && !dirty.value));
    const items = computed(() => (props.rec?.result?.items || []).map((x, idx) => ({
      ...x, _idx: idx, _st: manualStatuses.value[idx] || x.manual_status || x.status,
    })));
    const changedCount = computed(() => items.value.filter(x => x._st !== x.status).length);
    const shown = computed(() => {
      const f = filter.value;
      if (f === 'ALL') return items.value;
      if (f === 'ISSUE') return items.value.filter(x => x._st === 'FAIL' || x._st === 'PARTIAL');
      return items.value.filter(x => x._st === f);
    });
    const issues = computed(() => items.value.filter(x => x._st === 'FAIL' || x._st === 'PARTIAL'));
    const langIssues = computed(() => props.rec?.result?.language_issues ?? null);
    const redFlags = computed(() => props.rec?.result?.red_flags || []);
    const incremental = computed(() => props.rec?.result?.incremental || null);
    const feedbackCount = computed(() => props.rec?.result?.feedback_rules_count || 0);
    const recheck = computed(() => props.rec?.result?.recheck || null);
    const hasPdf = computed(() => (props.rec?.file_refs || []).some(r => r.type === 'pdf'));
    const rectCounts = computed(() => {
      const rs = recheck.value?.rectifications || [];
      return {
        total: rs.length,
        fixed: rs.filter(x => x.rectify_status === 'FIXED').length,
        partial: rs.filter(x => x.rectify_status === 'PARTIALLY_FIXED').length,
        notFixed: rs.filter(x => x.rectify_status === 'NOT_FIXED').length,
      };
    });
    const stdBox = ref(null);
    const stdData = computed(() => buildHighlightedStd(props.rec?.standard_content, issues.value));
    const stdHtml = computed(() => stdData.value.previewHtml);
    async function confirmReview() {
      saving.value = true;
      try {
        const updated = await api(`/api/history/${props.rec.id}/review`, {
          method: 'PUT',
          body: { statuses: manualStatuses.value },
        });
        emit('updated', updated);
        reviewed.value = true;
        dirty.value = false;
        emit('notify', '人工判定已保存，最终报告已生成');
      } catch (e) { emit('notify', e.message, 'err'); }
      saving.value = false;
    }
    async function copyStdHtml() {
      const el = stdBox.value;
      const { emailHtml, plainText } = stdData.value;
      if (!el || !emailHtml) return;
      const copied = await copyRichToClipboard(emailHtml, plainText, el);
      if (copied) emit('notify', '已复制带高亮与差异说明的标准原文，可直接粘贴到邮件');
      else emit('notify', '复制失败，请手动选中下方文本按 Ctrl+C 复制', 'err');
    }
    async function copySuggested(text) {
      if (!text) return;
      try {
        await navigator.clipboard.writeText(text);
        emit('notify', '已复制推荐合规英文参考措辞');
      } catch (e) {
        emit('notify', '复制失败，请手动选中复制', 'err');
      }
    }
    const s = computed(() => {
      const arr = items.value;
      const cnt = k => arr.filter(x => x._st === k).length;
      return {
        total: arr.length, pass: cnt('PASS'), partial: cnt('PARTIAL'), fail: cnt('FAIL'), na: cnt('NA'),
        overall_comment: props.rec?.result?.summary?.overall_comment || '',
      };
    });
    const md = computed(() => window.marked ? marked.parse(props.rec?.raw || '')
      : '<pre>' + (props.rec?.raw || '').replace(/</g, '&lt;') + '</pre>');
    const cards = computed(() => [
      { k: 'ALL', label: '总条款', v: s.value.total, numCls: 'text-zinc-900 dark-text-primary', bar: 'bg-zinc-900 dark-bar-primary' },
      { k: 'PASS', label: '符合', v: s.value.pass, numCls: s.value.pass ? 'text-emerald-700' : 'text-zinc-400', bar: 'bg-emerald-600' },
      { k: 'PARTIAL', label: '不完整', v: s.value.partial, numCls: s.value.partial ? 'text-amber-700' : 'text-zinc-400', bar: 'bg-amber-500' },
      { k: 'FAIL', label: '不符合', v: s.value.fail, numCls: s.value.fail ? 'text-red-700' : 'text-zinc-400', bar: 'bg-red-600' },
      { k: 'NA', label: '不适用', v: s.value.na, numCls: s.value.na ? 'text-zinc-600' : 'text-zinc-400', bar: 'bg-zinc-400' },
    ]);
    const filters = [
      { k: 'ALL', label: '全部' }, { k: 'ISSUE', label: '不符合与不完整' }, { k: 'FAIL', label: '不符合' },
      { k: 'PARTIAL', label: '不完整' }, { k: 'PASS', label: '符合' }, { k: 'NA', label: '不适用' },
    ];
    function pageNums(text) { return extractPageNumbers(text); }
    return {
      filter, items, shown, issues, langIssues, redFlags, redFlagOpen, incremental, feedbackCount, recheck, hasPdf, rectCounts, stdBox, stdHtml, copyStdHtml, copySuggested, s, md, cards, filters,
      STATUS, MANUAL_OPTS, RECTIFY_STATUS, manualStatuses, onManualChange, reviewed, dirty, saving, reportReady, changedCount, confirmReview, pageNums,
    };
  },
};

const app = createApp({
  components: { ResultView },
  setup() {
    const NAV = [
      { k: 'manual', icon: 'file-text', label: '说明书检查', group: 'work' },
      { k: 'label', icon: 'tag', label: '标签检查', group: 'work' },
      { k: 'consistency', icon: 'link', label: '跨载体稽核', group: 'work' },
      { k: 'orders', icon: 'clipboard', label: '单号管理', group: 'work' },
      { k: 'standards', icon: 'book', label: '标准库', group: 'sys' },
      { k: 'feedback', icon: 'lightbulb', label: '判标先例库', group: 'sys' },
      { k: 'prompts', icon: 'sliders', label: '提示词', group: 'sys' },
      { k: 'settings', icon: 'settings', label: 'API 配置', group: 'sys' },
      { k: 'history', icon: 'clock', label: '历史记录', group: 'sys' },
    ];
    const CAT = { manual: '说明书', label: '标签' };
    const launched = ref(false);
    const view = ref('manual');
    const viewTitle = computed(() => NAV.find(n => n.k === view.value).label);

    // ---------- 暗/亮双主题 ----------
    const dark = ref(localStorage.getItem('cw_theme') === 'dark');
    function applyTheme(isDark) {
      document.documentElement.classList.toggle('dark', isDark);
      localStorage.setItem('cw_theme', isDark ? 'dark' : 'light');
    }
    function toggleTheme() { dark.value = !dark.value; applyTheme(dark.value); }
    applyTheme(dark.value);

    function enterWorkbench(target = 'manual') {
      if (target === 'orders') orderDetail.value = null;
      view.value = target;
      launched.value = true;
    }
    async function enterOrder(orderNo) {
      launched.value = true;
      await openOrder(orderNo);
    }
    function onSpotMove(e) {
      const r = e.currentTarget.getBoundingClientRect();
      e.currentTarget.style.setProperty('--mx', (e.clientX - r.left) + 'px');
      e.currentTarget.style.setProperty('--my', (e.clientY - r.top) + 'px');
    }

    // ---------- 提示 ----------
    const toasts = ref([]);
    function dismissToast(id) { toasts.value = toasts.value.filter(x => x.id !== id); }
    function toast(msg, type = 'ok') {
      const id = Date.now() + Math.random();
      const dur = type === 'err' ? 8000 : 5000;
      toasts.value.push({ id, msg, type, dur });
      setTimeout(() => dismissToast(id), dur);
    }
    async function safe(fn) { try { return await fn(); } catch (e) { toast(e.message, 'err'); } }

    // ---------- API 配置 + Magpie 网关 / DeepSeek 适配 ----------
    function normalizeModelName(model) {
      const m = String(model || '').trim().toLowerCase();
      if (!m) return '';
      return m.includes('/') ? m.split('/').pop().trim() : m;
    }
    const configs = ref([]);
    const activeCfg = computed(() => configs.value.find(c => c.is_active));
    const isDeepSeekTextOnly = computed(() => {
      const c = activeCfg.value;
      if (!c) return false;
      if (c.text_only) return true;
      const base = (c.base_url || '').toLowerCase();
      if (base.includes('api.deepseek.com')) return true;
      const m = normalizeModelName(c.model);
      return m === 'deepseek-chat' || m === 'deepseek-reasoner' || m === 'deepseek-r1'
        || m.startsWith('deepseek-chat-') || m.startsWith('deepseek-reasoner-') || m.startsWith('deepseek-r1-');
    });
    const loadConfigs = () => safe(async () => { configs.value = await api('/api/configs'); });
    const activate = id => safe(async () => {
      await api(`/api/configs/${id}/activate`, { method: 'POST' });
      await loadConfigs();
    });
    const modelOpen = ref(false), modelQuery = ref('');
    const filteredModels = computed(() => {
      const q = modelQuery.value.trim().toLowerCase();
      const ms = activeCfg.value?.models || [];
      return q ? ms.filter(m => m.toLowerCase().includes(q)) : ms;
    });
    const selectModel = m => safe(async () => {
      await api(`/api/configs/${activeCfg.value.id}/model`, { method: 'PUT', body: { model: m } });
      activeCfg.value.model = m;
      modelOpen.value = false; modelQuery.value = '';
      toast('已切换模型：' + m);
    });
    function openModel() {
      if (!activeCfg.value) return toast('请先在【API 设置】中添加 API 配置', 'err');
      modelOpen.value = !modelOpen.value;
    }
    const refreshing = ref(false);
    async function refreshModels(c) {
      c = c || activeCfg.value;
      if (!c) return toast('请先在【API 设置】中添加 API 配置', 'err');
      refreshing.value = true;
      await safe(async () => {
        c.models = await api(`/api/configs/${c.id}/models`, { method: 'POST' });
        toast(`已获取 ${c.models.length} 个模型`);
      });
      refreshing.value = false;
    }
    const testResults = reactive({});
    async function testCfg(c) {
      testResults[c.id] = { loading: true };
      try { testResults[c.id] = await api(`/api/configs/${c.id}/test`, { method: 'POST' }); }
      catch (e) { testResults[c.id] = { ok: false, message: e.message }; }
    }
    const cfgForm = ref(null);
    function editCfg(c) {
      cfgForm.value = c
        ? { id: c.id, name: c.name, base_url: c.base_url, api_key: '', masked: c.api_key_masked, text_only: !!c.text_only }
        : { name: '', base_url: 'https://api.openai.com/v1', api_key: '', text_only: false };
    }
    function applyDeepSeekPreset() {
      if (!cfgForm.value) {
        cfgForm.value = { name: 'DeepSeek 官方', base_url: 'https://api.deepseek.com', api_key: '', text_only: true };
      } else {
        cfgForm.value.name = 'DeepSeek 官方';
        cfgForm.value.base_url = 'https://api.deepseek.com';
        cfgForm.value.text_only = true;
      }
      toast('已填入 DeepSeek 官方预设，请输入 API Key 后保存并拉取模型');
    }
    const saveCfg = () => safe(async () => {
      const f = cfgForm.value;
      if (!f.name.trim() || !f.base_url.trim()) return toast('配置名称和 Base URL 不能为空', 'err');
      await api(f.id ? `/api/configs/${f.id}` : '/api/configs',
        { method: f.id ? 'PUT' : 'POST', body: { name: f.name, base_url: f.base_url, api_key: f.api_key, text_only: !!f.text_only } });
      cfgForm.value = null;
      await loadConfigs();
      toast('API 配置已保存');
    });
    const delCfg = c => confirm(`确定删除 API 配置“${c.name}”吗？`) && safe(async () => {
      await api(`/api/configs/${c.id}`, { method: 'DELETE' });
      await loadConfigs();
    });

    // ---------- 标准库 ----------
    const standards = ref([]);
    const loadStandards = () => safe(async () => { standards.value = await api('/api/standards'); });
    const stdTab = ref('manual'), stdQuery = ref('');
    const stdList = computed(() => {
      const q = stdQuery.value.trim().toLowerCase();
      return standards.value.filter(s => s.category === stdTab.value &&
        (!q || s.code.toLowerCase().includes(q) || (s.note || '').toLowerCase().includes(q)));
    });
    const stdForm = ref(null);
    function editStd(s, category, quick = false) {
      stdForm.value = s ? { ...s } : { code: '', category: category || stdTab.value, content: '', note: '' };
      stdForm.value._quick = quick;
    }
    const saveStd = () => safe(async () => {
      const f = stdForm.value;
      if (!f.code.trim() || !f.content.trim()) return toast('标准名称/编号和条款原文不能为空', 'err');
      const body = { code: f.code, category: f.category, content: f.content, note: f.note || '' };
      const saved = await api(f.id ? `/api/standards/${f.id}` : '/api/standards', { method: f.id ? 'PUT' : 'POST', body });
      await loadStandards();
      if (f._quick) {
        const cur = wb[saved.category].standard_ids;
        if (cur.length <= 1) wb[saved.category].standard_ids = [saved.id];
        else if (!cur.includes(saved.id)) cur.push(saved.id);
      }
      stdForm.value = null;
      toast('标准已保存');
    });
    const copyStd = s => safe(async () => { await api(`/api/standards/${s.id}/copy`, { method: 'POST' }); await loadStandards(); toast('已复制'); });
    const delStd = s => confirm(`确定删除标准“${s.code}”吗？`) && safe(async () => {
      await api(`/api/standards/${s.id}`, { method: 'DELETE' });
      await loadStandards();
    });

    // ---------- 工作台（说明书 / 标签 各自独立 + SSE 进度与断点重试） ----------
    const mk = () => ({
      files: [], order_no: '', project: '', standard_ids: [], mode: 'vision', spellcheck: false,
      red_flag_check: true, product_context: '', profileLoading: false, profileResult: null,
      loading: false, uploading: false, error: '', result: null, elapsed: 0, dragging: false,
      jobId: '', progressPct: 0, progressStage: '', batches: [], streamChars: 0,
      reasoningChars: 0, reasoningTail: '', failedBatches: [], aborting: false,
    });
    const wb = reactive({ manual: mk(), label: mk() });
    const cw = computed(() => wb[view.value]);
    async function detectProductProfile(target) {
      if (!activeCfg.value || !activeCfg.value.model) return toast('请先在【API 设置】中配置接口并选择模型', 'err');
      if (!target.files.length) return toast('请先上传说明书文件', 'err');
      const useMode = isDeepSeekTextOnly.value ? 'text' : (target.mode === 'vision' && hasImageOnlyFiles(target) ? 'vision' : 'text');
      target.profileLoading = true;
      try {
        const d = await api('/api/profile', {
          method: 'POST',
          body: { files: target.files.map(f => ({ id: f.id, range: f.range || '' })), mode: useMode },
        });
        target.profileResult = d;
        if (d.context_text) target.product_context = d.context_text;
        toast(`已识别产品配置${d.suggested_na_clauses?.length ? `，建议 ${d.suggested_na_clauses.length} 类条款预判 N/A` : ''}`);
      } catch (e) {
        toast(e.message, 'err');
      }
      target.profileLoading = false;
    }
    const stdOptions = computed(() => standards.value.filter(s => s.category === view.value));
    watch(standards, list => {
      for (const cat of ['manual', 'label']) {
        const opts = list.filter(s => s.category === cat);
        const validIds = new Set(opts.map(s => s.id));
        const kept = wb[cat].standard_ids.filter(id => validIds.has(id));
        wb[cat].standard_ids = kept.length ? kept : (opts[0] ? [opts[0].id] : []);
      }
    });
    function addStandardRow() {
      const w = cw.value, opts = stdOptions.value;
      if (!opts.length) return toast('当前类别下暂无标准，请先点击“录入新标准”', 'err');
      const next = opts.find(s => !w.standard_ids.includes(s.id));
      if (!next) return toast('当前类别下的已有标准已全部添加，可点击“录入新标准”新增', 'err');
      w.standard_ids.push(next.id);
    }
    function removeStandardRow(idx) {
      if (cw.value.standard_ids.length <= 1) return;
      cw.value.standard_ids.splice(idx, 1);
    }
    const matchedOrder = computed(() => {
      const no = (cw.value?.order_no || '').trim().toLowerCase();
      return no ? orders.value.find(o => o.order_no.toLowerCase() === no) : null;
    });
    function onOrderInput() {
      const m = matchedOrder.value;
      if (m && m.project && !cw.value.project.trim()) cw.value.project = m.project;
    }
    function formatPageRangesJS(pages) {
      if (!pages || !pages.length) return '';
      const s = Array.from(new Set(pages)).sort((a, b) => a - b);
      const parts = [];
      let start = s[0], prev = s[0];
      for (let i = 1; i < s.length; i++) {
        if (s[i] === prev + 1) { prev = s[i]; }
        else { parts.push(start !== prev ? `${start}-${prev}` : `${start}`); start = prev = s[i]; }
      }
      parts.push(start !== prev ? `${start}-${prev}` : `${start}`);
      return parts.join(', ');
    }
    function toggleFileLang(f, langCode) {
      if (!Array.isArray(f.selectedLangs)) f.selectedLangs = [];
      const idx = f.selectedLangs.indexOf(langCode);
      if (idx === -1) f.selectedLangs.push(langCode);
      else f.selectedLangs.splice(idx, 1);
      if (!f.selectedLangs.length) {
        f.range = '';
        return;
      }
      const pages = [];
      for (const l of (f.languages || [])) {
        if (f.selectedLangs.includes(l.lang)) pages.push(...(l.pages || []));
      }
      f.range = formatPageRangesJS(pages);
    }
    async function uploadTo(target, fileList) {
      if (!fileList || !fileList.length) return;
      const fd = new FormData();
      for (const f of fileList) fd.append('files', f);
      target.uploading = true;
      await safe(async () => {
        const res = await api('/api/upload', { method: 'POST', body: fd });
        res.forEach(r => target.files.push({ ...r, range: '', selectedLangs: [] }));
      });
      target.uploading = false;
    }
    function onDrop(e) { cw.value.dragging = false; uploadTo(cw.value, e.dataTransfer.files); }
    function onPick(e) { uploadTo(cw.value, e.target.files); e.target.value = ''; }
    const rangeInfo = f => f.type === 'pdf' ? parseRange(f.range, f.pages) : null;
    function imageCount(w) {
      if (w.mode !== 'vision') return 0;
      return w.files.reduce((n, f) => n + (f.type === 'pdf' ? (rangeInfo(f).count || 0) : f.images), 0);
    }
    function hasImageOnlyFiles(w) {
      return (w.files || []).some(f => f.type === 'image');
    }
    const fileIcon = t => ({ pdf: 'file-text', docx: 'file-text', xlsx: 'table', image: 'image' }[t] || 'file-text');
    function fileDesc(f) {
      if (f.type === 'pdf') return `PDF · 共 ${f.pages} 页`;
      if (f.type === 'image') return '图片';
      return `${f.type === 'docx' ? 'Word' : 'Excel'} · 内嵌图片 ${f.images} 张`;
    }
    const fmtSize = b => b > 1048576 ? (b / 1048576).toFixed(1) + ' MB' : Math.ceil(b / 1024) + ' KB';

    function calcProgress(target, event, d) {
      const total = Math.max(1, target.batches.length || d.total_batches || 1);
      const doneCnt = target.batches.filter(b => b.status === 'done' || b.status === 'error').length;
      if (event === 'extract_progress') {
        const frac = (d.current || 0) / Math.max(1, d.total || 1);
        target.progressPct = Math.min(95, Math.round(((doneCnt + frac * 0.25) / total) * 100));
      } else if (event === 'batch_start') {
        target.progressPct = Math.min(95, Math.round(((doneCnt + 0.3) / total) * 100));
      } else if (event === 'batch_delta') {
        const sub = Math.min(0.65, 0.3 + (d.chars || 0) / 8000);
        target.progressPct = Math.min(96, Math.round(((doneCnt + sub) / total) * 100));
      } else if (event === 'batch_done' || event === 'batch_error') {
        target.progressPct = Math.min(98, Math.round((doneCnt / total) * 100));
      } else if (event === 'complete') {
        target.progressPct = 100;
      }
    }

    async function executeStreamCheck(target, url, body, onComplete) {
      target.loading = true;
      target.error = '';
      target.aborting = false;
      target.elapsed = 0;
      target.streamChars = 0;
      target.reasoningChars = 0;
      target.reasoningTail = '';
      if (!url.endsWith('/retry')) {
        target.result = null;
        target.batches = [];
        target.failedBatches = [];
        target.progressPct = 4;
        target.progressStage = '正在初始化核查任务…';
      } else {
        target.progressStage = '正在重试失败批次…';
      }
      const timer = setInterval(() => target.elapsed++, 1000);
      try {
        await streamSSE(url, body, (ev, d) => {
          if (ev === 'job_created') {
            target.jobId = d.job_id;
            target.batches = d.batches || [];
            target.progressStage = d.retry_mode ? '正在重试失败批次…' : `已拆分为 ${d.total_batches} 个核查批次，准备解析文件…`;
          } else if (ev === 'extract_progress') {
            target.progressStage = d.message || `正在提取第 ${d.current}/${d.total} 页`;
            calcProgress(target, ev, d);
          } else if (ev === 'batch_start') {
            target.batches = d.batches || target.batches;
            target.streamChars = 0;
            target.reasoningChars = 0;
            target.reasoningTail = '';
            target.progressStage = d.message || `正在核查批次 ${d.batch_index + 1}/${d.total_batches}`;
            calcProgress(target, ev, d);
          } else if (ev === 'batch_delta') {
            target.streamChars = d.chars || 0;
            target.reasoningChars = d.reasoning_chars || 0;
            target.reasoningTail = d.reasoning_tail || target.reasoningTail;
            target.progressStage = d.reasoning_chars && !d.chars
              ? `批次 ${d.batch_index + 1}/${d.total_batches} · 推理模型思考中（已思考 ${d.reasoning_chars} 字）`
              : `批次 ${d.batch_index + 1}/${d.total_batches} · AI 正在输出判定结果（已生成 ${d.chars} 字）`;
            calcProgress(target, ev, d);
          } else if (ev === 'batch_done') {
            target.batches = d.batches || target.batches;
            target.progressStage = `批次 ${d.batch_index + 1}/${d.total_batches} 核查完成`;
            calcProgress(target, ev, d);
          } else if (ev === 'batch_error') {
            target.batches = d.batches || target.batches;
            target.progressStage = `批次 ${d.batch_index + 1} 失败：${d.error}`;
            calcProgress(target, ev, d);
          } else if (ev === 'aborted') {
            target.batches = d.batches || target.batches;
            target.failedBatches = target.batches.filter(b => b.status === 'error' || b.status === 'aborted').map(b => b.index);
            target.progressStage = d.message || '核查已中止';
            if (d.record) onComplete(d.record, true, d);
            else toast(d.message || '核查已中止', 'err');
          } else if (ev === 'complete') {
            target.batches = d.batches || target.batches;
            target.failedBatches = d.failed_batches || [];
            target.progressPct = 100;
            target.progressStage = target.failedBatches.length
              ? `部分完成：${d.completed_batches}/${d.total_batches} 批次成功，${target.failedBatches.length} 批次失败`
              : '汇总完成';
            if (d.record) {
              onComplete(d.record, false, d);
            } else if (target.failedBatches.length) {
              target.error = '所有批次均失败，请检查上方失败批次原因后点击“仅重试失败批次”。';
            }
          }
        });
      } catch (e) {
        target.error = e.message;
      }
      clearInterval(timer);
      target.loading = false;
      target.aborting = false;
    }

    async function abortJob(target) {
      if (!target.jobId || target.aborting) return;
      target.aborting = true;
      target.progressStage = '正在中止当前批次并保存已完成结果…';
      try {
        await api(`/api/check/${target.jobId}/abort`, { method: 'POST' });
      } catch (e) {
        toast(e.message, 'err');
      }
    }

    async function retryFailedBatches(target, isRecheck = false) {
      if (!target.jobId || target.loading) return;
      await executeStreamCheck(target, `/api/check/${target.jobId}/retry`, {}, async (rec, aborted, d) => {
        if (isRecheck) {
          await openOrder(orderDetail.value.order_no, orderTab.value);
          activeRoundId.value = rec.id;
          await loadOrders();
          toast(d.failed_batches?.length ? '重试完成，但仍有批次失败' : `第 ${rec.round} 轮失败批次重试完成`);
        } else {
          target.result = rec;
          await loadOrders();
          toast(d.failed_batches?.length ? '重试完成，但仍有批次失败' : '失败批次重试完成，结果已自动合并');
        }
      });
    }

    async function runCheck() {
      const w = cw.value, cat = view.value;
      if (!activeCfg.value) return toast('请先在【API 设置】中添加并启用 API 配置', 'err');
      if (!activeCfg.value.model) return toast('请先在页面顶部选择模型', 'err');
      if (!w.order_no.trim()) return toast('请先输入单号（例如：CZHL2611019425SP）', 'err');
      if (!w.files.length) return toast('请先上传待核查文件', 'err');
      if (isDeepSeekTextOnly.value && w.mode === 'vision') {
        if (hasImageOnlyFiles(w)) {
          return toast('DeepSeek 官方模型不支持图片输入，当前包含纯图片文件，请切换支持视觉的模型', 'err');
        }
        w.mode = 'text';
        toast('检测到 DeepSeek 官方模型，已自动切换为纯文本提取模式');
      }
      const sids = Array.from(new Set(w.standard_ids.filter(Boolean)));
      if (!sids.length) return toast('请至少选择一个核查依据标准', 'err');
      const bad = w.files.find(f => rangeInfo(f)?.error);
      if (bad) return toast(`“${bad.name}”页码范围有误：${rangeInfo(bad).error}`, 'err');

      await executeStreamCheck(w, '/api/check/stream', {
        category: cat, standard_ids: sids, order_no: w.order_no.trim(), project: w.project,
        mode: w.mode, spellcheck: !!w.spellcheck,
        red_flag_check: !!w.red_flag_check,
        product_context: w.product_context || '',
        files: w.files.map(f => ({ id: f.id, range: f.range || '' })),
      }, async (rec, aborted, d) => {
        w.result = rec;
        await loadOrders();
        if (aborted) toast(`已中止并保留已完成批次结果（单号 ${rec.order_no}）`);
        else if (d.failed_batches?.length) toast(`部分批次失败，已保留成功结果，可点击“仅重试失败批次”`, 'err');
        else toast(`核查完成，已归入单号 ${rec.order_no}`);
      });
    }
    const fmtTime = s => `${Math.floor(s / 60)} 分 ${s % 60} 秒`;

    // ---------- 单号管理与整改复查（完整保留并接入 SSE + v2.2 增量锁定） ----------
    const orders = ref([]), orderQuery = ref(''), orderDetail = ref(null);
    const orderTab = ref('manual'), activeRoundId = ref(null);
    const orderEdit = reactive({ project: '', note: '' });
    const comboSel = reactive({ manual_id: null, label_id: null });
    const comboPreviewOpen = ref(false);
    const comboStdBox = ref(null);
    const rc = reactive({
      parent_id: null, files: [], mode: 'vision', spellcheck: false,
      incremental_recheck: true, unlock_clauses: [], red_flag_check: true, product_context: '',
      uploading: false, loading: false,
      error: '', elapsed: 0, dragging: false, jobId: '', progressPct: 0, progressStage: '',
      batches: [], streamChars: 0, reasoningChars: 0, reasoningTail: '', failedBatches: [], aborting: false,
    });
    function onUnlockClause(clause) {
      const c = String(clause || '').trim();
      if (!c) return;
      if (view.value !== 'orders') {
        return toast(`请进入【单号管理】后对条款 ${c} 执行解锁重审`, 'err');
      }
      if (!rc.unlock_clauses.includes(c)) {
        rc.unlock_clauses.push(c);
        toast(`已将 ${c} 加入下轮增量复核解锁重审清单`);
      } else {
        toast(`${c} 已在解锁重审清单中`);
      }
    }
    function removeUnlockClause(clause) {
      rc.unlock_clauses = rc.unlock_clauses.filter(x => x !== clause);
    }
    const loadOrders = () => safe(async () => { orders.value = await api('/api/orders?q=' + encodeURIComponent(orderQuery.value)); });
    const orderRounds = computed(() => orderDetail.value ? (orderDetail.value[orderTab.value] || []) : []);
    const activeRound = computed(() => orderRounds.value.find(r => r.id === activeRoundId.value) || orderRounds.value[0] || null);
    const baseRound = computed(() => orderRounds.value.find(r => r.id === rc.parent_id) || orderRounds.value[0] || null);
    const basePendingIssues = computed(() => {
      const items = baseRound.value?.result?.items || [];
      return items.filter(x => {
        const st = x.manual_status || x.status;
        return st === 'FAIL' || st === 'PARTIAL';
      });
    });
    const orderCombinedManualRec = computed(() => {
      const list = orderDetail.value?.manual || [];
      if (!list.length) return null;
      return list.find(r => r.id === comboSel.manual_id) || list[0];
    });
    const orderCombinedLabelRec = computed(() => {
      const list = orderDetail.value?.label || [];
      if (!list.length) return null;
      return list.find(r => r.id === comboSel.label_id) || list[0];
    });
    const orderCombinedInfo = computed(() => {
      const m = orderCombinedManualRec.value;
      const l = orderCombinedLabelRec.value;
      const unreviewedLabels = [];
      if (m && m.result && !m.result.reviewed) unreviewedLabels.push('说明书');
      if (l && l.result && !l.result.reviewed) unreviewedLabels.push('标签');
      return { hasManual: !!m, hasLabel: !!l, unreviewedLabels };
    });
    const orderCombinedStd = computed(() => buildCombinedHighlightedStd(orderDetail.value, orderCombinedManualRec.value, orderCombinedLabelRec.value));
    const orderCombinedExportUrl = computed(() => {
      if (!orderDetail.value) return '#';
      const params = new URLSearchParams();
      if (orderCombinedManualRec.value) params.set('manual_id', String(orderCombinedManualRec.value.id));
      if (orderCombinedLabelRec.value) params.set('label_id', String(orderCombinedLabelRec.value.id));
      const qs = params.toString();
      return '/api/orders/' + encodeURIComponent(orderDetail.value.order_no) + '/export' + (qs ? '?' + qs : '');
    });
    async function copyOrderCombinedHtml() {
      const { emailHtml, plainText } = orderCombinedStd.value;
      if (!emailHtml) return toast('当前单号暂无可复制的高亮标准原文', 'err');
      const copied = await copyRichToClipboard(emailHtml, plainText, comboStdBox.value);
      if (copied) toast('已一键复制单号合并高亮文字（含差异说明），可直接粘贴到邮件');
      else toast('复制失败，请展开高亮预览后手动选中按 Ctrl+C 复制', 'err');
    }
    function syncOrderTab() {
      const list = orderRounds.value;
      activeRoundId.value = list[0]?.id ?? null;
      rc.parent_id = list[0]?.id ?? null;
      rc.files = []; rc.error = ''; rc.batches = []; rc.failedBatches = [];
      rc.unlock_clauses = [];
    }
    watch(orderTab, syncOrderTab);
    async function openOrder(orderNo, preferCat = null) {
      await safe(async () => {
        const d = await api('/api/orders/' + encodeURIComponent(orderNo));
        orderDetail.value = d;
        orderEdit.project = d.project || '';
        orderEdit.note = d.note || '';
        comboSel.manual_id = d.manual[0]?.id ?? null;
        comboSel.label_id = d.label[0]?.id ?? null;
        comboPreviewOpen.value = false;
        view.value = 'orders';
        orderTab.value = preferCat || (d.manual.length ? 'manual' : (d.label.length ? 'label' : 'manual'));
        syncOrderTab();
      });
    }
    const saveOrderMeta = () => safe(async () => {
      const d = await api('/api/orders/' + encodeURIComponent(orderDetail.value.order_no),
        { method: 'PUT', body: { project: orderEdit.project, note: orderEdit.note } });
      orderDetail.value.project = d.project; orderDetail.value.note = d.note;
      await loadOrders();
      toast('单号信息已保存');
    });
    const delOrder = o => confirm(`确定删除单号“${o.order_no}”及其下的全部说明书和标签核查记录吗？此操作不可恢复。`) && safe(async () => {
      await api('/api/orders/' + encodeURIComponent(o.order_no), { method: 'DELETE' });
      if (orderDetail.value?.order_no === o.order_no) orderDetail.value = null;
      await loadOrders();
      toast('单号已删除');
    });
    function goInitialCheck(cat) {
      wb[cat].order_no = orderDetail.value.order_no;
      if (orderDetail.value.project) wb[cat].project = orderDetail.value.project;
      view.value = cat;
    }
    function onRcDrop(e) { rc.dragging = false; uploadTo(rc, e.dataTransfer.files); }
    function onRcPick(e) { uploadTo(rc, e.target.files); e.target.value = ''; }
    async function runRecheck() {
      const base = baseRound.value;
      if (!base) return toast('请先选择要对比的基准轮次', 'err');
      if (!activeCfg.value) return toast('请先在【API 设置】中添加并启用 API 配置', 'err');
      if (!activeCfg.value.model) return toast('请先在页面顶部选择模型', 'err');
      if (!rc.files.length) return toast('请先上传客户修改后的新版文件', 'err');
      if (isDeepSeekTextOnly.value && rc.mode === 'vision') {
        if (hasImageOnlyFiles(rc)) {
          return toast('DeepSeek 官方模型不支持图片输入，请切换支持视觉的模型', 'err');
        }
        rc.mode = 'text';
        toast('检测到 DeepSeek 官方模型，已自动切换为纯文本提取模式');
      }
      const bad = rc.files.find(f => rangeInfo(f)?.error);
      if (bad) return toast(`“${bad.name}”页码范围有误：${rangeInfo(bad).error}`, 'err');

      await executeStreamCheck(rc, '/api/check/stream', {
        category: orderTab.value,
        standard_ids: base.standard_ids && base.standard_ids.length ? base.standard_ids : [base.standard_id],
        order_no: orderDetail.value.order_no,
        project: orderDetail.value.project || base.project || '',
        mode: rc.mode,
        spellcheck: !!rc.spellcheck,
        incremental_recheck: !!rc.incremental_recheck,
        unlock_clauses: [...rc.unlock_clauses],
        red_flag_check: !!rc.red_flag_check,
        product_context: rc.product_context || '',
        parent_id: base.id,
        files: rc.files.map(f => ({ id: f.id, range: f.range || '' })),
      }, async (res, aborted, d) => {
        rc.files = [];
        rc.unlock_clauses = [];
        await openOrder(orderDetail.value.order_no, orderTab.value);
        activeRoundId.value = res.id;
        await loadOrders();
        if (aborted) toast(`复查已中止，已保留第 ${res.round} 轮已完成批次`);
        else if (d.failed_batches?.length) toast('复查部分批次失败，可点击“仅重试失败批次”', 'err');
        else toast(`第 ${res.round} 轮整改复查完成`);
      });
    }
    function onOrderRoundUpdated(updated) {
      const list = orderDetail.value?.[orderTab.value];
      if (!list) return;
      const idx = list.findIndex(r => r.id === updated.id);
      if (idx !== -1) list[idx] = updated;
      loadOrders();
    }
    function orderCatBadge(latest) {
      if (!latest) return { text: '未核查', cls: 'bg-zinc-100 text-zinc-500 border-zinc-200 dark-badge-na', dot: 'bg-zinc-400' };
      const r = `第 ${latest.round || 1} 轮`;
      if (latest.unstructured) return { text: `${r} · 非结构化`, cls: 'bg-amber-50 text-amber-800 border-amber-200 dark-badge-partial', dot: 'bg-amber-500' };
      if (!latest.fail_count && !latest.partial_count) return { text: `${r} · 全部符合`, cls: 'bg-emerald-50 text-emerald-800 border-emerald-200 dark-badge-pass', dot: 'bg-emerald-600' };
      const parts = [];
      if (latest.fail_count) parts.push(`不符合 ${latest.fail_count}`);
      if (latest.partial_count) parts.push(`不完整 ${latest.partial_count}`);
      return {
        text: `${r} · ${parts.join(' / ')}`,
        cls: latest.fail_count ? 'bg-red-50 text-red-700 border-red-200 dark-badge-fail' : 'bg-amber-50 text-amber-800 border-amber-200 dark-badge-partial',
        dot: latest.fail_count ? 'bg-red-600' : 'bg-amber-500',
      };
    }

    function orderConsistencyBadge(latest, count) {
      if (!count || !latest) return { text: '未稽核', cls: 'bg-zinc-100 text-zinc-500 border-zinc-200 dark-badge-na', dot: 'bg-zinc-400' };
      if (latest.conflict_count) {
        return { text: `${count} 次 · 冲突 ${latest.conflict_count}`, cls: 'bg-red-50 text-red-700 border-red-200 dark-badge-fail', dot: 'bg-red-600' };
      }
      if (latest.partial_count) {
        return { text: `${count} 次 · 缺失 ${latest.partial_count}`, cls: 'bg-amber-50 text-amber-800 border-amber-200 dark-badge-partial', dot: 'bg-amber-500' };
      }
      return { text: `${count} 次 · 一致`, cls: 'bg-emerald-50 text-emerald-800 border-emerald-200 dark-badge-pass', dot: 'bg-emerald-600' };
    }
    function goNewConsistencyAudit(order) {
      const o = order || orderDetail.value;
      if (!o) return;
      conForm.order_no = o.order_no || '';
      conForm.project = o.project || '';
      view.value = 'consistency';
    }
    function openOrderConAudit(a) {
      if (!a) return;
      conForm.result = a;
      conForm.order_no = a.order_no || conForm.order_no;
      conForm.project = a.project || conForm.project;
      conForm.filter = 'ALL';
      conForm.error = '';
      view.value = 'consistency';
    }
    const orderExpandedConId = ref(null);
    function toggleOrderConExpand(aid) {
      orderExpandedConId.value = orderExpandedConId.value === aid ? null : aid;
    }

    // ---------- 模块 4：PDF 原页高清预览抽屉（支持红框证据高亮、局部高清放大与电子物理卡尺测距） ----------
    const pdfDrawer = reactive({
      open: false, mode: 'history', historyId: null, files: [], activeFileId: '', fileName: '',
      page: 1, totalPages: 1, zoom: 100, loading: false, error: '', imgUrl: '', highlightQuery: '',
      // 电子物理卡尺与局部高清放大状态
      tool: 'pan', // 'pan' | 'zoom_crop' | 'measure'
      pageMeta: null, // { width_pt, height_pt, width_mm, height_mm, is_vector, rotation }
      cropBox: null,  // null | { x0, y0, x1, y1, width_mm, height_mm }
      scalePreset: '1', customScale: '1',
      measurements: [], // [{ id, x0, y0, x1, y1, w_mm, h_mm }]
      activeDrag: null, // null | { x0, y0, x1, y1, startX, startY, w_mm, h_mm }
    });
    const pdfImgRef = ref(null);
    const pdfScaleFactor = computed(() => {
      const raw = pdfDrawer.scalePreset === 'custom' ? pdfDrawer.customScale : pdfDrawer.scalePreset;
      const n = parseFloat(raw);
      return Number.isFinite(n) && n > 0 ? n : 1;
    });
    const pdfViewPhysSize = computed(() => {
      if (pdfDrawer.cropBox) {
        return { w: pdfDrawer.cropBox.width_mm, h: pdfDrawer.cropBox.height_mm };
      }
      if (pdfDrawer.pageMeta) {
        return { w: pdfDrawer.pageMeta.width_mm, h: pdfDrawer.pageMeta.height_mm };
      }
      return null;
    });
    function setPdfScale(preset) {
      pdfDrawer.scalePreset = preset;
      if (preset !== 'custom') pdfDrawer.customScale = preset;
      recalcPdfMeasurements();
    }
    function recalcPdfMeasurements() {
      const vp = pdfViewPhysSize.value;
      if (!vp) return;
      const sc = pdfScaleFactor.value;
      for (const m of pdfDrawer.measurements) {
        m.w_mm = Number(((m.x1 - m.x0) * vp.w * sc).toFixed(2));
        m.h_mm = Number(((m.y1 - m.y0) * vp.h * sc).toFixed(2));
      }
    }
    function clearPdfMeasurements() {
      pdfDrawer.measurements = [];
      pdfDrawer.activeDrag = null;
    }
    async function loadPdfPageMeta() {
      if (!pdfDrawer.activeFileId || !pdfDrawer.page) {
        pdfDrawer.pageMeta = null;
        return;
      }
      try {
        pdfDrawer.pageMeta = await api(`/api/files/${encodeURIComponent(pdfDrawer.activeFileId)}/page/${pdfDrawer.page}/meta`);
      } catch (e) {
        pdfDrawer.pageMeta = null;
      }
    }
    function loadPdfPage(resetCrop = true) {
      if (!pdfDrawer.page) return;
      if (resetCrop) {
        pdfDrawer.cropBox = null;
        pdfDrawer.measurements = [];
        pdfDrawer.activeDrag = null;
      }
      pdfDrawer.loading = true;
      pdfDrawer.error = '';
      if (pdfDrawer.cropBox && pdfDrawer.activeFileId) {
        const c = pdfDrawer.cropBox;
        const q = new URLSearchParams({
          x0: c.x0.toFixed(6), y0: c.y0.toFixed(6),
          x1: c.x1.toFixed(6), y1: c.y1.toFixed(6),
          max_edge: '2000',
        });
        pdfDrawer.imgUrl = `/api/files/${encodeURIComponent(pdfDrawer.activeFileId)}/page/${pdfDrawer.page}/crop?${q.toString()}`;
      } else if (pdfDrawer.mode === 'file' && pdfDrawer.activeFileId) {
        const q = new URLSearchParams({ dpi: '160' });
        if (pdfDrawer.highlightQuery) q.set('highlight_query', pdfDrawer.highlightQuery);
        pdfDrawer.imgUrl = `/api/files/${encodeURIComponent(pdfDrawer.activeFileId)}/page/${pdfDrawer.page}?${q.toString()}`;
      } else if (pdfDrawer.historyId) {
        const q = new URLSearchParams({ dpi: '160' });
        if (pdfDrawer.activeFileId) q.set('file_id', pdfDrawer.activeFileId);
        if (pdfDrawer.highlightQuery) q.set('highlight_query', pdfDrawer.highlightQuery);
        pdfDrawer.imgUrl = `/api/history/${pdfDrawer.historyId}/page/${pdfDrawer.page}?${q.toString()}`;
      }
      loadPdfPageMeta();
    }
    function resetPdfCrop() {
      pdfDrawer.cropBox = null;
      pdfDrawer.measurements = [];
      pdfDrawer.activeDrag = null;
      loadPdfPage(false);
    }
    function openPdfPreview({ rec, page, query = '' }) {
      const pdfs = (rec?.file_refs || []).filter(r => r.type === 'pdf');
      if (!pdfs.length) {
        return toast('该记录未关联可预览的 PDF 原文件（可能为旧版记录或非 PDF 文件）', 'err');
      }
      const target = pdfs[0];
      pdfDrawer.mode = 'history';
      pdfDrawer.historyId = rec.id;
      pdfDrawer.files = pdfs;
      pdfDrawer.activeFileId = target.id;
      pdfDrawer.fileName = target.name;
      pdfDrawer.totalPages = target.pages || 1;
      pdfDrawer.page = Math.max(1, Math.min(Number(page) || 1, pdfDrawer.totalPages));
      pdfDrawer.highlightQuery = String(query || '').trim();
      pdfDrawer.zoom = 100;
      pdfDrawer.tool = 'pan';
      pdfDrawer.open = true;
      loadPdfPage(true);
    }
    function openFilePdfPreview(file, page = 1) {
      if (!file || file.type !== 'pdf' || !file.id) {
        return toast('请选择有效的 PDF 文件进行物理测距预览', 'err');
      }
      pdfDrawer.mode = 'file';
      pdfDrawer.historyId = null;
      pdfDrawer.files = [{ id: file.id, name: file.name, type: 'pdf', pages: file.pages || 1 }];
      pdfDrawer.activeFileId = file.id;
      pdfDrawer.fileName = file.name;
      pdfDrawer.totalPages = file.pages || 1;
      pdfDrawer.page = Math.max(1, Math.min(Number(page) || 1, pdfDrawer.totalPages));
      pdfDrawer.highlightQuery = '';
      pdfDrawer.zoom = 100;
      pdfDrawer.tool = 'pan';
      pdfDrawer.open = true;
      loadPdfPage(true);
    }
    function switchPdfFile(fid) {
      const f = pdfDrawer.files.find(x => x.id === fid);
      if (!f) return;
      pdfDrawer.activeFileId = f.id;
      pdfDrawer.fileName = f.name;
      pdfDrawer.totalPages = f.pages || 1;
      pdfDrawer.page = 1;
      loadPdfPage(true);
    }
    function stepPdfPage(delta) {
      const next = pdfDrawer.page + delta;
      if (next < 1 || next > pdfDrawer.totalPages) return;
      pdfDrawer.page = next;
      loadPdfPage(true);
    }
    function onPdfImgError() {
      pdfDrawer.loading = false;
      pdfDrawer.error = '无法加载该页 PDF 图像（原文件可能已超过 7 天清理期或页码越界）';
    }
    function _pdfNormPoint(e) {
      const el = pdfImgRef.value;
      if (!el) return null;
      const r = el.getBoundingClientRect();
      if (!r.width || !r.height) return null;
      const x = Math.max(0, Math.min(1, (e.clientX - r.left) / r.width));
      const y = Math.max(0, Math.min(1, (e.clientY - r.top) / r.height));
      return { x, y };
    }
    function onPdfOverlayDown(e) {
      if (pdfDrawer.tool === 'pan' || pdfDrawer.loading || pdfDrawer.error) return;
      const pt = _pdfNormPoint(e);
      if (!pt) return;
      e.preventDefault();
      pdfDrawer.activeDrag = {
        startX: pt.x, startY: pt.y,
        x0: pt.x, y0: pt.y, x1: pt.x, y1: pt.y,
        w_mm: 0, h_mm: 0,
      };
    }
    function onPdfOverlayMove(e) {
      if (!pdfDrawer.activeDrag) return;
      const pt = _pdfNormPoint(e);
      if (!pt) return;
      const d = pdfDrawer.activeDrag;
      d.x0 = Math.min(d.startX, pt.x);
      d.y0 = Math.min(d.startY, pt.y);
      d.x1 = Math.max(d.startX, pt.x);
      d.y1 = Math.max(d.startY, pt.y);
      const vp = pdfViewPhysSize.value;
      if (vp) {
        const sc = pdfScaleFactor.value;
        d.w_mm = Number(((d.x1 - d.x0) * vp.w * sc).toFixed(2));
        d.h_mm = Number(((d.y1 - d.y0) * vp.h * sc).toFixed(2));
      }
    }
    function onPdfOverlayUp() {
      const d = pdfDrawer.activeDrag;
      pdfDrawer.activeDrag = null;
      if (!d) return;
      const bw = d.x1 - d.x0;
      const bh = d.y1 - d.y0;
      if (bw < 0.006 || bh < 0.006) return;
      if (pdfDrawer.tool === 'zoom_crop') {
        if (!pdfDrawer.activeFileId || !pdfDrawer.pageMeta) {
          return toast('未读取到 PDF 物理尺寸元数据，暂时无法局部高清放大', 'err');
        }
        const base = pdfDrawer.cropBox || { x0: 0, y0: 0, x1: 1, y1: 1 };
        const nx0 = base.x0 + d.x0 * (base.x1 - base.x0);
        const ny0 = base.y0 + d.y0 * (base.y1 - base.y0);
        const nx1 = base.x0 + d.x1 * (base.x1 - base.x0);
        const ny1 = base.y0 + d.y1 * (base.y1 - base.y0);
        pdfDrawer.cropBox = {
          x0: nx0, y0: ny0, x1: nx1, y1: ny1,
          width_mm: Number(((nx1 - nx0) * pdfDrawer.pageMeta.width_mm).toFixed(2)),
          height_mm: Number(((ny1 - ny0) * pdfDrawer.pageMeta.height_mm).toFixed(2)),
        };
        pdfDrawer.measurements = [];
        pdfDrawer.zoom = 100;
        pdfDrawer.tool = 'measure';
        loadPdfPage(false);
        toast(`已高清放大局部区域（${pdfDrawer.cropBox.width_mm} × ${pdfDrawer.cropBox.height_mm} mm），可直接拉框测距`);
      } else if (pdfDrawer.tool === 'measure') {
        const vp = pdfViewPhysSize.value;
        if (!vp) return toast('未获取到物理尺寸，无法换算毫米', 'err');
        const sc = pdfScaleFactor.value;
        pdfDrawer.measurements.push({
          id: Date.now() + Math.random(),
          x0: d.x0, y0: d.y0, x1: d.x1, y1: d.y1,
          w_mm: Number((bw * vp.w * sc).toFixed(2)),
          h_mm: Number((bh * vp.h * sc).toFixed(2)),
        });
      }
    }
    const quickPdfDragging = ref(false);
    const quickPdfUploading = ref(false);
    async function uploadAndOpenQuickPdf(fileList) {
      const f = fileList && fileList[0];
      if (!f) return;
      if (!f.name.toLowerCase().endsWith('.pdf')) return toast('请拖入或选择 .pdf 文件进行物理测距预览', 'err');
      quickPdfUploading.value = true;
      await safe(async () => {
        const fd = new FormData();
        fd.append('files', f);
        const res = await api('/api/upload', { method: 'POST', body: fd });
        if (res && res[0]) openFilePdfPreview(res[0], 1);
      });
      quickPdfUploading.value = false;
    }
    function onQuickPdfDrop(e) { quickPdfDragging.value = false; uploadAndOpenQuickPdf(e.dataTransfer.files); }
    function onQuickPdfPick(e) { uploadAndOpenQuickPdf(e.target.files); e.target.value = ''; }

    // ---------- 模块 3：检查后“询问 AI”文档对话抽屉 ----------
    const chatDrawer = reactive({
      open: false, rec: null, messages: [], pageCount: 0, input: '', sending: false,
      streamingText: '', streamingReasoning: '', error: '',
    });
    const chatScroll = ref(null);
    const QUICK_QUESTIONS = [
      '这份说明书里样品重量和最大载重是多少？',
      '文档中提到了哪些安全警示语（WARNING/CAUTION）？',
      '推荐的紧固扭矩或轮胎气压参数是多少？',
      '维护保养与检查周期写了哪些内容？',
    ];
    async function scrollChatBottom() {
      await nextTick();
      if (chatScroll.value) chatScroll.value.scrollTop = chatScroll.value.scrollHeight;
    }
    async function openChatDrawer(rec) {
      chatDrawer.rec = rec;
      chatDrawer.open = true;
      chatDrawer.error = '';
      chatDrawer.streamingText = '';
      chatDrawer.streamingReasoning = '';
      try {
        const d = await api(`/api/history/${rec.id}/chat`);
        chatDrawer.messages = d.messages || [];
        chatDrawer.pageCount = d.page_count || 0;
        await scrollChatBottom();
      } catch (e) {
        chatDrawer.error = e.message;
      }
    }
    async function clearChat() {
      if (!chatDrawer.rec || !confirm('确定清空当前文档的对话记录吗？')) return;
      await safe(async () => {
        await api(`/api/history/${chatDrawer.rec.id}/chat`, { method: 'DELETE' });
        chatDrawer.messages = [];
        toast('对话已清空');
      });
    }
    async function sendChat(presetQ = null) {
      const q = (typeof presetQ === 'string' ? presetQ : chatDrawer.input).trim();
      if (!q || chatDrawer.sending || !chatDrawer.rec) return;
      chatDrawer.input = '';
      chatDrawer.error = '';
      chatDrawer.messages.push({ id: 'u-' + Date.now(), role: 'user', content: q, reasoning: '' });
      chatDrawer.sending = true;
      chatDrawer.streamingText = '';
      chatDrawer.streamingReasoning = '';
      await scrollChatBottom();
      try {
        await streamSSE(`/api/history/${chatDrawer.rec.id}/chat`, { question: q }, (ev, d) => {
          if (ev === 'reasoning') {
            chatDrawer.streamingReasoning += d.delta || '';
            scrollChatBottom();
          } else if (ev === 'delta') {
            chatDrawer.streamingText += d.delta || '';
            scrollChatBottom();
          } else if (ev === 'done') {
            chatDrawer.messages.push({
              id: d.id || 'a-' + Date.now(), role: 'assistant',
              content: d.content || chatDrawer.streamingText,
              reasoning: d.reasoning || chatDrawer.streamingReasoning,
            });
            chatDrawer.streamingText = '';
            chatDrawer.streamingReasoning = '';
            scrollChatBottom();
          } else if (ev === 'error') {
            chatDrawer.error = d.error || '对话请求失败';
          }
        });
      } catch (e) {
        chatDrawer.error = e.message;
      }
      chatDrawer.sending = false;
    }
    function onChatContentClick(e) {
      const btn = e.target.closest('[data-page]');
      if (!btn || !chatDrawer.rec) return;
      const p = parseInt(btn.getAttribute('data-page'), 10);
      if (p) openPdfPreview({ rec: chatDrawer.rec, page: p });
    }

    // ---------- 模块 5：双语整改通知邮件弹窗 ----------
    const emailModal = reactive({
      open: false, rec: null, items: [], includePartial: true, subject: '', plain: '', html: '', count: 0,
    });
    function rebuildEmail() {
      if (!emailModal.rec) return;
      const d = buildBilingualEmail(emailModal.rec, emailModal.items, emailModal.includePartial);
      emailModal.subject = d.subject;
      emailModal.plain = d.plain;
      emailModal.html = d.html;
      emailModal.count = d.count;
    }
    function openEmailModal({ rec, items }) {
      emailModal.rec = rec;
      emailModal.items = items || [];
      emailModal.includePartial = true;
      rebuildEmail();
      emailModal.open = true;
    }
    async function copyEmailPlain() {
      try {
        await navigator.clipboard.writeText(`Subject: ${emailModal.subject}\n\n${emailModal.plain}`);
        toast('已复制纯文本双语整改邮件');
      } catch (e) { toast('复制失败，请手动全选复制', 'err'); }
    }
    async function copyEmailHtml() {
      try {
        if (navigator.clipboard && window.ClipboardItem) {
          await navigator.clipboard.write([new ClipboardItem({
            'text/html': new Blob([emailModal.html], { type: 'text/html' }),
            'text/plain': new Blob([emailModal.plain], { type: 'text/plain' }),
          })]);
        } else {
          await navigator.clipboard.writeText(emailModal.plain);
        }
        toast('已复制富文本邮件（可直接粘贴至 Outlook）');
      } catch (e) { toast('复制失败，请改用“复制纯文本”', 'err'); }
    }

    // ---------- 模块 6：GitHub 零 Git 热更新 ----------
    const updateModal = ref(false);
    const updateState = reactive({
      current_version: '2.0.0', latest_version: '2.0.0', has_update: false,
      changelog: '', repo: 'Meacle/compliance-workbench', branch: 'main', auto_check: true,
      checked_at: '', error: '', checking: false, applying: false, restarting: false,
    });
    const updateForm = reactive({ repo: 'Meacle/compliance-workbench', branch: 'main', auto_check: true });
    async function loadUpdateStatus() {
      try {
        const d = await api('/api/update/status');
        Object.assign(updateState, d);
        updateForm.repo = d.repo;
        updateForm.branch = d.branch;
        updateForm.auto_check = !!d.auto_check;
      } catch (e) {}
    }
    async function checkUpdate(silent = false) {
      updateState.checking = true;
      try {
        const d = await api('/api/update/check', { method: 'POST' });
        Object.assign(updateState, d);
        if (!silent) {
          if (d.error) toast(d.error, 'err');
          else if (d.has_update) toast(`发现新版本 v${d.latest_version}，可点击一键热更新`);
          else toast(`当前已是最新版本 v${d.current_version}`);
        }
      } catch (e) {
        if (!silent) toast(e.message, 'err');
      }
      updateState.checking = false;
    }
    async function saveUpdateCfg() {
      await safe(async () => {
        const d = await api('/api/update/config', { method: 'PUT', body: { ...updateForm } });
        updateState.repo = d.repo;
        updateState.branch = d.branch;
        updateState.auto_check = d.auto_check;
        toast('更新源配置已保存');
      });
    }
    function pollHealthAndReload() {
      let tries = 0;
      const timer = setInterval(async () => {
        tries++;
        try {
          const r = await fetch('/api/health', { cache: 'no-store' });
          if (r.ok) {
            clearInterval(timer);
            location.reload();
          }
        } catch (e) {}
        if (tries > 40) {
          clearInterval(timer);
          updateState.restarting = false;
          toast('请手动刷新页面或重新双击 start.bat', 'err');
        }
      }, 1200);
    }
    async function applyUpdate() {
      if (!confirm(`确定从 ${updateState.repo} (${updateState.branch}) 拉取最新代码并热更新吗？\n您的 data/ 数据库、venv 环境与 update_config.json 将受到绝对保护。`)) return;
      updateState.applying = true;
      try {
        const d = await api('/api/update/apply', { method: 'POST' });
        toast(`代码已更新至 v${d.new_version}（覆盖 ${d.updated_count} 个文件）`);
        if (d.restarting) {
          updateState.restarting = true;
          setTimeout(pollHealthAndReload, 2500);
        } else {
          await loadUpdateStatus();
          toast('更新完成，请重启本地服务以生效最新后端代码');
        }
      } catch (e) {
        toast(e.message, 'err');
      }
      updateState.applying = false;
    }

    // ---------- 跨载体“参数打架”一致性稽核 ----------
    const CARRIER_ROLES = [
      { k: 'manual', label: '说明书' },
      { k: 'label', label: '铭牌/警告标签' },
      { k: 'packaging', label: '彩盒/外箱展开图' },
      { k: 'spec', label: '测试申请单/规格表' },
    ];
    const CARRIER_ROLE_MAP = Object.fromEntries(CARRIER_ROLES.map(r => [r.k, r.label]));
    const CON_STATUS = {
      CONFLICT: { label: '冲突', cls: 'bg-red-50 text-red-700 border-red-200 dark-badge-fail', dot: 'bg-red-600', row: 'row-fail' },
      PARTIAL: { label: '缺失/单方', cls: 'bg-amber-50 text-amber-800 border-amber-200 dark-badge-partial', dot: 'bg-amber-500', row: 'row-partial' },
      MATCH: { label: '一致', cls: 'bg-emerald-50 text-emerald-800 border-emerald-200 dark-badge-pass', dot: 'bg-emerald-600', row: '' },
      NA: { label: '均未提及', cls: 'bg-zinc-100 text-zinc-600 border-zinc-200 dark-badge-na', dot: 'bg-zinc-400', row: '' },
    };
    const CONSISTENCY_DIMS = [
      { key: 'model', label: '型号/货号' },
      { key: 'max_load', label: '最大载重/用户体重' },
      { key: 'electrical', label: '电气与动力参数' },
      { key: 'age_class', label: '适用年龄/身高/使用等级' },
      { key: 'standard', label: '执行标准号与年份' },
      { key: 'manufacturer', label: '制造商名称与地址' },
      { key: 'importer', label: '进口商/欧代/英代' },
      { key: 'warnings_torque', label: '关键警告数值与组装扭矩' },
    ];
    const mkCarrier = (role = 'manual') => ({
      role, file: null, range: '', manual_text: '', selectedLangs: [], uploading: false, dragging: false,
    });
    const conForm = reactive({
      order_no: '', project: '', mode: 'auto', custom_fields_text: '',
      dimensions: CONSISTENCY_DIMS.map(d => d.key),
      focusedCarrierIdx: 0,
      carriers: [mkCarrier('manual'), mkCarrier('label')],
      loading: false, error: '', result: null, filter: 'ALL',
    });
    function toggleConDim(key) {
      const idx = conForm.dimensions.indexOf(key);
      if (idx === -1) conForm.dimensions.push(key);
      else conForm.dimensions.splice(idx, 1);
    }
    function selectAllConDims() {
      conForm.dimensions = CONSISTENCY_DIMS.map(d => d.key);
    }
    function onCarrierDrop(c, idx, e) {
      c.dragging = false;
      conForm.focusedCarrierIdx = idx;
      if (e.dataTransfer?.files?.length) uploadCarrierFile(c, e.dataTransfer.files);
    }
    const conAudits = ref([]);
    const conQuery = ref('');
    const loadConAudits = () => safe(async () => {
      conAudits.value = await api('/api/consistency/audits?q=' + encodeURIComponent(conQuery.value));
    });
    const openConAudit = a => safe(async () => {
      conForm.result = await api(`/api/consistency/audits/${a.id}`);
      conForm.filter = 'ALL';
      conForm.error = '';
    });
    const delConAudit = a => confirm('确定删除这条跨载体一致性稽核记录吗？') && safe(async () => {
      await api(`/api/consistency/audits/${a.id}`, { method: 'DELETE' });
      if (conForm.result?.id === a.id) conForm.result = null;
      await loadConAudits();
      toast('已删除稽核记录');
    });
    function addCarrier() {
      if (conForm.carriers.length >= 4) return toast('最多支持同时稽核 4 份载体', 'err');
      const used = new Set(conForm.carriers.map(c => c.role));
      const next = CARRIER_ROLES.find(r => !used.has(r.k))?.k || 'packaging';
      conForm.carriers.push(mkCarrier(next));
    }
    function removeCarrier(idx) {
      if (conForm.carriers.length <= 2) return;
      conForm.carriers.splice(idx, 1);
    }
    async function uploadCarrierFile(c, fileList) {
      if (!fileList || !fileList.length) return;
      const fd = new FormData();
      fd.append('files', fileList[0]);
      c.uploading = true;
      await safe(async () => {
        const res = await api('/api/upload', { method: 'POST', body: fd });
        if (res && res[0]) {
          c.file = res[0];
          c.range = '';
          c.selectedLangs = [];
        }
      });
      c.uploading = false;
    }
    function onCarrierPick(c, e) { uploadCarrierFile(c, e.target.files); e.target.value = ''; }
    function toggleCarrierLang(c, langCode) {
      if (!c.file) return;
      if (!Array.isArray(c.selectedLangs)) c.selectedLangs = [];
      const idx = c.selectedLangs.indexOf(langCode);
      if (idx === -1) c.selectedLangs.push(langCode);
      else c.selectedLangs.splice(idx, 1);
      if (!c.selectedLangs.length) { c.range = ''; return; }
      const pages = [];
      for (const l of (c.file.languages || [])) {
        if (c.selectedLangs.includes(l.lang)) pages.push(...(l.pages || []));
      }
      c.range = formatPageRangesJS(pages);
    }
    const conHasUnbackedImage = computed(() => conForm.carriers.some(
      c => c.file && c.file.type === 'image' && !(c.manual_text || '').trim()
    ));
    const conRows = computed(() => conForm.result?.result?.rows || []);
    const conCounts = computed(() => {
      const rs = conRows.value;
      return {
        total: rs.length,
        conflict: rs.filter(r => r.status === 'CONFLICT').length,
        partial: rs.filter(r => r.status === 'PARTIAL').length,
        match: rs.filter(r => r.status === 'MATCH').length,
        na: rs.filter(r => r.status === 'NA').length,
      };
    });
    const conFilteredRows = computed(() => {
      if (conForm.filter === 'ALL') return conRows.value;
      return conRows.value.filter(r => r.status === conForm.filter);
    });
    async function runConsistencyAudit() {
      if (!activeCfg.value || !activeCfg.value.model) return toast('请先在【API 设置】中添加并启用 API 配置并选择模型', 'err');
      if (conForm.carriers.length < 2) return toast('请至少提供 2 份载体进行跨载体比对', 'err');
      if ((isDeepSeekTextOnly.value || conForm.mode === 'text') && conHasUnbackedImage.value) {
        conForm.error = '当前为纯文本模型，无法直接识图（如铭牌/彩盒照片）；请切换支持视觉的模型，或先在对应载体文本框粘贴铭牌文字后再比对。';
        return toast(conForm.error, 'err');
      }
      for (let i = 0; i < conForm.carriers.length; i++) {
        const c = conForm.carriers[i];
        if (!c.file && !(c.manual_text || '').trim()) {
          return toast(`第 ${i + 1} 份载体（${CARRIER_ROLE_MAP[c.role]}）请上传文件或填写人工核对文字`, 'err');
        }
        if (c.file && c.file.type === 'pdf' && rangeInfo({ ...c.file, range: c.range })?.error) {
          return toast(`“${c.file.name}”页码范围有误：${rangeInfo({ ...c.file, range: c.range }).error}`, 'err');
        }
      }
      conForm.loading = true;
      conForm.error = '';
      try {
        const customFields = (conForm.custom_fields_text || '')
          .split(/[\n,，;；]+/)
          .map(s => s.trim())
          .filter(Boolean);
        if (!conForm.dimensions.length && !customFields.length) {
          conForm.loading = false;
          return toast('请至少勾选一个默认比对维度或填写自定义维度', 'err');
        }
        const d = await api('/api/consistency/audit', {
          method: 'POST',
          body: {
            order_no: conForm.order_no.trim(),
            project: conForm.project.trim(),
            mode: conForm.mode,
            dimensions: [...conForm.dimensions],
            custom_fields: customFields,
            carriers: conForm.carriers.map(c => ({
              role: c.role,
              file_id: c.file ? c.file.id : '',
              range: c.range || '',
              manual_text: (c.manual_text || '').trim(),
            })),
          },
        });
        conForm.result = d;
        conForm.filter = 'ALL';
        await loadConAudits();
        if (d.order_no) await loadOrders();
        toast(d.conflict_count ? `稽核完成：发现 ${d.conflict_count} 项参数冲突` : '稽核完成：未发现参数冲突');
      } catch (e) {
        conForm.error = e.message;
        toast(e.message, 'err');
      }
      conForm.loading = false;
    }
    async function copyConMarkdown() {
      const a = conForm.result;
      const rows = a?.result?.rows || [];
      if (!rows.length) return toast('暂无可复制的对照表', 'err');
      const lines = [
        `### 跨载体参数一致性稽核（单号：${a.order_no || '-'} | 样品：${a.project || '-'}）`,
        '',
        '| 比对维度 | 状态 | 各载体抽取参数 | 比对分析 |',
        '|---|---|---|---|',
      ];
      for (const r of rows) {
        const stLbl = (CON_STATUS[r.status]?.label) || r.status;
        const vals = (r.values || [])
          .map(v => `${CARRIER_ROLE_MAP[v.role] || v.role}: ${v.value || '未提及'}${v.location ? ` [${v.location}]` : ''}`)
          .join('<br>');
        const dim = (r.dimension || '').replace(/\|/g, '/');
        const ana = (r.analysis || '').replace(/\|/g, '/').replace(/\n/g, ' ');
        lines.push(`| ${dim} | ${stLbl} | ${vals.replace(/\|/g, '/')} | ${ana} |`);
      }
      try {
        await navigator.clipboard.writeText(lines.join('\n'));
        toast('已复制 Markdown 对照表');
      } catch (e) {
        toast('复制失败，请手动复制', 'err');
      }
    }

    // ---------- 实验室尺度“人工纠偏 Few-Shot 记忆库” ----------
    const fbRules = ref([]);
    const fbQuery = ref('');
    const fbStdFilter = ref('');
    const fbCatFilter = ref('');
    const fbModal = ref(null);
    const loadFbRules = () => safe(async () => {
      const p = new URLSearchParams();
      if (fbQuery.value.trim()) p.set('q', fbQuery.value.trim());
      if (fbStdFilter.value.trim()) p.set('standard_name', fbStdFilter.value.trim());
      if (fbCatFilter.value) p.set('category', fbCatFilter.value);
      fbRules.value = await api('/api/feedback-rules' + (p.toString() ? '?' + p.toString() : ''));
    });
    function openFbModal(r = null) {
      fbModal.value = r ? { ...r } : {
        id: null, standard_name: '*', category: 'all', clause_pattern: '',
        ai_misjudgment: '', lab_rule: '', expected_tendency: 'GUIDANCE', enabled: true,
      };
    }
    function openSaveRuleFromResult({ rec, item, manualStatus }) {
      const st = manualStatus || item.manual_status || item.status;
      fbModal.value = {
        id: null,
        standard_name: rec.standard_name || '*',
        category: rec.category || 'manual',
        clause_pattern: item.clause || '',
        ai_misjudgment: item.status !== st ? `AI 原判 ${item.status}（${(item.gap_analysis || '').slice(0, 60)}）` : '',
        lab_rule: item.gap_analysis && item.status !== st
          ? `经人工复核改判为 ${st}：请结合实验室尺度核实（原说明：${item.gap_analysis.slice(0, 80)}）`
          : '',
        expected_tendency: ['PASS', 'FAIL', 'PARTIAL', 'NA'].includes(st) ? st : 'GUIDANCE',
        enabled: true,
      };
    }
    const saveFbRule = () => safe(async () => {
      const f = fbModal.value;
      if (!f || !f.lab_rule.trim()) return toast('请填写实验室判标尺度与理由', 'err');
      const body = {
        standard_name: f.standard_name || '*',
        category: f.category || 'all',
        clause_pattern: f.clause_pattern || '',
        ai_misjudgment: f.ai_misjudgment || '',
        lab_rule: f.lab_rule.trim(),
        expected_tendency: f.expected_tendency || 'GUIDANCE',
        enabled: !!f.enabled,
      };
      if (f.id) {
        await api(`/api/feedback-rules/${f.id}`, { method: 'PUT', body });
        toast('判标先例已更新');
      } else {
        await api('/api/feedback-rules', { method: 'POST', body });
        toast('已存入实验室判标先例库，后续同类标准核查将自动参考');
      }
      fbModal.value = null;
      await loadFbRules();
    });
    const toggleFbRule = r => safe(async () => {
      const updated = await api(`/api/feedback-rules/${r.id}/toggle`, { method: 'PATCH' });
      r.enabled = updated.enabled;
      toast(updated.enabled ? '已启用该先例' : '已暂停该先例');
    });
    const delFbRule = r => confirm('确定删除这条实验室判标先例吗？') && safe(async () => {
      await api(`/api/feedback-rules/${r.id}`, { method: 'DELETE' });
      await loadFbRules();
      toast('已删除判标先例');
    });
    const fbDragging = ref(false);
    async function _importFbRulesFile(file) {
      if (!file) return;
      await safe(async () => {
        const txt = await file.text();
        const parsed = JSON.parse(txt);
        const rules = Array.isArray(parsed) ? parsed : (parsed.rules || []);
        const d = await api('/api/feedback-rules/import', { method: 'POST', body: { rules } });
        await loadFbRules();
        toast(`导入完成：新增 ${d.added} 条，跳过重复/无效 ${d.skipped} 条`);
      });
    }
    async function importFbRulesJson(e) {
      const file = e.target.files?.[0];
      e.target.value = '';
      await _importFbRulesFile(file);
    }
    function onFbJsonDrop(e) {
      fbDragging.value = false;
      const file = e.dataTransfer?.files?.[0];
      if (!file) return;
      _importFbRulesFile(file);
    }

    // ---------- 一键导入 8001 标准库快照 ----------
    const imp8001 = reactive({
      open: false, uploading: false, committing: false, error: '', sourceFormat: '', dragging: false,
      documents: [], activeDocKey: '', clauseQuery: '', selectedKeys: [],
      includeNotes: true, category: 'manual', code: '', note: '', mode: 'new',
    });
    function openImp8001() {
      imp8001.open = true;
      imp8001.error = '';
      imp8001.dragging = false;
      imp8001.category = stdTab.value || 'manual';
      imp8001.documents = [];
      imp8001.activeDocKey = '';
      imp8001.clauseQuery = '';
      imp8001.selectedKeys = [];
      imp8001.code = '';
      imp8001.note = '';
      imp8001.mode = 'new';
      imp8001.includeNotes = true;
    }
    const imp8001Doc = computed(() => imp8001.documents.find(d => d.doc_key === imp8001.activeDocKey) || null);
    const imp8001FilteredClauses = computed(() => {
      const doc = imp8001Doc.value;
      if (!doc) return [];
      const q = imp8001.clauseQuery.trim().toLowerCase();
      if (!q) return doc.clauses || [];
      return (doc.clauses || []).filter(c =>
        (c.clause_no || '').toLowerCase().includes(q)
        || (c.title || '').toLowerCase().includes(q)
        || (c.content || '').toLowerCase().includes(q)
      );
    });
    function selectImp8001Doc(docKey) {
      imp8001.activeDocKey = docKey;
      const doc = imp8001.documents.find(d => d.doc_key === docKey);
      if (!doc) return;
      imp8001.code = doc.display_name || doc.standard_code;
      imp8001.selectedKeys = (doc.clauses || []).filter(c => c.auto_selected).map(c => c.clause_key);
      imp8001.clauseQuery = '';
    }
    async function _uploadImp8001File(file) {
      if (!file) return;
      imp8001.uploading = true;
      imp8001.error = '';
      try {
        const fd = new FormData();
        fd.append('file', file);
        const d = await api('/api/standards/import-8001/preview', { method: 'POST', body: fd });
        imp8001.sourceFormat = d.source_format || '';
        imp8001.documents = d.documents || [];
        const defDoc = imp8001.documents.find(x => x.is_default) || imp8001.documents[0];
        if (defDoc) selectImp8001Doc(defDoc.doc_key);
        toast(`快照解析成功：共 ${imp8001.documents.length} 份标准文档`);
      } catch (err) {
        imp8001.error = err.message;
        toast(err.message, 'err');
      }
      imp8001.uploading = false;
    }
    async function onImp8001FilePick(e) {
      const file = e.target.files?.[0];
      e.target.value = '';
      await _uploadImp8001File(file);
    }
    function onImp8001Drop(e) {
      imp8001.dragging = false;
      const file = e.dataTransfer?.files?.[0];
      if (!file) return;
      _uploadImp8001File(file);
    }
    function imp8001SelectAll() {
      imp8001.selectedKeys = (imp8001Doc.value?.clauses || []).map(c => c.clause_key);
    }
    function imp8001SelectAuto() {
      imp8001.selectedKeys = (imp8001Doc.value?.clauses || []).filter(c => c.auto_selected).map(c => c.clause_key);
    }
    function imp8001ClearSel() { imp8001.selectedKeys = []; }
    function toggleImp8001Clause(key) {
      const idx = imp8001.selectedKeys.indexOf(key);
      if (idx === -1) imp8001.selectedKeys.push(key);
      else imp8001.selectedKeys.splice(idx, 1);
    }
    async function commitImp8001() {
      const doc = imp8001Doc.value;
      if (!doc) return toast('请先上传并选择一份标准文档', 'err');
      const chosen = (doc.clauses || []).filter(c => imp8001.selectedKeys.includes(c.clause_key));
      if (!chosen.length) return toast('请至少勾选一条要导入的条款', 'err');
      if (!imp8001.code.trim()) return toast('请输入目标标准名称/编号', 'err');
      imp8001.committing = true;
      imp8001.error = '';
      try {
        const res = await api('/api/standards/import-8001/commit', {
          method: 'POST',
          body: {
            category: imp8001.category,
            code: imp8001.code.trim(),
            note: imp8001.note.trim(),
            mode: imp8001.mode,
            include_notes: !!imp8001.includeNotes,
            clauses: chosen.map(c => ({
              clause_no: c.clause_no, title: c.title, content: c.content, notes: c.notes || [],
            })),
          },
        });
        await loadStandards();
        stdTab.value = imp8001.category;
        imp8001.open = false;
        toast(`已${res.mode_used === 'overwrite' ? '更新覆盖' : '新建'}标准“${res.code}”（共 ${res.clause_count} 条）`);
      } catch (err) {
        imp8001.error = err.message;
        toast(err.message, 'err');
      }
      imp8001.committing = false;
    }

    // ---------- 提示词 ----------
    const promptTab = ref('manual');
    const promptData = reactive({ manual: null, label: null, consistency: null });
    const loadPrompt = cat => safe(async () => { promptData[cat] = await api(`/api/prompts/${cat}`); });
    const savePrompt = () => safe(async () => {
      const cat = promptTab.value;
      promptData[cat] = await api(`/api/prompts/${cat}`, { method: 'PUT', body: { content: promptData[cat].content } });
      toast('提示词已保存');
    });
    const resetPrompt = () => confirm('确定恢复为系统默认提示词吗？当前修改将丢失。') && safe(async () => {
      const cat = promptTab.value;
      promptData[cat] = await api(`/api/prompts/${cat}/reset`, { method: 'POST' });
      toast('已恢复默认提示词');
    });

    // ---------- 历史 ----------
    const history = ref([]), histQuery = ref(''), histDetail = ref(null);
    const loadHistory = () => safe(async () => { history.value = await api('/api/history?q=' + encodeURIComponent(histQuery.value)); });
    const openHist = h => safe(async () => { histDetail.value = await api(`/api/history/${h.id}`); });
    const delHist = h => confirm('确定删除这条历史记录吗？') && safe(async () => {
      await api(`/api/history/${h.id}`, { method: 'DELETE' });
      if (histDetail.value?.id === h.id) histDetail.value = null;
      await loadHistory();
    });
    watch(view, v => {
      if (v === 'history') { histDetail.value = null; loadHistory(); }
      if (v === 'orders') { loadOrders(); }
      if (v === 'consistency') { loadConAudits(); }
      if (v === 'feedback') { loadFbRules(); }
    });

    function onGlobalPaste(e) {
      const items = e.clipboardData?.items;
      if (!items || !items.length) return;
      const imgFiles = [];
      for (const it of items) {
        if (it.kind === 'file' && it.type && it.type.startsWith('image/')) {
          const f = it.getAsFile();
          if (f) {
            const ext = (it.type.split('/')[1] || 'png').replace(/[^a-z0-9]/gi, '') || 'png';
            const named = f.name && f.name !== 'image.png' ? f : new File([f], `paste_${Date.now()}_${imgFiles.length + 1}.${ext}`, { type: f.type });
            imgFiles.push(named);
          }
        }
      }
      if (!imgFiles.length) return;
      if (view.value === 'label') {
        e.preventDefault();
        uploadTo(wb.label, imgFiles);
        toast(`已通过 Ctrl+V 粘贴上传 ${imgFiles.length} 张图片到标签检查`);
      } else if (view.value === 'consistency') {
        const idx = Math.max(0, Math.min(conForm.focusedCarrierIdx || 0, conForm.carriers.length - 1));
        const carrier = conForm.carriers[idx];
        if (carrier) {
          e.preventDefault();
          uploadCarrierFile(carrier, imgFiles);
          toast(`已通过 Ctrl+V 粘贴上传图片到载体 #${idx + 1}（${CARRIER_ROLE_MAP[carrier.role] || carrier.role}）`);
        }
      }
    }

    onMounted(async () => {
      // 全局防误拖跳页
      window.addEventListener('dragover', e => e.preventDefault());
      window.addEventListener('drop', e => e.preventDefault());
      // Ctrl+V 粘贴图片快捷上传
      window.addEventListener('paste', onGlobalPaste);

      loadConfigs(); loadStandards(); loadOrders(); loadConAudits(); loadFbRules();
      loadPrompt('manual'); loadPrompt('label'); loadPrompt('consistency');
      await loadUpdateStatus();
      if (updateState.auto_check) {
        setTimeout(() => checkUpdate(true), 2000);
      }
    });

    return {
      NAV, CAT, launched, view, viewTitle, dark, toggleTheme, enterWorkbench, enterOrder, onSpotMove, toasts, toast, dismissToast,
      configs, activeCfg, isDeepSeekTextOnly, activate, modelOpen, modelQuery, filteredModels, selectModel, openModel, refreshing, refreshModels,
      testResults, testCfg, cfgForm, editCfg, applyDeepSeekPreset, saveCfg, delCfg,
      standards, stdTab, stdQuery, stdList, stdForm, editStd, saveStd, copyStd, delStd,
      imp8001, imp8001Doc, imp8001FilteredClauses, openImp8001, onImp8001FilePick, onImp8001Drop, selectImp8001Doc,
      imp8001SelectAll, imp8001SelectAuto, imp8001ClearSel, toggleImp8001Clause, commitImp8001,
      wb, cw, detectProductProfile, stdOptions, addStandardRow, removeStandardRow, matchedOrder, onOrderInput, onDrop, onPick, rangeInfo, toggleFileLang, imageCount, hasImageOnlyFiles,
      fileIcon, fileDesc, fmtSize, runCheck, abortJob, retryFailedBatches, fmtTime,
      orders, orderQuery, orderDetail, orderTab, activeRoundId, orderRounds, activeRound, baseRound, basePendingIssues, orderEdit, rc,
      onUnlockClause, removeUnlockClause,
      comboSel, comboPreviewOpen, comboStdBox, orderCombinedInfo, orderCombinedStd, orderCombinedExportUrl, copyOrderCombinedHtml,
      loadOrders, openOrder, saveOrderMeta, delOrder, goInitialCheck, onRcDrop, onRcPick, runRecheck, onOrderRoundUpdated,
      orderCatBadge, orderConsistencyBadge, goNewConsistencyAudit, openOrderConAudit, orderExpandedConId, toggleOrderConExpand,
      CARRIER_ROLES, CARRIER_ROLE_MAP, CON_STATUS, CONSISTENCY_DIMS, conForm, conAudits, conQuery, conHasUnbackedImage, conRows, conCounts, conFilteredRows,
      toggleConDim, selectAllConDims, onCarrierDrop,
      loadConAudits, openConAudit, delConAudit, addCarrier, removeCarrier, onCarrierPick, toggleCarrierLang, runConsistencyAudit, copyConMarkdown,
      fbRules, fbQuery, fbStdFilter, fbCatFilter, fbModal, fbDragging, loadFbRules, openFbModal, openSaveRuleFromResult, saveFbRule, toggleFbRule, delFbRule, importFbRulesJson, onFbJsonDrop,
      pdfDrawer, pdfImgRef, pdfScaleFactor, pdfViewPhysSize, setPdfScale, recalcPdfMeasurements, clearPdfMeasurements,
      openPdfPreview, openFilePdfPreview, switchPdfFile, stepPdfPage, resetPdfCrop, onPdfImgError,
      onPdfOverlayDown, onPdfOverlayMove, onPdfOverlayUp,
      quickPdfDragging, quickPdfUploading, onQuickPdfDrop, onQuickPdfPick,
      chatDrawer, chatScroll, QUICK_QUESTIONS, openChatDrawer, clearChat, sendChat, onChatContentClick, renderChatMarkdown,
      emailModal, openEmailModal, rebuildEmail, copyEmailPlain, copyEmailHtml,
      updateModal, updateState, updateForm, checkUpdate, saveUpdateCfg, applyUpdate,
      promptTab, promptData, savePrompt, resetPrompt,
      history, histQuery, histDetail, loadHistory, openHist, delHist,
    };
  },
});
app.component('UiIcon', UiIcon);
app.mount('#app');
