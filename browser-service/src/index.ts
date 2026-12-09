import cors from 'cors';
import express, { type Request, type Response } from 'express';
import { Manager } from './manager.js';

const app = express(), manager = new Manager();
app.use(cors()); app.use(express.json({ limit: '100mb' }));
const ok = (res: Response, data: unknown = {}) => res.json({ code: 0, msg: 'ok', data });
const route = (fn: (r: Request) => Promise<unknown> | unknown) => async (req: Request, res: Response) => { try { ok(res, await fn(req)); } catch (error) { res.status(500).json({ code: 1, msg: error instanceof Error ? error.message : String(error), data: null }); } };

app.get('/health', route(r => ({ service: 'browser', version: '2.0.0', ...manager.info(String(r.query.sessionId ?? 'default')) })));
app.post('/browser/start', route(r => manager.start(r.body)));
app.post('/browser/close', route(r => manager.close(r.body)));
app.post('/browser/storage-state', route(async r => { const session = manager.requireSession(r.body); await session.context.storageState({ path: r.body.path }); return { saved: r.body.path }; }));

app.post('/page/navigate', route(async r => { const page = manager.requirePage(r.body); const response = await page.goto(r.body.url, { waitUntil: r.body.waitUntil ?? 'domcontentloaded', timeout: r.body.timeoutMs ?? 30000 }); return { url: page.url(), status: response?.status() }; }));
app.post('/dom/click', route(async r => { await (await manager.locator(r.body)).click({ timeout: r.body.timeoutMs ?? 10000, force: Boolean(r.body.force) }); return { clicked: true }; }));
app.post('/dom/double-click', route(async r => { await (await manager.locator(r.body)).dblclick({ timeout: r.body.timeoutMs ?? 10000 }); return { clicked: true }; }));
app.post('/dom/hover', route(async r => { await (await manager.locator(r.body)).hover({ timeout: r.body.timeoutMs ?? 10000 }); return { hovered: true }; }));
app.post('/dom/drag', route(async r => { const source = await manager.locator(r.body); const target = await manager.locator({ ...r.body, selector: r.body.targetSelector, index: r.body.targetIndex }); await source.dragTo(target, { timeout: r.body.timeoutMs ?? 10000 }); return { dragged: true }; }));
app.post('/dom/input', route(async r => { const locator = await manager.locator(r.body); if (r.body.clear !== false) await locator.fill(''); if (r.body.typeHumanLike) await locator.pressSequentially(String(r.body.text ?? ''), { delay: r.body.delayMs ?? 40 }); else await locator.fill(String(r.body.text ?? '')); return { input: true }; }));
app.post('/dom/text', route(async r => ({ text: await (await manager.locator(r.body)).innerText({ timeout: r.body.timeoutMs ?? 10000 }) })));
app.post('/dom/wait', route(async r => { await (await manager.locator(r.body)).waitFor({ state: r.body.state ?? 'visible', timeout: r.body.timeoutMs ?? 10000 }); return { found: true }; }));
app.post('/dom/screen-rect', route(r => manager.screenRect(r.body)));
app.post('/dom/action', route(async r => { const locator = await manager.locator(r.body); const action = r.body.action; const timeoutMs = Number(r.body.timeoutMs ?? 5000); const force = Boolean(r.body.force); if (action === 'click') await locator.click({ timeout: timeoutMs, force }); else if (action === 'double_click') await locator.dblclick({ timeout: timeoutMs, force }); else if (action === 'input') await locator.fill(String(r.body.text ?? ''), { timeout: timeoutMs, force }); else if (action === 'extract_text') return { text: await locator.innerText({ timeout: timeoutMs }) }; else if (action === 'locate') return { boundingBox: await locator.boundingBox(), count: await locator.count() }; else throw new Error('Unsupported DOM action'); return { success: true }; }));

