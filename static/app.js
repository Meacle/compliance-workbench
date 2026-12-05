const { createApp, reactive, ref, computed, watch, onMounted } = Vue;

const STATUS = {
  PASS: { label: '✅ 已包含', mlabel: '✅ 符合', cls: 'bg-green-100 text-green-800', row: '' },
  PARTIAL: { label: '⚠️ 部分包含/存疑', mlabel: '⚠️ 不完整', cls: 'bg-yellow-100 text-yellow-800', row: 'bg-yellow-50' },
  FAIL: { label: '❌ 未包含', mlabel: '❌ 不符合', cls: 'bg-red-100 text-red-700', row: 'bg-red-50' },
  NA: { label: '➖ 待确认适用性', mlabel: '➖ 不适用', cls: 'bg-slate-100 text-slate-600', row: '' },
};
const MANUAL_OPTS = [
  { k: 'PASS', label: '✅ 符合' },
  { k: 'FAIL', label: '❌ 不符合' },
  { k: 'PARTIAL', label: '⚠️ 不完整' },
  { k: 'NA', label: '➖ 不适用' },
];
const RECTIFY_STATUS = {
  FIXED: { label: '✅ 已按要求整改', cls: 'bg-green-100 text-green-800', row: 'bg-green-50/40' },
  PARTIALLY_FIXED: { label: '⚠️ 部分整改/存疑', cls: 'bg-yellow-100 text-yellow-800', row: 'bg-yellow-50' },
  NOT_FIXED: { label: '❌ 未整改', cls: 'bg-red-100 text-red-700', row: 'bg-red-50' },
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

function buildHighlightedStdHtml(fullText, issues) {
  const text = (fullText || '').trim();
  if (!text) return '';
  const marks = new Array(text.length).fill(null);
  const findSpan = needle => {
    needle = (needle || '').trim();
    if (!needle) return null;
    let i = text.indexOf(needle);
    if (i !== -1) return [i, i + needle.length];
    i = text.toLowerCase().indexOf(needle.toLowerCase());
    if (i !== -1) return [i, i + needle.length];
    const tokens = needle.split(/\s+/).filter(Boolean);
    for (const toks of tokens.length >= 5 ? [tokens, tokens.slice(1)] : [tokens]) {
      const re = new RegExp(toks.map(t => t.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')).join('\\s+'), 'i');
      const m = re.exec(text);
      if (m) return [m.index, m.index + m[0].length];
    }
    return null;
  };
  for (const st of ['PARTIAL', 'FAIL']) {
    for (const x of issues) {
      if ((x._st || x.status) !== st) continue;
      const span = findSpan(x.standard_text);
      if (span) for (let k = span[0]; k < span[1]; k++) marks[k] = st;
    }
  }
  let html = '', i = 0;
  while (i < text.length) {
    const m = marks[i];
    let j = i + 1;
    while (j < text.length && marks[j] === m) j++;
    const seg = escHtml(text.slice(i, j));
    if (m === 'FAIL') html += `<mark style="background:#fef08a;color:#b91c1c;font-weight:600">${seg}</mark>`;
    else if (m === 'PARTIAL') html += `<mark style="background:#fef08a;color:#a16207;font-weight:600">${seg}</mark>`;
    else html += seg;
    i = j;
  }
  return html;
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
    const stdHtml = computed(() => buildHighlightedStdHtml(props.rec?.standard_content, issues.value));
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
      if (!el) return;
      try {
        if (navigator.clipboard && window.ClipboardItem) {
          await navigator.clipboard.write([new ClipboardItem({
            'text/html': new Blob([`<div style="white-space:pre-wrap;font-family:Calibri,Arial,sans-serif;font-size:10pt">${el.innerHTML}</div>`], { type: 'text/html' }),
            'text/plain': new Blob([el.innerText], { type: 'text/plain' }),
          })]);
        } else {
          const r = document.createRange(); r.selectNodeContents(el);
          const sel = window.getSelection(); sel.removeAllRanges(); sel.addRange(r);
          document.execCommand('copy'); sel.removeAllRanges();
        }
        emit('notify', '已复制带高亮的标准原文，可直接粘贴到邮件');
      } catch (e) { emit('notify', '复制失败，请手动选中下方文本按 Ctrl+C 复制', 'err'); }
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
      { k: 'ALL', label: '总条款数', v: s.value.total, cls: 'text-slate-800 border-slate-300' },
      { k: 'PASS', label: '✅ 符合', v: s.value.pass, cls: 'text-green-700 border-green-300' },
      { k: 'PARTIAL', label: '⚠️ 不完整', v: s.value.partial, cls: 'text-yellow-700 border-yellow-300' },
      { k: 'FAIL', label: '❌ 不符合', v: s.value.fail, cls: 'text-red-700 border-red-300' },
      { k: 'NA', label: '➖ 不适用', v: s.value.na, cls: 'text-slate-600 border-slate-300' },
    ]);
    const filters = [
      { k: 'ALL', label: '全部' }, { k: 'ISSUE', label: '仅看不符合与不完整' }, { k: 'FAIL', label: '❌ 不符合' },
      { k: 'PARTIAL', label: '⚠️ 不完整' }, { k: 'PASS', label: '✅ 符合' }, { k: 'NA', label: '➖ 不适用' },
    ];
    return {
      filter, items, shown, issues, langIssues, recheck, rectCounts, stdBox, stdHtml, copyStdHtml, s, md, cards, filters,
      STATUS, MANUAL_OPTS, RECTIFY_STATUS, manualStatuses, onManualChange, reviewed, dirty, saving, reportReady, changedCount, confirmReview,
    };
  },
};

