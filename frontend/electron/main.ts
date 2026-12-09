import { app, BrowserWindow, dialog, ipcMain, Menu, screen } from 'electron';
import { join, dirname } from 'node:path';
import { readFile, writeFile, mkdir, appendFile } from 'node:fs/promises';
import { spawn, execFile, type ChildProcess } from 'node:child_process';
import { createConnection } from 'node:net';
import { fileURLToPath } from 'node:url';

const __dirname = dirname(fileURLToPath(import.meta.url));
// 必须在 app ready 前启用 DPI 感知，避免 Windows 缩放导致窗口尺寸被压缩
app.commandLine.appendSwitch('high-dpi-support', '1');
let mainWindow: BrowserWindow | null = null;
const services: ChildProcess[] = [];
// 画布是否有未保存修改（渲染层通过 app:dirty 上报）；forceClose 用于"保存后/放弃保存后"放行关闭
let windowDirty = false;
let forceClose = false;

// --- 杀掉整个进程树（Windows taskkill /T /F）---
// 打包后的服务 exe 是 PyInstaller onefile：外层是解压引导壳，内层才是真正跑服务的进程。
// child.kill() 只杀外层引导壳，内层服务会变成孤儿继续占用端口（8765/8766），
// 导致下次启动时新服务绑定失败、秒退（用户看到"黑色终端一闪"）。
// 因此退出/清理时必须杀进程树，而不是只 kill 父进程。
function killTree(pid: number | undefined) {
  if (!pid) return;
  try {
    if (process.platform === 'win32') {
      spawn('taskkill', ['/PID', String(pid), '/T', '/F'], { windowsHide: true, stdio: 'ignore' });
    } else {
      process.kill(-pid, 'SIGTERM');
    }
  } catch {}
}

// --- TCP 快速探测端口是否被占用（~50ms，无需 spawn 进程）---
// 端口空闲时直接跳过 PowerShell 清理，省 2-4s 启动耗时。
function checkPortBusy(port: number): Promise<boolean> {
  return new Promise(resolve => {
    const sock = createConnection({ host: '127.0.0.1', port, timeout: 500 });
    sock.once('connect', () => { sock.destroy(); resolve(true); });
    sock.once('timeout', () => { sock.destroy(); resolve(false); });
    sock.once('error', () => resolve(false));
  });
}

// --- 探测端口占用并清理残留进程（启动服务前调用）---
// 上次异常退出可能遗留孤儿服务占住 8765/8766，先找到监听该端口的进程 PID 再杀掉，
// 保证本次启动的服务一定能绑定成功。
async function cleanupPortIfNeeded(port: number) {
  if (!(await checkPortBusy(port))) return; // 端口空闲，跳过 PowerShell
  await cleanupPort(port);
}

function cleanupPort(port: number) {
  return new Promise<void>(resolve => {
    execFile('powershell.exe', ['-NoProfile', '-NonInteractive', '-Command',
      `Get-NetTCPConnection -LocalPort ${port} -State Listen -ErrorAction SilentlyContinue | Select-Object -ExpandProperty OwningProcess -Unique`],
      { windowsHide: true, timeout: 8000 },
      (err, stdout) => {
        if (!err && stdout) {
          const pids = new Set((stdout.match(/\d+/g) ?? []).map(Number));
          for (const pid of pids) {
            if (pid && pid !== process.pid) {
              appendLog('cleanup', `port ${port} owned by PID ${pid}, killing`);
              killTree(pid);
            }
          }
        }
        resolve();
      });
  });
}

// --- 等待端口释放（轮询 TCP 连接，成功=仍被占用，失败=已释放）---
// 替代固定 sleep：taskkill 是异步的，等它真正生效后再继续启动服务。
async function waitPortReleased(port: number, timeoutMs: number): Promise<void> {
  const deadline = Date.now() + timeoutMs;
  while (Date.now() < deadline) {
    const busy = await new Promise<boolean>(resolve => {
      const sock = createConnection({ host: '127.0.0.1', port, timeout: 500 });
      sock.once('connect', () => { sock.destroy(); resolve(true); });
      sock.once('timeout', () => { sock.destroy(); resolve(false); });
      sock.once('error', () => resolve(false));
    });
    if (!busy) return;
    await new Promise(r => setTimeout(r, 200));
  }
}

