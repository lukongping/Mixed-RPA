import { addEdge, applyEdgeChanges, applyNodeChanges, type Connection, type EdgeChange, type NodeChange } from '@xyflow/react';
import { create } from 'zustand';
import type { ConditionalBreakpoint, REdge, RNode, Workflow } from './types';

const initial: RNode[] = [{ id: 'start-1', type: 'rpa', position: { x: 100, y: 100 }, data: { label: '开始', nodeType: 'start', config: {} } }];
const defaults = (type: string): Record<string, any> => ({
  log: { message: '日志消息', level: 'info' }, delay: { mode: 'fixed', milliseconds: 1000, minMilliseconds: 500, maxMilliseconds: 1500 }, set_variable: { name: 'variable', value: '', valueType: 'string' }, condition: { expression: "value == 'ok'", defaultValue: false }, loop: { mode: 'count', count: 3, minCount: 2, maxCount: 8, indexVariable: 'loopIndex' }, foreach: { items: 'csvRows', itemVariable: 'row', indexVariable: 'rowIndex' },
  browser_action: { action: 'start', url: 'https://example.com', preActionDelay: { enabled: false, minMs: 100, maxMs: 300 } },
  mouse_action: { action: 'click', coordMode: 'explicit', mouseButton: 'left', clickAtX: 0, clickAtY: 0, clickCount: 1, holdDurationMs: 1000, hoverDurationMs: 500, wheelDeltaY: -3, wheelDeltaX: 0, clickOffsetX: 0, clickOffsetY: 0, mouseCurve: true, randomDelay: true, pressDurationMinMs: 35, pressDurationMaxMs: 130, outputVariable: 'mouseResult', preActionDelay: { enabled: false, minMs: 100, maxMs: 300 } },
  keyboard_action: { action: 'input', text: '', key: 'enter', intervalMinMs: 20, intervalMaxMs: 80, outputVariable: 'keyResult' },
  vision_action: { action: 'click', roiMode: 'window', retryCount: 2, adaptiveVision: true, strategies: [{ type: 'dom', enabled: true, outputVariable: 'domResult' }, { type: 'ocr', enabled: true, outputVariable: 'ocrResult' }, { type: 'orb', enabled: true, outputVariable: 'orbResult' }], roi: { relative_rx: 0, relative_ry: 0, width: 500, height: 300 }, excludeRois: [], dom: { selector: '' }, ocrParam: { targetText: '确定', matchMode: 'contains', resultIndex: 0, language: 'ch' }, orbParam: { threshold: .7, maxFeature: 800 }, preActionDelay: { enabled: false, minMs: 100, maxMs: 350 } },
  dom_locate: { action: 'locate', dom: { selector: '' } }, ocr_locate: { action: 'locate', globalSearch: true, ocrParam: { targetText: '确定', matchMode: 'contains' } }, orb_locate: { action: 'locate', globalSearch: true, orbParam: { threshold: .7, maxFeature: 800 } }, desktop_action: { action: 'click', roiMode: 'screen', roi: { x: 0, y: 0, width: 800, height: 600 }, strategies: [{ type: 'ocr', enabled: true }, { type: 'orb', enabled: true }], ocrParam: { targetText: '确定', matchMode: 'contains' }, orbParam: { threshold: .7, maxFeature: 800 } },
  parallel: { mode: 'all', branches: [], joinNodeId: '', mergeStrategy: 'last_wins' }, csv_load: { path: './data.csv', outputVariable: 'csvRows' }, clipboard: { action: 'read', outputVariable: 'clipboard' }, advanced_wait: { kind: 'dom', selector: 'body', state: 'visible', timeoutMs: 10000 }, subworkflow: { path: './examples/control-flow.workflow.json' }, js_script: { code: '() => document.title', outputVariable: 'scriptResult', sandbox: true, scriptTimeoutMs: 5000 }, http_request: { method: 'GET', url: 'https://example.com', outputVariable: 'httpResponse' }, python_script: { code: "result = variables.get('value')", sandbox: true, scriptTimeoutMs: 5000 }, window_action: { action: 'activate', title: 'Chrome' }, alert: { method: 'log', message: '{{lastError.message}}', path: './alerts.log' }, snapshot: {}, file_read: { path: './input.txt' }, file_write: { path: './output.txt', content: '' },
}[type] ?? {});
const blankBreakpoint = (): ConditionalBreakpoint => ({ enabled: false, variable: '', operator: 'equals', value: '' });

