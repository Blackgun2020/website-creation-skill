#!/usr/bin/env node
/**
 * responsive_check.js — 多视口响应式与运行时自检（零依赖，需 Node >= 22）
 *
 * 用法:
 *   node responsive_check.js <站点目录> [选项]
 *
 * 选项:
 *   --pages a.html,b.html    指定检查的页面（默认: 目录下所有 .html，index.html 排第一）
 *   --viewports 1440x900,1024x768,768x1024,390x844   视口列表（默认即这四档）
 *   --shots <目录>           保存全页截图 {页面名}-{宽度}.jpg，便于肉眼核对排版
 *   --delay 700              页面加载后等待毫秒数（等待字体/入场动画）
 *   --browser <路径>         指定浏览器可执行文件（默认自动查找 Edge / Chrome）
 *   --json                   输出 JSON 结果
 *
 * 检查项:
 *   1. 横向溢出: document.scrollWidth > 视口宽度，并定位未被裁剪的越界元素
 *   2. 图片加载失败 (naturalWidth === 0)
 *   3. JS 运行时异常 / console.error
 *
 * 退出码: 0 全部通过; 1 存在失败项; 2 运行环境错误
 */
'use strict';

const fs = require('fs');
const path = require('path');
const os = require('os');
const http = require('http');
const net = require('net');
const { spawn } = require('child_process');

const DEFAULT_VIEWPORTS = '1440x900,1024x768,768x1024,390x844';

function parseArgs(argv) {
  const opts = {
    dir: null,
    pages: null,
    viewports: DEFAULT_VIEWPORTS,
    shots: null,
    delay: 700,
    browser: process.env.BROWSER_PATH || null,
    json: false,
  };
  const rest = [];
  for (let i = 0; i < argv.length; i++) {
    const a = argv[i];
    if (a === '--pages') opts.pages = argv[++i];
    else if (a === '--viewports') opts.viewports = argv[++i];
    else if (a === '--shots') opts.shots = argv[++i];
    else if (a === '--delay') opts.delay = parseInt(argv[++i], 10);
    else if (a === '--browser') opts.browser = argv[++i];
    else if (a === '--json') opts.json = true;
    else rest.push(a);
  }
  opts.dir = rest[0] || null;
  return opts;
}

/* ------------------------------ 静态服务器 ------------------------------ */

const MIME = {
  '.html': 'text/html; charset=utf-8', '.htm': 'text/html; charset=utf-8',
  '.css': 'text/css; charset=utf-8', '.js': 'text/javascript; charset=utf-8',
  '.mjs': 'text/javascript; charset=utf-8', '.json': 'application/json; charset=utf-8',
  '.svg': 'image/svg+xml', '.png': 'image/png', '.jpg': 'image/jpeg', '.jpeg': 'image/jpeg',
  '.webp': 'image/webp', '.gif': 'image/gif', '.ico': 'image/x-icon',
  '.woff': 'font/woff', '.woff2': 'font/woff2', '.ttf': 'font/ttf', '.otf': 'font/otf',
  '.mp4': 'video/mp4', '.webm': 'video/webm', '.mp3': 'audio/mpeg',
  '.pdf': 'application/pdf', '.txt': 'text/plain; charset=utf-8', '.xml': 'application/xml',
};

function startServer(root) {
  const rootAbs = path.resolve(root);
  const server = http.createServer((req, res) => {
    try {
      const urlPath = decodeURIComponent((req.url || '/').split('?')[0]);
      let filePath = path.normalize(path.join(rootAbs, urlPath));
      if (!filePath.startsWith(rootAbs)) { res.writeHead(403); return res.end('forbidden'); }
      const candidates = [filePath];
      if (!path.extname(filePath)) candidates.push(filePath + '.html', path.join(filePath, 'index.html'));
      for (const c of candidates) {
        if (fs.existsSync(c) && fs.statSync(c).isFile()) {
          res.writeHead(200, { 'Content-Type': MIME[path.extname(c).toLowerCase()] || 'application/octet-stream', 'Cache-Control': 'no-store' });
          return fs.createReadStream(c).pipe(res);
        }
      }
      res.writeHead(404, { 'Content-Type': 'text/plain; charset=utf-8' });
      res.end('404');
    } catch (e) {
      res.writeHead(500); res.end('500');
    }
  });
  return new Promise((resolve, reject) => {
    server.on('error', reject);
    server.listen(0, '127.0.0.1', () => resolve({ server, port: server.address().port }));
  });
}