// --- 写入后端服务日志到 userData/logs/services.log ---
async function appendLog(label: string, text: string) {
  try {
    const d = app.getPath('userData');
    const p = join(d, 'logs', 'services.log');
    await mkdir(dirname(p), { recursive: true }).catch(() => {});
    const ts = new Date().toISOString().replace('T', ' ').slice(0, 19);
    const safe = text.replace(/\r?\n/g, ' | ').slice(0, 1000);
    await appendFile(p, `[${ts}] [${label}] ${safe}\n`);
  } catch {}
}

function spawnService(cmd: string, args: string[], opts: any, label: string) {
  const p = spawn(cmd, args, opts) as any;
  let stderrTail = '';
  p.stdout?.on?.('data', (d: Buffer) => appendLog(label, 'stdout: ' + d.toString()));
  p.stderr?.on?.('data', (d: Buffer) => {
    const s = d.toString();
    stderrTail = (stderrTail + s).slice(-800);
    appendLog(label, 'stderr: ' + s);
  });
  p.on('error', (e: any) => appendLog(label, 'error event: ' + e.message));
  p.on('exit', (code: number | null, signal: string | null) => {
    const i = services.indexOf(p);
    if (i >= 0) services.splice(i, 1);
    if (code !== 0) {
      appendLog(label, `exited code=${code} signal=${signal}`);
      appendLog(label, `last stderr tail: ${stderrTail}`);
    }
  });
  services.push(p);
  return p;
}

// --- 轮询 vision-service 的 /health 直至它就绪 ---
async function waitVisionReady(url: string, timeoutMs: number) {
  const deadline = Date.now() + timeoutMs;
  let lastErr: string | undefined;
  while (Date.now() < deadline) {
    try {
      const controller = new AbortController();
      const timer = setTimeout(() => controller.abort(), 3000);
      const r = await fetch(url + '/health', { signal: controller.signal } as any);
      clearTimeout(timer);
      if (r.status >= 200 && r.status < 500) {
        const j = await r.json().catch(() => ({}));
        return { ok: true, ocr: j, elapsedMs: Date.now() - (deadline - timeoutMs) };
      }
      lastErr = `HTTP ${r.status}`;
    } catch (e: any) {
      lastErr = e?.message || String(e);
    }
    await new Promise(r => setTimeout(r, 500));
  }
  return { ok: false, error: lastErr, elapsedMs: Date.now() - (deadline - timeoutMs) };
}

let _launchPromise: Promise<any> | null = null;
function getLaunchState(): Promise<any> {
  if (_launchPromise) return _launchPromise;
  _launchPromise = (async () => {
    if (!app.isPackaged) return { mode: 'dev' as const };
    const d = join(process.resourcesPath, 'services');
    const userData = app.getPath('userData');
    const homeDir = join(userData, 'mixed-rpa');
    await mkdir(homeDir, { recursive: true }).catch(() => {});
    const modelsDir = join(d, 'models');
    const baseEnv: Record<string, any> = {
      ...process.env,
      MIXED_RPA_HOME: homeDir,
      MIXED_RPA_OCR_MODEL_DIR: modelsDir,
      VISION_PORT: '8766',
      VISION_HOST: '127.0.0.1',
      WORKFLOW_PORT: '8765',
      WORKFLOW_HOST: '127.0.0.1',
      MIXED_RPA_VISION_URL: 'http://127.0.0.1:8766',
      MIXED_RPA_BROWSER_URL: 'http://127.0.0.1:8767',
    };
    await mkdir(join(userData, 'logs'), { recursive: true }).catch(() => {});
    const launchT0 = Date.now();
    // 清理上次可能遗留的孤儿服务进程，避免端口占用导致本次启动秒退。
    // 并行清理两个端口；服务 exe 为 PyInstaller onedir，不再有"只杀引导壳"的孤儿问题，
    // 但仍保留清理逻辑兜底（旧版 onefile 残留进程仍会占端口）。
    await Promise.all([cleanupPortIfNeeded(8765), cleanupPortIfNeeded(8766)]);
    // 等待端口真正释放（并行轮询两个端口，替代串行各等 3s）
    await Promise.all([waitPortReleased(8765, 3000), waitPortReleased(8766, 3000)]);
    appendLog('main', `port cleanup done in ${Date.now() - launchT0}ms`);
    // 并行启动三个后端服务（onedir 目录结构：exe 在各自子目录下）
    spawnService(join(d, 'MixedRpaWorkflow', 'MixedRpaWorkflow.exe'), [], { cwd: d, windowsHide: true, env: baseEnv, detached: false }, 'workflow');
    spawnService(join(d, 'MixedRpaVision', 'MixedRpaVision.exe'), [], { cwd: d, windowsHide: true, env: baseEnv, detached: false }, 'vision');
    spawnService(process.execPath, [join(d, 'browser', 'index.js')], { cwd: d, windowsHide: true, env: { ...baseEnv, ELECTRON_RUN_AS_NODE: '1' }, detached: false }, 'browser');
    const ready = await waitVisionReady('http://127.0.0.1:8766', 60_000);
    appendLog('main', `vision ready in ${ready.elapsedMs}ms (total launch ${Date.now() - launchT0}ms)`);
    return { mode: 'packaged' as const, vision: ready, homeDir };
  })();
  return _launchPromise;
}