type HistorySnapshot = { nodes: RNode[]; edges: REdge[] };
const MAX_HISTORY = 50;

type ClipboardData = { nodes: RNode[]; edges: REdge[] } | null;
type State = {
  nodes: RNode[]; edges: REdge[]; selectedIds: string[]; selectedId?: string; selectedEdgeIds: string[]; filePath?: string; workflowName: string; workflowId: string; globalVars: Record<string, unknown>; variableTypes: Record<string, string>; config: Workflow['config']; metadata: Record<string, any>; clipboard: ClipboardData; roiClipboard?: Record<string, unknown>;
  past: HistorySnapshot[]; future: HistorySnapshot[];
  dirty: boolean; markSaved: () => void;
  setSelected: (ids: string[], edgeIds?: string[]) => void; onNodesChange: (c: NodeChange<RNode>[]) => void; onEdgesChange: (c: EdgeChange<REdge>[]) => void; onConnect: (c: Connection) => void; addNode: (t: string, l: string) => void; updateNode: (id: string, p: Partial<RNode['data']>) => void; patchSelectedConfig: (p: Record<string, unknown>) => void; load: (w: Workflow, p?: string) => void; serialize: () => Workflow; setPath: (p?: string) => void; appendRecorded: (e: Array<Record<string, any>>) => void; appendSystemRecorded: (e: Array<Record<string, any>>) => void; copySelection: () => void; pasteSelection: () => void; deleteSelection: () => void; autoLayout: () => void; copyRoi: () => void; pasteRoi: () => void;
  commitHistory: () => void; undo: () => void; redo: () => void; canUndo: () => boolean; canRedo: () => boolean;
};

const snapshot = (s: State): HistorySnapshot => ({ nodes: structuredClone(s.nodes), edges: structuredClone(s.edges) });

// 录制生成节点的排布位置：放在现有节点下方（每行6列），避免与上一次录制生成的节点重叠
const recordingPos = (s: State, i: number) => {
  const baseY = s.nodes.reduce((m, n) => Math.max(m, (n.position?.y ?? 0)), -Infinity);
  const startY = Number.isFinite(baseY) ? baseY + 160 : 320;
  return { x: 280 + (i % 6) * 190, y: startY + Math.floor(i / 6) * 130 };
};

