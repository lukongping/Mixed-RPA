import { contextBridge, ipcRenderer } from 'electron';
contextBridge.exposeInMainWorld('mixedRpa', {
  openWorkflow: () => ipcRenderer.invoke('workflow:open'),
  saveWorkflow: (content: string, path?: string) => ipcRenderer.invoke('workflow:save', content, path),
  pickRoi: () => ipcRenderer.invoke('roi:pick'),
  getLaunchState: () => ipcRenderer.invoke('launch:state'),
  onLaunchReady: (cb: (info: any) => void) => {
    const h = (_e: any, info: any) => cb(info);
    ipcRenderer.on('launch-ready', h);
    return () => ipcRenderer.removeListener('launch-ready', h);
  },
  // 未保存退出保护：上报画布 dirty 状态；main 收到关闭请求时通知渲染层确认；确认后放行关闭
  setDirty: (dirty: boolean) => ipcRenderer.send('app:dirty', dirty),
  confirmClose: () => ipcRenderer.send('app:confirm-close'),
  onCloseRequest: (cb: () => void) => {
    const h = () => cb();
    ipcRenderer.on('app:close-request', h);
    return () => ipcRenderer.removeListener('app:close-request', h);
  },
});
