const { createApp, reactive, ref, computed, watch, onMounted } = Vue;

const STATUS = {
  PASS: { label: '✅ 已包含', cls: 'bg-green-100 text-green-800', row: '' },
  PARTIAL: { label: '⚠️ 部分包含/存疑', cls: 'bg-yellow-100 text-yellow-800', row: 'bg-yellow-50' },
  FAIL: { label: '❌ 未包含', cls: 'bg-red-100 text-red-700', row: 'bg-red-50' },
  NA: { label: '➖ 待确认适用性', cls: 'bg-slate-100 text-slate-600', row: '' },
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

const ResultView = {
  template: '#tpl-result',
  props: ['rec'],
  setup(props) {
    const filter = ref('ALL');
    const items = computed(() => props.rec?.result?.items || []);
    const shown = computed(() => {
      const f = filter.value;
      if (f === 'ALL') return items.value;
      if (f === 'ISSUE') return items.value.filter(x => x.status === 'FAIL' || x.status === 'PARTIAL');
      return items.value.filter(x => x.status === f);
    });
    const issues = computed(() => items.value.filter(x => x.status === 'FAIL' || x.status === 'PARTIAL'));
    const s = computed(() => props.rec?.result?.summary || {});
    // shortcut: 模型输出未做 HTML 消毒，仅限本机使用；如需对外部署请引入 DOMPurify
    const md = computed(() => window.marked ? marked.parse(props.rec?.raw || '')
      : '<pre>' + (props.rec?.raw || '').replace(/</g, '&lt;') + '</pre>');
    watch(() => props.rec?.id, () => { filter.value = 'ALL'; });
    const cards = computed(() => [
      { k: 'ALL', label: '总条款数', v: s.value.total, cls: 'text-slate-800 border-slate-300' },
      { k: 'PASS', label: '✅ 已包含', v: s.value.pass, cls: 'text-green-700 border-green-300' },
      { k: 'PARTIAL', label: '⚠️ 部分包含', v: s.value.partial, cls: 'text-yellow-700 border-yellow-300' },
      { k: 'FAIL', label: '❌ 未包含', v: s.value.fail, cls: 'text-red-700 border-red-300' },
      { k: 'NA', label: '➖ 待确认适用性', v: s.value.na, cls: 'text-slate-600 border-slate-300' },
    ]);
    const filters = [
      { k: 'ALL', label: '全部' }, { k: 'ISSUE', label: '仅看未包含与存疑' }, { k: 'FAIL', label: '❌ 未包含' },
      { k: 'PARTIAL', label: '⚠️ 部分包含' }, { k: 'PASS', label: '✅ 已包含' }, { k: 'NA', label: '➖ 待确认' },
    ];
    return { filter, items, shown, issues, s, md, cards, filters, STATUS };
  },
};

createApp({
  components: { ResultView },
  setup() {
    const NAV = [
      { k: 'manual', icon: '📄', label: '说明书合规检查' },
      { k: 'label', icon: '🏷️', label: '标签合规检查' },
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
    function toast(msg, type = 'ok') {
      const t = { id: Date.now() + Math.random(), msg, type };
      toasts.value.push(t);
      setTimeout(() => { toasts.value = toasts.value.filter(x => x !== t); }, type === 'err' ? 7000 : 3500);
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
      if (f._quick) wb[saved.category].standard_id = saved.id;
      stdForm.value = null;
      toast('标准已保存');
    });
    const copyStd = s => safe(async () => { await api(`/api/standards/${s.id}/copy`, { method: 'POST' }); await loadStandards(); toast('已复制'); });
    const delStd = s => confirm(`确定删除标准“${s.code}”吗？`) && safe(async () => {
      await api(`/api/standards/${s.id}`, { method: 'DELETE' });
      await loadStandards();
    });

    // ---------- 工作台（说明书 / 标签 各自独立） ----------
    const mk = () => ({ files: [], project: '', standard_id: null, mode: 'vision', loading: false, uploading: false, error: '', result: null, elapsed: 0, dragging: false });
    const wb = reactive({ manual: mk(), label: mk() });
    const cw = computed(() => wb[view.value]);
    const stdOptions = computed(() => standards.value.filter(s => s.category === view.value));
    watch(standards, list => {
      for (const cat of ['manual', 'label']) {
        const opts = list.filter(s => s.category === cat);
        if (!opts.some(s => s.id === wb[cat].standard_id)) wb[cat].standard_id = opts[0]?.id ?? null;
      }
    });
    async function addFiles(fileList) {
      const w = cw.value;
      if (!fileList || !fileList.length) return;
      const fd = new FormData();
      for (const f of fileList) fd.append('files', f);
      w.uploading = true;
      await safe(async () => {
        const res = await api('/api/upload', { method: 'POST', body: fd });
        res.forEach(r => w.files.push({ ...r, range: '' }));
      });
      w.uploading = false;
    }
    function onDrop(e) { cw.value.dragging = false; addFiles(e.dataTransfer.files); }
    function onPick(e) { addFiles(e.target.files); e.target.value = ''; }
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
      if (!w.files.length) return toast('请先上传待核查文件', 'err');
      if (!w.standard_id) return toast('请先选择核查依据标准', 'err');
      const bad = w.files.find(f => rangeInfo(f)?.error);
      if (bad) return toast(`“${bad.name}”页码范围有误：${rangeInfo(bad).error}`, 'err');
      w.loading = true; w.error = ''; w.result = null; w.elapsed = 0;
      const timer = setInterval(() => w.elapsed++, 1000);
      try {
        w.result = await api('/api/check', {
          method: 'POST',
          body: { category: cat, standard_id: w.standard_id, project: w.project, mode: w.mode, files: w.files.map(f => ({ id: f.id, range: f.range || '' })) },
        });
        toast('核查完成，结果已自动保存到历史记录');
      } catch (e) { w.error = e.message; }
      clearInterval(timer);
      w.loading = false;
    }
    const fmtTime = s => `${Math.floor(s / 60)} 分 ${s % 60} 秒`;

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
    watch(view, v => { if (v === 'history') { histDetail.value = null; loadHistory(); } });

    onMounted(() => { loadConfigs(); loadStandards(); loadPrompt('manual'); loadPrompt('label'); });

    return {
      NAV, CAT, view, viewTitle, toasts,
      configs, activeCfg, activate, modelOpen, modelQuery, filteredModels, selectModel, openModel, refreshing, refreshModels,
      testResults, testCfg, cfgForm, editCfg, saveCfg, delCfg,
      standards, stdTab, stdQuery, stdList, stdForm, editStd, saveStd, copyStd, delStd,
      wb, cw, stdOptions, onDrop, onPick, rangeInfo, imageCount, fileIcon, fileDesc, fmtSize, runCheck, fmtTime,
      promptTab, promptData, savePrompt, resetPrompt,
      history, histQuery, histDetail, loadHistory, openHist, delHist,
    };
  },
}).mount('#app');