function stopServices() {
  for (const c of services) {
    if (!c.killed) killTree(c.pid);
    if (!c.killed) c.kill();
  }
  services.length = 0;
}

async function create() {
  mainWindow = new BrowserWindow({
    width: 1500,
    height: 920,
    minWidth: 1100,
    minHeight: 700,
    backgroundColor: '#0b1020',
    // 自定义图标（Windows）：文件不存在时 Electron 自动忽略，不影响运行
    icon: join(__dirname, '../build/icon.ico'),
    webPreferences: {
      preload: join(__dirname, 'preload.cjs'),
      contextIsolation: true,
      nodeIntegration: false,
    },
  });
  // 关闭拦截：画布还有未保存修改时先通知渲染层（渲染层弹"保存并退出/放弃退出/取消"确认框）
  mainWindow.on('close', (e) => {
    if (!forceClose && windowDirty) {
      e.preventDefault();
      mainWindow?.webContents.send('app:close-request');
    }
  });
  if (app.isPackaged) {
    const stPromise = getLaunchState();
    mainWindow.webContents.on('did-finish-load', () => {
      stPromise
        .then(info => mainWindow?.webContents.send('launch-ready', info))
        .catch(e => mainWindow?.webContents.send('launch-ready', { mode: 'packaged', vision: { ok: false, error: String(e) } }));
    });
    await mainWindow.loadFile(join(__dirname, '../dist/index.html'));
  } else {
    await mainWindow.loadURL(process.env.VITE_DEV_SERVER_URL ?? 'http://localhost:5173');
  }
}

ipcMain.handle('workflow:open', async () => {
  const c = await dialog.showOpenDialog({
    properties: ['openFile'],
    filters: [{ name: 'Mixed-RPA Workflow', extensions: ['json', 'mrpa'] }],
  });
  if (c.canceled || !c.filePaths[0]) return null;
  return { path: c.filePaths[0], content: await readFile(c.filePaths[0], 'utf-8') };
});

ipcMain.handle('workflow:save', async (_e, content: string, current?: string) => {
  let path = current;
  if (!path) {
    const c = await dialog.showSaveDialog({
      defaultPath: 'workflow.json',
      filters: [{ name: 'Mixed-RPA Workflow', extensions: ['json', 'mrpa'] }],
    });
    if (c.canceled || !c.filePath) return null;
    path = c.filePath;
  }
  await writeFile(path, content, 'utf-8');
  return path;
});

// 探测物理像素坐标点处的窗口（vision-service /window/at_point）。
// 遮罩关闭后前台窗口会回到 Mixed-RPA 自身，必须用 WindowFromPoint 拿框选区域正下方的目标窗口。
async function probeWindowAtPoint(px: number, py: number) {
  try {
    await new Promise(r => setTimeout(r, 250)); // 等遮罩窗口完全关闭，避免点到遮罩残留
    const visionUrl = process.env.MIXED_RPA_VISION_URL ?? 'http://127.0.0.1:8766';
    // fetch 加超时，避免 vision-service 未就绪/挂起时 pickRoi 一直不返回
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), 8000);
    const res = await fetch(visionUrl + '/window/at_point', {
      method: 'POST',
      headers: { 'content-type': 'application/json' },
      body: JSON.stringify({ x: px, y: py }),
      signal: controller.signal,
    } as any);
    clearTimeout(timer);
    const body = await res.json().catch(() => ({}));
    return body?.data ?? undefined;
  } catch {
    return undefined;
  }
}

