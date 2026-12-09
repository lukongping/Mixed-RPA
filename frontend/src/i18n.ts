export type Locale = 'zh-CN' | 'en-US';
const messages = {
  'zh-CN': { nodes: '节点库', inspector: '参数', logs: '运行日志', assets: '素材库', versions: '版本', schedules: '定时', metrics: '监控', plugins: '插件', search: '搜索节点/备注', autoLayout: '自动排版', run: '运行', pause: '暂停', resume: '继续', step: '单步', stop: '停止', probeCoords: '坐标回测' },
  'en-US': { nodes: 'Nodes', inspector: 'Inspector', logs: 'Runtime logs', assets: 'Assets', versions: 'Versions', schedules: 'Schedules', metrics: 'Metrics', plugins: 'Plugins', search: 'Search node/note', autoLayout: 'Auto layout', run: 'Run', pause: 'Pause', resume: 'Resume', step: 'Step', stop: 'Stop', probeCoords: 'Probe coords' },
} as const;
export const tr = (locale: Locale, key: keyof typeof messages['zh-CN']) => messages[locale][key];