/* ------------------------------ 浏览器查找 ------------------------------ */

function findBrowser(explicit) {
  const candidates = [];
  if (explicit) candidates.push(explicit);
  if (process.platform === 'win32') {
    const pf = process.env['ProgramFiles'] || 'C:\\Program Files';
    const pf86 = process.env['ProgramFiles(x86)'] || 'C:\\Program Files (x86)';
    const local = process.env['LOCALAPPDATA'] || '';
    candidates.push(
      path.join(pf86, 'Microsoft', 'Edge', 'Application', 'msedge.exe'),
      path.join(pf, 'Microsoft', 'Edge', 'Application', 'msedge.exe'),
      path.join(pf, 'Google', 'Chrome', 'Application', 'chrome.exe'),
      path.join(pf86, 'Google', 'Chrome', 'Application', 'chrome.exe'),
      path.join(local, 'Google', 'Chrome', 'Application', 'chrome.exe'),
      path.join(local, 'Microsoft', 'Edge', 'Application', 'msedge.exe'),
    );
  } else if (process.platform === 'darwin') {
    candidates.push(
      '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
      '/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge',
      '/Applications/Chromium.app/Contents/MacOS/Chromium',
    );
  } else {
    candidates.push('/usr/bin/google-chrome', '/usr/bin/chromium', '/usr/bin/chromium-browser', '/usr/bin/microsoft-edge');
  }
  return candidates.find((p) => p && fs.existsSync(p)) || null;
}

function freePort() {
  return new Promise((resolve, reject) => {
    const s = net.createServer();
    s.on('error', reject);
    s.listen(0, '127.0.0.1', () => { const p = s.address().port; s.close(() => resolve(p)); });
  });
}

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

async function waitForDevtools(port, child, timeoutMs = 20000) {
  const deadline = Date.now() + timeoutMs;
  while (Date.now() < deadline) {
    if (child.exitCode !== null) throw new Error('浏览器提前退出, exit=' + child.exitCode);
    try {
      const r = await fetch(`http://127.0.0.1:${port}/json/version`);
      if (r.ok) return await r.json();
    } catch (_) { /* not ready */ }
    await sleep(250);
  }
  throw new Error('等待浏览器 DevTools 超时');
}

/* ------------------------------ 极简 CDP 客户端 ------------------------------ */

class CDP {
  constructor(url) {
    this.ws = new WebSocket(url);
    this.seq = 0;
    this.pending = new Map();
    this.listeners = new Map(); // "session|method" -> [fn]
    this.ready = new Promise((resolve, reject) => {
      this.ws.onopen = resolve;
      this.ws.onerror = () => reject(new Error('CDP WebSocket 连接失败'));
    });
    this.ws.onmessage = (ev) => {
      let msg;
      try { msg = JSON.parse(typeof ev.data === 'string' ? ev.data : Buffer.from(ev.data).toString('utf8')); } catch (_) { return; }
      if (msg.id && this.pending.has(msg.id)) {
        const { resolve, reject } = this.pending.get(msg.id);
        this.pending.delete(msg.id);
        if (msg.error) reject(new Error(msg.error.message || JSON.stringify(msg.error)));
        else resolve(msg.result || {});
        return;
      }
      if (msg.method) {
        const key = (msg.sessionId || '') + '|' + msg.method;
        const fns = this.listeners.get(key);
        if (fns) fns.forEach((fn) => { try { fn(msg.params || {}); } catch (_) {} });
      }
    };
  }
  on(sessionId, method, fn) {
    const key = (sessionId || '') + '|' + method;
    if (!this.listeners.has(key)) this.listeners.set(key, []);
    this.listeners.get(key).push(fn);
  }
  send(method, params = {}, sessionId) {
    const id = ++this.seq;
    const payload = { id, method, params };
    if (sessionId) payload.sessionId = sessionId;
    return new Promise((resolve, reject) => {
      this.pending.set(id, { resolve, reject });
      try { this.ws.send(JSON.stringify(payload)); } catch (e) { this.pending.delete(id); reject(e); }
    });
  }
  close() { try { this.ws.close(); } catch (_) {} }
}

