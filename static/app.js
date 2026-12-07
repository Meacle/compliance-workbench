const { createApp, reactive, ref, computed, watch, onMounted, h } = Vue;

const ICONS = {
  'file-text': '<path d="M14.5 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V7.5L14.5 2z"/><polyline points="14 2 14 8 20 8"/><line x1="8" y1="13" x2="16" y2="13"/><line x1="8" y1="17" x2="13" y2="17"/>',
  'tag': '<path d="M12.586 2.586A2 2 0 0 0 11.172 2H4a2 2 0 0 0-2 2v7.172a2 2 0 0 0 .586 1.414l8.704 8.704a2.426 2.426 0 0 0 3.42 0l6.58-6.58a2.426 2.426 0 0 0 0-3.42z"/><circle cx="7.5" cy="7.5" r=".5" fill="currentColor"/>',
  'clipboard': '<rect x="8" y="2" width="8" height="4" rx="1"/><path d="M16 4h2a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2h2"/><path d="M9 12h6"/><path d="M9 16h4"/>',
  'book': '<path d="M4 19.5v-15A2.5 2.5 0 0 1 6.5 2H20v20H6.5a2.5 2.5 0 0 1 0-5H20"/>',
  'sliders': '<line x1="4" y1="6" x2="20" y2="6"/><line x1="4" y1="12" x2="20" y2="12"/><line x1="4" y1="18" x2="20" y2="18"/><circle cx="9" cy="6" r="2" fill="#fff"/><circle cx="15" cy="12" r="2" fill="#fff"/><circle cx="10" cy="18" r="2" fill="#fff"/>',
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
  'rotate-ccw': '<path d="M3 12a9 9 0 1 0 3-6.7L3 8"/><path d="M3 3v5h5"/>',
  'activity': '<polyline points="22 12 18 12 15 21 9 3 6 12 2 12"/>',
};

const UiIcon = {
  props: { name: String, cls: { type: String, default: 'w-4 h-4' } },
  render() {
    return h('svg', {
      class: `${this.cls} shrink-0`,
      viewBox: '0 0 24 24',
      fill: 'none',
      stroke: 'currentColor',
      'stroke-width': 1.75,
      'stroke-linecap': 'round',
      'stroke-linejoin': 'round',
      innerHTML: ICONS[this.name] || '',
    });
  },
};

