import { chromium, type Browser, type BrowserContext, type Frame, type Locator, type Page, type Route } from 'playwright';
import { promises as fs, existsSync } from 'node:fs';
import path from 'node:path';
import os from 'node:os';

export type SelectorSpec = {
  selector?: string;
  index?: number;
  framePath?: string[];
  sessionId?: string;
};

type Session = { browser: Browser; context: BrowserContext; page: Page; recorded: Array<Record<string, unknown>>; recordingInstalled: boolean; installedPages: Set<Page>; pageHookActive: boolean };

const dataRoot = process.env.MIXED_RPA_DATA_DIR ?? path.join(os.homedir(), '.mixed-rpa', 'data');
const environmentFile = path.join(dataRoot, 'browser-environments.json');

/**
 * 录制注入脚本（IIFE 字符串）。通过 addInitScript 注入：每次导航（含所有 iframe）后自动执行；
 * 也通过 frame.evaluate 对当前已加载文档立即执行（避免为录制强制刷新页面）。
 * - 顶层与每个 iframe 的 document 都会挂上 click/change 捕获监听（事件不跨文档冒泡，必须逐 frame 挂载）。
 * - 每个 frame 的 window 上挂 __mixedRpaRecInstalled 标记，防止同一文档被重复注入。
 * - 选择器评分：id>data-testid>aria-label>name>css-path，<70 分标记 unstable（后续建议配 ROI 兜底）。
 */
const RECORD_SCRIPT = `(() => {
  if (window.__mixedRpaRecInstalled) return; window.__mixedRpaRecInstalled = true;
  var scoreSelector = function (el) {
    var candidates = [], h = el;
    if (h.id) candidates.push({ selector: '#' + CSS.escape(h.id), score: 100, reason: 'id' });
    ['data-testid', 'data-test', 'data-qa'].forEach(function (key) { var v = el.getAttribute(key); if (v) candidates.push({ selector: '[' + key + '="' + CSS.escape(v) + '"]', score: 95, reason: key }); });
    var name = el.getAttribute('name'); if (name) candidates.push({ selector: el.tagName.toLowerCase() + '[name="' + CSS.escape(name) + '"]', score: 80, reason: 'name' });
    var aria = el.getAttribute('aria-label'); if (aria) candidates.push({ selector: el.tagName.toLowerCase() + '[aria-label="' + CSS.escape(aria) + '"]', score: 85, reason: 'aria-label' });
    var parts = [], current = el;
    while (current && current.tagName.toLowerCase() !== 'html') {
      var part = current.tagName.toLowerCase(), parent = current.parentElement;
      var stableClass = Array.prototype.slice.call(current.classList).find(function (x) { return !/\\d{3,}|active|selected|hover/i.test(x); });
      if (stableClass) part += '.' + CSS.escape(stableClass);
      if (parent) { var siblings = Array.prototype.filter.call(parent.children, function (x) { return x.tagName === current.tagName; }); if (siblings.length > 1) part += ':nth-of-type(' + (siblings.indexOf(current) + 1) + ')'; }
      parts.unshift(part); current = parent;
    }
    candidates.push({ selector: parts.join(' > '), score: 45, reason: 'css-path' });
    candidates.sort(function (a, b) { return b.score - a.score; }); return candidates;
  };
  function emit(ev) { try { window.__mixedRpaRecord(ev); } catch (e) {} }
  document.addEventListener('click', function (e) {
    var target = e.target;
    if (!target || target === document.documentElement || target === document.body) return;
    var cs = scoreSelector(target);
    emit({ type: 'click', selector: cs[0] ? cs[0].selector : '', selectorCandidates: cs, selectorScore: cs[0] ? cs[0].score : 0, unstable: !cs[0] || cs[0].score < 70, text: (target.textContent || '').trim().slice(0, 120), tag: target.tagName, url: location.href, timestamp: Date.now() });
  }, true);
  document.addEventListener('change', function (e) {
    var target = e.target;
    if (!target || typeof target.value === 'undefined') return;
    var cs = scoreSelector(target);
    emit({ type: 'input', selector: cs[0] ? cs[0].selector : '', selectorCandidates: cs, selectorScore: cs[0] ? cs[0].score : 0, unstable: !cs[0] || cs[0].score < 70, value: String(target.value).slice(0, 200), tag: target.tagName, url: location.href, timestamp: Date.now() });
  }, true);
})();`;

export class Manager {
  sessions = new Map<string, Session>();