app.post('/page/evaluate', route(async r => { const page = manager.requirePage(r.body); const timeout = Number(r.body.timeoutMs ?? 5000); const blocked = Boolean(r.body.sandbox) && /\b(fetch|XMLHttpRequest|WebSocket|localStorage|indexedDB)\b/.test(String(r.body.code)); if (blocked) throw new Error('JS sandbox blocked network/storage API'); const work = page.evaluate(r.body.code, r.body.argument); const result = await Promise.race([work, new Promise((_, reject) => setTimeout(() => reject(new Error('JS script timed out')), timeout))]); return { result }; }));
app.post('/page/scroll', route(async r => {
  const page = manager.requirePage(r.body);
  const dx = Number(r.body.deltaX ?? 0);
  const dy = Number(r.body.deltaY ?? 600);
  const code = `
    (function() {
      var x = ${dx}, y = ${dy};
      window.scrollBy(x, y);
      var selectors = ['#root main', '#douyin-right-container', '.scroll-container', '[class*="scroll"]', 'main', 'article', 'body'];
      for (var i = 0; i < selectors.length; i++) {
        var el = document.querySelector(selectors[i]);
        if (el) {
          var before = el.scrollTop;
          el.scrollTop += y;
          el.scrollLeft += x;
          if (el.scrollTop !== before || el.scrollLeft !== 0) break;
        }
      }
      if (x === 0 && Math.abs(y) > 0) {
        for (var j = 0; j < selectors.length; j++) {
          var el2 = document.querySelector(selectors[j]);
          if (el2 && el2.getBoundingClientRect().height > 0) {
            var rect = el2.getBoundingClientRect();
            var cx = rect.left + rect.width / 2;
            var cy = rect.top + rect.height / 2;
            var opts = { bubbles: true, cancelable: true, clientX: cx, clientY: cy, pointerId: 1, pointerType: 'touch' };
            el2.dispatchEvent(new PointerEvent('pointerdown', opts));
            el2.dispatchEvent(new PointerEvent('touchstart', opts));
            var mo = Object.assign({}, opts, { clientY: cy - y });
            el2.dispatchEvent(new PointerEvent('pointermove', mo));
            el2.dispatchEvent(new PointerEvent('touchmove', mo));
            el2.dispatchEvent(new PointerEvent('pointerup', mo));
            el2.dispatchEvent(new PointerEvent('touchend', mo));
            break;
          }
        }
      }
      return { x: x, y: y, success: true };
    })();
  `;
  await page.evaluate(code);
  return { scrolled: true };
}));
app.post('/page/wait-url', route(async r => { const page = manager.requirePage(r.body); await page.waitForURL(r.body.urlPattern ?? r.body.url, { timeout: r.body.timeoutMs ?? 10000, waitUntil: r.body.waitUntil ?? 'domcontentloaded' }); return { url: page.url() }; }));
app.post('/page/wait-load-state', route(async r => { await manager.requirePage(r.body).waitForLoadState(r.body.state ?? 'networkidle', { timeout: r.body.timeoutMs ?? 10000 }); return { state: r.body.state ?? 'networkidle' }; }));
app.post('/page/screenshot', route(async r => ({ imageBase64: (await manager.requirePage(r.body).screenshot({ fullPage: Boolean(r.body.fullPage), type: 'png' })).toString('base64') })));
app.post('/page/auto-close-popups', route(async r => { const page = manager.requirePage(r.body); const keywords = (r.body.keywords ?? ['关闭', '取消', '稍后', '×', 'Close', 'No thanks']) as string[]; let closed = 0; for (const word of keywords) { const candidates = page.getByText(word, { exact: true }); const count = Math.min(await candidates.count(), Number(r.body.maxPerKeyword ?? 3)); for (let i = 0; i < count; i++) { const item = candidates.nth(i); if (await item.isVisible().catch(() => false)) { await item.click({ timeout: 1000 }).catch(() => undefined); closed++; } } } return { closed }; }));

app.post('/network/wait-response', route(async r => { const page = manager.requirePage(r.body); const pattern = String(r.body.urlPattern ?? r.body.url ?? ''); const response = await page.waitForResponse(x => { const urlOk = pattern.startsWith('/') && pattern.endsWith('/') ? new RegExp(pattern.slice(1, -1)).test(x.url()) : x.url().includes(pattern); const methodOk = !r.body.method || x.request().method() === String(r.body.method).toUpperCase(); const statusOk = !r.body.status || x.status() === Number(r.body.status); return urlOk && methodOk && statusOk; }, { timeout: r.body.timeoutMs ?? 15000 }); let body: unknown = null; try { body = await response.json(); } catch { body = await response.text().catch(() => null); } return { url: response.url(), status: response.status(), headers: response.headers(), body }; }));
app.post('/network/intercepts', route(r => manager.applyIntercepts(r.body)));

