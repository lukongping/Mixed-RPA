/// <reference types="vite/client" />
interface Window {
  mixedRpa?: {
    openWorkflow: () => Promise<{ path: string; content: string } | null>;
    saveWorkflow: (content: string, path?: string) => Promise<string | null>;
    pickRoi: () => Promise<{ x: number; y: number; width: number; height: number; window?: Record<string, unknown> } | null>;
    getLaunchState: () => Promise<{ mode: 'dev' | 'packaged'; vision?: { ok: boolean; error?: string; ocr?: any; elapsedMs?: number }; homeDir?: string }>;
    onLaunchReady: (cb: (info: any) => void) => () => void;
    setDirty: (dirty: boolean) => void;
    confirmClose: () => void;
    onCloseRequest: (cb: () => void) => () => void;
  };
}