  private id(o: Record<string, unknown> = {}) { return typeof o.sessionId === 'string' ? o.sessionId : 'default'; }

  async start(o: Record<string, unknown> = {}) {
    const id = this.id(o);
    if (this.sessions.has(id)) {
      const existing = this.sessions.get(id)!;
      try {
        if (!existing.browser.isConnected()) throw new Error('browser disconnected');
        const pages = existing.context.pages();
        if (pages.length === 0) { existing.page = await existing.context.newPage(); }
        else { existing.page = pages[pages.length - 1]; }
        return this.info(id);
      } catch {
        try { await existing.browser.close().catch(() => undefined); } catch {}
        this.sessions.delete(id);
      }
    }
    const defaultChannel = process.env.PLAYWRIGHT_BROWSER_CHANNEL ?? 'chrome';
    const defaultExecutable = process.env.PLAYWRIGHT_EXECUTABLE_PATH ?? (
      ['G:\\App\\Chrome\\Application\\chrome.exe',
       'C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe',
       `${process.env.LOCALAPPDATA ?? ''}\\Google\\Chrome\\Application\\chrome.exe`,
       `${process.env['PROGRAMFILES(X86)'] ?? ''}\\Google\\Chrome\\Application\\chrome.exe`
      ].find(p => existsSync(p))
    );
    const userCdp = typeof o.cdpEndpoint === 'string' && o.cdpEndpoint.trim().length > 0
      ? String(o.cdpEndpoint).trim()
      : null;
    // 🔧 自动探测已有 Chrome：用户没显式配置 cdpEndpoint 时，先尝试常见的 9222 端口
    // （对应 scripts/启动Chrome调试模式.bat / .ps1 启动的 Chrome，--remote-debugging-port=9222）
    // 这样即便用户没填参数，也能自动连上"已经打开的Chrome"。
    const autoDetectCdp = !userCdp && o.attachExisting !== false;
    const autoEndpoint = 'http://127.0.0.1:9222';
    let endpoint: string | null = userCdp;
    if (autoDetectCdp) {
      try {
        const resp = await fetch(`${autoEndpoint}/json/version`, { signal: AbortSignal.timeout(1200) });
        if (resp.ok) endpoint = autoEndpoint;
      } catch { /* noop */ }
    }
    const attachCdp = endpoint !== null;
    if (attachCdp) {
      const endpointFinal = endpoint!;
      const browser = await chromium.connectOverCDP(endpointFinal);
      const contexts = browser.contexts();
      const context = contexts.length > 0 ? contexts[0] : await browser.newContext();
      const pages = context.pages();

      // 智能选择页面：优先找抖音页面，其次找目标 URL 匹配的页面，最后取最后一个
      const targetUrl = typeof o.targetUrl === 'string' ? o.targetUrl : '';
      let page = pages.length > 0 ? pages[pages.length - 1] : await context.newPage();
      if (pages.length > 0) {
        // 优先找抖音页面
        const douyinPage = pages.find(p => {
          const url = p.url();
          return url && (url.includes('douyin.com') || url.includes('iesdouyin.com'));
        });
        if (douyinPage) {
          page = douyinPage;
        } else if (targetUrl) {
          // 其次找匹配 targetUrl 的页面
          const matchedPage = pages.find(p => p.url().includes(targetUrl));
          if (matchedPage) page = matchedPage;
        }
        // 激活页面到前台
        try { await page.bringToFront(); } catch {}
      }

      const session: Session = { browser, context, page, recorded: [], recordingInstalled: false, installedPages: new Set(), pageHookActive: false };
      this.sessions.set(id, session);
      browser.on('disconnected', () => this.sessions.delete(id));
      context.on('page', p => {
        // 只在没有抖音页面时才自动切换
        if (!session.page.url().includes('douyin')) {
          session.page = p;
        }
      });
      return { ...this.info(id), attached: true, cdpEndpoint: endpointFinal, autoDetected: autoDetectCdp && endpointFinal !== userCdp, pages: pages.length, currentPageUrl: page.url() };
    }
    const extraArgs: string[] = [];
    const debuggingPort = typeof o.debuggingPort === 'number' ? o.debuggingPort : (o.enableDebugging ? 9222 : null);
    if (debuggingPort !== null) extraArgs.push(`--remote-debugging-port=${debuggingPort}`);
    const w = typeof o.width === 'number' ? o.width : 1280;
    const h = typeof o.height === 'number' ? o.height : 800;
    const maximize = o.maximize !== false && !o.headless;
    if (maximize) {
      extraArgs.push('--start-maximized');
    } else {
      extraArgs.push(`--window-size=${w},${h}`);
    }
    const userArgs = Array.isArray(o.args) ? o.args as string[] : [];
    const browser = await chromium.launch({
      headless: Boolean(o.headless ?? false),
      executablePath: typeof o.executablePath === 'string' ? o.executablePath : defaultExecutable,
      args: [...extraArgs, ...userArgs],
      channel: typeof o.channel === 'string' ? o.channel : defaultChannel,
    });
    const storageState = typeof o.storageStatePath === 'string' ? o.storageStatePath : undefined;
    const noDefaultViewport = o.noDefaultViewport !== false;
    const viewportArg = noDefaultViewport ? null : {
      width: typeof o.viewportWidth === 'number' ? o.viewportWidth : 1280,
      height: typeof o.viewportHeight === 'number' ? o.viewportHeight : 720,
    };
    const context = await browser.newContext({
      locale: typeof o.locale === 'string' ? o.locale : 'zh-CN',
      proxy: o.proxy as { server: string; username?: string; password?: string } | undefined,
      userAgent: typeof o.userAgent === 'string' ? o.userAgent : undefined,
      storageState,
      viewport: noDefaultViewport ? null : viewportArg,
      ignoreHTTPSErrors: Boolean(o.ignoreHTTPSErrors ?? false),
      extraHTTPHeaders: o.extraHTTPHeaders as Record<string, string> | undefined,
    });
    const page = await context.newPage();
    const session: Session = { browser, context, page, recorded: [], recordingInstalled: false, installedPages: new Set(), pageHookActive: false };
      this.sessions.set(id, session);
      browser.on('disconnected', () => this.sessions.delete(id));
      context.on('page', p => { session.page = p; });
    return this.info(id);
  }