/* ------------------------------ 页面内检测脚本 ------------------------------ */

const EVAL_SNAPSHOT = `(() => {
  const vw = window.innerWidth;
  const docEl = document.documentElement;
  const body = document.body;
  const scrollW = Math.max(docEl ? docEl.scrollWidth : 0, body ? body.scrollWidth : 0);
  const tolerance = 1;

  const isClipped = (el) => {
    let p = el.parentElement;
    while (p && p !== docEl) {
      const cs = getComputedStyle(p);
      const ox = cs.overflowX;
      if (ox === 'hidden' || ox === 'clip' || ox === 'auto' || ox === 'scroll') return true;
      p = p.parentElement;
    }
    return false;
  };

  const describe = (el) => {
    let s = el.tagName.toLowerCase();
    if (el.id) s += '#' + el.id;
    const cls = (typeof el.className === 'string' ? el.className : '').trim().split(/\\s+/).filter(Boolean).slice(0, 3);
    if (cls.length) s += '.' + cls.join('.');
    return s;
  };

  const offenders = [];
  if (body) {
    const all = body.querySelectorAll('*');
    for (const el of all) {
      const cs = getComputedStyle(el);
      if (cs.display === 'none' || cs.visibility === 'hidden') continue;
      const r = el.getBoundingClientRect();
      if (r.width <= 0 || r.height <= 0) continue;
      if (r.right <= vw + tolerance && r.left >= -tolerance) continue;
      if (cs.position === 'fixed') continue;
      if (isClipped(el)) continue;
      // 绝对定位/变换导致且宽度超过视口的装饰元素同样算越界
      offenders.push({
        el: describe(el),
        left: Math.round(r.left),
        right: Math.round(r.right),
        width: Math.round(r.width),
        pos: cs.position,
      });
      if (offenders.length >= 10) break;
    }
  }

  const brokenImages = [];
  document.querySelectorAll('img').forEach((img) => {
    const src = img.getAttribute('src') || '';
    if (!src) return;
    if (img.complete && img.naturalWidth === 0 && img.getAttribute('loading') !== 'lazy') {
      brokenImages.push(src.slice(0, 120));
    }
  });

  const docH = Math.max(docEl ? docEl.scrollHeight : 0, body ? body.scrollHeight : 0);

  // 手机端可点区域过小（仅统计，不算失败）
  const smallTargets = [];
  if (vw <= 600) {
    document.querySelectorAll('a, button, [role="button"], summary').forEach((el) => {
      const cs = getComputedStyle(el);
      if (cs.display === 'none' || cs.visibility === 'hidden') return;
      const r = el.getBoundingClientRect();
      if (r.width === 0 || r.height === 0) return;
      if (r.height < 32 || r.width < 24) {
        smallTargets.push({ el: describe(el), w: Math.round(r.width), h: Math.round(r.height) });
      }
    });
  }

  return {
    vw,
    scrollW,
    overflowX: scrollW - vw,
    docH,
    offenders,
    brokenImages,
    smallTargets: smallTargets.slice(0, 8),
    title: document.title || '',
    url: location.pathname,
  };
})()`;

/* ------------------------------ 主流程 ------------------------------ */