export const useStore = create<State>((set, get) => ({
  nodes: initial, edges: [], selectedIds: [], selectedEdgeIds: [], dirty: false, workflowName: '未命名流程', workflowId: crypto.randomUUID(), globalVars: {}, variableTypes: {}, metadata: { behaviorProfiles: { quick: { enabled: true, minMs: 20, maxMs: 80 }, stealth: { enabled: true, minMs: 250, maxMs: 900 } } }, config: { defaultVisionOrder: ['ocr', 'orb'], browserHeadless: false, maxSteps: 10000, ignoreAllDelays: false, locale: 'zh-CN', snapshotEnabled: true }, clipboard: null, past: [], future: [],
  commitHistory: () => set(s => {
    const snap = snapshot(s);
    const past = [...s.past, snap].slice(-MAX_HISTORY);
    return { past, future: [] };
  }),
  undo: () => set(s => {
    if (s.past.length === 0) return {};
    const past = [...s.past];
    const prev = past.pop()!;
    const future = [snapshot(s), ...s.future].slice(0, MAX_HISTORY);
    return { nodes: prev.nodes, edges: prev.edges, past, future, dirty: true };
  }),
  redo: () => set(s => {
    if (s.future.length === 0) return {};
    const future = [...s.future];
    const next = future.shift()!;
    const past = [...s.past, snapshot(s)].slice(-MAX_HISTORY);
    return { nodes: next.nodes, edges: next.edges, past, future, dirty: true };
  }),
  canUndo: () => get().past.length > 0,
  canRedo: () => get().future.length > 0,
  setSelected: (ids, edgeIds) => set(s => {
    const nextId = ids[0];
    const nextEdgeIds = edgeIds ?? [];
    if (s.selectedId === nextId && s.selectedIds.length === ids.length && ids.every((id, i) => id === s.selectedIds[i]) && s.selectedEdgeIds.length === nextEdgeIds.length && nextEdgeIds.every((id, i) => id === s.selectedEdgeIds[i])) return {};
    return { selectedIds: ids, selectedId: nextId, selectedEdgeIds: nextEdgeIds };
  }),
  onNodesChange: changes => set(s => ({ nodes: applyNodeChanges(changes, s.nodes), dirty: s.dirty || changes.some(c => c.type !== 'select' && c.type !== 'dimensions') })),
  onEdgesChange: changes => set(s => ({ edges: applyEdgeChanges(changes, s.edges), dirty: s.dirty || changes.some(c => c.type !== 'select') })),
  onConnect: connection => {
    get().commitHistory();
    set(s => ({ edges: addEdge({ ...connection, animated: true }, s.edges), dirty: true }));
  },
  addNode: (type, label) => {
    if (get().metadata.securityPolicy?.readonly) return;
    get().commitHistory();
    set(s => ({ nodes: [...s.nodes, { id: crypto.randomUUID(), type: 'rpa', position: { x: 260 + s.nodes.length * 25, y: 120 + s.nodes.length * 30 }, data: { label, nodeType: type, config: defaults(type), conditionalBreakpoint: blankBreakpoint() } }], dirty: true }));
  },
  updateNode: (id, patch) => {
    if (get().metadata.securityPolicy?.readonly) return;
    set(s => ({ nodes: s.nodes.map(node => node.id === id ? { ...node, data: { ...node.data, ...patch } } : node), dirty: true }));
  },
  patchSelectedConfig: patch => {
    if (get().metadata.securityPolicy?.readonly) return;
    set(s => ({ nodes: s.nodes.map(node => s.selectedIds.includes(node.id) ? { ...node, data: { ...node.data, config: { ...node.data.config, ...patch } } } : node), dirty: true }));
  },
  load: (w, path) => {
    set({ past: [], future: [], dirty: false, workflowName: w.workflowName, workflowId: w.workflowId ?? crypto.randomUUID(), filePath: path, globalVars: w.globalVars ?? {}, variableTypes: w.variableTypes ?? {}, config: { ...w.config, defaultVisionOrder: w.config.defaultVisionOrder ?? ['ocr', 'orb'], browserHeadless: w.config.browserHeadless ?? false, maxSteps: w.config.maxSteps ?? 10000 }, metadata: w.metadata ?? {}, nodes: w.nodes.map(n => ({ id: n.id, type: 'rpa', position: n.position ?? { x: 0, y: 0 }, data: { label: n.name ?? n.type, nodeType: n.type, config: n.config ?? {}, breakpoint: n.breakpoint, conditionalBreakpoint: n.conditionalBreakpoint ?? blankBreakpoint(), note: n.note, color: n.color, tags: n.tags } })), edges: w.connections.map((e, i) => ({ id: e.id ?? `e-${i}`, source: e.source, target: e.target, sourceHandle: e.sourceHandle, targetHandle: e.targetHandle, animated: true })), selectedIds: [], selectedId: undefined });
  },
  markSaved: () => set({ dirty: false }),
  serialize: () => ({ schemaVersion: '2.0', workflowName: get().workflowName, workflowId: get().workflowId, createTime: new Date().toISOString(), updateTime: new Date().toISOString(), nodes: get().nodes.map(n => ({ id: n.id, type: n.data.nodeType, name: n.data.label, config: n.data.config, position: n.position, breakpoint: n.data.breakpoint, conditionalBreakpoint: n.data.conditionalBreakpoint, note: n.data.note, color: n.data.color, tags: n.data.tags })), connections: get().edges.map(e => ({ id: e.id, source: e.source, target: e.target, sourceHandle: e.sourceHandle, targetHandle: e.targetHandle })), globalVars: get().globalVars, variableTypes: get().variableTypes, config: get().config, assetManifest: {}, metadata: get().metadata }),
  setPath: filePath => set({ filePath }),
  appendRecorded: events => {
    get().commitHistory();
    set(s => {
      // 操作间延时识别：相邻有效操作间隔 >= 800ms 视为人为停顿，自动插入延时节点
      const RECORD_DELAY_THRESHOLD_MS = 800;
      const sorted = [...events].sort((a: any, b: any) => (a.timestamp ?? 0) - (b.timestamp ?? 0));
      const created: RNode[] = [];
      let chain = 0; // 排布序号（含插入的延时节点）
      let lastTs: number | undefined;
      // 插入延时节点（毫秒取整到 0.1s，最小 100ms）
      const pushDelay = (ms: number) => {
        const rounded = Math.max(100, Math.round(ms / 100) * 100);
        created.push({ id: crypto.randomUUID(), type: 'rpa', position: recordingPos(s, chain++), data: { label: `延时 ${rounded}ms`, nodeType: 'delay', config: { ...defaults('delay'), mode: 'fixed', milliseconds: rounded } } });
      };
      for (const e of sorted) {
        if (e.type !== 'click' && e.type !== 'input') continue;
        const ts = Number(e.timestamp ?? lastTs);
        if (lastTs !== undefined && ts - lastTs >= RECORD_DELAY_THRESHOLD_MS) pushDelay(ts - lastTs);
        lastTs = ts;
        created.push(e.unstable ? { id: crypto.randomUUID(), type: 'rpa', position: recordingPos(s, chain++), data: { label: `混合录制 ${String(e.text ?? '')}`.slice(0, 28), nodeType: 'vision_action', config: { ...defaults('vision_action'), dom: { selector: e.selector }, recordingHint: { unstable: true, selectorCandidates: e.selectorCandidates, requiresRoi: true } }, color: '#8b5cf6' } } : { id: crypto.randomUUID(), type: 'rpa', position: recordingPos(s, chain++), data: { label: e.type === 'click' ? `点击 ${String(e.text ?? '')}`.slice(0, 28) : '录制输入', nodeType: 'browser_action', config: e.type === 'click' ? { action: 'click', selector: e.selector } : { action: 'input', selector: e.selector, text: e.value } } });
      }
      const edges = [...s.edges]; let previous = s.selectedId ?? s.nodes.at(-1)?.id;
      for (const node of created) { if (previous) edges.push({ id: crypto.randomUUID(), source: previous, target: node.id, animated: true }); previous = node.id; }
      return { nodes: [...s.nodes, ...created], edges, dirty: true };
    });
  },
  // 系统级录制事件 → 节点（屏幕绝对坐标，不依赖浏览器）：click/scroll → mouse_action，input/key_enter → keyboard_action
  appendSystemRecorded: events => {
    get().commitHistory();
    set(s => {
      // 操作间延时识别：相邻操作间隔 >= 800ms 视为人为停顿，自动插入延时节点
      const RECORD_DELAY_THRESHOLD_MS = 800;
      const sorted = [...events].sort((a: any, b: any) => (a.timestamp ?? 0) - (b.timestamp ?? 0));
      const created: RNode[] = [];
      let chain = 0; // 排布序号（含插入的延时节点）
      let lastTs: number | undefined;
      // 插入延时节点（毫秒取整到 0.1s，最小 100ms）
      const pushDelay = (ms: number) => {
        const rounded = Math.max(100, Math.round(ms / 100) * 100);
        created.push({ id: crypto.randomUUID(), type: 'rpa', position: recordingPos(s, chain++), data: { label: `延时 ${rounded}ms`, nodeType: 'delay', config: { ...defaults('delay'), mode: 'fixed', milliseconds: rounded } } });
      };
      for (const e of sorted) {
        const ts = Number(e.timestamp ?? lastTs);
        if (e.type === 'click' || e.type === 'scroll' || e.type === 'input' || e.type === 'key_enter') {
          if (lastTs !== undefined && ts - lastTs >= RECORD_DELAY_THRESHOLD_MS) pushDelay(ts - lastTs);
          lastTs = ts;
        }
        if (e.type === 'click') { const base = { ...defaults('mouse_action') }; created.push({ id: crypto.randomUUID(), type: 'rpa', position: recordingPos(s, chain++), data: { label: `系统点击 ${String(e.windowTitle ?? '').slice(0, 12)}`.slice(0, 28), nodeType: 'mouse_action', config: { ...base, action: 'click', coordMode: 'explicit', clickAtX: e.x, clickAtY: e.y, mouseButton: e.button === 'right' ? 'right' : e.button === 'middle' ? 'middle' : 'left', clickCount: e.clickCount ?? 1, note: `系统录制：${e.windowTitle ?? ''}` } } }); }
        else if (e.type === 'scroll') { let dy = Number(e.dy ?? 0); if (Math.abs(dy) >= 120) dy = dy / 120; created.push({ id: crypto.randomUUID(), type: 'rpa', position: recordingPos(s, chain++), data: { label: '系统滚轮', nodeType: 'mouse_action', config: { ...defaults('mouse_action'), action: 'scroll_wheel', coordMode: 'explicit', scrollAtX: e.x, scrollAtY: e.y, wheelDeltaY: dy, note: `系统录制：${e.windowTitle ?? ''}` } } }); }
        else if (e.type === 'input' || e.type === 'key_enter') { const kb = { ...defaults('keyboard_action') }; const isEnter = e.type === 'key_enter'; created.push({ id: crypto.randomUUID(), type: 'rpa', position: recordingPos(s, chain++), data: { label: isEnter ? '键盘回车' : `键盘输入 ${String(e.text ?? '').slice(0, 10)}`.slice(0, 28), nodeType: 'keyboard_action', config: { ...kb, action: isEnter ? 'key' : 'input', key: isEnter ? 'enter' : 'enter', text: isEnter ? '' : String(e.text ?? ''), note: `系统录制：${e.windowTitle ?? ''}` } } }); }
      }
      const edges = [...s.edges]; let previous = s.selectedId ?? s.nodes.at(-1)?.id;
      for (const node of created) { if (previous) edges.push({ id: crypto.randomUUID(), source: previous, target: node.id, animated: true }); previous = node.id; }
      return { nodes: [...s.nodes, ...created], edges, dirty: true };
    });
  },
  copySelection: () => { const s = get(), ids = new Set(s.selectedIds); set({ clipboard: { nodes: s.nodes.filter(n => ids.has(n.id)), edges: s.edges.filter(e => ids.has(e.source) && ids.has(e.target)) } }); },
  pasteSelection: () => {
    const s = get(); if (!s.clipboard) return;
    get().commitHistory();
    const ids = new Map<string, string>();
    const nodes = s.clipboard.nodes.map(n => { const id = crypto.randomUUID(); ids.set(n.id, id); return { ...n, id, selected: true, position: { x: n.position.x + 42, y: n.position.y + 42 }, data: structuredClone(n.data) }; });
    const edges = s.clipboard.edges.map(e => ({ ...e, id: crypto.randomUUID(), source: ids.get(e.source)!, target: ids.get(e.target)! }));
    set({ nodes: [...s.nodes.map(n => ({ ...n, selected: false })), ...nodes], edges: [...s.edges, ...edges], selectedIds: nodes.map(n => n.id), selectedId: nodes[0]?.id, dirty: true });
  },
  deleteSelection: () => {
    if (get().metadata.securityPolicy?.readonly) return;
    get().commitHistory();
    set(s => { const ids = new Set(s.selectedIds); const eids = new Set(s.selectedEdgeIds); return { nodes: s.nodes.filter(n => !ids.has(n.id)), edges: s.edges.filter(e => !eids.has(e.id) && !ids.has(e.source) && !ids.has(e.target)), selectedIds: [], selectedId: undefined, selectedEdgeIds: [], dirty: true }; });
  },
  autoLayout: () => {
    get().commitHistory();
    set(s => { const incoming = new Map<string, number>(s.nodes.map(n => [n.id, 0] as [string, number])); s.edges.forEach(e => incoming.set(e.target, (incoming.get(e.target) ?? 0) + 1)); const level = new Map<string, number>(); const queue = s.nodes.filter(n => (incoming.get(n.id) ?? 0) === 0).map(n => n.id); queue.forEach(id => level.set(id, 0)); while (queue.length) { const id = queue.shift()!; for (const edge of s.edges.filter(e => e.source === id)) { level.set(edge.target, Math.max(level.get(edge.target) ?? 0, (level.get(id) ?? 0) + 1)); incoming.set(edge.target, (incoming.get(edge.target) ?? 1) - 1); if (incoming.get(edge.target) === 0) queue.push(edge.target); } } const rows = new Map<number, number>(); return { nodes: s.nodes.map(node => { const x = level.get(node.id) ?? 0, y = rows.get(x) ?? 0; rows.set(x, y + 1); return { ...node, position: { x: 80 + x * 240, y: 70 + y * 150 } }; }), dirty: true }; });
  },
  copyRoi: () => { const selected = get().nodes.find(n => n.id === get().selectedId); if (selected?.data.config.roi) set({ roiClipboard: structuredClone(selected.data.config.roi) }); },
  pasteRoi: () => {
    const roi = get().roiClipboard; if (roi) {
      get().commitHistory();
      get().patchSelectedConfig({ roi: structuredClone(roi) });
    }
  },
}));