ipcMain.handle('roi:pick', async () => {
  const ds = screen.getAllDisplays();
  // Windows 会把"大于屏幕"的 transparent 窗口裁剪回单块屏幕，导致遮罩不全屏、且看起来随软件窗口位置变动。
  // 改为每个显示器单独创建一个恰好等于其尺寸的遮罩窗口，保证所有屏幕（含负坐标多屏布局）都被完整覆盖。
  // 注意：vision-service 是 per-monitor DPI aware，其坐标是物理像素，因此这里把 DIP 结果统一换算成物理像素返回，
  // 避免与 window_rect / capture_roi 的坐标混用导致 ROI 相对位置错位。
  const wins: BrowserWindow[] = [];
  const maskHtml = `<!doctype html><meta charset="utf-8"><style>
    *{box-sizing:border-box}html,body{margin:0;width:100%;height:100%;overflow:hidden;cursor:none;background:transparent;user-select:none}
    /* 暗色遮罩：用四块半透明条带遮暗"选区之外"的区域，选区本身保持全透明。
       关键：半透明像素(alpha 1-254)盖住硬件加速视频(抖音等)时会强制软件重合成导致画面变模糊，
       所以被选中的区域不盖任何半透明层 → 框选视频时画面保持清晰；框选前整屏变暗便于定位。 */
    .dim{position:fixed;background:rgba(0,0,0,.45);pointer-events:none;z-index:1}
    .dim.top{top:0;left:0;right:0;height:100%}
    .dim.bottom{bottom:0;left:0;right:0;height:0}
    .dim.left{top:0;bottom:0;left:0;width:0}
    .dim.right{top:0;bottom:0;right:0;width:0}
    /* 提示条用完全不透明背景，避免半透明像素落到视频上触发软件合成 */
    .hint{position:fixed;top:18px;left:50%;transform:translateX(-50%);padding:8px 14px;border-radius:8px;background:#10182d;border:1px solid #2c3f6d;color:white;font:14px Segoe UI;z-index:3}
    /* 选区框：只画实心描边、不加半透明填充（填充盖住视频也会导致模糊） */
    .box{position:fixed;border:2px solid #68a0ff;display:none;pointer-events:none;z-index:2}
    /* 自绘十字光标：白线+黑描边，亮/暗背景下都醒目 */
    .crosshair{position:fixed;width:36px;height:36px;pointer-events:none;z-index:4;display:none;transform:translate(-50%,-50%)}
    .crosshair::before,.crosshair::after{content:'';position:absolute;background:#fff;box-shadow:0 0 0 1px rgba(0,0,0,.75)}
    .crosshair::before{left:50%;top:0;bottom:0;width:2px;margin-left:-1px}
    .crosshair::after{top:50%;left:0;right:0;height:2px;margin-top:-1px}
  </style><div class="hint">拖动框选 ROI，Esc 取消</div><div class="dim top"></div><div class="dim bottom"></div><div class="dim left"></div><div class="dim right"></div><div class="box"></div><div class="crosshair"></div>`;
  try {
    // ⚠️ 关键：每个遮罩窗口的 promise 相互独立，用 Promise.race 等"第一个"完成，
    // 绝不能 Promise.all —— 多屏时只有用户操作的那块屏幕会触发 pointerup，
    // 其他屏幕的遮罩窗口 promise 永远 pending，Promise.all 会永久卡死、遮罩不退出。
    // （早期单屏只有 1 个窗口所以 Promise.all 能完成，这就是"以前没问题"的原因）
    const pending = ds.map(async (d, i) => {
      const w = new BrowserWindow({
        x: d.bounds.x,
        y: d.bounds.y,
        width: d.bounds.width,
        height: d.bounds.height,
        transparent: true,
        frame: false,
        alwaysOnTop: true,
        skipTaskbar: true,
        resizable: false,
        webPreferences: { contextIsolation: true, nodeIntegration: false },
      });
      wins.push(w);
      w.setBounds(d.bounds);
      w.setAlwaysOnTop(true, 'screen-saver');
      appendLog('roi', `mask#${i} bounds=${JSON.stringify(d.bounds)} scaleFactor=${d.scaleFactor}`);
      await w.loadURL('data:text/html;charset=utf-8,' + encodeURIComponent(maskHtml));
      return w.webContents.executeJavaScript(`new Promise(resolve=>{
        window.focus();
        const b=document.querySelector('.box'),ch=document.querySelector('.crosshair');
        const d={top:document.querySelector('.dim.top'),bottom:document.querySelector('.dim.bottom'),left:document.querySelector('.dim.left'),right:document.querySelector('.dim.right')};
        let sx=0,sy=0,on=false;
        // 自绘十字光标：白线+黑描边，亮/暗背景下都醒目（先放屏幕中央兜底，随鼠标移动即时更新）
        ch.style.display='block';ch.style.left=(innerWidth/2)+'px';ch.style.top=(innerHeight/2)+'px';
        const showCross=e=>{ch.style.left=e.clientX+'px';ch.style.top=e.clientY+'px';};
        // 根据当前选区矩形(x,y,w,h)调整四块暗色条带：选区外变暗、选区内保持全透明（避免盖住视频强制软件重合成→模糊）
        const setDim=(x,y,w,h)=>{const W=innerWidth,H=innerHeight;
          d.top.style.height=Math.max(0,Math.min(y,H))+'px';
          d.bottom.style.height=Math.max(0,H-Math.max(y+h,0))+'px';
          d.left.style.top=Math.max(0,Math.min(y,H))+'px';
          d.left.style.height=Math.max(0,Math.min(y+h,H)-Math.max(y,0))+'px';
          d.left.style.width=Math.max(0,Math.min(x,W))+'px';
          d.right.style.top=Math.max(0,Math.min(y,H))+'px';
          d.right.style.height=Math.max(0,Math.min(y+h,H)-Math.max(y,0))+'px';
          d.right.style.width=Math.max(0,W-Math.max(x+w,0))+'px';};
        document.addEventListener('pointermove',e=>{
          showCross(e);
          if(!on)return;
          const x=Math.min(sx,e.clientX),y=Math.min(sy,e.clientY);
          const w=Math.abs(e.clientX-sx),h=Math.abs(e.clientY-sy);
          b.style.display='block';b.style.left=x+'px';b.style.top=y+'px';
          b.style.width=w+'px';b.style.height=h+'px';
          setDim(x,y,w,h);
        });
        document.addEventListener('pointerdown',e=>{
          on=true;sx=e.clientX;sy=e.clientY;b.style.display='block';
          b.style.left=sx+'px';b.style.top=sy+'px';b.style.width='0px';b.style.height='0px';
          setDim(sx,sy,0,0);
          try{e.target.setPointerCapture(e.pointerId);}catch(_){}
          e.preventDefault();
        },{passive:false});
        document.addEventListener('pointerup',e=>{
          if(!on)return;on=false;
          resolve({i:${i},x:Math.min(sx,e.clientX),y:Math.min(sy,e.clientY),width:Math.abs(e.clientX-sx),height:Math.abs(e.clientY-sy)});
        });
        addEventListener('keydown',e=>{if(e.key==='Escape')resolve(null)});
      })`).catch(() => new Promise<null>(() => {})); // 窗口被 close 时占位挂起，避免 race 误判为取消
    });
    // 兜底超时：任何情况下都不允许遮罩永久卡死，超时按取消处理（返回 null）
    const timeout = new Promise<null>(res => setTimeout(() => res(null), 60_000));
    const settled = await Promise.race([...pending, timeout]);
    for (const w of wins) w.close();
    if (!settled) return null;
    const d = ds[settled.i];
    const scale = d.scaleFactor || 1;
    // DIP -> 物理像素（vision-service 的坐标系）
    const rect = {
      x: Math.round((settled.x + d.bounds.x) * scale),
      y: Math.round((settled.y + d.bounds.y) * scale),
      width: Math.round(settled.width * scale),
      height: Math.round(settled.height * scale),
    };
    // 遮罩关闭后探测框选区域正下方的窗口，让 ROI 关联到目标窗口而不是软件自身
    const px = Math.round((settled.x + settled.width / 2 + d.bounds.x) * scale);
    const py = Math.round((settled.y + settled.height / 2 + d.bounds.y) * scale);
    const window = await probeWindowAtPoint(px, py);
    appendLog('roi', `rect(px)=${JSON.stringify(rect)} center=(${px},${py}) window=${JSON.stringify(window)}`);
    return { x: rect.x, y: rect.y, width: rect.width, height: rect.height, window };
  } catch (e: any) {
    for (const w of wins) w.destroy?.();
    appendLog('roi', `error: ${e?.message ?? e}`);
    return null;
  }
});

ipcMain.handle('launch:state', async () => getLaunchState());

// 渲染层上报画布"未保存"状态；app:confirm-close 在用户确认（保存或放弃）后放行真正关闭窗口
ipcMain.on('app:dirty', (_e, dirty: boolean) => { windowDirty = dirty; });
ipcMain.on('app:confirm-close', () => { forceClose = true; mainWindow?.close(); });

app.whenReady().then(async () => {
  // 禁用 Electron 默认菜单：避免 Ctrl+N（新建窗口）等默认快捷键拦截渲染层的自定义快捷键
  Menu.setApplicationMenu(null);
  if (app.isPackaged) getLaunchState().catch(() => {});
  await create();
});
app.on('before-quit', stopServices);
app.on('window-all-closed', () => {
  if (process.platform !== 'darwin') app.quit();
});
app.on('activate', () => {
  if (BrowserWindow.getAllWindows().length === 0) void create();
});