  async close(o: Record<string, unknown> = {}) {
    const id = this.id(o); const session = this.sessions.get(id);
    await session?.browser.close(); this.sessions.delete(id); return { closed: true, sessionId: id };
  }

  requireSession(o: Record<string, unknown> = {}) {
    const id = this.id(o); const session = this.sessions.get(id);
    if (!session) throw new Error(`Browser session is not started: ${id}`);
    return session;
  }

  requirePage(o: Record<string, unknown> = {}) { return this.requireSession(o).page; }

  info(id = 'default') {
    const session = this.sessions.get(id);
    const started = Boolean(session && session.browser.isConnected());
    if (session && !started) { try { session.browser.close().catch(() => undefined); } catch {} this.sessions.delete(id); }
    return { started, pages: session?.context.pages().length ?? 0, sessionId: id, sessions: [...this.sessions.keys()] };
  }

  async frame(spec: SelectorSpec): Promise<Frame> {
    let frame: Frame = this.requirePage(spec).mainFrame();
    for (const selector of spec.framePath ?? []) {
      const handle = await frame.locator(selector).elementHandle();
      if (!handle) throw new Error(`iframe not found: ${selector}`);
      const child = await handle.contentFrame();
      if (!child) throw new Error(`element is not an iframe: ${selector}`);
      frame = child;
    }
    return frame;
  }

  async locator(spec: SelectorSpec): Promise<Locator> {
    if (!spec.selector) throw new Error('selector is required');
    const frame = await this.frame(spec);
    // Playwright CSS selectors pierce open Shadow DOM. The explicit >>> notation is normalized for compatibility.
    const selector = spec.selector.replace(/\s*>>>\s*/g, ' >> ');
    return frame.locator(selector).nth(spec.index ?? 0);
  }

  async screenRect(spec: SelectorSpec) {
    const locator = await this.locator(spec); const box = await locator.boundingBox();
    if (!box) throw new Error('Element has no visible bounding box');
    const page = this.requirePage(spec);
    const metrics = await page.evaluate(() => ({ screenX: window.screenX, screenY: window.screenY, outerWidth: window.outerWidth, innerWidth: window.innerWidth, outerHeight: window.outerHeight, innerHeight: window.innerHeight, dpr: window.devicePixelRatio || 1 }));
    const chromeLeft = Math.max(0, (metrics.outerWidth - metrics.innerWidth) / 2);
    const chromeTop = Math.max(0, metrics.outerHeight - metrics.innerHeight);
    return { x: metrics.screenX + chromeLeft + box.x, y: metrics.screenY + chromeTop + box.y, width: box.width, height: box.height, devicePixelRatio: metrics.dpr };
  }

