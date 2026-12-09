// 诊断脚本：连接 Electron DevTools，抓取 DOM 和 console 错误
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
  } else if (msg.method === 'Runtime.exceptionThrown') {
    console.log('=== EXCEPTION THROWN ===');
    console.log(JSON.stringify(msg.params.exceptionDetails, null, 2));
  } else if (msg.method === 'Runtime.consoleAPICalled') {
    const type = msg.params.type;
    const text = msg.params.args.map(a => a.value ?? a.description ?? '').join(' ');
    console.log(`[console.${type}] ${text}`);
  }
};

ws.onopen = async () => {
  try {
    await send('Runtime.enable');
    await send('Console.enable');
    // 等 React 渲染稳定
    await new Promise(r => setTimeout(r, 5000));

    // 1. 页面标题和根元素结构
    const dom = await send('Runtime.evaluate', {
      expression: `JSON.stringify({
        title: document.title,
        bodyChildren: document.body.children.length,
        bodyHtml: document.body.innerHTML.slice(0, 2000),
        url: location.href
      })`,
      returnByValue: true
    });
    console.log('=== DOM STATE ===');
    console.log(dom.result.value);

    // 2. 检查是否有 React 错误边界或空白 root
    const rootInfo = await send('Runtime.evaluate', {
      expression: `JSON.stringify({
        rootHtml: (document.getElementById('root')||{}).innerHTML ? document.getElementById('root').innerHTML.slice(0,3000) : 'NO #root',
        launchWaiting: !!document.querySelector('.spinner'),
        headerText: (document.querySelector('header, .toolbar, .top-bar')||{}).innerText || 'NO HEADER',
        shellExists: !!document.querySelector('.shell'),
        mainExists: !!document.querySelector('main, .main, .workspace'),
        logListExists: !!document.querySelector('.log-list')
      })`,
      returnByValue: true
    });
    console.log('=== ROOT STATE ===');
    console.log(rootInfo.result.value);
    ws.close();
    process.exit(0);
  } catch (e) {
    console.log('ERROR:', e.message);
    process.exit(1);
  }
};
ws.onerror = (e) => { console.log('WS error', e.message); process.exit(1); };
