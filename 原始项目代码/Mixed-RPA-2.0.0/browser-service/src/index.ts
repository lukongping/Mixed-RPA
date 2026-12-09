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
app.post('/dom/action', route(async r => { const locator = await manager.locator(r.body); const action = r.body.action; if (action === 'click') await locator.click(); else if (action === 'double_click') await locator.dblclick(); else if (action === 'input') await locator.fill(String(r.body.text ?? '')); else if (action === 'extract_text') return { text: await locator.innerText() }; else if (action === 'locate') return { boundingBox: await locator.boundingBox(), count: await locator.count() }; else throw new Error('Unsupported DOM action'); return { success: true }; }));

app.post('/page/evaluate', route(async r => { const page = manager.requirePage(r.body); const timeout = Number(r.body.timeoutMs ?? 5000); const blocked = Boolean(r.body.sandbox) && /\b(fetch|XMLHttpRequest|WebSocket|localStorage|indexedDB)\b/.test(String(r.body.code)); if (blocked) throw new Error('JS sandbox blocked network/storage API'); const work = page.evaluate(r.body.code, r.body.argument); const result = await Promise.race([work, new Promise((_, reject) => setTimeout(() => reject(new Error('JS script timed out')), timeout))]); return { result }; }));
app.post('/page/scroll', route(async r => { await manager.requirePage(r.body).evaluate(({ x, y }) => window.scrollBy(x, y), { x: r.body.deltaX ?? 0, y: r.body.deltaY ?? 600 }); return { scrolled: true }; }));
app.post('/page/wait-url', route(async r => { const page = manager.requirePage(r.body); await page.waitForURL(r.body.urlPattern ?? r.body.url, { timeout: r.body.timeoutMs ?? 10000, waitUntil: r.body.waitUntil ?? 'domcontentloaded' }); return { url: page.url() }; }));
app.post('/page/wait-load-state', route(async r => { await manager.requirePage(r.body).waitForLoadState(r.body.state ?? 'networkidle', { timeout: r.body.timeoutMs ?? 10000 }); return { state: r.body.state ?? 'networkidle' }; }));
app.post('/page/screenshot', route(async r => ({ imageBase64: (await manager.requirePage(r.body).screenshot({ fullPage: Boolean(r.body.fullPage), type: 'png' })).toString('base64') })));
app.post('/page/auto-close-popups', route(async r => { const page = manager.requirePage(r.body); const keywords = (r.body.keywords ?? ['关闭', '取消', '稍后', '×', 'Close', 'No thanks']) as string[]; let closed = 0; for (const word of keywords) { const candidates = page.getByText(word, { exact: true }); const count = Math.min(await candidates.count(), Number(r.body.maxPerKeyword ?? 3)); for (let i = 0; i < count; i++) { const item = candidates.nth(i); if (await item.isVisible().catch(() => false)) { await item.click({ timeout: 1000 }).catch(() => undefined); closed++; } } } return { closed }; }));

app.post('/network/wait-response', route(async r => { const page = manager.requirePage(r.body); const pattern = String(r.body.urlPattern ?? r.body.url ?? ''); const response = await page.waitForResponse(x => { const urlOk = pattern.startsWith('/') && pattern.endsWith('/') ? new RegExp(pattern.slice(1, -1)).test(x.url()) : x.url().includes(pattern); const methodOk = !r.body.method || x.request().method() === String(r.body.method).toUpperCase(); const statusOk = !r.body.status || x.status() === Number(r.body.status); return urlOk && methodOk && statusOk; }, { timeout: r.body.timeoutMs ?? 15000 }); let body: unknown = null; try { body = await response.json(); } catch { body = await response.text().catch(() => null); } return { url: response.url(), status: response.status(), headers: response.headers(), body }; }));
app.post('/network/intercepts', route(r => manager.applyIntercepts(r.body)));

app.get('/environments', route(() => manager.readEnvironments()));
app.post('/environment/save', route(r => manager.saveEnvironment(r.body.name, r.body.config)));
app.post('/environment/load', route(r => manager.loadEnvironment(r.body.name, r.body.overrides)));
app.delete('/environment/:name', route(r => manager.deleteEnvironment(r.params.name)));

app.post('/record/start', route(r => manager.recordStart(r.body)));
app.post('/record/stop', route(r => manager.recordStop(r.body)));

app.listen(Number(process.env.BROWSER_PORT ?? 8767), '127.0.0.1', () => console.log('Mixed-RPA browser service 2.0 ready'));
