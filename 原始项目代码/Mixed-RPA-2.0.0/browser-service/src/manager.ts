import { chromium, type Browser, type BrowserContext, type Frame, type Locator, type Page, type Route } from 'playwright';
import { promises as fs } from 'node:fs';
import path from 'node:path';
import os from 'node:os';

export type SelectorSpec = {
  selector?: string;
  index?: number;
  framePath?: string[];
  sessionId?: string;
};

type Session = { browser: Browser; context: BrowserContext; page: Page; recorded: Array<Record<string, unknown>>; recordingInstalled: boolean };

const dataRoot = process.env.MIXED_RPA_DATA_DIR ?? path.join(os.homedir(), '.mixed-rpa', 'data');
const environmentFile = path.join(dataRoot, 'browser-environments.json');

export class Manager {
  sessions = new Map<string, Session>();

  private id(o: Record<string, unknown> = {}) { return typeof o.sessionId === 'string' ? o.sessionId : 'default'; }

  async start(o: Record<string, unknown> = {}) {
    const id = this.id(o);
    if (this.sessions.has(id)) return this.info(id);
    const browser = await chromium.launch({
      headless: Boolean(o.headless ?? false),
      executablePath: typeof o.executablePath === 'string' ? o.executablePath : undefined,
      args: Array.isArray(o.args) ? o.args as string[] : [],
      channel: typeof o.channel === 'string' ? o.channel : undefined,
    });
    const storageState = typeof o.storageStatePath === 'string' ? o.storageStatePath : undefined;
    const context = await browser.newContext({
      locale: typeof o.locale === 'string' ? o.locale : 'zh-CN',
      proxy: o.proxy as { server: string; username?: string; password?: string } | undefined,
      userAgent: typeof o.userAgent === 'string' ? o.userAgent : undefined,
      storageState,
      viewport: o.viewport as { width: number; height: number } | undefined,
      ignoreHTTPSErrors: Boolean(o.ignoreHTTPSErrors ?? false),
      extraHTTPHeaders: o.extraHTTPHeaders as Record<string, string> | undefined,
    });
    const page = await context.newPage();
    const session: Session = { browser, context, page, recorded: [], recordingInstalled: false };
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
    return { started: Boolean(session), pages: session?.context.pages().length ?? 0, sessionId: id, sessions: [...this.sessions.keys()] };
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
    const session = this.requireSession(o); const page = session.page; session.recorded = [];
    if (!session.recordingInstalled) {
      await page.exposeBinding('__mixedRpaRecord', (_source, event) => session.recorded.push(event as Record<string, unknown>)).catch(() => undefined);
      await page.addInitScript(() => {
        const scoreSelector = (el: Element) => {
          const candidates: Array<{ selector: string; score: number; reason: string }> = [];
          const h = el as HTMLElement;
          if (h.id) candidates.push({ selector: '#' + CSS.escape(h.id), score: 100, reason: 'id' });
          for (const key of ['data-testid', 'data-test', 'data-qa']) { const v = el.getAttribute(key); if (v) candidates.push({ selector: `[${key}="${CSS.escape(v)}"]`, score: 95, reason: key }); }
          const name = el.getAttribute('name'); if (name) candidates.push({ selector: `${el.tagName.toLowerCase()}[name="${CSS.escape(name)}"]`, score: 80, reason: 'name' });
          const aria = el.getAttribute('aria-label'); if (aria) candidates.push({ selector: `${el.tagName.toLowerCase()}[aria-label="${CSS.escape(aria)}"]`, score: 85, reason: 'aria-label' });
          const parts: string[] = []; let current: Element | null = el;
          while (current && current.tagName.toLowerCase() !== 'html') {
            let part = current.tagName.toLowerCase(); const parent = current.parentElement;
            const stableClass = [...current.classList].find(x => !/\d{3,}|active|selected|hover/i.test(x)); if (stableClass) part += '.' + CSS.escape(stableClass);
            if (parent) { const siblings = [...parent.children].filter(x => x.tagName === current!.tagName); if (siblings.length > 1) part += `:nth-of-type(${siblings.indexOf(current) + 1})`; }
            parts.unshift(part); current = parent;
          }
          candidates.push({ selector: parts.join(' > '), score: 45, reason: 'css-path' });
          candidates.sort((a, b) => b.score - a.score); return candidates;
        };
        const emit = (event: Record<string, unknown>) => void (window as unknown as { __mixedRpaRecord: (e: unknown) => Promise<void> }).__mixedRpaRecord(event);
        document.addEventListener('click', e => { const target = e.target as Element; const candidates = scoreSelector(target); emit({ type: 'click', selector: candidates[0]?.selector, selectorCandidates: candidates, selectorScore: candidates[0]?.score, unstable: (candidates[0]?.score ?? 0) < 70, text: target.textContent?.trim().slice(0, 120), url: location.href, timestamp: Date.now() }); }, true);
        document.addEventListener('change', e => { const target = e.target as HTMLInputElement; const candidates = scoreSelector(target); emit({ type: 'input', selector: candidates[0]?.selector, selectorCandidates: candidates, selectorScore: candidates[0]?.score, unstable: (candidates[0]?.score ?? 0) < 70, value: target.value, url: location.href, timestamp: Date.now() }); }, true);
      });
      session.recordingInstalled = true;
      await page.reload({ waitUntil: 'domcontentloaded' });
    }
    return { recording: true };
  }

  recordStop(o: Record<string, unknown> = {}) {
    const session = this.requireSession(o);
    const optimized = session.recorded.filter((event, index, all) => index === 0 || JSON.stringify(event) !== JSON.stringify(all[index - 1]));
    return { recording: false, events: optimized, rawEventCount: session.recorded.length, optimization: { removedDuplicates: session.recorded.length - optimized.length, unstableEvents: optimized.filter(x => x.unstable).length } };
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