async function main() {
  const rawArgs = process.argv.slice(2);
  if (rawArgs.includes('-h') || rawArgs.includes('--help')) {
    console.log('用法: node responsive_check.js <站点目录> [--shots 目录] [--pages a.html,b.html] [--viewports 1440x900,1024x768,768x1024,390x844] [--delay 700] [--browser 路径] [--json]');
    return;
  }
  const opts = parseArgs(rawArgs);
  if (!opts.dir) {
    console.error('用法: node responsive_check.js <站点目录> [--shots 目录] [--pages a.html,b.html] [--viewports 1440x900,...]');
    process.exit(2);
  }
  const siteDir = path.resolve(opts.dir);
  if (!fs.existsSync(siteDir)) { console.error('目录不存在: ' + siteDir); process.exit(2); }

  let pages = opts.pages
    ? opts.pages.split(',').map((s) => s.trim()).filter(Boolean)
    : fs.readdirSync(siteDir).filter((f) => /\.html?$/i.test(f)).sort((a, b) => (a === 'index.html' ? -1 : b === 'index.html' ? 1 : a.localeCompare(b)));
  if (!pages.length) { console.error('未找到 .html 页面'); process.exit(2); }

  const viewports = opts.viewports.split(',').map((s) => {
    const m = /^(\d+)x(\d+)$/.exec(s.trim());
    if (!m) { console.error('视口格式错误: ' + s); process.exit(2); }
    return { width: +m[1], height: +m[2] };
  });

  const exe = findBrowser(opts.browser);
  if (!exe) { console.error('未找到 Edge/Chrome，可用 --browser 指定浏览器路径'); process.exit(2); }

  const { server, port: httpPort } = await startServer(siteDir);
  const debugPort = await freePort();
  const profileDir = fs.mkdtempSync(path.join(os.tmpdir(), 'rcheck-profile-'));
  const child = spawn(exe, [
    '--headless=new', '--disable-gpu', '--hide-scrollbars', '--no-first-run', '--no-default-browser-check',
    '--disable-extensions', '--disable-background-networking', '--mute-audio',
    `--remote-debugging-port=${debugPort}`, `--user-data-dir=${profileDir}`, 'about:blank',
  ], { stdio: 'ignore' });

  let cdp;
  const results = [];
  let fatal = null;
  try {
    const ver = await waitForDevtools(debugPort, child);
    cdp = new CDP(ver.webSocketDebuggerUrl);
    await cdp.ready;
    const { targetId } = await cdp.send('Target.createTarget', { url: 'about:blank' });
    const { sessionId } = await cdp.send('Target.attachToTarget', { targetId, flatten: true });
    await cdp.send('Page.enable', {}, sessionId);
    await cdp.send('Runtime.enable', {}, sessionId);

    let errors = [];
    cdp.on(sessionId, 'Runtime.exceptionThrown', (p) => {
      const d = p.exceptionDetails || {};
      const text = (d.exception && (d.exception.description || d.exception.value)) || d.text || 'exception';
      errors.push(String(text).split('\n')[0].slice(0, 200));
    });
    cdp.on(sessionId, 'Runtime.consoleAPICalled', (p) => {
      if (p.type !== 'error') return;
      const text = (p.args || []).map((a) => a.value || a.description || '').join(' ');
      if (/analytics|favicon|ERR_INTERNET_DISCONNECTED|net::ERR/i.test(text)) return;
      errors.push(('console.error: ' + text).slice(0, 200));
    });

    if (opts.shots) fs.mkdirSync(path.resolve(opts.shots), { recursive: true });

    for (const vp of viewports) {
      const mobile = vp.width <= 600;
      await cdp.send('Emulation.setDeviceMetricsOverride', { width: vp.width, height: vp.height, deviceScaleFactor: 1, mobile }, sessionId);
      await cdp.send('Emulation.setTouchEmulationEnabled', { enabled: mobile }, sessionId);

      for (const page of pages) {
        errors = [];
        const url = `http://127.0.0.1:${httpPort}/${encodeURIComponent(page)}`;
        await cdp.send('Page.navigate', { url }, sessionId);
        // 等待 loadEventFired；超时则继续
        await new Promise((resolve) => {
          let done = false;
          const finish = () => { if (!done) { done = true; resolve(); } };
          cdp.on(sessionId, 'Page.loadEventFired', finish);
          setTimeout(finish, 8000);
        });
        await sleep(opts.delay);

        let snap;
        try {
          const r = await cdp.send('Runtime.evaluate', { expression: EVAL_SNAPSHOT, returnByValue: true }, sessionId);
          snap = r.result ? r.result.value : null;
          if (!snap && r.exceptionDetails) throw new Error(r.exceptionDetails.text || 'evaluate failed');
        } catch (e) {
          snap = { vw: vp.width, scrollW: vp.width, overflowX: 0, docH: 0, offenders: [], brokenImages: [], smallTargets: [], error: String(e.message || e) };
        }

        const problems = [];
        if (snap.overflowX > 1) problems.push(`横向溢出 ${snap.overflowX}px (scrollWidth=${snap.scrollW})`);
        if (snap.brokenImages && snap.brokenImages.length) problems.push(`图片加载失败: ${snap.brokenImages.join(', ')}`);
        if (errors.length) problems.push(`JS 错误: ${[...new Set(errors)].join(' | ')}`);
        if (snap.error) problems.push('检测脚本失败: ' + snap.error);

        const item = {
          page, viewport: `${vp.width}x${vp.height}`, pass: problems.length === 0,
          overflowX: snap.overflowX, scrollW: snap.scrollW, docH: snap.docH,
          offenders: snap.offenders || [], smallTargets: snap.smallTargets || [],
          brokenImages: snap.brokenImages || [], errors: [...new Set(errors)], problems,
        };
        results.push(item);

        if (opts.shots) {
          try {
            // 先从头滚到底再回到顶部，触发滚动揭示类动画，避免全页截图出现空白区块
            await cdp.send('Runtime.evaluate', {
              expression: `(async () => {
                const h = Math.max(document.documentElement.scrollHeight, document.body ? document.body.scrollHeight : 0);
                const step = Math.max(280, Math.round(window.innerHeight * 0.8));
                for (let y = 0; y <= h; y += step) {
                  window.scrollTo({ top: y, behavior: 'instant' });
                  await new Promise((r) => setTimeout(r, 80));
                }
                window.scrollTo({ top: h, behavior: 'instant' });
                await new Promise((r) => setTimeout(r, 220));
                window.scrollTo({ top: 0, behavior: 'instant' });
                await new Promise((r) => setTimeout(r, 260));
                return true;
              })()`,
              awaitPromise: true,
            }, sessionId);
            const lm = await cdp.send('Page.getLayoutMetrics', {}, sessionId);
            const cs = lm.cssContentSize || lm.contentSize;
            const shot = await cdp.send('Page.captureScreenshot', {
              format: 'jpeg', quality: 78, captureBeyondViewport: true,
              clip: { x: 0, y: 0, width: Math.max(1, Math.ceil(cs.width)), height: Math.max(1, Math.ceil(cs.height)), scale: 1 },
            }, sessionId);
            const name = `${page.replace(/\.html?$/i, '')}-${vp.width}.jpg`;
            fs.writeFileSync(path.join(path.resolve(opts.shots), name), Buffer.from(shot.data, 'base64'));
          } catch (_) { /* 截图失败不影响判定 */ }
        }
      }
    }
  } catch (e) {
    fatal = e;
  } finally {
    if (cdp) cdp.close();
    try { child.kill(); } catch (_) {}
    server.close();
    try { fs.rmSync(profileDir, { recursive: true, force: true }); } catch (_) {}
  }

  if (fatal) { console.error('运行失败: ' + (fatal.message || fatal)); process.exit(2); }

  if (opts.json) {
    console.log(JSON.stringify(results, null, 2));
  } else {
    console.log(`站点: ${siteDir}`);
    console.log(`页面: ${pages.join(', ')}`);
    for (const r of results) {
      console.log(`\n[${r.pass ? 'PASS' : 'FAIL'}] ${r.page} @ ${r.viewport}  docH=${r.docH}  scrollW=${r.scrollW}  overflowX=${r.overflowX}`);
      for (const p of r.problems) console.log('   - ' + p);
      for (const o of r.offenders) console.log(`     越界元素: ${o.el}  left=${o.left} right=${o.right} width=${o.width}`);
      if (r.smallTargets.length) console.log('     提示(触控目标偏小): ' + r.smallTargets.map((t) => `${t.el}(${t.w}x${t.h})`).join(', '));
    }
    const failed = results.filter((r) => !r.pass).length;
    console.log(`\n合计 ${results.length} 项，通过 ${results.length - failed}，失败 ${failed}`);
  }
  process.exit(results.some((r) => !r.pass) ? 1 : 0);
}

main().catch((e) => { console.error(e); process.exit(2); });
