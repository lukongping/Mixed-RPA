import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { Background, Controls, MiniMap, ReactFlow, ReactFlowProvider, useReactFlow } from '@xyflow/react';
import '@xyflow/react/dist/style.css';
import { Activity, Boxes, ChevronDown, ChevronLeft, ChevronRight, CirclePause, CirclePlay, Clock3, Compass, Copy, Crosshair, FileDown, FilePlus2, FileUp, Languages, LayoutGrid, MousePointerClick, PackageOpen, PanelBottom, PanelLeft, PanelRight, Plug, Redo2, Save, Search, Shield, Sparkles, Square, StepForward, Trash2, Undo2 } from 'lucide-react';
import { api, connect } from './api';
import { tr, type Locale } from './i18n';
import { RpaNodeView } from './RpaNode';
import { useStore } from './store';
import type { Workflow } from './types';
import { getSchema } from './nodeSchemas';
import { FormEditor } from './FormEditor';

const palette = [['start','开始'],['browser_action','浏览器操作'],['mouse_action','鼠标操作'],['keyboard_action','键盘输入'],['vision_action','混合定位'],['dom_locate','DOM定位'],['ocr_locate','OCR定位'],['orb_locate','ORB定位'],['desktop_action','桌面视觉操作'],['delay','延时'],['set_variable','变量赋值'],['condition','条件分支'],['loop','循环'],['foreach','列表循环'],['parallel','并行分支'],['csv_load','CSV加载'],['clipboard','剪贴板'],['advanced_wait','高级等待'],['subworkflow','子工作流'],['js_script','JS脚本'],['python_script','Python脚本'],['http_request','HTTP请求'],['file_read','文件读取'],['file_write','文件写入'],['window_action','窗口管理'],['alert','告警通知'],['snapshot','运行快照'],['log','日志']] as const;
type Panel = 'inspector'|'assets'|'versions'|'schedules'|'metrics'|'plugins'|'ai';
type LogItem = { text: string; nodeId?: string; level?: string };

function download(name: string, content: string, type = 'application/json') { const blob = new Blob([content], { type }), a = document.createElement('a'); a.href = URL.createObjectURL(blob); a.download = name; a.click(); URL.revokeObjectURL(a.href); }

// 通用模态框（替代 Electron 不支持的 window.prompt / 原生 confirm）：pick=选项列表，input=单文本输入，confirm=确认
type GenericModal = null | { title: string; kind: 'pick'; items: { id: string; label: string }[]; onPick: (id: string) => void } | { title: string; kind: 'input'; label?: string; initial?: string; placeholder?: string; onConfirm: (text: string) => void } | { title: string; kind: 'confirm'; label: string; confirmText?: string; cancelText?: string; onConfirm: () => void; onCancel?: () => void };
function GenericModalBox({ modal, input, setInput, onClose }: { modal: Exclude<GenericModal, null>; input: string; setInput: (v: string) => void; onClose: () => void }) {
  const close = () => { if (modal.kind === 'confirm') modal.onCancel?.(); onClose(); };
  const confirm = () => { if (modal.kind === 'confirm') { modal.onConfirm(); onClose(); } };
  return <div className="modal-mask" onClick={onClose}><div className="modal-box" onClick={e => e.stopPropagation()}><h3>{modal.title}</h3>{modal.kind === 'pick' ? <div className="pick-list">{modal.items.map(it => <button key={it.id} className="pick-item" onClick={() => { onClose(); modal.onPick(it.id); }}><span>{it.id}</span>{it.label}</button>)}</div> : modal.kind === 'confirm' ? <><p className="modal-hint">{modal.label}</p><div className="modal-actions"><button onClick={close}>{modal.cancelText ?? '取消'}</button><button className="primary" onClick={confirm}>{modal.confirmText ?? '确定'}</button></div></> : <><p className="modal-hint">{modal.label}</p><input className="form-input" value={input} onChange={e => setInput(e.target.value)} placeholder={modal.placeholder} autoFocus onKeyDown={e => { if (e.key === 'Enter') { const v = input; onClose(); modal.onConfirm(v); } }}/><div className="modal-actions"><button onClick={onClose}>取消</button><button className="primary" disabled={!input.trim()} onClick={() => { const v = input; onClose(); modal.onConfirm(v); }}>确认</button></div></>}</div></div>;
}

function StrategyEditor({ config, update }: { config: Record<string, any>; update: (p: Record<string, any>) => void }) {
  const strategies = (config.strategies ?? []).map((x: any) => ({ enabled: true, ...x }));
  const move = (index: number, delta: number) => { const next = [...strategies], target = index + delta; if (target < 0 || target >= next.length) return; [next[index], next[target]] = [next[target], next[index]]; update({ strategies: next }); };
  return <div className="strategy-editor"><strong>定位策略顺序</strong>{strategies.map((s: any, i: number) => <div className="strategy-row" key={`${s.type}-${i}`}><input type="checkbox" checked={s.enabled} onChange={e => { const next = [...strategies]; next[i] = { ...s, enabled: e.target.checked }; update({ strategies: next }); }}/><span>{s.type.toUpperCase()}</span><input value={s.outputVariable ?? `${s.type}Result`} onChange={e => { const next = [...strategies]; next[i] = { ...s, outputVariable: e.target.value }; update({ strategies: next }); }}/><button onClick={() => move(i, -1)}>↑</button><button onClick={() => move(i, 1)}>↓</button></div>)}</div>;
}

