// 诊断3：触发 roi:pick 并读取遮罩窗口实际 bounds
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
    await new Promise(r => setTimeout(r, 5000));

    // 触发 roi:pick，但会在鼠标按下/释放时才 resolve，所以不 await 完整结果，
    // 而是触发后立即枚举 BrowserWindow。这里无法从渲染进程访问 Electron API，
    // 但可以检查 window.mixedRpa.pickRoi 是 async function 且返回 Promise。
    const r1 = await send('Runtime.evaluate', {
      expression: `JSON.stringify({
        pickRoiType: typeof window.mixedRpa?.pickRoi,
        screenAvailW: window.screen.availWidth,
        screenAvailH: window.screen.availHeight,
        screenX: window.screenX,
        screenY: window.screenY,
        outerW: window.outerWidth,
        outerH: window.outerHeight
      })`,
      returnByValue: true
    });
    console.log('=== SCREEN INFO ===');
    console.log(r1.result.value);

    // 读取 main process 诊断日志（appendLog 写入 userData/logs/roi.log?）
    // 无法直接读，先打印可能的日志位置
    const r2 = await send('Runtime.evaluate', {
      expression: `JSON.stringify({ 
        userData: window.mixedRpa ? 'exists' : 'no',
        nav: navigator.userAgent
      })`,
      returnByValue: true
    });
    console.log('=== NAV ===');
    console.log(r2.result.value);

    ws.close();
    process.exit(0);
  } catch (e) {
    console.log('ERROR:', e.message);
    process.exit(1);
  }
};
ws.onerror = (e) => { console.log('WS error', e.message); process.exit(1); };