createApp({
  components: { ResultView },
  setup() {
    const NAV = [
      { k: 'manual', icon: '📄', label: '说明书合规检查' },
      { k: 'label', icon: '🏷️', label: '标签合规检查' },
      { k: 'orders', icon: '📋', label: '单号管理' },
      { k: 'standards', icon: '📚', label: '标准库管理' },
      { k: 'prompts', icon: '🧠', label: '提示词配置' },
      { k: 'settings', icon: '⚙️', label: 'API 设置' },
      { k: 'history', icon: '🕘', label: '历史记录' },
    ];
    const CAT = { manual: '说明书', label: '标签' };
    const view = ref('manual');
    const viewTitle = computed(() => NAV.find(n => n.k === view.value).label);

    // ---------- 提示 ----------
    const toasts = ref([]);
    function dismissToast(id) { toasts.value = toasts.value.filter(x => x.id !== id); }
    function toast(msg, type = 'ok') {
      const id = Date.now() + Math.random();
      toasts.value.push({ id, msg, type });
      setTimeout(() => dismissToast(id), type === 'err' ? 8000 : 5000);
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
    const fileIcon = t => ({ pdf: '📕', docx: '📘', xlsx: '📗', image: '🖼️' }[t] || '📄');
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
      if (!latest) return { text: '未核查', cls: 'bg-slate-100 text-slate-500' };
      const r = `第${latest.round || 1}轮`;
      if (latest.unstructured) return { text: `${r} · 非结构化`, cls: 'bg-orange-100 text-orange-700' };
      if (!latest.fail_count && !latest.partial_count) return { text: `${r} · ✅ 全部符合`, cls: 'bg-green-100 text-green-800' };
      const parts = [];
      if (latest.fail_count) parts.push(`❌${latest.fail_count}`);
      if (latest.partial_count) parts.push(`⚠️${latest.partial_count}`);
      return { text: `${r} · ${parts.join(' ')}`, cls: latest.fail_count ? 'bg-red-100 text-red-700' : 'bg-yellow-100 text-yellow-800' };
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
      NAV, CAT, view, viewTitle, toasts, toast, dismissToast,
      configs, activeCfg, activate, modelOpen, modelQuery, filteredModels, selectModel, openModel, refreshing, refreshModels,
      testResults, testCfg, cfgForm, editCfg, saveCfg, delCfg,
      standards, stdTab, stdQuery, stdList, stdForm, editStd, saveStd, copyStd, delStd,
      wb, cw, stdOptions, addStandardRow, removeStandardRow, matchedOrder, onOrderInput, onDrop, onPick, rangeInfo, imageCount, fileIcon, fileDesc, fmtSize, runCheck, fmtTime,
      orders, orderQuery, orderDetail, orderTab, activeRoundId, orderRounds, activeRound, baseRound, basePendingIssues, orderEdit, rc,
      loadOrders, openOrder, saveOrderMeta, delOrder, goInitialCheck, onRcDrop, onRcPick, runRecheck, onOrderRoundUpdated, orderCatBadge,
      promptTab, promptData, savePrompt, resetPrompt,
      history, histQuery, histDetail, loadHistory, openHist, delHist,
    };
  },
}).mount('#app');