  async recordStart(o: Record<string, unknown> = {}) {
    const session = this.requireSession(o);
    session.recorded = [];
    // 给单个页面安装录制脚本：exposeBinding 全局回传 + addInitScript（后续每次导航自动重挂）+ 对当前已加载文档立即注入（无需刷新页面）。
    // 幂等：同一页面只安装一次（脚本本身带 __mixedRpaRecInstalled 防重标记），避免二次录制时重复挂监听。
    const install = async (page: Page) => {
      if (session.installedPages.has(page)) return;
      session.installedPages.add(page);
      await page.exposeBinding('__mixedRpaRecord', (_source, event) => session.recorded.push(event as Record<string, unknown>)).catch(() => undefined);
      await page.addInitScript(RECORD_SCRIPT).catch(() => undefined);
      for (const frame of page.frames()) await frame.evaluate(RECORD_SCRIPT).catch(() => undefined);
      page.on('framenavigated', frame => { if (frame !== page.mainFrame()) void frame.evaluate(RECORD_SCRIPT).catch(() => undefined); });
    };
    // 已打开的所有标签页全部注入（原来只注入 session.page，用户新开标签页/点链接打开新页面的操作全部录不到）
    for (const page of session.context.pages()) await install(page);
    // 录制期间新开的标签页/弹窗自动注入，并切为当前录制页（同一会话只注册一次，避免多次录制时监听器叠加）
    if (!session.pageHookActive) {
      session.pageHookActive = true;
      session.context.on('page', page => { session.page = page; void install(page); });
    }
    return { recording: true, pages: session.context.pages().length, note: '已为全部标签页启用录制，无需刷新页面' };
  }

  recordStop(o: Record<string, unknown> = {}) {
    const session = this.requireSession(o);
    const optimized = session.recorded.filter((event, index, all) => index === 0 || JSON.stringify(event) !== JSON.stringify(all[index - 1]));
    // 诊断信息：0 事件时帮助定位问题（哪个页面已注入、有几个标签页/框架）
    const diagnostics = {
      pages: session.context.pages().map(p => ({ url: p.url().slice(0, 160), frames: p.frames().length, injected: session.installedPages.has(p) })),
      installedCount: session.installedPages.size,
    };
    return { recording: false, events: optimized, rawEventCount: session.recorded.length, diagnostics, optimization: { removedDuplicates: session.recorded.length - optimized.length, unstableEvents: optimized.filter(x => x.unstable).length } };
  }

  async readEnvironments(): Promise<Record<string, unknown>> {
    await fs.mkdir(path.dirname(environmentFile), { recursive: true });
    try { return JSON.parse(await fs.readFile(environmentFile, 'utf8')) as Record<string, unknown>; } catch { return {}; }
  }

  async saveEnvironment(name: string, config: Record<string, unknown>) {
    const all = await this.readEnvironments(); all[name] = config; await fs.writeFile(environmentFile, JSON.stringify(all, null, 2), 'utf8'); return { name, config };
  }

  async loadEnvironment(name: string, overrides: Record<string, unknown> = {}) {
    const all = await this.readEnvironments(); const value = all[name]; if (!value || typeof value !== 'object') throw new Error(`Environment not found: ${name}`);
    await this.close(overrides).catch(() => undefined); return this.start({ ...(value as Record<string, unknown>), ...overrides });
  }

  async deleteEnvironment(name: string) { const all = await this.readEnvironments(); delete all[name]; await fs.writeFile(environmentFile, JSON.stringify(all, null, 2), 'utf8'); return { deleted: name }; }

  async applyIntercepts(o: Record<string, unknown>) {
    const session = this.requireSession(o); await session.context.unrouteAll({ behavior: 'ignoreErrors' });
    for (const rule of (o.rules as Array<Record<string, unknown>> | undefined) ?? []) {
      await session.context.route(String(rule.pattern ?? '**/*'), async (route: Route) => {
        if (rule.action === 'abort') await route.abort();
        else if (rule.action === 'fulfill') await route.fulfill({ status: Number(rule.status ?? 200), contentType: String(rule.contentType ?? 'application/json'), body: typeof rule.body === 'string' ? rule.body : JSON.stringify(rule.body ?? {}) });
        else await route.continue({ headers: rule.headers as Record<string, string> | undefined });
      });
    }
    return { installed: ((o.rules as unknown[]) ?? []).length };
  }
}