function UtilityPanel({ panel, logs, setLogs, preview, setPreview }: { panel: Panel; logs: LogItem[]; setLogs: React.Dispatch<React.SetStateAction<LogItem[]>>; preview?: string; setPreview: (x?: string) => void }) {
  const [genericModal, setGenericModal] = useState<GenericModal>(null);
  const [genericInput, setGenericInput] = useState('');
  const [previewLoading, setPreviewLoading] = useState(false);
  const nodes = useStore(s => s.nodes);
  const selectedId = useStore(s => s.selectedId);
  const workflowId = useStore(s => s.workflowId);
  const workflowName = useStore(s => s.workflowName);
  const filePath = useStore(s => s.filePath);
  const updateNode = useStore(s => s.updateNode);
  const copyRoi = useStore(s => s.copyRoi);
  const pasteRoi = useStore(s => s.pasteRoi);
  const load = useStore(s => s.load);
  const serialize = useStore(s => s.serialize);
  const selected = nodes.find(n => n.id === selectedId);
  const [draft, setDraft] = useState(''), [showJson, setShowJson] = useState(false), [assets, setAssets] = useState<any[]>([]), [versions, setVersions] = useState<any[]>([]), [schedules, setSchedules] = useState<any[]>([]), [metrics, setMetrics] = useState<any>(null), [snapshots, setSnapshots] = useState<any[]>([]), [plugins, setPlugins] = useState<any[]>([]);
  const [aiCfg, setAiCfg] = useState<{ baseUrl: string; apiKey: string; model: string }>({ baseUrl: '', apiKey: '', model: '' });
  const [aiTest, setAiTest] = useState<{ ok?: boolean; message?: string; error?: string } | null>(null);
  const [windowPicker, setWindowPicker] = useState<{ open: boolean; windows: any[]; keyword: string }>({ open: false, windows: [], keyword: '' });
  useEffect(() => setDraft(selected ? JSON.stringify(selected.data.config, null, 2) : ''), [selected?.id, selected?.data.config]);
  useEffect(() => { if (panel === 'assets') void api.assets().then(x => setAssets(x.data.data)); if (panel === 'versions') void api.versions(workflowId).then(x => setVersions(x.data.data)); if (panel === 'schedules') void api.schedules().then(x => setSchedules(x.data.data)); if (panel === 'metrics') { void api.metrics().then(x => setMetrics(x.data.data)); void api.snapshots().then(x => setSnapshots(x.data.data)); } if (panel === 'plugins') void api.plugins().then(x => setPlugins(x.data.data)); if (panel === 'ai') void api.aiConfig().then(x => { const d = x.data.data ?? {}; setAiCfg({ baseUrl: d.baseUrl ?? '', apiKey: d.apiKey ?? '', model: d.model ?? '' }); setAiTest(null); }); }, [panel, workflowId]);
  // ⚠️ 必须从 store 实时获取最新 config，不能用闭包中的 selected.data.config。
  // pick 函数会连续调用 update({ window }) + update({ roi })，若用闭包快照，
  // 第二次 update 的 base config 不含第一次写入的 window → window 配置被 roi 覆盖丢失！
  const update = (patch: Record<string, any>) => {
    const node = useStore.getState().nodes.find(n => n.id === selectedId);
    if (node) updateNode(node.id, { config: { ...node.data.config, ...patch } });
  };
  const roiOrigin = async () => {
    // ⚠️ 从 store 实时获取最新 config，不能用闭包快照
    const node = useStore.getState().nodes.find(n => n.id === selectedId);
    if (!node) return { x: 0, y: 0 };
    const cfg = node.data.config;
    if (cfg.roiMode === 'screen') return { x: cfg.roi?.x ?? cfg.roi?.relative_rx ?? 0, y: cfg.roi?.y ?? cfg.roi?.relative_ry ?? 0 };
    try {
      const resp = await api.windowRect(cfg.window ?? {});
      return { x: resp.data.data.left + (cfg.roi?.relative_rx ?? 0), y: resp.data.data.top + (cfg.roi?.relative_ry ?? 0) };
    } catch (e: any) {
      setLogs(v => [...v, { text: `❌ 获取窗口位置失败: ${e.message ?? e}`, level: 'error' }]);
      return { x: 0, y: 0 };
    }
  };
  const pick = async (exclusion = false) => {
    if (!selected) return;
    const actionLabel = exclusion ? '添加屏蔽区' : '框选 ROI';
    setLogs(v => [...v, { text: `🔲 ${actionLabel}：2 秒后开始，请切换到目标窗口（按 Esc 取消）`, level: 'info' }]);
    let result: any = null;
    if (window.mixedRpa?.pickRoi) { result = await window.mixedRpa.pickRoi(); }
    else {
      try {
        const resp = await api.pickRoi();
        result = resp.data.data;
      } catch (e: any) {
        const errMsg = e?.response?.data?.msg ?? e.message ?? String(e);
        setLogs(v => [...v, { text: `❌ ${actionLabel}失败: ${errMsg}`, level: 'error' }]);
        return;
      }
    }
    if (!result) { setLogs(v => [...v, { text: `⏹ ${actionLabel}已取消`, level: 'warning' }]); return; }
    const rect = { x: result.x, y: result.y, width: result.width, height: result.height };
    // ⚠️ 从 store 实时获取最新 config（闭包快照已过时）
    const currentNode = useStore.getState().nodes.find(n => n.id === selectedId);
    const cfg = currentNode?.data.config ?? {};
    const pickerWin: any = result.window;
    const winInfo: any = pickerWin ?? (await (async () => {
      // 遮罩关闭后前台窗口会回到软件自身，不能用 foreground；优先探测框选区域正下方的窗口
      try {
        const cx = Math.round(rect.x + rect.width / 2);
        const cy = Math.round(rect.y + rect.height / 2);
        return (await api.windowAtPoint(cx, cy)).data.data;
      } catch {
        try { return (await api.windowForeground()).data.data; } catch { return null; }
      }
    })());
    if (winInfo?.title) {
      const saved = winInfo.title.length > 40 ? winInfo.title.slice(0, 40) : winInfo.title;
      setLogs(v => [...v, { text: `🪟 已识别操作窗口: "${saved}"（${winInfo.width}×${winInfo.height}）`, level: 'info' }]);
    }
    const buildWindowCfg = (info: any) => {
      const base: any = { title: info.title, className: info.className ?? '' };
      if (info.handle !== undefined && info.handle !== null) base.handle = info.handle;
      if (typeof info.left === 'number') {
        base.snapshotAtRoiPick = {
          left: info.left, top: info.top, right: info.right, bottom: info.bottom,
          width: info.width, height: info.height,
          ts: Date.now(),
        };
      }
      return base;
    };
    const windowCfg = winInfo?.title ? buildWindowCfg(winInfo) : (cfg.window ?? {});
    if (winInfo?.title && !exclusion) update({ window: windowCfg });
    if (exclusion) {
      const origin = await roiOrigin();
      // 从最新 store config 读取 excludeRois，避免闭包快照导致的丢失/重复
      const existingEx = Array.isArray(cfg.excludeRois) ? cfg.excludeRois : [];
      const newEx = { x: rect.x - origin.x, y: rect.y - origin.y, width: rect.width, height: rect.height, coordinateSpace: 'roi' as const };
      update({ excludeRois: [...existingEx, newEx] });
      setLogs(v => [...v, { text: `✅ 已添加屏蔽区 #${existingEx.length + 1}：位置(${newEx.x},${newEx.y}) 大小${newEx.width}×${newEx.height}`, level: 'info' }]);
      return;
    }
    if (cfg.roiMode === 'screen') {
      const roi = { x: rect.x, y: rect.y, width: rect.width, height: rect.height };
      update({ roi, excludeRois: [] });  // 重新框选时清理旧屏蔽区
      setLogs(v => [...v, { text: `✅ ROI 已设置（全屏模式）：位置(${roi.x},${roi.y}) 大小${roi.width}×${roi.height}`, level: 'info' }]);
    } else {
      try {
        let winRect: any = pickerWin ? { left: pickerWin.left, top: pickerWin.top } : null;
        if (!winRect) { const r = await api.windowRect(windowCfg); winRect = { left: r.data.data.left, top: r.data.data.top }; }
        const roi = { relative_rx: rect.x - winRect.left, relative_ry: rect.y - winRect.top, width: rect.width, height: rect.height };
        update({ roi, excludeRois: [] });  // 重新框选时清理旧屏蔽区
        setLogs(v => [...v, { text: `✅ ROI 已设置（窗口模式）：相对窗口(${roi.relative_rx},${roi.relative_ry}) 大小${roi.width}×${roi.height}`, level: 'info' }]);
      } catch (e: any) {
        setLogs(v => [...v, { text: `❌ ROI 设置失败（获取窗口位置）: ${e.message ?? e}`, level: 'error' }]);
      }
    }
  };
  // ⚠️ 所有从 store 读取 config 的地方都用 getState()，不要用闭包快照
  const getCfg = () => {
    const node = useStore.getState().nodes.find(n => n.id === selectedId);
    return node?.data.config ?? {};
  };
  const payload = () => {
    const cfg = getCfg();
    return { roi: cfg.roi, roiMode: cfg.roiMode ?? 'window', window: cfg.window ?? {}, globalSearch: cfg.globalSearch ?? false, excludeRois: cfg.excludeRois ?? [], preprocess: cfg.preprocess ?? {}, ...(cfg.ocrParam ?? cfg.orbParam ?? {}) };
  };
  // 采集素材：按当前节点的 ROI/窗口配置截图并保存为素材
  const captureTemplate = async () => {
    if (!selected) return;
    const cfg = getCfg();
    try {
      const response = await fetch('http://127.0.0.1:8766/capture_roi', { method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify(payload()) });
      const body = await response.json();
      if (!body?.data?.imageBase64) {
        setLogs(v => [...v, { text: `❌ 采集素材失败: ${body?.msg ?? '未能截取到有效区域，请检查 ROI 或窗口配置'}`, level: 'error' }]);
        return;
      }
      const item = await api.assetCreate({ name: `${selected.data.label}-模板`, imageBase64: body.data.imageBase64, category: 'orb' });
      update({ orbParam: { ...(cfg.orbParam ?? {}), assetId: item.data.data.id, templateBase64: undefined } });
      setAssets((await api.assets()).data.data);
      setLogs(v => [...v, { text: `✅ 素材已采集并关联：${selected.data.label}-模板`, level: 'info' }]);
    } catch (e: any) {
      setLogs(v => [...v, { text: `❌ 采集素材失败: ${e.message ?? e}`, level: 'error' }]);
    }
  };
  // 查看当前节点关联的素材
  const viewTemplate = async () => {
    if (!selected) return;
    const cfg = getCfg();
    const assetId = cfg.orbParam?.assetId;
    const base64 = cfg.orbParam?.templateBase64;
    if (base64) { setPreview(base64); return; }
    if (!assetId) { setLogs(v => [...v, { text: 'ℹ️ 当前节点未关联素材，请先采集或框选素材', level: 'warning' }]); return; }
    try {
      setPreviewLoading(true);
      setLogs(v => [...v, { text: '⏳ 正在加载节点关联素材…', level: 'info' }]);
      const asset = await fetch(`http://127.0.0.1:8765/api/assets/${assetId}?includeData=true`).then(x => x.json());
      if (asset?.data?.imageBase64) { setPreview(asset.data.imageBase64); }
      else { setLogs(v => [...v, { text: '❌ 素材数据为空', level: 'error' }]); }
    } catch (e: any) {
      setLogs(v => [...v, { text: `❌ 查看素材失败: ${e.message ?? e}`, level: 'error' }]);
    } finally {
      setPreviewLoading(false);
    }
  };
  // 导入本地图片文件作为素材并关联到当前节点
  const importTemplate = (e: React.ChangeEvent<HTMLInputElement>) => {
    if (!selected || !e.target.files?.length) return;
    const cfg = getCfg();
    const files = [...e.target.files];
    Promise.all(files.map(file => new Promise<Record<string, unknown>>(resolve => {
      const reader = new FileReader();
      reader.onload = () => resolve({ name: file.name.replace(/\.[^.]+$/, ''), imageBase64: reader.result });
      reader.readAsDataURL(file);
    }))).then(async items => {
      // 只取第一个文件关联到当前节点，其余导入素材库
      const first = items[0];
      const created = await api.assetImport(items, 'imported');
      const newAssets = (await api.assets()).data.data;
      setAssets(newAssets);
      // 关联第一个素材到当前节点
      const firstId = created.data.data?.ids?.[0] ?? newAssets[newAssets.length - items.length]?.id;
      if (firstId) {
        update({ orbParam: { ...(cfg.orbParam ?? {}), assetId: firstId, templateBase64: undefined } });
      }
      setLogs(v => [...v, { text: `✅ 已导入 ${items.length} 张素材${firstId ? '，并关联首张到当前节点' : ''}`, level: 'info' }]);
    }).catch(err => {
      setLogs(v => [...v, { text: `❌ 导入素材失败: ${err.message ?? err}`, level: 'error' }]);
    });
    // 清空 input，允许重复选择同一文件
    e.target.value = '';
  };
  // 框选素材：弹出遮罩让用户直接在屏幕上框选区域，截取为素材并关联到当前节点
  const pickTemplate = async () => {
    if (!selected) return;
    const cfg = getCfg();
    setLogs(v => [...v, { text: '🔲 框选素材：2 秒后开始，请在屏幕上框选目标区域（按 Esc 取消）', level: 'info' }]);
    let result: any = null;
    if (window.mixedRpa?.pickRoi) { result = await window.mixedRpa.pickRoi(); }
    else {
      try {
        const resp = await api.pickRoi();
        result = resp.data.data;
      } catch (e: any) {
        const errMsg = e?.response?.data?.msg ?? e.message ?? String(e);
        setLogs(v => [...v, { text: `❌ 框选素材失败: ${errMsg}`, level: 'error' }]);
        return;
      }
    }
    if (!result) { setLogs(v => [...v, { text: '⏹ 框选素材已取消', level: 'warning' }]); return; }
    // 用 screen 模式截取框选区域
    const roi = { x: result.x, y: result.y, width: result.width, height: result.height };
    const response = await fetch('http://127.0.0.1:8766/capture_roi', {
      method: 'POST', headers: { 'content-type': 'application/json' },
      body: JSON.stringify({ roiMode: 'screen', roi }),
    });
    const body = await response.json();
    if (!body?.data?.imageBase64) { setLogs(v => [...v, { text: '❌ 截取素材失败', level: 'error' }]); return; }
    const name = `${selected.data.label}-框选素材`;
    const item = await api.assetCreate({ name, imageBase64: body.data.imageBase64, category: 'orb' });
    update({ orbParam: { ...(cfg.orbParam ?? {}), assetId: item.data.data.id, templateBase64: undefined } });
    setAssets((await api.assets()).data.data);
    setLogs(v => [...v, { text: `✅ 素材已采集：${name}（${roi.width}×${roi.height}）`, level: 'info' }]);
  };
  const test = async () => {
    if (!selected) return;
    try {
      const cfg = getCfg();
      const nodeType = selected.data.nodeType;
      const p = payload();
      let mode: 'ocr'|'orb'|'dom';
      if (nodeType === 'dom_locate') mode = 'dom';
      else if (cfg.ocrParam) mode = 'ocr';
      else mode = 'orb';
      if (mode === 'dom') {
        const domCfg = cfg.dom ?? {};
        const hasSel = !!domCfg.selector;
        setLogs(v => [...v, { text: `DOM 测试(无预览): selector=${domCfg.selector ?? '(空)'}`, nodeId: selected.id, level: hasSel ? 'info' : 'warning' }]);
        return;
      }
      if (mode === 'orb' && !cfg.orbParam?.assetId && !cfg.orbParam?.templateBase64) {
        setLogs(v => [...v, { text: '⚠️ ORB 节点未关联素材：请先「框选素材」或「导入素材」再测试', nodeId: selected.id, level: 'warning' }]);
        return;
      }
      if (mode === 'orb' && cfg.orbParam?.assetId && !cfg.orbParam.templateBase64) {
        const asset = await fetch(`http://127.0.0.1:8765/api/assets/${cfg.orbParam.assetId}?includeData=true`).then(x => x.json());
        (p as any).templateBase64 = asset.data.imageBase64;
      }
      const result = (await api.visionTest(mode, p)).data.data;
      if (result.annotatedBase64) setPreview(result.annotatedBase64);
      setLogs(v => [...v, { text: `视觉测试(${mode.toUpperCase()}): ${JSON.stringify({ ...result, annotatedBase64: result.annotatedBase64 ? '[image]' : undefined })}`, nodeId: selected.id, level: result.matched ? 'info' : 'warning' }]);
    } catch (e: any) {
      const errMsg = e?.response?.data?.msg ?? e?.message ?? String(e);
      setLogs(v => [...v, { text: `❌ 测试识别失败: ${errMsg}`, nodeId: selected.id, level: 'error' }]);
    }
  };
  if (panel === 'assets') return <div><h3>素材资源中心</h3><div className="vision-tools"><button onClick={() => void captureTemplate()}>从当前 ROI 采集</button><button onClick={() => void pickTemplate()}>框选素材</button><label className="file-button">批量导入<input type="file" multiple accept="image/*" onChange={async e => { const files = await Promise.all([...e.target.files ?? []].map(file => new Promise<Record<string, unknown>>(resolve => { const reader = new FileReader(); reader.onload = () => resolve({ name: file.name.replace(/\.[^.]+$/, ''), imageBase64: reader.result }); reader.readAsDataURL(file); }))); if (files.length) { await api.assetImport(files, 'imported'); setAssets((await api.assets()).data.data); } }}/></label><button onClick={async () => { const ids = new Set<string>(); const scan = (v: any) => { if (Array.isArray(v)) v.forEach(scan); else if (v && typeof v === 'object') Object.entries(v).forEach(([k,x]) => k === 'assetId' && typeof x === 'string' ? ids.add(x) : scan(x)); }; scan(serialize()); const result = await api.assetCleanup([...ids]); setLogs(v => [...v, { text: `清理素材: ${JSON.stringify(result.data.data)}` }]); setAssets((await api.assets()).data.data); }}>清理未引用</button></div>{assets.map(a => <div className="list-row" key={a.id}><span><b>{a.name}</b><small>{a.category} · {Math.round(a.size / 1024)}KB</small></span><button onClick={async () => { setPreviewLoading(true); setLogs(v => [...v, { text: `⏳ 正在加载素材「${a.name}」…`, level: 'info' }]); try { const result = await api.assetGet(a.id, true); setPreview(result.data.data.imageBase64); } catch (e: any) { setLogs(v => [...v, { text: `❌ 预览素材失败: ${e?.response?.data?.msg ?? e?.message ?? e}`, level: 'error' }]); } finally { setPreviewLoading(false); } }}>预览</button><button onClick={() => { setGenericInput(a.name); setGenericModal({ title: '重命名素材', kind: 'input', label: '素材名称', onConfirm: (name) => { if (name.trim()) void api.assetUpdate(a.id, { name }).then(async () => setAssets((await api.assets()).data.data)); } }); }}>重命名</button><button onClick={() => selected && update({ orbParam: { ...(selected.data.config.orbParam ?? {}), assetId: a.id, templateBase64: undefined } })}>引用</button><button onClick={() => void api.assetDelete(a.id).then(() => setAssets(assets.filter(x => x.id !== a.id)))}><Trash2 size={13}/></button></div>)}{genericModal && <GenericModalBox modal={genericModal} input={genericInput} setInput={setGenericInput} onClose={() => setGenericModal(null)}/>}</div>;
  if (panel === 'versions') return <div><h3>工作流版本</h3><button onClick={() => { setGenericInput(`快照 ${new Date().toLocaleString()}`); setGenericModal({ title: '创建版本快照', kind: 'input', label: '版本名称', onConfirm: (name) => { if (name.trim()) void api.versionCreate(serialize(), name).then(async () => setVersions((await api.versions(workflowId)).data.data)); } }); }}>创建快照</button>{versions.map(v => <div className="list-row" key={v.id}><span><b>{v.name}</b><small>{new Date(v.createdAt).toLocaleString()}</small></span><button onClick={() => setGenericModal({ title: '确认回滚', kind: 'confirm', label: `确定回滚到版本「${v.name}」？当前画布将被该版本内容替换。`, onConfirm: () => { void api.versionRollback(workflowId, v.id).then(x => load(x.data.data)); } })}>回滚</button></div>)}{genericModal && <GenericModalBox modal={genericModal} input={genericInput} setInput={setGenericInput} onClose={() => setGenericModal(null)}/>}</div>;
  if (panel === 'schedules') return <div><h3>定时任务</h3><button disabled={!filePath} onClick={() => { setGenericInput('0 * * * *'); setGenericModal({ title: '创建定时任务', kind: 'input', label: 'Cron 表达式（如 0 * * * * 每小时整点）', onConfirm: (expression) => { if (expression.trim() && filePath) void api.schedulePut({ name: workflowName, workflowPath: filePath, trigger: 'cron', expression: expression.trim(), enabled: true }).then(async () => setSchedules((await api.schedules()).data.data)); } }); }}>创建 Cron 任务</button>{!filePath && <p className="hint">先保存工作流后才能创建定时任务。</p>}{schedules.map(v => <div className="list-row" key={v.id}><span><b>{v.name}</b><small>{v.trigger}: {v.expression}</small></span><button onClick={() => void api.scheduleDelete(v.id).then(() => setSchedules(schedules.filter(x => x.id !== v.id)))}><Trash2 size={13}/></button></div>)}{genericModal && <GenericModalBox modal={genericModal} input={genericInput} setInput={setGenericInput} onClose={() => setGenericModal(null)}/>}</div>;
  if (panel === 'metrics') return <div><h3>可观测性</h3><button onClick={() => { void api.metrics().then(x => setMetrics(x.data.data)); void api.snapshots().then(x => setSnapshots(x.data.data)); }}>刷新</button><button onClick={() => void api.diagnose().then(x => setLogs(v => [...v, { text: `诊断: ${JSON.stringify(x.data.data)}`, level: 'info' }]))}>故障诊断</button><pre className="data-preview">{JSON.stringify(metrics, null, 2)}</pre><h3>运行快照</h3>{snapshots.slice(0, 10).map(x => <div className="list-row" key={x.snapshotId}><span><b>{x.runId}</b><small>{new Date(x.createdAt).toLocaleString()} · {x.currentNodeId}</small></span><button onClick={() => void api.start(serialize(), x.snapshotId)}>续跑</button></div>)}</div>;
  if (panel === 'plugins') return <div><h3>插件管理</h3><label className="file-button">导入 Python 插件<input type="file" accept=".py" onChange={async e => { const file = e.target.files?.[0]; if (file) { await api.pluginInstall(file.name, await file.text()); setPlugins((await api.plugins()).data.data); } }}/></label>{plugins.map(p => <div className="list-row" key={p.name}><span><b>{p.name}</b><small>{p.path}</small></span><input type="checkbox" checked={p.enabled} onChange={e => void api.pluginToggle(p.name, e.target.checked).then(() => setPlugins(plugins.map(x => x.name === p.name ? { ...x, enabled: e.target.checked } : x)))}/><button onClick={() => void api.pluginDelete(p.name).then(() => setPlugins(plugins.filter(x => x.name !== p.name)))}><Trash2 size={13}/></button></div>)}</div>;
  if (panel === 'ai') return <div><h3>AI 大模型设置</h3><p className="hint">用于「自然语言生成流程」和「智能优化」。支持 OpenAI 兼容接口（DeepSeek / OpenAI / 通义等）。未配置或调用失败时自动回退本地规则。</p><label>Base URL<input value={aiCfg.baseUrl} placeholder="https://api.deepseek.com/v1" onChange={e => setAiCfg({ ...aiCfg, baseUrl: e.target.value })}/></label><label>API Key<input type="password" value={aiCfg.apiKey} placeholder="sk-..." onChange={e => setAiCfg({ ...aiCfg, apiKey: e.target.value })}/></label><label>模型名称<input value={aiCfg.model} placeholder="deepseek-chat" onChange={e => setAiCfg({ ...aiCfg, model: e.target.value })}/></label><div className="vision-tools"><button onClick={async () => { try { await api.aiConfigSave(aiCfg); setLogs(v => [...v, { text: '✅ AI 配置已保存', level: 'info' }]); } catch (e: any) { setLogs(v => [...v, { text: `❌ 保存 AI 配置失败: ${e?.response?.data?.msg ?? e?.message ?? e}`, level: 'error' }]); } }}>保存配置</button><button onClick={async () => { setAiTest(null); setLogs(v => [...v, { text: '⏳ 正在测试 AI 连接…', level: 'info' }]); try { const x = (await api.aiTest()).data.data; setAiTest(x); setLogs(v => [...v, { text: x.ok ? `✅ AI 连接正常: ${x.message}` : `❌ AI 连接失败: ${x.error}`, level: x.ok ? 'info' : 'error' }]); } catch (e: any) { setLogs(v => [...v, { text: `❌ 测试 AI 连接失败: ${e?.message ?? e}`, level: 'error' }]); } }}>测试连接</button></div>{aiTest && <pre className="data-preview">{JSON.stringify(aiTest, null, 2)}</pre>}</div>;
  return <div><h3>参数</h3>{selected ? <><label>名称<input value={selected.data.label} onChange={e => updateNode(selected.id, { label: e.target.value })}/></label><label>备注<input value={selected.data.note ?? ''} onChange={e => updateNode(selected.id, { note: e.target.value })}/></label><label>标签颜色<input type="color" value={selected.data.color ?? '#405174'} onChange={e => updateNode(selected.id, { color: e.target.value })}/></label>
    {['vision_action','dom_locate','ocr_locate','orb_locate','desktop_action'].includes(selected.data.nodeType) && <>{(selected.data.nodeType === 'vision_action' || selected.data.nodeType === 'desktop_action') && <StrategyEditor config={selected.data.config} update={update}/>}<div className="roi-status">{(() => { const cfg = selected.data.config; const roi = cfg.roi; const hasRoi = Boolean(roi && (roi.width > 0 || roi.relative_rx !== undefined)); const exCount = Array.isArray(cfg.excludeRois) ? cfg.excludeRois.length : 0; const modeLabel: Record<string,string> = { window: '窗口内', screen: '全屏', global: '全局', dom_anchor: 'DOM锚点' }; const winTitle = cfg.window?.title; return <><span className={`roi-badge ${hasRoi ? 'has' : 'none'}`}>{hasRoi ? `✓ ROI 已设置${roi && roi.relative_rx !== undefined ? `(窗口内:${roi.relative_rx},${roi.relative_ry} ${roi.width}×${roi.height})` : `(${roi?.x},${roi?.y} ${roi?.width}×${roi?.height})`}` : '○ 未设置 ROI'}</span><span className="roi-mode">{modeLabel[cfg.roiMode ?? 'window'] ?? cfg.roiMode}</span>{winTitle && <span className="roi-badge has" title={winTitle}>🪟 ${winTitle.length > 18 ? winTitle.slice(0, 18) + '…' : winTitle}</span>}{exCount > 0 && <span className="roi-badge has">🚫 {exCount} 个屏蔽区</span>}{!hasRoi && exCount === 0 && <span className="roi-hint">建议先框选 ROI 缩小搜索范围，提高识别速度和准确率</span>}</>; })()}</div><div className="vision-tools"><button onClick={() => void pick()}>框选 ROI</button><button onClick={() => void pick(true)}>添加屏蔽区</button><button onClick={copyRoi}><Copy size={13}/>复制 ROI</button><button onClick={pasteRoi}>粘贴 ROI</button>{(selected.data.nodeType === 'vision_action' || selected.data.nodeType === 'orb_locate' || selected.data.nodeType === 'desktop_action') && <button onClick={() => void captureTemplate()}>采集素材</button>}{(selected.data.nodeType === 'vision_action' || selected.data.nodeType === 'orb_locate' || selected.data.nodeType === 'desktop_action') && <button onClick={() => void pickTemplate()}>框选素材</button>}{(selected.data.nodeType === 'vision_action' || selected.data.nodeType === 'orb_locate' || selected.data.nodeType === 'desktop_action') && <label className="file-button">导入素材<input type="file" accept="image/*" onChange={importTemplate}/></label>}{(selected.data.nodeType === 'vision_action' || selected.data.nodeType === 'orb_locate' || selected.data.nodeType === 'desktop_action') && <button onClick={() => void viewTemplate()}>查看素材</button>}<button onClick={() => void test()}>测试识别</button></div>{selected.data.config.globalSearch && <p className="warning-hint">全屏识别会显著增加 CPU 与延迟，优先使用 ROI。</p>}</>}
    {getSchema(selected.data.nodeType) && (
      <div className="config-form-section">
        <h4>节点配置</h4>
        <FormEditor
          schema={getSchema(selected.data.nodeType)!.fields}
          config={selected.data.config ?? {}}
          onChange={cfg => updateNode(selected.id, { config: cfg })}
          onPickFile={async opts => {
            try {
              const resp = await api.pickFile({
                title: opts?.title,
                save: opts?.save,
                filetypes: opts?.filetypes,
              });
              return resp.data.data ?? null;
            } catch (e: any) {
              const errMsg = e?.response?.data?.msg ?? e.message ?? String(e);
              setLogs(v => [...v, { text: `❌ 选择文件失败: ${errMsg}`, level: 'error' }]);
              return null;
            }
          }}
        />
      {(selected.data.nodeType === 'window_action' || ['vision_action', 'desktop_action', 'ocr_locate', 'orb_locate', 'dom_locate'].includes(selected.data.nodeType)) && (
        <div className="vision-tools" style={{ marginTop: 8 }}>
          <button onClick={async () => {
            try {
              setLogs(v => [...v, { text: '🔍 正在获取窗口列表...', level: 'info' }]);
              const resp = await api.listWindows();
              const windows = resp.data.data;
              if (!windows?.length) { setLogs(v => [...v, { text: '❌ 没有可见窗口', level: 'warning' }]); return; }
              setWindowPicker({ open: true, windows, keyword: '' });
            } catch (e: any) {
              setLogs(v => [...v, { text: `❌ 获取窗口列表失败: ${e.message ?? e}`, level: 'error' }]);
            }
          }}>选择窗口</button>
          {selected.data.nodeType === 'window_action' && (
            <button onClick={async () => {
              try {
                const resp = await api.windowForeground();
                if (resp.data.data) {
                  setLogs(v => [...v, { text: `🪟 当前前台窗口: ${resp.data.data.title}`, level: 'info' }]);
                  updateNode(selected.id, { config: { ...selected.data.config, title: resp.data.data.title } });
                }
              } catch (e: any) {
                setLogs(v => [...v, { text: `❌ 获取前台窗口失败: ${e.message ?? e}`, level: 'error' }]);
              }
            }}>获取当前前台窗口</button>
          )}
        </div>
      )}
      {selected.data.nodeType === 'browser_action' && (
        <div className="vision-tools" style={{ marginTop: 8 }}>
          {/* 拾取元素：在已连接浏览器中 hover 高亮、点击生成 CSS 选择器 */}
          <button onClick={async () => {
            const cfg = getCfg();
            try {
              setLogs(v => [...v, { text: '🎯 拾取元素：请切换到浏览器，移动鼠标高亮元素后点击（按 Esc 取消）', level: 'info' }]);
              const resp = await api.pickElement({ timeoutMs: 90000 });
              const picked = resp.data?.data?.picked;
              if (!picked) { setLogs(v => [...v, { text: '⏹ 拾取元素已取消', level: 'warning' }]); return; }
              const sel = (picked as any).selector;
              const tag = (picked as any).tagName;
              const text = (picked as any).text;
              const cands = (picked as any).candidates ?? [];
              setLogs(v => [...v, { text: `✅ 已拾取元素 <${tag}> "${text}"`, level: 'info' }]);
              if (cands.length > 1) {
                const lines = cands.map((c: any) => `  · [${c.score}] ${c.selector}  (${c.reason})`);
                setLogs(v => [...v, { text: `候选选择器：\n${lines.join('\n')}`, level: 'info' }]);
              }
              updateNode(selected.id, { config: { ...cfg, selector: sel } });
            } catch (e: any) {
              const errMsg = e?.response?.data?.msg ?? e.message ?? String(e);
              setLogs(v => [...v, { text: `❌ 拾取元素失败: ${errMsg}（请先确保浏览器会话已启动）`, level: 'error' }]);
            }
          }}>拾取元素</button>
          {/* 获取当前页面 URL：一键填入 url 字段（navigate 动作时使用） */}
          <button onClick={async () => {
            const cfg = getCfg();
            try {
              const resp = await api.currentPageUrl();
              const info = resp.data?.data;
              if (!info?.url) { setLogs(v => [...v, { text: '❌ 当前页面 URL 为空', level: 'warning' }]); return; }
              setLogs(v => [...v, { text: `🔗 当前页面 URL: ${info.url}${info.title ? `（标题：${info.title}）` : ''}`, level: 'info' }]);
              updateNode(selected.id, { config: { ...cfg, url: info.url } });
            } catch (e: any) {
              const errMsg = e?.response?.data?.msg ?? e.message ?? String(e);
              setLogs(v => [...v, { text: `❌ 获取当前 URL 失败: ${errMsg}（请先确保浏览器会话已启动）`, level: 'error' }]);
            }
          }}>获取当前页面URL</button>
        </div>
      )}
      {selected.data.nodeType === 'http_request' && (
        <div className="vision-tools" style={{ marginTop: 8 }}>
          <button onClick={() => setGenericModal({ title: '选择 HTTP 模板', kind: 'pick', items: [
            { id: '1', label: 'GET JSON API' }, { id: '2', label: 'POST JSON' }, { id: '3', label: 'PUT 更新' }, { id: '4', label: 'DELETE 删除' },
            { id: '5', label: 'Basic 认证' }, { id: '6', label: 'Bearer Token' }, { id: '7', label: '表单提交' }, { id: '8', label: '文件下载' },
          ], onPick: (t) => {
            const cfg = getCfg();
            const templates: Record<string, any> = {
              '1': { method: 'GET', headers: { 'Accept': 'application/json' }, json: '', body: '', params: {} },
              '2': { method: 'POST', headers: { 'Content-Type': 'application/json', 'Accept': 'application/json' }, json: '{\n  "key": "value"\n}', body: '' },
              '3': { method: 'PUT', headers: { 'Content-Type': 'application/json' }, json: '{\n  "id": {{id}},\n  "name": "{{name}}"\n}', body: '' },
              '4': { method: 'DELETE', headers: {}, json: '', body: '', params: {} },
              '5': { method: 'GET', headers: { 'Authorization': 'Basic {{base64(user:pass)}}', 'Accept': 'application/json' }, json: '', body: '' },
              '6': { method: 'GET', headers: { 'Authorization': 'Bearer {{token}}', 'Accept': 'application/json' }, json: '', body: '' },
              '7': { method: 'POST', headers: { 'Content-Type': 'application/x-www-form-urlencoded' }, body: 'field1={{value1}}&field2={{value2}}', json: '' },
              '8': { method: 'GET', headers: { 'Accept': 'application/octet-stream' }, json: '', body: '', outputVariable: 'httpResponse' },
            };
            const tpl = templates[t];
            if (!tpl) { setLogs(v => [...v, { text: '⚠ 无效的模板序号', level: 'warning' }]); return; }
            updateNode(selected.id, { config: { ...cfg, ...tpl } });
            setLogs(v => [...v, { text: `✅ 已应用 HTTP 模板 #${t}`, level: 'info' }]);
          } })}>插入模板</button>
          <button onClick={() => {
            const cfg = getCfg();
            const errors: string[] = [];
            if (!cfg.url || !/^https?:\/\//.test(cfg.url)) errors.push('URL 未填或不以 http(s):// 开头');
            for (const key of ['params', 'headers', 'json']) {
              const v = cfg[key];
              if (v && typeof v === 'string' && v.trim()) {
                try { JSON.parse(v); } catch { errors.push(`${key} 不是合法 JSON`); }
              } else if (v && typeof v === 'object') {
                try { JSON.stringify(v); } catch { errors.push(`${key} 无法序列化`); }
              }
            }
            if (cfg.body && cfg.json) errors.push('body 与 json 不能同时使用');
            if (errors.length) setLogs(v => [...v, { text: `⚠ HTTP 配置校验：\n${errors.map(e => '  · ' + e).join('\n')}`, level: 'warning' }]);
            else setLogs(v => [...v, { text: '✅ HTTP 配置校验通过', level: 'info' }]);
          }}>格式校验</button>
        </div>
      )}
      {(selected.data.nodeType === 'js_script' || selected.data.nodeType === 'python_script') && (
        <div className="vision-tools" style={{ marginTop: 8 }}>
          <button onClick={() => {
            const isJs = selected.data.nodeType === 'js_script';
            const cfg = getCfg();
            const jsSnippets: Record<string, string> = {
              '1': "// 读取/修改工作流变量\nconst a = variables.get('a', 0);\nconst b = variables.get('b', 0);\nvariables.set('sum', a + b);\nresult = a + b;",
              '2': "// 条件判断\nconst value = variables.get('status', '');\nif (value === 'success') {\n  variables.set('next', 'step2');\n  result = 'go step2';\n} else {\n  variables.set('next', 'retry');\n  result = 'retry';\n}",
              '3': "// 循环处理列表\nconst items = variables.get('items', []);\nconst results = [];\nfor (const item of items) {\n  results.push(item.name);\n}\nvariables.set('names', results);\nresult = results;",
              '4': "// 字符串处理\nconst text = variables.get('text', '');\nconst trimmed = text.trim();\nconst replaced = trimmed.replace(/\\s+/g, ' ');\nvariables.set('cleanText', replaced);\nresult = replaced;",
              '5': "// 日期时间\nconst now = new Date();\nconst ts = now.getTime();\nconst iso = now.toISOString();\nvariables.set('timestamp', ts);\nvariables.set('isoTime', iso);\nresult = { ts, iso };",
              '6': "// HTTP 请求（沙箱需关闭）\nconst resp = await fetch('https://api.example.com/data', {\n  headers: { 'Authorization': 'Bearer ' + variables.get('token', '') }\n});\nconst data = await resp.json();\nvariables.set('apiData', data);\nresult = data;",
              '7': "// JSON 解析\nconst str = variables.get('jsonStr', '{}');\ntry {\n  const obj = JSON.parse(str);\n  variables.set('parsed', obj);\n  result = obj;\n} catch (e) {\n  result = { error: String(e) };\n}",
              '8': "// 等待延时\nconst ms = variables.get('delayMs', 1000);\nawait new Promise(r => setTimeout(r, ms));\nresult = 'waited ' + ms + 'ms';",
            };
            const pySnippets: Record<string, string> = {
              '1': "# 读取/修改工作流变量\na = variables.get('a', 0)\nb = variables.get('b', 0)\nvariables['sum'] = a + b\nresult = a + b",
              '2': "# 条件判断\nvalue = variables.get('status', '')\nif value == 'success':\n    variables['next'] = 'step2'\n    result = 'go step2'\nelse:\n    variables['next'] = 'retry'\n    result = 'retry'",
              '3': "# 循环处理列表\nitems = variables.get('items', [])\nresults = []\nfor item in items:\n    results.append(item.get('name', ''))\nvariables['names'] = results\nresult = results",
              '4': "# 字符串处理\ntext = variables.get('text', '')\ntrimmed = text.strip()\nimport re\nreplaced = re.sub(r'\\s+', ' ', trimmed)\nvariables['cleanText'] = replaced\nresult = replaced",
              '5': "# 日期时间\nfrom datetime import datetime\nnow = datetime.now()\nvariables['timestamp'] = int(now.timestamp())\nvariables['isoTime'] = now.isoformat()\nresult = {'ts': variables['timestamp'], 'iso': variables['isoTime']}",
              '6': "# JSON 解析\nimport json\ns = variables.get('jsonStr', '{}')\ntry:\n    obj = json.loads(s)\n    variables['parsed'] = obj\n    result = obj\nexcept Exception as e:\n    result = {'error': str(e)}",
              '7': "# 字典操作\nd = variables.get('config', {})\nd.setdefault('newKey', 'defaultValue')\nfor k, v in list(d.items()):\n    if v is None:\n        del d[k]\nvariables['config'] = d\nresult = d",
              '8': "# 列表操作\nlst = variables.get('items', [])\n# 去重保序\nseen = set()\nunique = [x for x in lst if not (x in seen or seen.add(x))]\n# 排序\nsorted_lst = sorted(unique, key=lambda x: x.get('order', 0) if isinstance(x, dict) else x)\nvariables['processed'] = sorted_lst\nresult = sorted_lst",
            };
            const labels = isJs ? ['读取/修改变量', '条件判断', '循环处理列表', '字符串处理', '日期时间', 'HTTP 请求（fetch）', 'JSON 解析', '等待延时'] : ['读取/修改变量', '条件判断', '循环处理列表', '字符串处理', '日期时间', 'JSON 解析', '字典操作', '列表操作'];
            setGenericModal({ title: `选择 ${isJs ? 'JS' : 'Python'} 代码片段`, kind: 'pick', items: labels.map((label, i) => ({ id: String(i + 1), label })), onPick: (t) => {
              const snippets = isJs ? jsSnippets : pySnippets;
              const snippet = snippets[t];
              if (!snippet) { setLogs(v => [...v, { text: '⚠ 无效的片段序号', level: 'warning' }]); return; }
              const cur = cfg.code ?? '';
              updateNode(selected.id, { config: { ...cfg, code: cur ? cur + '\n\n' + snippet : snippet } });
              setLogs(v => [...v, { text: `✅ 已插入 ${isJs ? 'JS' : 'Python'} 代码片段 #${t}`, level: 'info' }]);
            } });
          }}>插入代码片段</button>
          <button onClick={() => {
            const cfg = getCfg();
            const code = cfg.code ?? '';
            const issues: string[] = [];
            if (!code.trim()) issues.push('代码为空');
            if (selected.data.nodeType === 'js_script' && cfg.sandbox && /\b(fetch|XMLHttpRequest|WebSocket|localStorage|indexedDB|require|import)\b/.test(code)) {
              issues.push('沙箱模式下使用了网络/存储/模块 API（fetch、localStorage、require 等），请关闭沙箱或改用其他方式');
            }
            if (selected.data.nodeType === 'python_script' && cfg.sandbox && /\b(open|os\.|subprocess|import\s+(os|subprocess|socket|shutil))\b/.test(code)) {
              issues.push('沙箱模式下使用了文件/系统/网络 API（open、os、subprocess 等），请关闭沙箱或改用其他方式');
            }
            if (issues.length) setLogs(v => [...v, { text: `⚠ 代码检查：\n${issues.map(i => '  · ' + i).join('\n')}`, level: 'warning' }]);
            else setLogs(v => [...v, { text: '✅ 代码检查通过', level: 'info' }]);
          }}>代码检查</button>
        </div>
      )}
      </div>
    )}
    <label className="checkbox" style={{ marginTop: 12 }}><input type="checkbox" checked={Boolean(selected.data.breakpoint)} onChange={e => updateNode(selected.id, { breakpoint: e.target.checked })}/>普通断点</label>
    <div className="conditional-box"><label className="checkbox"><input type="checkbox" checked={Boolean(selected.data.conditionalBreakpoint?.enabled)} onChange={e => updateNode(selected.id, { conditionalBreakpoint: { ...(selected.data.conditionalBreakpoint ?? { variable: '', operator: 'equals' }), enabled: e.target.checked } })}/>条件断点</label>{selected.data.conditionalBreakpoint?.enabled && <><input placeholder="变量路径" value={selected.data.conditionalBreakpoint.variable} onChange={e => updateNode(selected.id, { conditionalBreakpoint: { ...selected.data.conditionalBreakpoint!, variable: e.target.value } })}/><select value={selected.data.conditionalBreakpoint.operator} onChange={e => updateNode(selected.id, { conditionalBreakpoint: { ...selected.data.conditionalBreakpoint!, operator: e.target.value } })}><option value="equals">等于</option><option value="contains">包含</option><option value="gt">大于</option><option value="gte">大于等于</option><option value="lt">小于</option><option value="lte">小于等于</option><option value="truthy">为真</option><option value="expression">表达式</option></select><input placeholder="比较值/表达式" value={String(selected.data.conditionalBreakpoint.value ?? selected.data.conditionalBreakpoint.expression ?? '')} onChange={e => updateNode(selected.id, { conditionalBreakpoint: selected.data.conditionalBreakpoint?.operator === 'expression' ? { ...selected.data.conditionalBreakpoint!, expression: e.target.value } : { ...selected.data.conditionalBreakpoint!, value: e.target.value } })}/></>}</div>
    <details className="json-advanced" open={showJson} onToggle={e => setShowJson((e.target as HTMLDetailsElement).open)}>
      <summary>⚙ 高级：JSON 配置</summary>
      <textarea value={draft} onChange={e => setDraft(e.target.value)} onBlur={() => { try { updateNode(selected.id, { config: JSON.parse(draft) }); } catch { setDraft(JSON.stringify(selected.data.config, null, 2)); } }}/>
    </details></> : <p>选择一个或多个节点。批量修改会作用于当前选择。</p>}{preview && <div className="preview-modal" onClick={() => setPreview(undefined)}><img src={`data:image/png;base64,${preview}`}/></div>}
    {previewLoading && <div className="preview-modal" onClick={() => setPreviewLoading(false)}><div className="preview-loading"><span className="spinner"/><p>素材加载中，请稍候…</p></div></div>}{windowPicker.open && (
      <div className="preview-modal" onClick={() => setWindowPicker({ open: false, windows: [], keyword: '' })}>
        <div className="window-picker" onClick={e => e.stopPropagation()}>
          <h3 style={{ margin: 0, marginBottom: 10 }}>🪟 选择窗口</h3>
          <input
            className="form-input"
            placeholder="🔍 输入关键词过滤窗口..."
            value={windowPicker.keyword}
            onChange={e => setWindowPicker({ ...windowPicker, keyword: e.target.value })}
            style={{ marginBottom: 10 }}
            autoFocus
          />
          <div className="window-list">
            {windowPicker.windows
              .filter((w: any) => !windowPicker.keyword || w.title.toLowerCase().includes(windowPicker.keyword.toLowerCase()))
              .map((w: any) => (
                <div
                  key={w.hwnd}
                  className="window-item"
                  onClick={() => {
                    if (selected) {
                      const isWindowAction = selected.data.nodeType === 'window_action';
                      if (isWindowAction) {
                        updateNode(selected.id, { config: { ...selected.data.config, title: w.title } });
                      } else {
                        updateNode(selected.id, { config: { ...selected.data.config, window: JSON.stringify({ title: w.title }) } });
                      }
                      setLogs(v => [...v, { text: `✅ 窗口已选择：${w.title}`, level: 'info' }]);
                    }
                    setWindowPicker({ open: false, windows: [], keyword: '' });
                  }}
                >
                  <span className="window-title">{w.title}</span>
                  <span className="window-class">{w.class_name}</span>
                </div>
              ))}
          </div>
          <div style={{ marginTop: 10, textAlign: 'right' }}>
            <button onClick={() => setWindowPicker({ open: false, windows: [], keyword: '' })}>取消</button>
          </div>
        </div>
      </div>
    )}{genericModal && <GenericModalBox modal={genericModal} input={genericInput} setInput={setGenericInput} onClose={() => setGenericModal(null)}/>}</div>;
}

function Workspace() {
  const nodes = useStore(s => s.nodes);
  const edges = useStore(s => s.edges);
  const selectedIds = useStore(s => s.selectedIds);
  const selectedId = useStore(s => s.selectedId);
  const workflowName = useStore(s => s.workflowName);
  const workflowId = useStore(s => s.workflowId);
  const globalVars = useStore(s => s.globalVars);
  const variableTypes = useStore(s => s.variableTypes);
  const config = useStore(s => s.config);
  const metadata = useStore(s => s.metadata);
  const clipboard = useStore(s => s.clipboard);
  const filePath = useStore(s => s.filePath);
  const setSelected = useStore(s => s.setSelected);
  const onNodesChange = useStore(s => s.onNodesChange);
  const onEdgesChange = useStore(s => s.onEdgesChange);
  const onConnect = useStore(s => s.onConnect);
  const addNode = useStore(s => s.addNode);
  const updateNode = useStore(s => s.updateNode);
  const patchSelectedConfig = useStore(s => s.patchSelectedConfig);
  const load = useStore(s => s.load);
  const serialize = useStore(s => s.serialize);
  const setPath = useStore(s => s.setPath);
  const markSaved = useStore(s => s.markSaved);
  const dirty = useStore(s => s.dirty);
  const appendRecorded = useStore(s => s.appendRecorded), appendSystemRecorded = useStore(s => s.appendSystemRecorded);
  const copySelection = useStore(s => s.copySelection);
  const pasteSelection = useStore(s => s.pasteSelection);
  const deleteSelection = useStore(s => s.deleteSelection);
  const autoLayout = useStore(s => s.autoLayout);
  const copyRoi = useStore(s => s.copyRoi);
  const pasteRoi = useStore(s => s.pasteRoi);
  const undo = useStore(s => s.undo);
  const redo = useStore(s => s.redo);
  const pastLen = useStore(s => s.past.length);
  const futureLen = useStore(s => s.future.length);
  const commitHistory = useStore(s => s.commitHistory);

  const s = useStore.getState();

  const flow = useReactFlow(), [logs, setLogs] = useState<LogItem[]>([]), [status, setStatus] = useState('idle'), [recording, setRecording] = useState(false), [systemRecording, setSystemRecording] = useState(false), [systemBusy, setSystemBusy] = useState(false), [probing, setProbing] = useState(false), [panel, setPanel] = useState<Panel>('inspector'), [query, setQuery] = useState(''), [preview, setPreview] = useState<string>(), [launchInfo, setLaunchInfo] = useState<any>(null), [launchWaiting, setLaunchWaiting] = useState(false), [fileMenuOpen, setFileMenuOpen] = useState(false), [leftOpen, setLeftOpen] = useState(true), [rightOpen, setRightOpen] = useState(true), [logsOpen, setLogsOpen] = useState(true), [logsHeight, setLogsHeight] = useState(190), [pwModal, setPwModal] = useState<{ mode: 'encrypt' } | { mode: 'decrypt'; content: string; path?: string } | null>(null), [pwValue, setPwValue] = useState(''), [pwReadonly, setPwReadonly] = useState(false), [genericModal, setGenericModal] = useState<GenericModal>(null), [genericInput, setGenericInput] = useState(''); const locale = (config.locale ?? 'zh-CN') as Locale; const nodeTypes = useMemo(() => ({ rpa: RpaNodeView }), []);
  useEffect(() => {
    let off: (() => void) | undefined;
    let prevVisionOk = false;
    const apply = (info: any) => {
      if (!info || info.mode !== 'packaged') { setLaunchInfo(info || null); return; }
      setLaunchInfo(info);
      if (!prevVisionOk && info.vision?.ok) setLogs(v => [...v, { text: '✅ 后端服务已就绪', level: 'success' }]);
      prevVisionOk = !!info.vision?.ok;
    };
    if (window.mixedRpa?.getLaunchState) window.mixedRpa.getLaunchState().then(apply).catch(() => {});
    if (window.mixedRpa?.onLaunchReady) off = window.mixedRpa.onLaunchReady(apply);
    const t = setInterval(() => { if (window.mixedRpa?.getLaunchState) window.mixedRpa.getLaunchState().then(apply).catch(() => {}); }, 5000);
    // 后端 90s 仍未就绪时输出警告日志，不阻塞 UI
    const to = setTimeout(() => {
      if (!prevVisionOk) setLogs(v => [...v, { text: '⚠️ 后端服务启动超时，请检查日志或重启软件', level: 'error' }]);
    }, 90_000);
    return () => { off?.(); clearInterval(t); clearTimeout(to); };
  }, []);
  // 未保存退出保护：把画布 dirty 状态同步给主进程；主进程拦截关闭后弹"保存并退出/放弃退出"确认框
  useEffect(() => { window.mixedRpa?.setDirty?.(dirty); }, [dirty]);
  useEffect(() => {
    const off = window.mixedRpa?.onCloseRequest?.(() => {
      setGenericModal({ title: '退出确认', kind: 'confirm', label: '当前画布还有未保存的修改，是否先保存再退出？', confirmText: '保存并退出', cancelText: '不保存，直接退出', onConfirm: () => { void (async () => {
        // 不依赖闭包 save（可能拿到旧 filePath），直接从 store 取最新状态执行保存
        const st = useStore.getState();
        const content = JSON.stringify(st.serialize(), null, 2);
        let savedPath = st.filePath;
        try {
          if (window.mixedRpa?.saveWorkflow) {
            savedPath = (await window.mixedRpa.saveWorkflow(content, savedPath)) ?? undefined;
            if (!savedPath) return; // 用户取消保存对话框 → 保持窗口不退出
          } else if (savedPath) {
            await api.writeFile(savedPath, content);
          } else {
            const resp = await api.pickFile({ title: '保存工作流', filetypes: [['Mixed-RPA Workflow', '*.json'], ['所有文件', '*.*']], save: true });
            savedPath = resp.data?.data ?? undefined;
            if (!savedPath) return;
            await api.writeFile(savedPath, content);
          }
          if (savedPath !== st.filePath) st.setPath(savedPath);
          st.markSaved();
          window.mixedRpa?.confirmClose?.();
        } catch (e: any) {
          setLogs(v => [...v, { text: `保存失败: ${e?.response?.data?.msg ?? e.message ?? e}`, level: 'error' }]);
        }
      })(); }, onCancel: () => window.mixedRpa?.confirmClose?.() });
    });
    return () => off?.();
  }, []);

  const onSelectionChange = useCallback(({ nodes: selNodes, edges: selEdges }: { nodes: any[]; edges: any[] }) => {
    const ids = selNodes.map(n => n.id);
    const eids = (selEdges ?? []).map(e => e.id);
    const state = useStore.getState();
    if (state.selectedId === ids[0] && state.selectedIds.length === ids.length && ids.every((id, i) => id === state.selectedIds[i]) && state.selectedEdgeIds.length === eids.length && eids.every((id, i) => id === state.selectedEdgeIds[i])) return;
    setSelected(ids, eids);
  }, [setSelected]);
  useEffect(() => {
    // 实时运行日志 WebSocket。⚠️ 打包版窗口在服务就绪前就会加载（main.ts 并行启动服务），
    // 首次连接可能被拒（workflow-service 尚未监听 8765），因此必须带自动重连：
    // 断开/失败后按 1s→2s→4s→8s→10s 退避重试，连接成功后重置退避，保证运行日志不丢。
    let socket: WebSocket | null = null;
    let disposed = false;
    let timer: ReturnType<typeof setTimeout> | undefined;
    let attempt = 0;
    const onEvent = (event: any) => {
      if (event.event === 'runtime.log') setLogs(x => [...x.slice(-999), { text: `[${event.data.level}] ${event.data.message}`, nodeId: event.data.nodeId, level: event.data.level }]);
      if (['runtime.snapshot', 'runtime.finished', 'runtime.status'].includes(event.event)) setStatus(String(event.data.status ?? 'idle'));
      if (event.event === 'node.started') setLogs(x => [...x.slice(-999), { text: `▶ ${event.data.nodeId}`, nodeId: event.data.nodeId }]);
    };
    const schedule = () => {
      if (disposed) return;
      const delay = Math.min(1000 * 2 ** attempt, 10000);
      attempt += 1;
      timer = setTimeout(open, delay);
    };
    const open = () => {
      if (disposed) return;
      try { socket = connect(onEvent); } catch { socket = null; }
      if (!socket) { schedule(); return; }
      socket.onopen = () => { attempt = 0; };
      socket.onclose = () => { socket = null; schedule(); };
      socket.onerror = () => { try { socket?.close(); } catch { } };
    };
    open();
    return () => { disposed = true; if (timer) clearTimeout(timer); try { socket?.close(); } catch { } };
  }, []);
  useEffect(() => { const key = (e: KeyboardEvent) => { const target = e.target as HTMLElement; if (['INPUT','TEXTAREA','SELECT'].includes(target.tagName)) return; if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'c') { if (target.closest('.log-list')) return; const sel = window.getSelection(); const hasTextSel = !!(sel && sel.toString().length > 0); if (hasTextSel) { return; } e.preventDefault(); copySelection(); } if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'v') { if (['INPUT','TEXTAREA'].includes(target.tagName)) return; if (target.isContentEditable) return; e.preventDefault(); pasteSelection(); } if ((e.ctrlKey || e.metaKey) && !e.shiftKey && e.key.toLowerCase() === 'z') { if (['INPUT','TEXTAREA'].includes(target.tagName) || target.isContentEditable) return; e.preventDefault(); undo(); } if ((e.ctrlKey || e.metaKey) && (e.key.toLowerCase() === 'y' || (e.shiftKey && e.key.toLowerCase() === 'z'))) { if (['INPUT','TEXTAREA'].includes(target.tagName) || target.isContentEditable) return; e.preventDefault(); redo(); } if (e.key === 'Delete' || e.key === 'Backspace') { if (['INPUT','TEXTAREA','SELECT'].includes(target.tagName) || target.isContentEditable) return; deleteSelection(); } }; addEventListener('keydown', key); return () => removeEventListener('keydown', key); }, [copySelection, pasteSelection, deleteSelection, undo, redo]);
  useEffect(() => {
    const cm = (e: MouseEvent) => {
      const t = e.target as HTMLElement;
      if (!t.closest('.react-flow') && !t.closest('.react-flow__pane') && !t.closest('.react-flow__edge') && !t.closest('.react-flow__node')) return;
      e.preventDefault();
      const edgeEl = t.closest('.react-flow__edge');
      const nodeEl = t.closest('.react-flow__node');
      const state = useStore.getState();
      if (edgeEl) {
        const edgeId = edgeEl.getAttribute('data-id') || edgeEl.getAttribute('class')?.match(/react-flow__edge-(\S+)/)?.[1];
        const match = state.edges.find(ed => edgeEl.textContent?.includes(ed.id) || edgeId === ed.id);
        if (match) {
          state.setSelected([], [match.id]);
          state.deleteSelection();
        } else if (state.edges.length === 1) {
          state.setSelected([], state.edges.map(ed => ed.id));
          state.deleteSelection();
        }
      } else if (nodeEl) {
        const nodeId = nodeEl.getAttribute('data-id');
        if (nodeId) {
          state.setSelected([nodeId], []);
          state.deleteSelection();
        }
      }
    };
    addEventListener('contextmenu', cm);
    return () => removeEventListener('contextmenu', cm);
  }, []);
  const search = () => { const node = nodes.find(n => `${n.data.label} ${n.data.note ?? ''} ${(n.data.tags ?? []).join(' ')}`.toLowerCase().includes(query.toLowerCase())); if (node) { setSelected([node.id]); void flow.fitView({ nodes: [node], duration: 400, padding: .8 }); } };
  const save = async (): Promise<boolean> => {
    const content = JSON.stringify(serialize(), null, 2);
    let savedPath = filePath;
    try {
      if (window.mixedRpa?.saveWorkflow) {
        // Electron 环境：已导入/已保存过（有路径）→ 直接覆盖该文件；新建（无路径）→ 弹保存对话框
        savedPath = (await window.mixedRpa.saveWorkflow(content, savedPath)) ?? undefined;
        if (!savedPath) return false; // 用户取消对话框
      } else if (savedPath) {
        // 浏览器/预览模式：有路径 → 直接写回导入的那个文件
        await api.writeFile(savedPath, content);
      } else {
        // 无路径 → 系统保存对话框选择路径后写入
        const resp = await api.pickFile({ title: '保存工作流', filetypes: [['Mixed-RPA Workflow', '*.json'], ['所有文件', '*.*']], save: true });
        savedPath = resp.data?.data ?? undefined;
        if (!savedPath) return false;
        await api.writeFile(savedPath, content);
      }
      if (savedPath !== filePath) setPath(savedPath);
      markSaved();
      setLogs(v => [...v, { text: `💾 已保存到 ${savedPath}`, level: 'info' }]);
      return true;
    } catch (e: any) {
      setLogs(v => [...v, { text: `保存失败: ${e?.response?.data?.msg ?? e.message ?? e}`, level: 'error' }]);
      return false;
    }
  };
  // 新建空白画布（历史栈清空，未保存状态清零）
  const newWorkflow = () => {
    const empty: Workflow = {
      schemaVersion: '2.0', workflowName: '未命名流程', workflowId: crypto.randomUUID(),
      createTime: new Date().toISOString(), updateTime: new Date().toISOString(),
      nodes: [{ id: 'start-1', type: 'start', name: '开始', config: {}, position: { x: 100, y: 100 } }],
      connections: [], globalVars: {}, variableTypes: {}, config: { defaultVisionOrder: ['ocr', 'orb'], browserHeadless: false, maxSteps: 10000 }, assetManifest: {}, metadata: {},
    };
    load(empty);
    setLogs(v => [...v, { text: '🆕 已新建空白画布', level: 'info' }]);
    void flow.fitView({ duration: 400, padding: .2 });
  };
  // 新建入口：已保存直接新建；未保存则弹模态框询问是否先保存（保存失败则中止）
  const createNew = () => {
    if (dirty) {
      setGenericModal({ title: '新建画布', kind: 'confirm', label: '当前项目有未保存的修改，是否先保存？', confirmText: '先保存再新建', cancelText: '不保存，直接新建', onConfirm: () => { void save().then(ok => { if (ok) newWorkflow(); }); }, onCancel: () => newWorkflow() });
    } else {
      newWorkflow();
    }
  };
  // 录制停止后的落点选择：有事件时弹模态框询问「追加到当前画布 / 清空画布仅保留本次录制（视为新项目）」
  const appendOrNew = (events: any[], appendFn: (e: any[]) => void) => {
    if (!events.length) return;
    setGenericModal({ title: '录制完成', kind: 'confirm', label: `已捕获 ${events.length} 个录制事件。`, confirmText: '追加到当前画布', cancelText: '清空画布，仅保留本次录制', onConfirm: () => appendFn(events), onCancel: () => { newWorkflow(); appendFn(events); } });
  };
  const open = async () => {
    let file: { path: string; content: string } | null = null;
    if (window.mixedRpa?.openWorkflow) {
      file = await window.mixedRpa.openWorkflow();
    } else {
      file = await new Promise(resolve => {
        const input = document.createElement('input');
        input.type = 'file';
        input.accept = '.json,.mrpa';
        input.onchange = () => {
          const f = input.files?.[0];
          if (!f) { resolve(null); return; }
          const reader = new FileReader();
          reader.onload = () => resolve({ path: f.name, content: String(reader.result) });
          reader.readAsText(f);
        };
        input.oncancel = () => resolve(null);
        input.click();
      });
    }
    if (!file) return;
    try {
      const raw = JSON.parse(file.content);
      let wf: Workflow | null = null;
      if (raw && Array.isArray(raw.nodes)) {
        if (Array.isArray(raw.connections)) {
          wf = raw as Workflow;
        } else if (Array.isArray(raw.edges)) {
          const isRNodeFormat = raw.nodes[0]?.type === 'rpa' && raw.nodes[0]?.data;
          if (isRNodeFormat) {
            wf = {
              schemaVersion: raw.schemaVersion ?? '2.0',
              workflowName: raw.workflowName ?? file!.path.replace(/\.[^.]+$/, ''),
              workflowId: raw.workflowId ?? crypto.randomUUID(),
              createTime: raw.createTime ?? new Date().toISOString(),
              updateTime: raw.updateTime ?? new Date().toISOString(),
              nodes: raw.nodes.map((n: any) => ({
                id: n.id, type: n.data.nodeType, name: n.data.label,
                config: n.data.config ?? {}, position: n.position,
                breakpoint: n.data.breakpoint, conditionalBreakpoint: n.data.conditionalBreakpoint,
                note: n.data.note, color: n.data.color, tags: n.data.tags
              })),
              connections: raw.edges.map((e: any) => ({
                id: e.id, source: e.source, target: e.target,
                sourceHandle: e.sourceHandle, targetHandle: e.targetHandle
              })),
              globalVars: raw.globalVars ?? {}, variableTypes: raw.variableTypes ?? {},
              config: raw.config ?? {}, assetManifest: raw.assetManifest ?? {}, metadata: raw.metadata ?? {}
            };
          } else {
            wf = { ...raw, connections: raw.edges } as Workflow;
          }
        }
      }
      if (!wf) {
        try {
          const resp = await api.importWorkflow(raw);
          wf = resp.data?.data?.workflow as Workflow;
        } catch (e: any) {
          setLogs(v => [...v, { text: `导入 API 失败: ${e.message ?? e}，尝试直接加载`, level: 'warning' }]);
        }
      }
      if (wf) {
        load(wf, file.path);
        setLogs(v => [...v, { text: `已导入: ${file.path} (${wf.nodes.length} 个节点)`, level: 'info' }]);
        void flow.fitView({ duration: 400, padding: .2 });
        return;
      }
      throw new Error('无法识别的工作流格式');
    } catch (e: any) {
      setLogs(v => [...v, { text: `导入失败: ${e.message ?? e}`, level: 'error' }]);
      // 可能是加密工作流（Electron 不支持 window.prompt，改用自定义模态框输入密码）
      setPwValue('');
      setPwModal({ mode: 'decrypt', content: file!.content, path: file!.path });
    }
  };
  // 加密导出：弹出密码模态框（替代 Electron 不支持的 window.prompt）
  const encrypted = () => { setPwValue(''); setPwReadonly(false); setPwModal({ mode: 'encrypt' }); };
  // 确认加密导出
  const doEncrypt = async () => {
    if (!pwValue || !pwModal || pwModal.mode !== 'encrypt') return;
    const pw = pwValue, readonly = pwReadonly;
    setPwModal(null);
    try {
      const result = (await api.encrypt(serialize(), pw, readonly)).data.data.payload;
      download(`${workflowName}.mrpa`, result, 'application/octet-stream');
      setLogs(v => [...v, { text: '🔐 已导出加密流程，请妥善保管密码', level: 'info' }]);
    } catch (e: any) {
      setLogs(v => [...v, { text: `加密失败: ${e.message ?? e}`, level: 'error' }]);
    }
  };
  // 确认解密导入
  const doDecrypt = async () => {
    if (!pwValue || !pwModal || pwModal.mode !== 'decrypt') return;
    const pw = pwValue, content = pwModal.content, path = pwModal.path;
    setPwModal(null);
    try {
      const result = (await api.decrypt(content.trim(), pw)).data.data;
      const wf = result.workflow as Workflow;
      wf.metadata = { ...(wf.metadata ?? {}), securityPolicy: result.policy };
      load(wf, path);
      void flow.fitView({ duration: 400, padding: .2 });
      setLogs(v => [...v, { text: `已解密导入: ${path ?? ''}`, level: 'info' }]);
    } catch (e2: any) {
      setLogs(v => [...v, { text: `解密失败: ${e2.message ?? e2}`, level: 'error' }]);
      alert(`导入失败: ${e2.message ?? e2}`);
    }
  };
  const doExport = (embedded: boolean) => { void api.exportWorkflow(serialize(), embedded ? 'embedded' : 'reference').then(x => { const result = x.data.data.workflow; download(`${workflowName}.json`, JSON.stringify(result, null, 2)); }); };
  const exportJson = () => { setGenericModal({ title: '导出工作流', kind: 'confirm', label: '是否内嵌素材？「仅引用」将只导出素材 ID。', confirmText: '内嵌素材', cancelText: '仅引用素材 ID', onConfirm: () => doExport(true), onCancel: () => doExport(false) }); };
  const record = async () => {
    if (recording) {
      try {
        const result = await api.recorderStop();
        const events = result.data.data.events;
        const diag = result.data.data.diagnostics;
        const opt = result.data.data.optimization ?? {};
        appendOrNew(events, appendRecorded);
        setRecording(false);
        setLogs(v => [...v, { text: `■ 已生成 ${events.length} 个录制事件；不稳定定位 ${opt.unstableEvents ?? 0} 个`, level: events.length ? 'info' : 'warning' }]);
        // 0 事件时展示诊断：哪个标签页已注入录制脚本、有几个标签页/框架
        if (diag && diag.pages) {
          for (const p of diag.pages) setLogs(v => [...v, { text: `  页面[注入:${p.injected ? '是' : '否'}][框架:${p.frames}] ${p.url}`, level: 'info' }]);
          if (events.length === 0) {
            setLogs(v => [...v, { text: '  未捕获到事件，常见原因：操作发生在浏览器外部（地址栏/扩展/书签）、点击了空白/无特征元素、页面加载前就操作。可改用「系统录制」捕获任意软件的操作（不限浏览器）。', level: 'warning' }]);
          }
        }
      } catch (e: any) {
        setRecording(false);
        setLogs(v => [...v, { text: `停止录制失败: ${e.message ?? e}`, level: 'error' }]);
      }
    } else {
      try {
        await api.recorderStart();
        setRecording(true);
        setLogs(v => [...v, { text: '● 录制已启动，请在弹出的 Chrome 中操作（所有标签页均已接入，无需刷新页面）', level: 'info' }]);
      } catch (e: any) {
        setLogs(v => [...v, { text: `启动录制失败: ${e.message ?? e}`, level: 'error' }]);
      }
    }
  };
  // 系统级录制：pynput 全局钩子，记录鼠标点击/滚轮（屏幕坐标 + 前台窗口），不依赖浏览器
  const recordSystem = async () => {
    if (systemBusy) return; // 防重复点击：请求处理中直接忽略，避免连点触发多次停止/启动
    setSystemBusy(true);
    try {
      if (systemRecording) {
        const result = await api.systemRecordStop();
        const events = result.data.data.events ?? [];
        appendOrNew(events, appendSystemRecorded);
        setSystemRecording(false);
        setLogs(v => [...v, { text: `■ 系统录制已停止，共捕获 ${events.length} 个事件，已生成鼠标/键盘节点`, level: events.length ? 'info' : 'warning' }]);
        if (events.length === 0) setLogs(v => [...v, { text: '  未捕获到事件：请确认本服务以有权限的进程运行（部分环境需要管理员权限才能全局钩子）。', level: 'warning' }]);
      } else {
        await api.systemRecordStart();
        setSystemRecording(true);
        setLogs(v => [...v, { text: '● 系统录制已启动：在任意软件中点击/滚轮/输入文字即可记录（记录屏幕坐标+所在窗口），回到本窗口再次点击「系统录制」停止', level: 'info' }]);
      }
    } catch (e: any) {
      setSystemRecording(false);
      const msg = e.message ?? e;
      const hint = /Network Error/i.test(msg) ? '（Network Error：多为 vision-service 未重启或未运行，新端点需重启 vision-service 后生效）' : '';
      setLogs(v => [...v, { text: `${systemRecording ? '停止系统录制失败' : '启动系统录制失败'}: ${msg} ${hint}`, level: 'error' }]);
    } finally {
      setSystemBusy(false);
    }
  };
  const probeCoords = async () => {
    if (probing) return;
    setProbing(true);
    setLogs(v => [...v, { text: '🎯 开始坐标回测，将逐个移动鼠标到相关节点坐标停留 3 秒...', level: 'info' }]);
    try {
      const resp = await api.probeCoords(serialize(), 3000);
      const { count, steps } = resp.data.data ?? { count: 0, steps: [] };
      setLogs(v => [...v, { text: `✅ 坐标回测完成，共 ${count} 个步骤：`, level: 'info' }]);
      for (const step of steps) {
        const info = step.info ?? {};
        const warnings: string[] = Array.isArray(info.warnings) ? info.warnings : [];
        const hasWarn = warnings.length > 0;
        // 仅含"ℹ️"开头的建议性提示时不标黄，避免纯建议刷屏
        const advisoryOnly = hasWarn && warnings.every(w => w.startsWith('ℹ️'));
        const level: any = info.error ? 'warning' : (hasWarn && !advisoryOnly ? 'warning' : 'info');
        const prefix = info.error ? '❌' : (hasWarn && !advisoryOnly ? '⚠️' : (info.skip ? '⏭' : (step.moved ? '📍' : 'ℹ️')));
        let line = `${prefix} [${step.nodeName}] ${info.desc ?? ''}`;
        if ('x' in info && 'y' in info) line += ` → 屏幕坐标(${info.x},${info.y})`;
        if (step.moveError) line += ` 移动失败: ${step.moveError}`;
        if (step.holdMs && step.moved) line += ` 停留${step.holdMs}ms`;
        setLogs(v => [...v, { text: line, nodeId: step.nodeId, level }]);
        // ⚠️窗口移动/句柄失效警告单独打印（黄色），更醒目
        for (const w of warnings) {
          setLogs(v => [...v, { text: `  └ ${w}`, nodeId: step.nodeId, level: 'warning' }]);
        }
        // 🐛 排障信息：仅在真正异常时打印（按句柄成功匹配属正常情况，不再刷"命中标题=0个"）
        const dbg: any = (info as any)._debug;
        const dbgIssue = dbg && (
          (dbg.matched_by && dbg.matched_by !== 'handle') ||
          dbg.has_handle === false ||
          dbg.used_fallback_title_only ||
          (dbg.matched_by === 'title' && typeof dbg.title_match_count === 'number' && dbg.title_match_count > 1)
        );
        if (dbgIssue) {
          const d: string[] = [];
          if (dbg.matched_by) d.push(`匹配方式=${dbg.matched_by}`);
          if (dbg.matched_by === 'title' && typeof dbg.title_match_count === 'number') d.push(`命中标题=${dbg.title_match_count}个`);
          d.push(`配置handle=${dbg.has_handle ? '有' : '无'}`);
          d.push(`配置快照=${dbg.has_snapshot ? '有' : '无'}`);
          if (dbg.used_fallback_title_only) d.push('句柄已失效降级标题');
          setLogs(v => [...v, { text: `  🐛 [排障] ${d.join('，')}`, nodeId: step.nodeId, level: 'warning' }]);
        }
      }
    } catch (e: any) {
      setLogs(v => [...v, { text: `❌ 坐标回测失败: ${e.message ?? e}`, level: 'error' }]);
    } finally {
      setProbing(false);
    }
  };
  const runStep = async () => {
    try {
      setLogs(v => [...v, { text: '⏭ 单步执行：每点击一次运行一个节点，执行完自动暂停', level: 'info' }]);
      const resp = await api.step(serialize());
      const st: any = resp.data?.data?.status;
      if (st) setStatus(st);
    } catch (e: any) {
      setLogs(v => [...v, { text: `❌ 单步执行失败: ${e?.response?.data?.msg ?? e?.response?.data?.detail ?? e?.message ?? e}`, level: 'error' }]);
    }
  };
  const optimize = () => void api.optimize(serialize()).then(x => setLogs(v => [...v, { text: `流程优化: ${JSON.stringify(x.data.data)}`, level: 'info' }]));
  const aiGenerate = () => { setGenericInput(''); setGenericModal({ title: '自然语言生成流程', kind: 'input', label: '描述需要生成的流程', placeholder: '例如：打开抖音，搜索美食，点击第一个视频', onConfirm: (t) => { if (t.trim()) void api.generate(t, workflowName).then(x => load(x.data.data)); } }); };
  const locateLog = (nodeId?: string) => {
    // 只有在未选中文字时才跳转，避免影响复制日志
    const sel = window.getSelection();
    if (sel && sel.toString().length > 0) return;
    if (!nodeId) return;
    const node = nodes.find(n => n.id === nodeId);
    if (node) { setSelected([nodeId]); void flow.fitView({ nodes: [node], duration: 350, padding: 1 }); }
  };
  // ============== 获取屏幕坐标工具（暗色遮罩+实时XY显示，Esc取消） ==============
  const [pickingCoords, setPickingCoords] = useState(false);
  const pickCoords = async () => {
    if (pickingCoords) return;
    setPickingCoords(true);
    setLogs(v => [...v, { text: '🔲 坐标拾取：屏幕已加暗色遮罩，移动鼠标实时查看坐标，点击选定（按 Esc 取消）', level: 'info' }]);
    try {
      let result: any = null;
      const rpa = window.mixedRpa as any;
      if (rpa?.pickCoords) {
        result = await rpa.pickCoords();
      } else {
        const resp = await api.pickCoords();
        result = resp.data.data;
      }
      if (!result) {
        setLogs(v => [...v, { text: '⏹ 坐标拾取已取消', level: 'warning' }]);
        return;
      }
      const titleStr = String(result.window?.title ?? '');
      let line = `✅ 已获取坐标：X=${result.x}, Y=${result.y}`;
      if (titleStr) line += ` | 窗口: "${titleStr.length > 40 ? titleStr.slice(0, 40) : titleStr}"`;
      if (result.window?.handle) line += ` (handle=${result.window.handle})`;
      setLogs(v => [...v, { text: line, level: 'info' }]);
      // 如果用户当前选中的是 mouse_action / 需要坐标的节点，就把坐标写进 config
      const state = useStore.getState();
      const node = state.nodes.find(n => n.id === selectedId);
      if (node && node.type === 'mouse_action') {
        const ncfg: any = node.data.config ?? {};
        const patch: any = {};
        if (typeof ncfg.clickAtX === 'number' || node.type === 'mouse_action') patch.clickAtX = result.x;
        if (typeof ncfg.clickAtY === 'number' || node.type === 'mouse_action') patch.clickAtY = result.y;
        if (result.window && !ncfg.window) patch.window = { title: result.window.title, handle: result.window.handle, className: result.window.className, snapshotAtRoiPick: { left: result.window.left, top: result.window.top, right: result.window.right, bottom: result.window.bottom, width: result.window.width, height: result.window.height, ts: Date.now() } };
        if (Object.keys(patch).length) {
          updateNode(node.id, { config: { ...node.data.config, ...patch } });
        }
        if (patch.clickAtX !== undefined) setLogs(v => [...v, { text: `   ℹ️已写入节点配置：clickAtX=${patch.clickAtX}, clickAtY=${patch.clickAtY}`, level: 'info' }]);
      }
    } catch (e: any) {
      const errMsg = e?.response?.data?.msg ?? e.message ?? String(e);
      setLogs(v => [...v, { text: `❌ 坐标拾取失败: ${errMsg}`, level: 'error' }]);
    } finally {
      setPickingCoords(false);
    }
  };
  // 全局快捷键：Ctrl+N 新建 / Ctrl+I 导入 / Ctrl+S 保存 / Ctrl+E 导出（文件菜单内同步标注）
  // 置于组件末尾，确保 createNew/open/save/exportJson 均已声明
  useEffect(() => {
    const key = (e: KeyboardEvent) => {
      if (!(e.ctrlKey || e.metaKey)) return;
      const k = e.key.toLowerCase();
      if (k === 's') { e.preventDefault(); void save(); }
      else if (k === 'n') { e.preventDefault(); void createNew(); }
      else if (k === 'i') { e.preventDefault(); void open(); }
      else if (k === 'e') { e.preventDefault(); void exportJson(); }
    };
    addEventListener('keydown', key);
    return () => removeEventListener('keydown', key);
  }, [save, filePath, createNew, open, exportJson]);
  // 日志栏高度拖拽：按住分隔条上下拖动调整高度（向上拖增大），最小 80px
  const startLogDrag = (e: React.MouseEvent) => {
    e.preventDefault();
    if (!logsOpen) return;
    const startY = e.clientY, startH = logsHeight;
    const move = (ev: MouseEvent) => {
      const h = Math.min(Math.max(startH + (startY - ev.clientY), 80), Math.max(220, window.innerHeight * .6));
      setLogsHeight(h);
    };
    const up = () => { removeEventListener('mousemove', move); removeEventListener('mouseup', up); };
    addEventListener('mousemove', move);
    addEventListener('mouseup', up);
  };
  const fileName = filePath ? filePath.split(/[\\/]/).pop() : `${workflowName}.json`;
  const panels: Array<[Panel, React.ReactNode, string]> = [['inspector', <Boxes size={15}/>, tr(locale,'inspector')], ['assets', <PackageOpen size={15}/>, tr(locale,'assets')], ['versions', <Shield size={15}/>, tr(locale,'versions')], ['schedules', <Clock3 size={15}/>, tr(locale,'schedules')], ['metrics', <Activity size={15}/>, tr(locale,'metrics')], ['plugins', <Plug size={15}/>, tr(locale,'plugins')], ['ai', <Sparkles size={15}/>, 'AI 设置']];
  if (launchWaiting) {
    const v = launchInfo?.vision;
    const sub = !v ? '正在初始化后端服务…' : (!v.ok ? (v.error ? `等待 OCR 引擎就绪… (${v.error.slice(0, 40)})` : '等待 OCR 引擎就绪，约 1-2 分钟…') : null);
    if (sub) return <div style={{display:'flex',alignItems:'center',justifyContent:'center',height:'100vh',background:'#0b1020',color:'#dbe7ff',fontFamily:'Segoe UI,system-ui,sans-serif',flexDirection:'column',gap:18}}><div style={{width:54,height:54,border:'3px solid #26406e',borderTopColor:'#6aa4ff',borderRadius:'50%',animation:'spinner 900ms linear infinite'}}/><div style={{fontSize:18,fontWeight:600,letterSpacing:.3}}>正在启动 Mixed-RPA</div><div style={{fontSize:13,opacity:.75,maxWidth:560,textAlign:'center'}}>{sub}<br/>OCR 首次加载模型较慢，请耐心等待，不要重复点击 UI。</div><style>{`@keyframes spinner { to { transform: rotate(360deg); } }`}</style></div>;
  }
  return <div className={`shell${leftOpen ? '' : ' no-left'}${rightOpen ? '' : ' no-right'}${logsOpen ? '' : ' no-logs'}`} style={{ '--logs-h': `${logsHeight}px` } as React.CSSProperties}><header><div className="brand">Mixed-RPA <span className="version">V2.0</span></div><div className="file-menu-wrap"><button className="file-menu-btn" onClick={() => setFileMenuOpen(v => !v)} title="文件操作：Ctrl+N 新建 / Ctrl+I 导入 / Ctrl+S 保存 / Ctrl+E 导出">文件<ChevronDown size={13}/></button>{fileMenuOpen && <><div className="file-menu-mask" onClick={() => setFileMenuOpen(false)}/><div className="file-menu"><button onClick={() => { setFileMenuOpen(false); void createNew(); }} title="新建空白流程"><FilePlus2 size={14}/><span>新建</span><kbd>Ctrl+N</kbd></button><button onClick={() => { setFileMenuOpen(false); void open(); }} title="导入工作流文件"><FileUp size={14}/><span>导入</span><kbd>Ctrl+I</kbd></button><button onClick={() => { setFileMenuOpen(false); void save(); }} title="保存到当前文件"><Save size={14}/><span>保存</span><kbd>Ctrl+S</kbd></button><button onClick={() => { setFileMenuOpen(false); void exportJson(); }} title="导出工作流 JSON"><FileDown size={14}/><span>导出</span><kbd>Ctrl+E</kbd></button><button onClick={() => { setFileMenuOpen(false); void encrypted(); }} title="加密导出为只读流程"><Shield size={14}/><span>加密</span></button></div></>}</div><span className={`proj-name ${dirty ? 'dirty' : ''}`} title={filePath ?? '尚未保存到本地文件'}>{dirty ? '● 未保存' : '✓ 已保存'} · {fileName}</span><div className="toolbar"><button onClick={undo} disabled={pastLen === 0} title="撤销 (Ctrl+Z)"><Undo2 size={16}/>撤销</button><button onClick={redo} disabled={futureLen === 0} title="重做 (Ctrl+Y)"><Redo2 size={16}/>重做</button><span className={`status ${status}`}>{status}</span>{launchInfo?.mode === 'packaged' && <span style={{fontSize:11,padding:'2px 8px',borderRadius:4,background:launchInfo.vision?.ok?'#1a3a2a':'#3a2a1a',color:launchInfo.vision?.ok?'#4ade80':'#fbbf24',border:`1px solid ${launchInfo.vision?.ok?'#2d5a3d':'#5a3d2d'}`,whiteSpace:'nowrap'}} title={launchInfo.vision?.ok?'后端服务已就绪':'后端服务正在启动…'}>{launchInfo.vision?.ok?'● 后端就绪':'● 后端启动中…'}</span>}<button onClick={() => void pickCoords()} disabled={pickingCoords} title="屏幕任意位置获取坐标（实时显示XY）" style={{background:'#1a2744',borderColor:'#3f5d96'}}><Compass size={16}/>{pickingCoords ? '拾取中...' : '获取坐标'}</button><button data-ctrl="record" className={`ctrl-btn ${recording ? 'is-active' : ''}`} onClick={() => void record()}>{recording ? '停止录制' : '智能录制'}</button><button data-ctrl="sysrecord" className={`ctrl-btn ${systemRecording ? 'is-active' : ''}`} onClick={() => void recordSystem()} disabled={systemBusy} title="系统级录制：记录任意软件的鼠标点击/滚轮/键盘输入（屏幕坐标+所在窗口），不依赖浏览器"><MousePointerClick size={16}/>{systemBusy ? '处理中...' : (systemRecording ? '停止' : '系统录制')}</button><button data-ctrl="run" className={`ctrl-btn ${status === 'running' ? 'is-active' : ''}`} onClick={() => { setStatus('running'); void api.start(serialize()); }}><CirclePlay size={16}/>{tr(locale,'run')}</button><button data-ctrl="pause" className={`ctrl-btn ${status === 'paused' ? 'is-active' : ''}`} onClick={() => { setStatus('paused'); void api.pause(); }}><CirclePause size={16}/>{tr(locale,'pause')}</button><button data-ctrl="resume" className={`ctrl-btn ${status === 'paused' ? 'is-active' : ''}`} onClick={() => { setStatus('running'); void api.resume(); }}><CirclePlay size={16}/>{tr(locale,'resume')}</button><button data-ctrl="step" className="ctrl-btn" onClick={() => void runStep()}><StepForward size={16}/>{tr(locale,'step')}</button><button data-ctrl="stop" className={`ctrl-btn ${status === 'stopping' ? 'is-active' : ''}`} onClick={() => { setStatus('stopping'); void api.stop(); }}><Square size={16}/>{tr(locale,'stop')}</button><button data-ctrl="probe" className={`ctrl-btn ${probing ? 'is-active' : ''}`} onClick={() => void probeCoords()} disabled={probing} title="按节点顺序移动鼠标到配置坐标，验证坐标准确性与鼠标API可用性"><Crosshair size={16}/>{probing ? '回测中...' : tr(locale,'probeCoords')}</button><span className="toolbar-sep"/><button className={`side-toggle ${leftOpen ? 'active' : ''}`} onClick={() => setLeftOpen(v => !v)} title="切换左侧节点面板"><PanelLeft size={15}/></button><button className={`side-toggle ${rightOpen ? 'active' : ''}`} onClick={() => setRightOpen(v => !v)} title="切换右侧属性面板"><PanelRight size={15}/></button><button className={`side-toggle ${logsOpen ? 'active' : ''}`} onClick={() => setLogsOpen(v => !v)} title="切换底部日志栏"><PanelBottom size={15}/></button></div></header><aside className="palette"><h3>{tr(locale,'nodes')}</h3><div className="search-box"><input placeholder={tr(locale,'search')} value={query} onChange={e => setQuery(e.target.value)} onKeyDown={e => e.key === 'Enter' && search()}/><button onClick={search}><Search size={13}/></button></div><button onClick={() => { autoLayout(); setTimeout(() => void flow.fitView({ duration: 300 }), 0); }}><LayoutGrid size={14}/>{tr(locale,'autoLayout')}</button><div className="batch-actions"><button onClick={copySelection}><Copy size={13}/></button><button onClick={pasteSelection}>粘贴</button><button onClick={deleteSelection}><Trash2 size={13}/></button></div>{palette.map(([type,label]) => <button key={type} onClick={() => addNode(type,label)}>{label}<small>{type}</small></button>)}</aside><main><ReactFlow nodes={nodes} edges={edges} nodeTypes={nodeTypes} onNodesChange={onNodesChange} onEdgesChange={onEdgesChange} onConnect={onConnect} onSelectionChange={onSelectionChange} selectionOnDrag multiSelectionKeyCode={['Control','Meta']} fitView><Background gap={22}/><MiniMap/><Controls/></ReactFlow></main><aside className="inspector"><div className="panel-tabs">{panels.map(([id,icon,label]) => <button className={panel === id ? 'active' : ''} title={label} key={id} onClick={() => setPanel(id)}>{icon}</button>)}</div><UtilityPanel panel={panel} logs={logs} setLogs={setLogs} preview={preview} setPreview={setPreview}/><div className="global-settings"><label className="checkbox"><input type="checkbox" checked={Boolean(config.ignoreAllDelays)} onChange={e => useStore.setState({ config: { ...config, ignoreAllDelays: e.target.checked } })}/>忽略全部延时</label><button onClick={optimize}>智能优化</button><button onClick={aiGenerate}>自然语言生成</button><button onClick={() => useStore.setState({ config: { ...config, locale: locale === 'zh-CN' ? 'en-US' : 'zh-CN' } })}><Languages size={14}/>{locale}</button></div></aside><section className="logs"><div className="log-resize-handle" onMouseDown={startLogDrag} title="拖动调整日志栏高度"/><div className="log-title">{tr(locale,'logs')}<span className="log-actions"><button onClick={() => { const text = logs.map(l => l.text).join('\n'); if (navigator.clipboard) { navigator.clipboard.writeText(text); setLogs(v => [...v, { text: '📋 日志已复制到剪贴板', level: 'info' }]); } }}>复制全部</button><button onClick={() => setLogs([])}>清空</button></span></div><div className="log-list">{logs.map((item,index) => <div key={index} className={`log-line ${item.level ?? ''}${item.nodeId ? ' has-node' : ''}`}
  onClick={() => locateLog(item.nodeId)}
  title={item.nodeId ? '单击日志定位对应节点 · 拖拽选中+Ctrl/Cmd+C 复制文字' : '拖拽选中+Ctrl/Cmd+C 复制文字'}
>{item.text}</div>)}</div></section>{pwModal && <div className="modal-mask" onClick={() => setPwModal(null)}><div className="modal-box" onClick={e => e.stopPropagation()}><h3>{pwModal.mode === 'encrypt' ? '加密导出流程' : '解密导入流程'}</h3>{pwModal.mode === 'decrypt' && <p className="modal-hint">文件可能是加密工作流，请输入加密密码进行解密。</p>}<input className="form-input" type="password" value={pwValue} onChange={e => setPwValue(e.target.value)} placeholder={pwModal.mode === 'encrypt' ? '设置加密密码（导出后用该密码解密）' : '输入加密密码'} autoFocus onKeyDown={e => { if (e.key === 'Enter') void (pwModal.mode === 'encrypt' ? doEncrypt() : doDecrypt()); }}/>{pwModal.mode === 'encrypt' && <label className="checkbox"><input type="checkbox" checked={pwReadonly} onChange={e => setPwReadonly(e.target.checked)}/>导出为只读流程</label>}<div className="modal-actions"><button onClick={() => setPwModal(null)}>取消</button><button className="primary" onClick={() => void (pwModal.mode === 'encrypt' ? doEncrypt() : doDecrypt())} disabled={!pwValue}>确认</button></div></div></div>}
  {genericModal && <GenericModalBox modal={genericModal} input={genericInput} setInput={setGenericInput} onClose={() => setGenericModal(null)}/>}</div>;
}

export default function App() { return <ReactFlowProvider><Workspace/></ReactFlowProvider>; }
