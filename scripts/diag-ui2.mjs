// 诊断2：验证 window.mixedRpa、ROI 路径、遮罩窗口实际尺寸
const wsUrl = process.argv[2];
const ws = new WebSocket(wsUrl);
let id = 0;
const pending = new Map();

function send(method, params = {}) {
  return new Promise((resolve, reject) => {
    const mid = ++id;
    pending.set(mid, { resolve, reject });
    ws.send(JSON.stringify({ id: mid, method, params }));
  });
}

ws.onmessage = (ev) => {
  const msg = JSON.parse(ev.data);
  if (msg.id && pending.has(msg.id)) {
    const { resolve, reject } = pending.get(msg.id);
    pending.delete(msg.id);
    if (msg.error) reject(new Error(JSON.stringify(msg.error)));
    else resolve(msg.result);
  }
};

ws.onopen = async () => {
  try {
    await send('Runtime.enable');
    await new Promise(r => setTimeout(r, 8000));

    // 1. window.mixedRpa 是否存在？
    const r1 = await send('Runtime.evaluate', {
      expression: `JSON.stringify({
        hasMixedRpa: !!window.mixedRpa,
        apiKeys: window.mixedRpa ? Object.keys(window.mixedRpa) : [],
        screenW: window.screen.width,
        screenH: window.screen.height,
        devicePixelRatio: window.devicePixelRatio,
        innerW: window.innerWidth,
        innerH: window.innerHeight
      })`,
      returnByValue: true
    });
    console.log('=== PRELOAD/SCREEN ===');
    console.log(r1.result.value);

    // 2. 检查是否显示 Loading 遮罩或主界面
    const r2 = await send('Runtime.evaluate', {
      expression: `JSON.stringify({
        rootChildren: document.getElementById('root')?.children.length ?? -1,
        hasShell: !!document.querySelector('.shell'),
        hasSpinner: !!document.querySelector('.spinner'),
        bodyText: document.body.innerText.slice(0, 200)
      })`,
      returnByValue: true
    });
    console.log('=== UI STATE ===');
    console.log(r2.result.value);

    ws.close();
    process.exit(0);
  } catch (e) {
    console.log('ERROR:', e.message);
    process.exit(1);
  }
};
ws.onerror = (e) => { console.log('WS error', e.message); process.exit(1); };