app.get('/environments', route(() => manager.readEnvironments()));
app.post('/environment/save', route(r => manager.saveEnvironment(r.body.name, r.body.config)));
app.post('/environment/load', route(r => manager.loadEnvironment(r.body.name, r.body.overrides)));
app.delete('/environment/:name', route(r => manager.deleteEnvironment(String(r.params.name))));

app.post('/record/start', route(r => manager.recordStart(r.body)));
app.post('/record/stop', route(r => manager.recordStop(r.body)));

// ======================== 元素拾取与页面信息 ========================
// 获取当前页面 URL（连接已有浏览器时一键获取当前 tab 的 URL）
app.post('/page/current-url', route(async r => {
  const page = manager.requirePage(r.body);
  return { url: page.url(), title: await page.title().catch(() => '') };
}));

// 获取所有标签页的 URL 列表（方便用户在多标签场景下选择）
app.post('/page/list-tabs', route(async r => {
  const session = manager.requireSession(r.body);
  const pages = session.context.pages();
  const tabs = await Promise.all(pages.map(async (p, i) => ({
    index: i,
    url: p.url(),
    title: await p.title().catch(() => ''),
  })));
  return { tabs, current: tabs.length > 0 ? pages.indexOf(session.page) : -1 };
}));

// 拾取元素：在当前页面注入 hover 高亮 + 点击生成选择器逻辑，
// 用户点击元素后通过 exposeBinding 回传 CSS 选择器；支持 Esc 取消。
// 必须用 page.evaluate（而非 addInitScript）才能在当前已加载页面上立即生效。
app.post('/page/pick-element', route(async r => {
  const session = manager.requireSession(r.body);
  const page = session.page;
  const timeoutMs = Number(r.body.timeoutMs ?? 60000);

  // 1. 先清理上一次拾取残留
  await page.evaluate(() => { (window as any).__mixedRpaPickCleanup?.(); }).catch(() => undefined);

  // 2. 注册 Node 侧回调（页面点击/Esc 时被调用）
  const pickedPromise = new Promise<Record<string, unknown> | null>(resolve => {
    page.exposeBinding('__mixedRpaPickElement', (_src, payload) => { resolve(payload as Record<string, unknown> | null); }).catch(() => {
      // exposeBinding 重复注册会抛错，忽略；通过 evaluate 内的 window 调用也可工作
    });
    // 兜底：如果 exposeBinding 失败，再用 waitForFunction 轮询 window 上的结果
    page.waitForFunction('(window as any).__mixedRpaPickResult !== undefined', { timeout: timeoutMs, polling: 200 })
      .then(() => page.evaluate(() => (window as any).__mixedRpaPickResult ?? null))
      .then(v => resolve(v as Record<string, unknown> | null))
      .catch(() => { /* 超时交给下面的 race 处理 */ });
  });

  // 3. 在页面注入拾取逻辑（立即生效）
  await page.evaluate(() => {
    (window as any).__mixedRpaPickCleanup = () => {
      document.querySelectorAll('.__mixedRpaPickHighlight').forEach(el => {
        const e = el as HTMLElement;
        e.classList.remove('__mixedRpaPickHighlight');
        e.style.outline = (e as any).__mixedRpaPickOldOutline ?? '';
        e.style.outlineOffset = (e as any).__mixedRpaPickOldOffset ?? '';
      });
      document.removeEventListener('mouseover', (window as any).__mixedRpaPickOver, true);
      document.removeEventListener('mouseout', (window as any).__mixedRpaPickOut, true);
      document.removeEventListener('click', (window as any).__mixedRpaPickClick, true);
      document.removeEventListener('keydown', (window as any).__mixedRpaPickKey, true);
      delete (window as any).__mixedRpaPickResult;
    };
    const genSelector = (el: Element): { selector: string; candidates: Array<{ selector: string; score: number; reason: string }>; tagName: string; text: string } => {
      const candidates: Array<{ selector: string; score: number; reason: string }> = [];
      const h = el as HTMLElement;
      if (h.id) candidates.push({ selector: '#' + CSS.escape(h.id), score: 100, reason: 'id' });
      for (const key of ['data-testid', 'data-test', 'data-qa']) {
        const v = el.getAttribute(key);
        if (v) candidates.push({ selector: `[${key}="${CSS.escape(v)}"]`, score: 95, reason: key });
      }
      const aria = el.getAttribute('aria-label');
      if (aria) candidates.push({ selector: `${el.tagName.toLowerCase()}[aria-label="${CSS.escape(aria)}"]`, score: 85, reason: 'aria-label' });
      const name = el.getAttribute('name');
      if (name) candidates.push({ selector: `${el.tagName.toLowerCase()}[name="${CSS.escape(name)}"]`, score: 80, reason: 'name' });
      const parts: string[] = [];
      let cur: Element | null = el;
      while (cur && cur.tagName.toLowerCase() !== 'html') {
        const current: Element = cur;
        let part = current.tagName.toLowerCase();
        const parent: Element | null = current.parentElement;
        const stableClass = [...current.classList].find(x => !/\d{3,}|active|selected|hover|focus/i.test(x));
        if (stableClass) part += '.' + CSS.escape(stableClass);
        if (parent) {
          const sibs = [...parent.children].filter(x => x.tagName === current.tagName);
          if (sibs.length > 1) part += `:nth-of-type(${sibs.indexOf(current) + 1})`;
        }
        parts.unshift(part);
        cur = parent;
      }
      candidates.push({ selector: parts.join(' > '), score: 45, reason: 'css-path' });
      candidates.sort((a, b) => b.score - a.score);
      return {
        selector: candidates[0]?.selector ?? el.tagName.toLowerCase(),
        candidates,
        tagName: el.tagName.toLowerCase(),
        text: (el.textContent ?? '').trim().slice(0, 120),
      };
    };
    const finish = (info: any) => {
      (window as any).__mixedRpaPickResult = info;
      try { void (window as any).__mixedRpaPickElement?.(info); } catch { /* noop */ }
    };
    let lastEl: Element | null = null;
    (window as any).__mixedRpaPickOver = (e: Event) => {
      const t = e.target as Element;
      if (!t || t === lastEl) return;
      if (lastEl) {
        (lastEl as HTMLElement).classList.remove('__mixedRpaPickHighlight');
        (lastEl as HTMLElement).style.outline = ((lastEl as any).__mixedRpaPickOldOutline) ?? '';
        (lastEl as HTMLElement).style.outlineOffset = ((lastEl as any).__mixedRpaPickOldOffset) ?? '';
      }
      lastEl = t;
      (t as any).__mixedRpaPickOldOutline = (t as HTMLElement).style.outline;
      (t as any).__mixedRpaPickOldOffset = (t as HTMLElement).style.outlineOffset;
      (t as HTMLElement).style.outline = '2px solid #ff5722';
      (t as HTMLElement).style.outlineOffset = '1px';
      t.classList.add('__mixedRpaPickHighlight');
    };
    (window as any).__mixedRpaPickOut = (e: Event) => {
      const t = e.target as Element;
      if (t && t === lastEl) {
        (t as HTMLElement).classList.remove('__mixedRpaPickHighlight');
        (t as HTMLElement).style.outline = ((t as any).__mixedRpaPickOldOutline) ?? '';
        (t as HTMLElement).style.outlineOffset = ((t as any).__mixedRpaPickOldOffset) ?? '';
        lastEl = null;
      }
    };
    (window as any).__mixedRpaPickClick = (e: Event) => {
      e.preventDefault(); e.stopPropagation();
      const t = e.target as Element;
      if (!t) return;
      const info = genSelector(t);
      (window as any).__mixedRpaPickCleanup?.();
      finish(info);
    };
    (window as any).__mixedRpaPickKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') { (window as any).__mixedRpaPickCleanup?.(); finish(null); }
    };
    document.addEventListener('mouseover', (window as any).__mixedRpaPickOver, true);
    document.addEventListener('mouseout', (window as any).__mixedRpaPickOut, true);
    document.addEventListener('click', (window as any).__mixedRpaPickClick, true);
    document.addEventListener('keydown', (window as any).__mixedRpaPickKey, true);
  });

  // 4. 等待用户点击/Esc，或超时
  const timeoutPromise = new Promise<null>((_, reject) =>
    setTimeout(() => reject(new Error(`拾取元素超时（${timeoutMs}ms），请先确保浏览器会话已启动`)), timeoutMs),
  );
  const result = await Promise.race([pickedPromise, timeoutPromise]).catch(err => { throw err; });

  // 5. 清理监听
  await page.evaluate(() => { (window as any).__mixedRpaPickCleanup?.(); }).catch(() => undefined);
  return { picked: result };
}));

app.listen(Number(process.env.BROWSER_PORT ?? 8767), '127.0.0.1', () => console.log('Mixed-RPA browser service 2.0 ready'));
