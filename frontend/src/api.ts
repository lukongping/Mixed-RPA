import axios from 'axios';
import type { Workflow } from './types';
const workflow = axios.create({ baseURL: import.meta.env.VITE_WORKFLOW_URL ?? 'http://127.0.0.1:8765', timeout: 60000 });
const browser = axios.create({ baseURL: import.meta.env.VITE_BROWSER_URL ?? 'http://127.0.0.1:8767', timeout: 60000 });
const vision = axios.create({ baseURL: import.meta.env.VITE_VISION_URL ?? 'http://127.0.0.1:8766', timeout: 120000 });
export const api = {
  migrate: (w: Workflow | Record<string, unknown>) => workflow.post('/api/workflow/migrate', { workflow: w }), importWorkflow: (w: Record<string, unknown>) => workflow.post('/api/workflow/import', { workflow: w }), exportWorkflow: (w: Workflow, mode: 'reference'|'embedded') => workflow.post('/api/workflow/export', { workflow: w, mode }),
  start: (w: Workflow, resumeSnapshotId?: string) => workflow.post('/api/workflow/start', { workflow: w, resumeSnapshotId }), pause: () => workflow.post('/api/workflow/pause'), resume: () => workflow.post('/api/workflow/resume'), step: (w?: Workflow) => workflow.post('/api/workflow/step', w ? { workflow: w } : {}), stop: () => workflow.post('/api/workflow/stop'),
  visionTest: (mode: 'ocr' | 'orb', payload: Record<string, unknown>) => workflow.post('/api/vision/test', { mode, payload, annotate: true }),
  recorderStart: async () => { await browser.post('/browser/start', {}); return browser.post('/record/start', {}); }, recorderStop: () => browser.post('/record/stop', {}),
  // 系统级录制（经 workflow-service 代理，自动等待 vision 就绪并重试，避免直连 8766 时报 Network Error）
  systemRecordStart: () => workflow.post('/api/vision/system_record_start'),
  systemRecordStop: () => workflow.post('/api/vision/system_record_stop'),
  assets: () => workflow.get('/api/assets'), assetGet: (id: string, includeData = false) => workflow.get(`/api/assets/${id}?includeData=${includeData}`), assetImport: (files: Array<Record<string, unknown>>, category = 'default') => workflow.post('/api/assets/import', { files, category }), assetUpdate: (id: string, changes: Record<string, unknown>) => workflow.patch(`/api/assets/${id}`, changes), assetCleanup: (referencedIds: string[]) => workflow.post('/api/assets/cleanup', { referencedIds }), assetCreate: (data: Record<string, unknown>) => workflow.post('/api/assets', data), assetDelete: (id: string) => workflow.delete(`/api/assets/${id}`),
  versionCreate: (w: Workflow, name: string, description = '') => workflow.post('/api/versions', { workflow: w, name, description }), versions: (id: string) => workflow.get(`/api/versions/${encodeURIComponent(id)}`), versionGet: (workflowId: string, versionId: string) => workflow.get(`/api/versions/${encodeURIComponent(workflowId)}/${versionId}`), versionRollback: (workflowId: string, versionId: string) => workflow.post(`/api/versions/${encodeURIComponent(workflowId)}/${versionId}/rollback`),
  schedules: () => workflow.get('/api/schedules'), schedulePut: (x: Record<string, unknown>) => workflow.post('/api/schedules', x), scheduleDelete: (id: string) => workflow.delete(`/api/schedules/${id}`),
  metrics: () => workflow.get('/api/runtime/metrics'), snapshots: () => workflow.get('/api/runtime/snapshots'),
  plugins: () => workflow.get('/api/plugins'), pluginInstall: (filename: string, content: string) => workflow.post('/api/plugins/install', { filename, content }), pluginDelete: (name: string) => workflow.delete(`/api/plugins/${name}`), pluginToggle: (name: string, enabled: boolean) => workflow.post('/api/plugins/toggle', { name, enabled }),
  optimize: (w: Workflow) => workflow.post('/api/ai/optimize', w), diagnose: () => workflow.post('/api/ai/diagnose', {}), generate: (prompt: string, workflowName: string) => workflow.post('/api/ai/generate', { prompt, workflowName }),
  aiConfig: () => workflow.get('/api/ai/config'), aiConfigSave: (cfg: Record<string, unknown>) => workflow.post('/api/ai/config', cfg), aiTest: () => workflow.post('/api/ai/test', {}),
  encrypt: (w: Workflow, password: string, readonly = false, runPassword?: string) => workflow.post('/api/security/encrypt', { workflow: w, password, readonly, runPassword }), decrypt: (payload: string, password: string, runPassword?: string) => workflow.post('/api/security/decrypt', { payload, password, runPassword }),
  pickRoi: () => workflow.post('/api/vision/pick_roi'),
  pickCoords: () => workflow.post('/api/vision/pick_coords'),
  windowRect: (cfg: any) => workflow.post('/api/vision/window_rect', cfg),
  windowForeground: () => workflow.post('/api/vision/window_foreground'),
  windowAtPoint: (x: number, y: number) => workflow.post('/api/vision/window_at_point', { x, y }),
  pickFile: (opts?: { title?: string; initialdir?: string; filetypes?: Array<[string, string]>; save?: boolean }) => workflow.post('/api/system/pick_file', opts ?? {}),
  pickFolder: (opts?: { title?: string; initialdir?: string }) => workflow.post('/api/system/pick_folder', opts ?? {}),
  writeFile: (path: string, content: string) => workflow.post('/api/system/write_file', { path, content }),
  listWindows: () => workflow.get('/api/system/list_windows'),
  probeCoords: (w: Workflow, holdMs = 3000) => workflow.post('/api/workflow/probe_coords', { workflow: w, holdMs }, { timeout: 10 * 60 * 1000 }),
  // 浏览器元素拾取与页面信息（直连 browser-service）
  pickElement: (opts?: { sessionId?: string; timeoutMs?: number }) => browser.post('/page/pick-element', opts ?? {}, { timeout: 120000 }),
  currentPageUrl: (opts?: { sessionId?: string }) => browser.post('/page/current-url', opts ?? {}),
  listTabs: (opts?: { sessionId?: string }) => browser.post('/page/list-tabs', opts ?? {}),
};
export const connect = (fn: (e: { event: string; data: Record<string, any> }) => void) => { const base = import.meta.env.VITE_WORKFLOW_WS ?? 'ws://127.0.0.1:8765/ws/runtime'; const socket = new WebSocket(base); socket.onmessage = e => fn(JSON.parse(e.data)); return socket; };