const STATUS = {
  PASS: { label: '已包含', mlabel: '符合', cls: 'bg-emerald-50 text-emerald-800 border-emerald-200', dot: 'bg-emerald-600', row: '' },
  PARTIAL: { label: '部分包含', mlabel: '不完整', cls: 'bg-amber-50 text-amber-800 border-amber-200', dot: 'bg-amber-500', row: 'bg-amber-50/40' },
  FAIL: { label: '未包含', mlabel: '不符合', cls: 'bg-red-50 text-red-700 border-red-200', dot: 'bg-red-600', row: 'bg-red-50/50' },
  NA: { label: '待确认', mlabel: '不适用', cls: 'bg-zinc-100 text-zinc-600 border-zinc-200', dot: 'bg-zinc-400', row: '' },
};
const MANUAL_OPTS = [
  { k: 'PASS', label: '符合' },
  { k: 'FAIL', label: '不符合' },
  { k: 'PARTIAL', label: '不完整' },
  { k: 'NA', label: '不适用' },
];
const RECTIFY_STATUS = {
  FIXED: { label: '已按要求整改', cls: 'bg-emerald-50 text-emerald-800 border-emerald-200', dot: 'bg-emerald-600', row: '' },
  PARTIALLY_FIXED: { label: '部分整改', cls: 'bg-amber-50 text-amber-800 border-amber-200', dot: 'bg-amber-500', row: 'bg-amber-50/40' },
  NOT_FIXED: { label: '未整改', cls: 'bg-red-50 text-red-700 border-red-200', dot: 'bg-red-600', row: 'bg-red-50/50' },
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

// 与后端 parsers.parse_page_range 规则一致，仅用于前端即时提示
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

const ResultView = {
  template: '#tpl-result',
  props: ['rec', 'inOrder'],
  emits: ['notify', 'updated', 'openOrder'],
  setup(props, { emit }) {
    const filter = ref('ALL');
    const manualStatuses = ref([]);
    const reviewed = ref(false);
    const dirty = ref(false);
    const saving = ref(false);
    function syncFromRec() {
      const arr = props.rec?.result?.items || [];
      manualStatuses.value = arr.map(x => x.manual_status || x.status);
      reviewed.value = !!props.rec?.result?.reviewed;
      dirty.value = false;
      filter.value = 'ALL';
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
    const recheck = computed(() => props.rec?.result?.recheck || null);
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
    const s = computed(() => {
      const arr = items.value;
      const cnt = k => arr.filter(x => x._st === k).length;
      return {
        total: arr.length, pass: cnt('PASS'), partial: cnt('PARTIAL'), fail: cnt('FAIL'), na: cnt('NA'),
        overall_comment: props.rec?.result?.summary?.overall_comment || '',
      };
    });
    // shortcut: 模型输出未做 HTML 消毒，仅限本机使用；如需对外部署请引入 DOMPurify
    const md = computed(() => window.marked ? marked.parse(props.rec?.raw || '')
      : '<pre>' + (props.rec?.raw || '').replace(/</g, '&lt;') + '</pre>');
    const cards = computed(() => [
      { k: 'ALL', label: '总条款', v: s.value.total, numCls: 'text-zinc-900', bar: 'bg-zinc-900' },
      { k: 'PASS', label: '符合', v: s.value.pass, numCls: s.value.pass ? 'text-emerald-700' : 'text-zinc-400', bar: 'bg-emerald-600' },
      { k: 'PARTIAL', label: '不完整', v: s.value.partial, numCls: s.value.partial ? 'text-amber-700' : 'text-zinc-400', bar: 'bg-amber-500' },
      { k: 'FAIL', label: '不符合', v: s.value.fail, numCls: s.value.fail ? 'text-red-700' : 'text-zinc-400', bar: 'bg-red-600' },
      { k: 'NA', label: '不适用', v: s.value.na, numCls: s.value.na ? 'text-zinc-600' : 'text-zinc-400', bar: 'bg-zinc-400' },
    ]);
    const filters = [
      { k: 'ALL', label: '全部' }, { k: 'ISSUE', label: '不符合与不完整' }, { k: 'FAIL', label: '不符合' },
      { k: 'PARTIAL', label: '不完整' }, { k: 'PASS', label: '符合' }, { k: 'NA', label: '不适用' },
    ];
    return {
      filter, items, shown, issues, langIssues, recheck, rectCounts, stdBox, stdHtml, copyStdHtml, s, md, cards, filters,
      STATUS, MANUAL_OPTS, RECTIFY_STATUS, manualStatuses, onManualChange, reviewed, dirty, saving, reportReady, changedCount, confirmReview,
    };
  },
};

const app = createApp({
  components: { ResultView },
  setup() {
    const NAV = [
      { k: 'manual', icon: 'file-text', label: '说明书检查', group: 'work' },
      { k: 'label', icon: 'tag', label: '标签检查', group: 'work' },
      { k: 'orders', icon: 'clipboard', label: '单号管理', group: 'work' },
      { k: 'standards', icon: 'book', label: '标准库', group: 'sys' },
      { k: 'prompts', icon: 'sliders', label: '提示词', group: 'sys' },
      { k: 'settings', icon: 'settings', label: 'API 配置', group: 'sys' },
      { k: 'history', icon: 'clock', label: '历史记录', group: 'sys' },
    ];
    const CAT = { manual: '说明书', label: '标签' };
    const launched = ref(false);
    const view = ref('manual');
    const viewTitle = computed(() => NAV.find(n => n.k === view.value).label);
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

    // ---------- API 配置 ----------
    const configs = ref([]);
    const activeCfg = computed(() => configs.value.find(c => c.is_active));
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
      cfgForm.value = c ? { id: c.id, name: c.name, base_url: c.base_url, api_key: '', masked: c.api_key_masked }
        : { name: '', base_url: 'https://api.openai.com/v1', api_key: '' };
    }
    const saveCfg = () => safe(async () => {
      const f = cfgForm.value;
      if (!f.name.trim() || !f.base_url.trim()) return toast('配置名称和 Base URL 不能为空', 'err');
      await api(f.id ? `/api/configs/${f.id}` : '/api/configs',
        { method: f.id ? 'PUT' : 'POST', body: { name: f.name, base_url: f.base_url, api_key: f.api_key } });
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

    // ---------- 工作台（说明书 / 标签 各自独立） ----------
    const mk = () => ({ files: [], order_no: '', project: '', standard_ids: [], mode: 'vision', spellcheck: false, loading: false, uploading: false, error: '', result: null, elapsed: 0, dragging: false });
    const wb = reactive({ manual: mk(), label: mk() });
    const cw = computed(() => wb[view.value]);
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
      if (!opts.length) return toast('当前类别下暂无标准，请先点击“快速录入新标准”', 'err');
      const next = opts.find(s => !w.standard_ids.includes(s.id));
      if (!next) return toast('当前类别下的已有标准已全部添加，可点击“快速录入新标准”新增', 'err');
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
    async function uploadTo(target, fileList) {
      if (!fileList || !fileList.length) return;
      const fd = new FormData();
      for (const f of fileList) fd.append('files', f);
      target.uploading = true;
      await safe(async () => {
        const res = await api('/api/upload', { method: 'POST', body: fd });
        res.forEach(r => target.files.push({ ...r, range: '' }));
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
    const fileIcon = t => ({ pdf: 'file-text', docx: 'file-text', xlsx: 'table', image: 'image' }[t] || 'file-text');
    function fileDesc(f) {
      if (f.type === 'pdf') return `PDF · 共 ${f.pages} 页`;
      if (f.type === 'image') return '图片';
      return `${f.type === 'docx' ? 'Word' : 'Excel'} · 内嵌图片 ${f.images} 张`;
    }
    const fmtSize = b => b > 1048576 ? (b / 1048576).toFixed(1) + ' MB' : Math.ceil(b / 1024) + ' KB';
    async function runCheck() {
      const w = cw.value, cat = view.value;
      if (!activeCfg.value) return toast('请先在【API 设置】中添加并启用 API 配置', 'err');
      if (!activeCfg.value.model) return toast('请先在页面顶部选择模型', 'err');
      if (!w.order_no.trim()) return toast('请先输入单号（例如：CZHL2611019425SP）', 'err');
      if (!w.files.length) return toast('请先上传待核查文件', 'err');
      const sids = Array.from(new Set(w.standard_ids.filter(Boolean)));
      if (!sids.length) return toast('请至少选择一个核查依据标准', 'err');
      const bad = w.files.find(f => rangeInfo(f)?.error);
      if (bad) return toast(`“${bad.name}”页码范围有误：${rangeInfo(bad).error}`, 'err');
      w.loading = true; w.error = ''; w.result = null; w.elapsed = 0;
      const timer = setInterval(() => w.elapsed++, 1000);
      try {
        w.result = await api('/api/check', {
          method: 'POST',
          body: { category: cat, standard_ids: sids, order_no: w.order_no.trim(), project: w.project, mode: w.mode, spellcheck: !!w.spellcheck, files: w.files.map(f => ({ id: f.id, range: f.range || '' })) },
        });
        await loadOrders();
        toast(`核查完成，已归入单号 ${w.result.order_no}`);
      } catch (e) { w.error = e.message; }
      clearInterval(timer);
      w.loading = false;
    }
    const fmtTime = s => `${Math.floor(s / 60)} 分 ${s % 60} 秒`;

    // ---------- 单号管理与整改复查 ----------
    const orders = ref([]), orderQuery = ref(''), orderDetail = ref(null);
    const orderTab = ref('manual'), activeRoundId = ref(null);
    const orderEdit = reactive({ project: '', note: '' });
    const comboSel = reactive({ manual_id: null, label_id: null });
    const comboPreviewOpen = ref(false);
    const comboStdBox = ref(null);
    const rc = reactive({ parent_id: null, files: [], mode: 'vision', spellcheck: false, uploading: false, loading: false, error: '', elapsed: 0, dragging: false });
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
      rc.files = []; rc.error = '';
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
      const bad = rc.files.find(f => rangeInfo(f)?.error);
      if (bad) return toast(`“${bad.name}”页码范围有误：${rangeInfo(bad).error}`, 'err');
      rc.loading = true; rc.error = ''; rc.elapsed = 0;
      const timer = setInterval(() => rc.elapsed++, 1000);
      try {
        const res = await api('/api/check', {
          method: 'POST',
          body: {
            category: orderTab.value,
            standard_ids: base.standard_ids && base.standard_ids.length ? base.standard_ids : [base.standard_id],
            order_no: orderDetail.value.order_no,
            project: orderDetail.value.project || base.project || '',
            mode: rc.mode,
            spellcheck: !!rc.spellcheck,
            parent_id: base.id,
            files: rc.files.map(f => ({ id: f.id, range: f.range || '' })),
          },
        });
        rc.files = [];
        await openOrder(orderDetail.value.order_no, orderTab.value);
        activeRoundId.value = res.id;
        await loadOrders();
        toast(`第 ${res.round} 轮整改复查完成`);
      } catch (e) { rc.error = e.message; }
      clearInterval(timer);
      rc.loading = false;
    }
    function onOrderRoundUpdated(updated) {
      const list = orderDetail.value?.[orderTab.value];
      if (!list) return;
      const idx = list.findIndex(r => r.id === updated.id);
      if (idx !== -1) list[idx] = updated;
      loadOrders();
    }
    function orderCatBadge(latest) {
      if (!latest) return { text: '未核查', cls: 'bg-zinc-100 text-zinc-500 border-zinc-200', dot: 'bg-zinc-400' };
      const r = `第 ${latest.round || 1} 轮`;
      if (latest.unstructured) return { text: `${r} · 非结构化`, cls: 'bg-amber-50 text-amber-800 border-amber-200', dot: 'bg-amber-500' };
      if (!latest.fail_count && !latest.partial_count) return { text: `${r} · 全部符合`, cls: 'bg-emerald-50 text-emerald-800 border-emerald-200', dot: 'bg-emerald-600' };
      const parts = [];
      if (latest.fail_count) parts.push(`不符合 ${latest.fail_count}`);
      if (latest.partial_count) parts.push(`不完整 ${latest.partial_count}`);
      return {
        text: `${r} · ${parts.join(' / ')}`,
        cls: latest.fail_count ? 'bg-red-50 text-red-700 border-red-200' : 'bg-amber-50 text-amber-800 border-amber-200',
        dot: latest.fail_count ? 'bg-red-600' : 'bg-amber-500',
      };
    }

    // ---------- 提示词 ----------
    const promptTab = ref('manual');
    const promptData = reactive({ manual: null, label: null });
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
    });

    onMounted(() => { loadConfigs(); loadStandards(); loadOrders(); loadPrompt('manual'); loadPrompt('label'); });

    return {
      NAV, CAT, launched, view, viewTitle, enterWorkbench, enterOrder, onSpotMove, toasts, toast, dismissToast,
      configs, activeCfg, activate, modelOpen, modelQuery, filteredModels, selectModel, openModel, refreshing, refreshModels,
      testResults, testCfg, cfgForm, editCfg, saveCfg, delCfg,
      standards, stdTab, stdQuery, stdList, stdForm, editStd, saveStd, copyStd, delStd,
      wb, cw, stdOptions, addStandardRow, removeStandardRow, matchedOrder, onOrderInput, onDrop, onPick, rangeInfo, imageCount, fileIcon, fileDesc, fmtSize, runCheck, fmtTime,
      orders, orderQuery, orderDetail, orderTab, activeRoundId, orderRounds, activeRound, baseRound, basePendingIssues, orderEdit, rc,
      comboSel, comboPreviewOpen, comboStdBox, orderCombinedInfo, orderCombinedStd, orderCombinedExportUrl, copyOrderCombinedHtml,
      loadOrders, openOrder, saveOrderMeta, delOrder, goInitialCheck, onRcDrop, onRcPick, runRecheck, onOrderRoundUpdated, orderCatBadge,
      promptTab, promptData, savePrompt, resetPrompt,
      history, histQuery, histDetail, loadHistory, openHist, delHist,
    };
  },
});
app.component('UiIcon', UiIcon);
app.mount('#app');
