#!/usr/bin/env node
/**
 * Deterministic UI layout, spacing, and alignment checker (no vision model).
 *
 * Launches local Chrome/Chromium over the Chrome DevTools Protocol (CDP) using
 * Node built-ins only (WebSocket + zlib PNG decoding; no npm dependencies) and
 * measures live DOM geometry, text baselines/cap heights, SVG ink bounds, and
 * 2x DPR control pixel-ink centering.
 *
 * Usage:
 *   layout-check.ts audit <file|url> [--viewports 1280,768,375] [--root SEL] [--theme light|dark] [--json]
 *   layout-check.ts inspect <file|url> <selector> [--viewport 1280] [--theme light|dark]
 *   layout-check.ts --selftest
 *   layout-check.ts --help
 *
 * Commands:
 *   audit      Run deterministic geometry, typography, and pixel-ink checks
 *              across one or more viewport widths and print ranked findings
 *              with CSS box-model root causes.
 *   inspect    Dump exact bounding rect, box model, overflow, neighbor gaps,
 *              and 2x DPR pixel-ink margins for one element selector.
 *
 * Options:
 *   --viewports LIST   Comma-separated widths for audit (default 1280,768)
 *   --viewport N       Width in px for inspect (default 1280)
 *   --root SEL         Scope audit checks to elements inside CSS selector SEL
 *   --theme MODE       Emulate prefers-color-scheme: light or dark
 *   --json             Print machine-readable JSON report
 *   --selftest         Run built-in buggy/clean fixture verification
 *   --help             Show this help text
 *
 * Environment:
 *   LAYOUT_CHECK_CHROME / CHROME_PATH / PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH
 *     Optional explicit path to a Chrome or Chromium executable.
 *
 * Exit codes:
 *   0  Clean (0 findings in audit, or inspect/selftest succeeded)
 *   1  One or more layout findings reported
 *   2  Usage error, missing browser, or navigation/protocol failure
 */

import { spawn, type ChildProcess } from "node:child_process";
import {
  existsSync,
  mkdtempSync,
  readdirSync,
  readFileSync,
  rmSync,
  writeFileSync,
} from "node:fs";
import { tmpdir } from "node:os";
import path from "node:path";
import { pathToFileURL } from "node:url";
import { inflateSync } from "node:zlib";

type Severity = "error" | "warn";

interface Finding {
  check: string;
  severity: Severity;
  viewport: number;
  viewports?: number[];
  selector: string;
  message: string;
  cause: string;
}

interface RailEntry {
  x: number;
  count: number;
  elements: string[];
}

interface BorderSpec {
  top: number;
  bottom: number;
  left: number;
  right: number;
  radius: number;
}

interface InkCandidate {
  selector: string;
  isIconOnly: boolean;
  textDescent: number;
  paddingTop: string;
  paddingBottom: string;
  paddingLeft: string;
  paddingRight: string;
  clip: { x: number; y: number; width: number; height: number };
  border: BorderSpec;
}

interface InkResult {
  topInkGap: number;
  bottomInkGap: number;
  leftInkGap: number;
  rightInkGap: number;
  verticalDelta: number;
  horizontalDelta: number;
  inkPixels: number;
}

interface DecodedPng {
  width: number;
  height: number;
  data: Uint8Array; // RGBA, 4 bytes per pixel
}

function docText(): string {
  const src = readFileSync(import.meta.filename, "utf8");
  const match = /\/\*\*\n([\s\S]*?)\n \*\//.exec(src);
  if (!match) return "layout-check.ts — deterministic UI layout checker";
  return match[1]
    .split("\n")
    .map((line) => line.replace(/^ \*( |$)/, ""))
    .join("\n");
}

function resolveTargetUrl(input: string): string {
  if (/^https?:\/\/|^file:\/\//i.test(input)) return input;
  return pathToFileURL(path.resolve(input)).href;
}

function findPlaywrightChromium(cacheDir: string): string[] {
  if (!existsSync(cacheDir)) return [];
  const entries = readdirSync(cacheDir)
    .filter((name) => /^(chromium_headless_shell|chromium)-\d+$/.test(name))
    .sort((a, b) => {
      // Prefer headless shell for startup speed, then highest revision number
      const aShell = a.startsWith("chromium_headless_shell-") ? 1 : 0;
      const bShell = b.startsWith("chromium_headless_shell-") ? 1 : 0;
      if (aShell !== bShell) return bShell - aShell;
      const aNum = parseInt(a.split("-").pop() || "0", 10);
      const bNum = parseInt(b.split("-").pop() || "0", 10);
      return bNum - aNum;
    });

  const found: string[] = [];
  for (const dir of entries) {
    const base = path.join(cacheDir, dir);
    for (const rel of [
      "chrome-headless-shell-mac-arm64/chrome-headless-shell",
      "chrome-headless-shell-mac-x64/chrome-headless-shell",
      "chrome-headless-shell-linux64/chrome-headless-shell",
      "chrome-linux/headless_shell",
      "chrome-mac-arm64/Google Chrome for Testing.app/Contents/MacOS/Google Chrome for Testing",
      "chrome-mac-x64/Google Chrome for Testing.app/Contents/MacOS/Google Chrome for Testing",
      "chrome-mac/Chromium.app/Contents/MacOS/Chromium",
      "chrome-linux/chrome",
    ]) {
      const candidate = path.join(base, rel);
      if (existsSync(candidate)) found.push(candidate);
    }
  }
  return found;
}

function findChromeExecutable(): string {
  const home = process.env.HOME || "";
  const envCandidates = [
    process.env.LAYOUT_CHECK_CHROME,
    process.env.CHROME_PATH,
    process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH,
  ].filter((p): p is string => Boolean(p));

  const pwCandidates = [
    ...findPlaywrightChromium(path.join(home, "Library/Caches/ms-playwright")),
    ...findPlaywrightChromium(path.join(home, ".cache/ms-playwright")),
  ];

  const systemCandidates = [
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Chromium.app/Contents/MacOS/Chromium",
    "/Applications/Google Chrome Canary.app/Contents/MacOS/Google Chrome Canary",
    "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
    "/usr/bin/google-chrome",
    "/usr/bin/google-chrome-stable",
    "/usr/bin/chromium",
    "/usr/bin/chromium-browser",
  ];

  for (const candidate of [...envCandidates, ...pwCandidates, ...systemCandidates]) {
    if (existsSync(candidate)) return candidate;
  }
  throw new Error(
    "Could not find Chrome or Chromium. Install Chrome/Chromium or set LAYOUT_CHECK_CHROME."
  );
}

// Minimal zero-dependency PNG decoder for 8-bit RGB/RGBA non-interlaced PNGs
// (the format Chrome Page.captureScreenshot produces).
function decodePng(buf: Buffer): DecodedPng {
  const sig = [137, 80, 78, 71, 13, 10, 26, 10];
  for (let i = 0; i < 8; i++) {
    if (buf[i] !== sig[i]) throw new Error("Invalid PNG signature");
  }

  let width = 0;
  let height = 0;
  let bitDepth = 0;
  let colorType = 0;
  const idatChunks: Buffer[] = [];

  let offset = 8;
  while (offset + 8 <= buf.length) {
    const len = buf.readUInt32BE(offset);
    const type = buf.toString("ascii", offset + 4, offset + 8);
    const dataStart = offset + 8;
    const dataEnd = dataStart + len;
    if (type === "IHDR") {
      width = buf.readUInt32BE(dataStart);
      height = buf.readUInt32BE(dataStart + 4);
      bitDepth = buf[dataStart + 8];
      colorType = buf[dataStart + 9];
      const interlace = buf[dataStart + 12];
      if (bitDepth !== 8 || (colorType !== 2 && colorType !== 6) || interlace !== 0) {
        throw new Error(`Unsupported PNG format (depth=${bitDepth}, colorType=${colorType}, interlace=${interlace})`);
      }
    } else if (type === "IDAT") {
      idatChunks.push(buf.subarray(dataStart, dataEnd));
    } else if (type === "IEND") {
      break;
    }
    offset = dataEnd + 4; // skip CRC
  }

  const raw = inflateSync(Buffer.concat(idatChunks));
  const bpp = colorType === 6 ? 4 : 3;
  const stride = width * bpp;
  const recon = new Uint8Array(height * stride);

  const paeth = (a: number, b: number, c: number): number => {
    const p = a + b - c;
    const pa = Math.abs(p - a);
    const pb = Math.abs(p - b);
    const pc = Math.abs(p - c);
    if (pa <= pb && pa <= pc) return a;
    return pb <= pc ? b : c;
  };

  let inPos = 0;
  for (let y = 0; y < height; y++) {
    const filter = raw[inPos++];
    const rowStart = y * stride;
    const prevRowStart = (y - 1) * stride;
    for (let x = 0; x < stride; x++) {
      const byte = raw[inPos++];
      const a = x >= bpp ? recon[rowStart + x - bpp] : 0;
      const b = y > 0 ? recon[prevRowStart + x] : 0;
      const c = x >= bpp && y > 0 ? recon[prevRowStart + x - bpp] : 0;
      let val = byte;
      if (filter === 1) val = (byte + a) & 0xff;
      else if (filter === 2) val = (byte + b) & 0xff;
      else if (filter === 3) val = (byte + ((a + b) >> 1)) & 0xff;
      else if (filter === 4) val = (byte + paeth(a, b, c)) & 0xff;
      recon[rowStart + x] = val;
    }
  }

  if (bpp === 4) return { width, height, data: recon };
  const rgba = new Uint8Array(width * height * 4);
  for (let i = 0, j = 0; i < recon.length; i += 3, j += 4) {
    rgba[j] = recon[i];
    rgba[j + 1] = recon[i + 1];
    rgba[j + 2] = recon[i + 2];
    rgba[j + 3] = 255;
  }
  return { width, height, data: rgba };
}

// Deterministic pixel-ink bounding-box scanner (no vision model).
function analyzeControlInk(pngBuffer: Buffer, dpr: number, border: BorderSpec): InkResult | null {
  const { width, height, data } = decodePng(pngBuffer);
  if (width < 4 || height < 4) return null;

  const px = (x: number, y: number): [number, number, number, number] => {
    const ix = Math.max(0, Math.min(width - 1, Math.round(x)));
    const iy = Math.max(0, Math.min(height - 1, Math.round(y)));
    const idx = (iy * width + ix) * 4;
    return [data[idx], data[idx + 1], data[idx + 2], data[idx + 3]];
  };

  // Clamp pill radii (e.g. 999px) to actual half-dimension
  const rCss = Math.min(border.radius, width / (2 * dpr), height / (2 * dpr));
  const rDev = rCss * dpr;

  const bTop = Math.ceil(border.top * dpr);
  const bBottom = Math.ceil(border.bottom * dpr);
  const bLeft = Math.ceil(border.left * dpr);
  const bRight = Math.ceil(border.right * dpr);
  const aaPad = Math.max(2, Math.ceil(1.5 * dpr));

  const innerLeft = bLeft + aaPad;
  const innerRight = width - 1 - bRight - aaPad;
  const innerTop = bTop + aaPad;
  const innerBottom = height - 1 - bBottom - aaPad;
  if (innerRight <= innerLeft || innerBottom <= innerTop) return null;

  // Exact rounded-rect interior predicate so curved corner borders never register as ink
  const innerR = Math.max(0, rDev - Math.max(bTop, bLeft) - aaPad);
  const isInsideRoundedInterior = (x: number, y: number): boolean => {
    if (x < innerLeft || x > innerRight || y < innerTop || y > innerBottom) return false;
    if (innerR <= 0) return true;
    const cxLeft = innerLeft + innerR;
    const cxRight = innerRight - innerR;
    const cyTop = innerTop + innerR;
    const cyBottom = innerBottom - innerR;
    if (x < cxLeft && y < cyTop) return Math.hypot(x - cxLeft, y - cyTop) <= innerR;
    if (x > cxRight && y < cyTop) return Math.hypot(x - cxRight, y - cyTop) <= innerR;
    if (x < cxLeft && y > cyBottom) return Math.hypot(x - cxLeft, y - cyBottom) <= innerR;
    if (x > cxRight && y > cyBottom) return Math.hypot(x - cxRight, y - cyBottom) <= innerR;
    return true;
  };

  const midX = (innerLeft + innerRight) / 2;
  const midY = (innerTop + innerBottom) / 2;
  const samples = [
    px(midX, innerTop),
    px(midX, innerBottom),
    px(Math.min(innerRight, innerLeft + innerR + 1), innerTop),
    px(Math.max(innerLeft, innerRight - innerR - 1), innerBottom),
    px(innerLeft, midY),
    px(innerRight, midY),
  ];

  // Pick medoid background sample; bail out if background is strongly non-uniform (e.g. gradient/photo)
  let bg = samples[0];
  let bestScore = Infinity;
  for (const s of samples) {
    let dist = 0;
    for (const t of samples) {
      dist += Math.hypot(s[0] - t[0], s[1] - t[1], s[2] - t[2]);
    }
    if (dist < bestScore) {
      bestScore = dist;
      bg = s;
    }
  }
  const nearBgCount = samples.filter(
    (s) => Math.hypot(s[0] - bg[0], s[1] - bg[1], s[2] - bg[2]) <= 22
  ).length;
  if (nearBgCount < 4) return null;

  let minX = Infinity;
  let maxX = -Infinity;
  let minY = Infinity;
  let maxY = -Infinity;
  let inkPixels = 0;
  const threshold = 28;

  for (let y = innerTop; y <= innerBottom; y++) {
    for (let x = innerLeft; x <= innerRight; x++) {
      if (!isInsideRoundedInterior(x, y)) continue;
      const idx = (y * width + x) * 4;
      const d = Math.hypot(data[idx] - bg[0], data[idx + 1] - bg[1], data[idx + 2] - bg[2]);
      if (d > threshold) {
        inkPixels++;
        if (x < minX) minX = x;
        if (x > maxX) maxX = x;
        if (y < minY) minY = y;
        if (y > maxY) maxY = y;
      }
    }
  }

  if (inkPixels < 6) return null;

  const topInkGap = (minY - bTop) / dpr;
  const bottomInkGap = (height - bBottom - 1 - maxY) / dpr;
  const leftInkGap = (minX - bLeft) / dpr;
  const rightInkGap = (width - bRight - 1 - maxX) / dpr;

  return {
    topInkGap: Number(topInkGap.toFixed(2)),
    bottomInkGap: Number(bottomInkGap.toFixed(2)),
    leftInkGap: Number(leftInkGap.toFixed(2)),
    rightInkGap: Number(rightInkGap.toFixed(2)),
    verticalDelta: Number((topInkGap - bottomInkGap).toFixed(2)),
    horizontalDelta: Number((leftInkGap - rightInkGap).toFixed(2)),
    inkPixels,
  };
}

// Lightweight zero-dep Chrome DevTools Protocol client over Node's built-in WebSocket.
class CdpBrowser {
  private proc: ChildProcess;
  private ws: WebSocket;
  private userDataDir: string;
  private nextId = 1;
  private pending = new Map<
    number,
    { resolve: (val: any) => void; reject: (err: Error) => void; timer: NodeJS.Timeout }
  >();
  private eventListeners = new Map<string, Set<(params: any) => void>>();
  private closed = false;

  private constructor(proc: ChildProcess, ws: WebSocket, userDataDir: string) {
    this.proc = proc;
    this.ws = ws;
    this.userDataDir = userDataDir;

    ws.addEventListener("message", (evt) => {
      const msg = JSON.parse(typeof evt.data === "string" ? evt.data : String(evt.data));
      if (typeof msg.id === "number") {
        const entry = this.pending.get(msg.id);
        if (!entry) return;
        this.pending.delete(msg.id);
        clearTimeout(entry.timer);
        if (msg.error) {
          entry.reject(new Error(`CDP ${msg.error.code}: ${msg.error.message}`));
        } else {
          entry.resolve(msg.result);
        }
      } else if (msg.method) {
        const key = msg.sessionId ? `${msg.sessionId}:${msg.method}` : msg.method;
        const listeners = this.eventListeners.get(key);
        if (listeners) {
          for (const fn of listeners) fn(msg.params);
        }
      }
    });

    ws.addEventListener("close", () => {
      for (const [, entry] of this.pending) {
        clearTimeout(entry.timer);
        entry.reject(new Error("CDP WebSocket closed"));
      }
      this.pending.clear();
    });
  }

  static async launch(): Promise<CdpBrowser> {
    const execPath = findChromeExecutable();
    const userDataDir = mkdtempSync(path.join(tmpdir(), "layout-check-"));
    const isHeadlessShell = path.basename(execPath).includes("headless-shell");
    const args = [
      isHeadlessShell ? "--headless" : "--headless=new",
      "--remote-debugging-port=0",
      "--no-first-run",
      "--no-default-browser-check",
      "--disable-background-networking",
      "--disable-component-update",
      "--disable-sync",
      "--disable-gpu",
      "--disable-dev-shm-usage",
      "--hide-scrollbars",
      "--mute-audio",
      `--user-data-dir=${userDataDir}`,
      "about:blank",
    ];

    const proc = spawn(execPath, args, { stdio: ["ignore", "ignore", "pipe"] });
    const wsUrl = await new Promise<string>((resolve, reject) => {
      let stderr = "";
      const timer = setTimeout(() => {
        proc.kill("SIGKILL");
        reject(new Error(`Timed out waiting for Chrome DevTools endpoint.\n${stderr}`));
      }, 15_000);

      proc.stderr!.on("data", (chunk: Buffer) => {
        stderr += chunk.toString("utf8");
        const match = /DevTools listening on (ws:\/\/[^\s]+)/.exec(stderr);
        if (match) {
          clearTimeout(timer);
          resolve(match[1]);
        }
      });
      proc.once("exit", (code) => {
        clearTimeout(timer);
        reject(new Error(`Chrome exited before DevTools started (code ${code}).\n${stderr}`));
      });
      proc.once("error", (err) => {
        clearTimeout(timer);
        reject(err);
      });
    });

    const ws = new WebSocket(wsUrl);
    await new Promise<void>((resolve, reject) => {
      const timer = setTimeout(() => reject(new Error("Timed out connecting CDP WebSocket")), 10_000);
      ws.addEventListener("open", () => {
        clearTimeout(timer);
        resolve();
      });
      ws.addEventListener("error", () => {
        clearTimeout(timer);
        reject(new Error("Failed to connect CDP WebSocket"));
      });
    });

    return new CdpBrowser(proc, ws, userDataDir);
  }

  send(method: string, params: Record<string, any> = {}, sessionId?: string, timeoutMs = 20_000): Promise<any> {
    const id = this.nextId++;
    const payload: Record<string, any> = { id, method, params };
    if (sessionId) payload.sessionId = sessionId;

    return new Promise((resolve, reject) => {
      const timer = setTimeout(() => {
        this.pending.delete(id);
        reject(new Error(`CDP timeout on ${method}`));
      }, timeoutMs);
      this.pending.set(id, { resolve, reject, timer });
      this.ws.send(JSON.stringify(payload));
    });
  }

  waitForEvent(method: string, sessionId: string, timeoutMs = 12_000): Promise<any> {
    const key = `${sessionId}:${method}`;
    return new Promise((resolve, reject) => {
      let set = this.eventListeners.get(key);
      if (!set) {
        set = new Set();
        this.eventListeners.set(key, set);
      }
      const handler = (params: any) => {
        clearTimeout(timer);
        set!.delete(handler);
        resolve(params);
      };
      const timer = setTimeout(() => {
        set!.delete(handler);
        reject(new Error(`Timed out waiting for ${method}`));
      }, timeoutMs);
      set.add(handler);
    });
  }

  async openPage(
    url: string,
    viewportWidth: number,
    viewportHeight: number,
    dpr: number,
    theme?: "light" | "dark"
  ): Promise<{ targetId: string; sessionId: string }> {
    const { targetId } = await this.send("Target.createTarget", { url: "about:blank" });
    const { sessionId } = await this.send("Target.attachToTarget", { targetId, flatten: true });

    await this.send("Page.enable", {}, sessionId);
    await this.send("Runtime.enable", {}, sessionId);
    await this.send(
      "Emulation.setDeviceMetricsOverride",
      {
        width: viewportWidth,
        height: viewportHeight,
        deviceScaleFactor: dpr,
        mobile: viewportWidth <= 480,
      },
      sessionId
    );
    if (theme) {
      await this.send(
        "Emulation.setEmulatedMedia",
        { features: [{ name: "prefers-color-scheme", value: theme }] },
        sessionId
      );
    }

    const loadPromise = this.waitForEvent("Page.loadEventFired", sessionId, 15_000).catch(() => {});
    await this.send("Page.navigate", { url }, sessionId);
    await loadPromise;

    // Wait for fonts and a brief layout settle (handles async hydration/styles)
    await this.evaluate(
      sessionId,
      `Promise.race([
        (document.fonts ? document.fonts.ready : Promise.resolve()),
        new Promise(r => setTimeout(r, 3000))
      ]).then(() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r))))`
    );
    // Short settle for dynamic client scripts without stalling on live websockets
    if (/^https?:\/\//i.test(url)) {
      await new Promise((r) => setTimeout(r, 400));
    }

    return { targetId, sessionId };
  }

  async evaluate<T = any>(sessionId: string, expression: string): Promise<T> {
    const res = await this.send(
      "Runtime.evaluate",
      { expression, awaitPromise: true, returnByValue: true },
      sessionId
    );
    if (res.exceptionDetails) {
      const desc =
        res.exceptionDetails.exception?.description ||
        res.exceptionDetails.text ||
        "Runtime.evaluate exception";
      throw new Error(desc);
    }
    return res.result?.value as T;
  }

  async captureClipPng(
    sessionId: string,
    clip: { x: number; y: number; width: number; height: number }
  ): Promise<Buffer> {
    const res = await this.send(
      "Page.captureScreenshot",
      {
        format: "png",
        captureBeyondViewport: true,
        clip: { x: clip.x, y: clip.y, width: clip.width, height: clip.height, scale: 1 },
      },
      sessionId,
      10_000
    );
    return Buffer.from(res.data, "base64");
  }

  async closePage(targetId: string): Promise<void> {
    await this.send("Target.closeTarget", { targetId }).catch(() => {});
  }

  async close(): Promise<void> {
    if (this.closed) return;
    this.closed = true;
    try {
      this.ws.close();
    } catch {}
    try {
      this.proc.kill("SIGTERM");
    } catch {}
    await new Promise((r) => setTimeout(r, 120));
    try {
      if (this.proc.exitCode === null) this.proc.kill("SIGKILL");
    } catch {}
    try {
      rmSync(this.userDataDir, { recursive: true, force: true });
    } catch {}
  }
}

// Browser-side deterministic DOM + CSSOM + Range + SVG/Canvas geometry audit.
// Defined as a real function so Node strips TS types before serializing via .toString().
function domAudit(vpW: number, rootSel: string | null) {
    const findings: Finding[] = [];
    const round = (n: number) => Math.round(n * 100) / 100;

    const rootEl: Element = rootSel ? document.querySelector(rootSel) || document.body : document.body;
    const qAll = (sel: string): Element[] => {
      const list = Array.from(rootEl.querySelectorAll(sel));
      if (rootEl !== document.body && rootEl.matches(sel)) list.unshift(rootEl);
      return list;
    };

    function isVisible(el: Element | null): el is Element {
      if (!el || el.nodeType !== 1) return false;
      const cs = getComputedStyle(el);
      if (cs.display === "none" || cs.visibility === "hidden" || parseFloat(cs.opacity) === 0) {
        return false;
      }
      // Exclude screen-reader-only / visually-hidden accessibility nodes
      if (cs.clip === "rect(0px, 0px, 0px, 0px)" || cs.clipPath === "inset(50%)") return false;
      const r = el.getBoundingClientRect();
      return r.width > 1.5 && r.height > 1.5;
    }

    function describe(el: Element | null): string {
      if (!el || el.nodeType !== 1) return "<unknown>";
      const tag = el.tagName.toLowerCase();
      const id = el.id ? `#${el.id}` : "";
      const classes =
        typeof (el as HTMLElement).className === "string"
          ? (el as HTMLElement).className
              .trim()
              .split(/\s+/)
              .filter(Boolean)
              .slice(0, 2)
              .map((c) => `.${c}`)
              .join("")
          : "";
      let nth = "";
      if (el.parentElement && !id) {
        const siblings = Array.from(el.parentElement.children);
        const same = siblings.filter(
          (c) => c.tagName === el.tagName && (c as HTMLElement).className === (el as HTMLElement).className
        );
        if (same.length > 1) {
          const idx = siblings.filter((c) => c.tagName === el.tagName).indexOf(el) + 1;
          nth = `:nth-of-type(${idx})`;
        }
      }
      const txt = (el.textContent || "").replace(/\s+/g, " ").trim();
      const snippet = txt && txt.length <= 28 && el.children.length <= 2 ? ` "${txt}"` : "";
      return `${tag}${id}${classes}${nth}${snippet}`;
    }

    function hasOpaqueBackground(cs: CSSStyleDeclaration): boolean {
      const bg = cs.backgroundColor;
      if (!bg || bg === "transparent") return false;
      const m = /rgba?\(\s*\d+\s*,\s*\d+\s*,\s*\d+(?:\s*,\s*([\d.]+))?\s*\)/.exec(bg);
      if (!m) return true;
      return m[1] === undefined || parseFloat(m[1]) >= 0.85;
    }

    function getDirectTextLineCount(el: Element): number {
      const range = document.createRange();
      const rects: DOMRect[] = [];
      const walker = document.createTreeWalker(el, NodeFilter.SHOW_TEXT);
      let node: Node | null;
      while ((node = walker.nextNode())) {
        if (!node.textContent || !node.textContent.trim()) continue;
        if (!isVisible(node.parentElement)) continue;
        range.selectNodeContents(node);
        for (const r of Array.from(range.getClientRects())) {
          if (r.width > 1.5 && r.height > 1.5) rects.push(r);
        }
      }
      if (!rects.length) return 0;
      const lines: { top: number; bottom: number }[] = [];
      for (const r of rects) {
        const match = lines.find((l) => Math.min(l.bottom, r.bottom) - Math.max(l.top, r.top) > 2);
        if (match) {
          match.top = Math.min(match.top, r.top);
          match.bottom = Math.max(match.bottom, r.bottom);
        } else {
          lines.push({ top: r.top, bottom: r.bottom });
        }
      }
      return lines.length;
    }

    const measureCanvas = document.createElement("canvas");
    const measureCtx = measureCanvas.getContext("2d")!;

    function getTextCapCenterY(el: Element) {
      const walker = document.createTreeWalker(el, NodeFilter.SHOW_TEXT);
      let node: Node | null;
      let targetNode: Node | null = null;
      while ((node = walker.nextNode())) {
        if (node.textContent && node.textContent.trim() && isVisible(node.parentElement)) {
          targetNode = node;
          break;
        }
      }
      if (!targetNode || !targetNode.parentElement) return null;
      const range = document.createRange();
      range.selectNodeContents(targetNode);
      const rects = Array.from(range.getClientRects()).filter((r) => r.width > 0.5 && r.height > 0.5);
      if (!rects.length) return null;
      const textRect = rects[0];
      const cs = getComputedStyle(targetNode.parentElement);

      measureCtx.font = `${cs.fontStyle} ${cs.fontWeight} ${cs.fontSize} ${cs.fontFamily}`;
      const capMetrics = measureCtx.measureText("H");
      const fontMetrics = measureCtx.measureText("Hg");
      const fs = parseFloat(cs.fontSize) || 14;
      const fontAsc = fontMetrics.fontBoundingBoxAscent || fs * 0.8;
      const fontDesc = fontMetrics.fontBoundingBoxDescent || fs * 0.2;
      const capAsc = capMetrics.actualBoundingBoxAscent || fs * 0.72;
      const leading = textRect.height - (fontAsc + fontDesc);
      const baselineY = textRect.top + leading / 2 + fontAsc;
      const capCenterY = baselineY - capAsc / 2;
      return {
        capCenterY,
        baselineY,
        textRectTop: textRect.top,
        textRectBottom: textRect.bottom,
        capHeight: capAsc,
      };
    }

    // 1. HORIZONTAL_OVERFLOW
    if (!rootSel && document.documentElement.scrollWidth > window.innerWidth + 1) {
      findings.push({
        check: "HORIZONTAL_OVERFLOW",
        severity: "error",
        viewport: vpW,
        selector: "html",
        message: `Document overflows viewport horizontally (${document.documentElement.scrollWidth}px > ${window.innerWidth}px)`,
        cause: `overflow delta +${round(document.documentElement.scrollWidth - window.innerWidth)}px`,
      });
    }

    // 2. NEAR_MISS_ALIGNMENT + dominant left-rail summary
    const allContainers = qAll("main, section, article, div, header, form");
    const railMap = new Map<number, string[]>();

    for (const parent of allContainers) {
      if (!isVisible(parent)) continue;
      const pcs = getComputedStyle(parent);
      const isVerticalStack =
        pcs.display === "block" ||
        (pcs.display.includes("flex") && pcs.flexDirection.startsWith("column")) ||
        (pcs.display.includes("grid") && pcs.gridTemplateColumns.split(" ").length === 1);
      if (!isVerticalStack) continue;

      const children = Array.from(parent.children).filter((c) => {
        if (!isVisible(c)) return false;
        const ccs = getComputedStyle(c);
        return ccs.position !== "absolute" && ccs.position !== "fixed";
      });
      if (children.length < 2) continue;

      if (parent.matches("main, .page") || (rootSel && parent === rootEl)) {
        for (const c of children) {
          const x = Math.round(c.getBoundingClientRect().left * 2) / 2;
          if (!railMap.has(x)) railMap.set(x, []);
          railMap.get(x)!.push(describe(c));
        }
      }

      // Skip centered vertical stacks where siblings share a centerX rail
      const centerXs = children.map((c) => {
        const r = c.getBoundingClientRect();
        return r.left + r.width / 2;
      });
      const medianCenter = [...centerXs].sort((a, b) => a - b)[Math.floor(centerXs.length / 2)];
      const allCentered =
        children.every((_, idx) => Math.abs(centerXs[idx] - medianCenter) <= 1.5) &&
        (pcs.textAlign === "center" || pcs.alignItems === "center" || pcs.justifyItems === "center");
      if (allCentered) continue;

      const leftBuckets = new Map<number, Element[]>();
      for (const c of children) {
        const x = Math.round(c.getBoundingClientRect().left * 2) / 2;
        if (!leftBuckets.has(x)) leftBuckets.set(x, []);
        leftBuckets.get(x)!.push(c);
      }
      const sortedBuckets = Array.from(leftBuckets.entries()).sort((a, b) => b[1].length - a[1].length);
      const [dominantX, dominantEls] = sortedBuckets[0];
      const refCs = getComputedStyle(dominantEls[0]);

      for (const [x, els] of sortedBuckets.slice(1)) {
        const diff = x - dominantX;
        const absDiff = Math.abs(diff);
        if (absDiff > 1.25 && absDiff <= 6) {
          for (const outlier of els) {
            const ocs = getComputedStyle(outlier);
            const ml = parseFloat(ocs.marginLeft) || 0;
            // Allow intentional optical left-hanging margin on large display headings
            if (outlier.matches("h1, h2") && parseFloat(ocs.fontSize) >= 36 && ml < 0 && ml >= -4) {
              continue;
            }
            findings.push({
              check: "NEAR_MISS_ALIGNMENT",
              severity: "warn",
              viewport: vpW,
              selector: `${describe(outlier)} (in ${describe(parent)})`,
              message: `Left edge misses sibling rail by ${diff > 0 ? "+" : ""}${round(diff)}px (rail has ${dominantEls.length} aligned peers)`,
              cause: `margin-left: ${ocs.marginLeft} (peers: ${refCs.marginLeft}); border-left: ${ocs.borderLeftWidth} (peers: ${refCs.borderLeftWidth})`,
            });
          }
        }
      }
    }

    const railSummary: RailEntry[] = Array.from(railMap.entries())
      .sort((a, b) => b[1].length - a[1].length)
      .map(([x, elements]) => ({ x, count: elements.length, elements }));

    // 3. SIBLING_HEIGHT_MISMATCH, SIBLING_GAP_INCONSISTENCY, PEER_WRAP_MISMATCH
    for (const parent of [...allContainers, ...qAll("nav, ul, ol")]) {
      if (!isVisible(parent)) continue;
      const pcs = getComputedStyle(parent);
      const isRow =
        (pcs.display.includes("flex") && !pcs.flexDirection.startsWith("column")) ||
        (pcs.display.includes("grid") && pcs.gridTemplateColumns.split(" ").length > 1);
      if (!isRow) continue;

      const children = Array.from(parent.children).filter(isVisible);
      if (children.length < 2) continue;

      const rects = children.map((el) => ({ el, r: el.getBoundingClientRect(), cs: getComputedStyle(el) }));
      const sameRow = rects.every((item, idx) => idx === 0 || item.r.left >= rects[idx - 1].r.right - 2);
      if (!sameRow) continue;

      // 3a. Boxed control height parity
      const controls = rects.filter(({ el, cs }) => {
        if (!el.matches("input, select, button, a, [role='button'], [role='tab']")) return false;
        if (el.matches("input, select")) return true;
        return parseFloat(cs.borderTopWidth) > 0 || hasOpaqueBackground(cs);
      });
      if (controls.length >= 2) {
        const heights = controls.map((c) => c.r.height);
        const minH = Math.min(...heights);
        const maxH = Math.max(...heights);
        const diff = maxH - minH;
        if (diff > 0.5 && diff <= 6) {
          const tallest = controls.find((c) => c.r.height === maxH)!;
          const shortest = controls.find((c) => c.r.height === minH)!;
          const breakdown = (item: (typeof controls)[number]) =>
            `${round(item.r.height)}px (pad ${round(parseFloat(item.cs.paddingTop))}+${round(parseFloat(item.cs.paddingBottom))}, border ${round(parseFloat(item.cs.borderTopWidth))}+${round(parseFloat(item.cs.borderBottomWidth))}, line-height ${item.cs.lineHeight})`;
          findings.push({
            check: "SIBLING_HEIGHT_MISMATCH",
            severity: "error",
            viewport: vpW,
            selector: describe(parent),
            message: `Row controls differ in height by ${round(diff)}px (${round(minH)}px vs ${round(maxH)}px)`,
            cause: `${describe(shortest.el)}: ${breakdown(shortest)} vs ${describe(tallest.el)}: ${breakdown(tallest)}`,
          });
        }
      }

      // 3b. Homogeneous horizontal peer gap consistency
      const allSameTag = children.every((c) => c.tagName === children[0].tagName);
      if (
        children.length >= 3 &&
        allSameTag &&
        pcs.justifyContent !== "space-between" &&
        pcs.justifyContent !== "space-around" &&
        pcs.justifyContent !== "space-evenly"
      ) {
        const gaps = [];
        for (let i = 0; i < rects.length - 1; i++) {
          gaps.push({
            gap: round(rects[i + 1].r.left - rects[i].r.right),
            leftEl: rects[i].el,
            rightEl: rects[i + 1].el,
            rightMarginLeft: parseFloat(rects[i + 1].cs.marginLeft),
            leftMarginRight: parseFloat(rects[i].cs.marginRight),
          });
        }
        const vals = gaps.map((g) => g.gap);
        const minG = Math.min(...vals);
        const maxG = Math.max(...vals);
        const spread = maxG - minG;
        if (spread > 1.25 && maxG < 48) {
          const outlier = gaps.find((g) => g.gap === maxG)!;
          findings.push({
            check: "SIBLING_GAP_INCONSISTENCY",
            severity: "warn",
            viewport: vpW,
            selector: describe(parent),
            message: `Inconsistent horizontal gaps across peers: [${vals.join("px, ")}px] (spread ${round(spread)}px)`,
            cause: `gap between ${describe(outlier.leftEl)} and ${describe(outlier.rightEl)} is ${outlier.gap}px (container gap=${pcs.columnGap}, extra margin-left=${outlier.rightMarginLeft}px, margin-right=${outlier.leftMarginRight}px)`,
          });
        }
      }

      // 3c. Single-item wrapping mismatch among horizontal single-block peers (tabs, nav links, buttons, chips)
      if (children.length >= 3) {
        const lineCounts = children
          .filter((el) => {
            // Skip multi-block cards (e.g. an <article> deliberately containing two stacked <p> elements)
            const blockKids = Array.from(el.children).filter((c) => {
              if (!isVisible(c)) return false;
              const d = getComputedStyle(c).display;
              return d === "block" || d === "flex" || d === "grid";
            });
            return blockKids.length <= 1;
          })
          .map((el) => ({ el, lines: getDirectTextLineCount(el) }))
          .filter((x) => x.lines > 0);
        if (lineCounts.length >= 3) {
          const singleLine = lineCounts.filter((x) => x.lines === 1);
          const wrapped = lineCounts.filter((x) => x.lines >= 2);
          if (singleLine.length >= Math.ceil(lineCounts.length / 2) && wrapped.length > 0) {
            findings.push({
              check: "PEER_WRAP_MISMATCH",
              severity: "error",
              viewport: vpW,
              selector: describe(parent),
              message: `${wrapped.length}/${lineCounts.length} horizontal peers wrap onto multiple lines while siblings stay single-line`,
              cause: `wrapped: ${wrapped.map((w) => `${describe(w.el)} (${w.lines} lines)`).join(", ")}`,
            });
          }
        }
      }
    }

    // 4. OPTICAL_CENTER_DRIFT (horizontal icon + text cap-height centering)
    for (const el of qAll("button, a, .status-pill, [role='button'], [role='tab']")) {
      if (!isVisible(el)) continue;
      const svg = el.querySelector(":scope > svg") as SVGSVGElement | null;
      if (!svg || !isVisible(svg)) continue;
      const textInfo = getTextCapCenterY(el);
      if (!textInfo) continue;

      const svgRect = svg.getBoundingClientRect();
      // Only side-by-side horizontal icon + text pairs
      if (Math.abs(svgRect.top + svgRect.height / 2 - textInfo.capCenterY) > Math.max(svgRect.height, 20)) {
        continue;
      }
      if (svgRect.bottom <= textInfo.textRectTop || svgRect.top >= textInfo.textRectBottom) continue;

      let svgInkCenterY = svgRect.top + svgRect.height / 2;
      let viewBoxShift = 0;
      try {
        const bbox = svg.getBBox();
        const ctm = svg.getScreenCTM();
        if (bbox && bbox.height > 0 && ctm) {
          const ptTop = svg.createSVGPoint();
          ptTop.x = bbox.x + bbox.width / 2;
          ptTop.y = bbox.y;
          const ptBot = svg.createSVGPoint();
          ptBot.x = bbox.x + bbox.width / 2;
          ptBot.y = bbox.y + bbox.height;
          const screenTop = ptTop.matrixTransform(ctm).y;
          const screenBot = ptBot.matrixTransform(ctm).y;
          svgInkCenterY = (screenTop + screenBot) / 2;
          viewBoxShift = svgInkCenterY - (svgRect.top + svgRect.height / 2);
        }
      } catch {}

      const drift = svgInkCenterY - textInfo.capCenterY;
      if (Math.abs(drift) > 1.5) {
        findings.push({
          check: "OPTICAL_CENTER_DRIFT",
          severity: "warn",
          viewport: vpW,
          selector: describe(el),
          message: `Icon visual center is ${round(Math.abs(drift))}px ${drift > 0 ? "below" : "above"} text cap-height center`,
          cause: `svg ink centerY=${round(svgInkCenterY)}px (viewBox internal offset ${viewBoxShift >= 0 ? "+" : ""}${round(viewBoxShift)}px) vs text cap-centerY=${round(textInfo.capCenterY)}px`,
        });
      }
    }

    // 4b. MIXED_FONT_CAP_MISMATCH (adjacent same-baseline inline spans)
    const measureInlineSpanCap = (span: Element) => {
      const cs = getComputedStyle(span);
      if (cs.verticalAlign !== "baseline") return null;
      const isChip =
        parseFloat(cs.borderTopWidth) > 0 ||
        (hasOpaqueBackground(cs) && parseFloat(cs.paddingLeft) >= 4);
      if (isChip) return null;

      const text = (span.textContent || "").trim();
      if (!/[A-Za-z]/.test(text)) return null;

      const walker = document.createTreeWalker(span, NodeFilter.SHOW_TEXT);
      let node: Node | null;
      let firstNode: Node | null = null;
      while ((node = walker.nextNode())) {
        if (node.textContent && /[A-Za-z]/.test(node.textContent) && isVisible(node.parentElement)) {
          firstNode = node;
          break;
        }
      }
      if (!firstNode || !firstNode.parentElement) return null;
      const range = document.createRange();
      range.selectNodeContents(firstNode);
      const rects = Array.from(range.getClientRects()).filter((r) => r.width > 1 && r.height > 1);
      if (!rects.length) return null;
      const rect = rects[0];

      const hostCs = getComputedStyle(firstNode.parentElement);
      const fontSize = parseFloat(hostCs.fontSize) || 0;
      if (fontSize < 10) return null;
      measureCtx.font = `${hostCs.fontStyle} ${hostCs.fontWeight} ${hostCs.fontSize} ${hostCs.fontFamily}`;
      const fm = measureCtx.measureText("Hg");
      const cm = measureCtx.measureText("H");
      const fontAsc = fm.fontBoundingBoxAscent || fontSize * 0.8;
      const fontDesc = fm.fontBoundingBoxDescent || fontSize * 0.2;
      const capHeight = cm.actualBoundingBoxAscent || fontSize * 0.72;
      const baselineY = rect.top + (rect.height - (fontAsc + fontDesc)) / 2 + fontAsc;

      return {
        el: span,
        rect,
        fontSize,
        primaryFamily: hostCs.fontFamily.split(",")[0].replace(/['"]/g, "").trim(),
        capHeight,
        baselineY,
      };
    };

    const seenCapPairs = new Set<string>();
    for (const container of qAll("h1, h2, h3, h4, h5, h6, a, button, span, [class*='wordmark'], [class*='brand'], [class*='logo']")) {
      if (!isVisible(container)) continue;
      const inlineKids = Array.from(container.children).filter((c) => {
        if (!isVisible(c)) return false;
        if (c.matches("sup, sub, code, kbd, samp, small, svg, img, br")) return false;
        const ccs = getComputedStyle(c);
        return ccs.display === "inline" || ccs.display === "inline-block";
      });
      if (inlineKids.length < 2) continue;
      if (getDirectTextLineCount(container) !== 1) continue;

      const measured = inlineKids.map(measureInlineSpanCap).filter((x): x is NonNullable<typeof x> => x !== null);
      if (measured.length < 2) continue;

      for (let i = 0; i < measured.length - 1; i++) {
        const a = measured[i];
        const b = measured[i + 1];
        const horizGap = b.rect.left - a.rect.right;
        const maxFs = Math.max(a.fontSize, b.fontSize);
        const minFs = Math.min(a.fontSize, b.fontSize);
        if (horizGap < -2 || horizGap > maxFs * 1.5) continue;
        if (Math.abs(a.baselineY - b.baselineY) > 3) continue;

        const diffFamily = a.primaryFamily !== b.primaryFamily;
        const sizeRatio = maxFs / minFs;
        if (sizeRatio > 1.5) continue;
        if (!diffFamily && sizeRatio < 1.03) continue;

        const capDelta = Math.abs(a.capHeight - b.capHeight);
        const capPct = capDelta / Math.min(a.capHeight, b.capHeight);
        if (capDelta > 1.5 && capPct > 0.03) {
          const pairKey = `${describe(a.el)}|${describe(b.el)}`;
          if (seenCapPairs.has(pairKey)) continue;
          seenCapPairs.add(pairKey);
          findings.push({
            check: "MIXED_FONT_CAP_MISMATCH",
            severity: "warn",
            viewport: vpW,
            selector: `${describe(container)} (${describe(a.el)} vs ${describe(b.el)})`,
            message: `Adjacent same-baseline inline spans differ in cap height by ${round(capDelta)}px (${round(capPct * 100)}%: ${round(a.capHeight)}px vs ${round(b.capHeight)}px)`,
            cause: `${describe(a.el)}: ${round(a.fontSize)}px ${a.primaryFamily} (cap ${round(a.capHeight)}px) vs ${describe(b.el)}: ${round(b.fontSize)}px ${b.primaryFamily} (cap ${round(b.capHeight)}px)`,
          });
        }
      }
    }

    // 5. PROXIMITY_VIOLATION (headings and form labels)
    for (const heading of qAll("h1, h2, h3, h4, h5, h6")) {
      if (!isVisible(heading) || !heading.parentElement) continue;
      const siblings = Array.from(heading.parentElement.children).filter((c) => {
        if (!isVisible(c)) return false;
        const ccs = getComputedStyle(c);
        return ccs.position !== "absolute" && ccs.position !== "fixed";
      });
      const idx = siblings.indexOf(heading);
      if (idx <= 0 || idx >= siblings.length - 1) continue;
      const prev = siblings[idx - 1];
      const next = siblings[idx + 1];
      const rH = heading.getBoundingClientRect();
      const rPrev = prev.getBoundingClientRect();
      const rNext = next.getBoundingClientRect();
      if (rH.top < rPrev.bottom - 2 || rNext.top < rH.bottom - 2) continue;
      if (rPrev.height < 12) continue;
      const gapAbove = round(rH.top - rPrev.bottom);
      const gapBelow = round(rNext.top - rH.bottom);
      if (gapAbove > 0 && gapAbove < gapBelow) {
        const csH = getComputedStyle(heading);
        findings.push({
          check: "PROXIMITY_VIOLATION",
          severity: "error",
          viewport: vpW,
          selector: describe(heading),
          message: `Heading is closer to preceding block (${gapAbove}px above) than to its own content (${gapBelow}px below)`,
          cause: `margin-top: ${csH.marginTop}, margin-bottom: ${csH.marginBottom}`,
        });
      }
    }

    for (const label of qAll("label[for]")) {
      if (!isVisible(label)) continue;
      const target = document.getElementById(label.getAttribute("for") || "");
      if (!target || !isVisible(target)) continue;
      const rL = label.getBoundingClientRect();
      const rT = target.getBoundingClientRect();
      if (rT.top < rL.bottom - 1) continue;
      const gapToControl = round(rT.top - rL.bottom);

      const wrapper = label.closest(".field, .form-group, div") || label;
      const parent = wrapper.parentElement;
      if (!parent) continue;
      const siblings = Array.from(parent.children).filter(isVisible);
      const wIdx = siblings.indexOf(wrapper);
      if (wIdx <= 0) continue;
      const prevSibling = siblings[wIdx - 1];
      if (/^H[1-6]$/.test(prevSibling.tagName)) continue;
      const rPrev = prevSibling.getBoundingClientRect();
      if (rL.top < rPrev.bottom - 1) continue;
      const gapAbove = round(rL.top - rPrev.bottom);

      if (gapToControl >= gapAbove) {
        const csL = getComputedStyle(label);
        findings.push({
          check: "PROXIMITY_VIOLATION",
          severity: "error",
          viewport: vpW,
          selector: describe(label),
          message: `Form label is farther from its input (${gapToControl}px) than from the previous group (${gapAbove}px)`,
          cause: `label margin-bottom: ${csL.marginBottom}; wrapper gap above: ${gapAbove}px`,
        });
      }
    }

    // 6. NON_CONCENTRIC_RADIUS (nested frame/panel/row containers)
    const roundedEls = qAll("div, section, article, aside, form, ul").filter((el) => {
      if (!isVisible(el)) return false;
      const cs = getComputedStyle(el);
      const r = parseFloat(cs.borderTopLeftRadius);
      const rect = el.getBoundingClientRect();
      return r >= 4 && r < rect.height / 2 - 1;
    });

    const reportedConcentric = new Set<string>();
    for (const child of roundedEls) {
      let parent = child.parentElement;
      while (parent && parent !== document.body) {
        const pcs = getComputedStyle(parent);
        const pr = parseFloat(pcs.borderTopLeftRadius);
        const hasSurface = parseFloat(pcs.borderTopWidth) > 0 || hasOpaqueBackground(pcs);
        if (pr >= 4 && hasSurface) {
          const cr = parseFloat(getComputedStyle(child).borderTopLeftRadius);
          const pRect = parent.getBoundingClientRect();
          const cRect = child.getBoundingClientRect();
          // Only nested frames/rows spanning at least half their parent's width (skip small icons/bars)
          if (cRect.width >= pRect.width * 0.5) {
            const insetLeft = cRect.left - (pRect.left + parseFloat(pcs.borderLeftWidth));
            const insetBottom = pRect.bottom - parseFloat(pcs.borderBottomWidth) - cRect.bottom;
            const insetTop = cRect.top - (pRect.top + parseFloat(pcs.borderTopWidth));
            const minCornerInset = Math.min(insetLeft, insetTop, insetBottom);

            if (insetLeft >= 2 && insetLeft <= 24 && minCornerInset >= 2 && minCornerInset <= 24) {
              const expected = Math.max(0, pr - insetLeft);
              const diff = Math.abs(cr - expected);
              const key = `${describe(parent)}>${(child as HTMLElement).className || child.tagName}`;
              if (diff > 2.5 && !reportedConcentric.has(key)) {
                reportedConcentric.add(key);
                findings.push({
                  check: "NON_CONCENTRIC_RADIUS",
                  severity: "warn",
                  viewport: vpW,
                  selector: `${describe(parent)} > ${describe(child)}`,
                  message: `Nested border-radius is non-concentric: outer ${round(pr)}px with ${round(insetLeft)}px inset expects ~${round(expected)}px inner radius, got ${round(cr)}px`,
                  cause: `outer border-radius=${round(pr)}px, horizontal inset=${round(insetLeft)}px, inner border-radius=${round(cr)}px (delta ${round(diff)}px)`,
                });
              }
            }
          }
          break;
        }
        parent = parent.parentElement;
      }
    }

    // 7. PADDING_ASYMMETRY (trailing child margin stacking onto symmetric card padding)
    for (const card of roundedEls) {
      const cs = getComputedStyle(card);
      const pt = parseFloat(cs.paddingTop);
      const pb = parseFloat(cs.paddingBottom);
      if (pt < 8 || Math.abs(pt - pb) > 1) continue;
      const kids = Array.from(card.children).filter(isVisible);
      if (!kids.length) continue;
      const last = kids[kids.length - 1];
      const lastMb = parseFloat(getComputedStyle(last).marginBottom);
      if (lastMb >= 2) {
        const cardRect = card.getBoundingClientRect();
        const firstRect = kids[0].getBoundingClientRect();
        const lastRect = last.getBoundingClientRect();
        const effTop = round(firstRect.top - (cardRect.top + parseFloat(cs.borderTopWidth)));
        const effBottom = round(cardRect.bottom - parseFloat(cs.borderBottomWidth) - lastRect.bottom);
        if (effBottom - effTop >= 2) {
          findings.push({
            check: "PADDING_ASYMMETRY",
            severity: "warn",
            viewport: vpW,
            selector: describe(card),
            message: `Card vertical inset is asymmetric (top ${effTop}px vs bottom ${effBottom}px) despite symmetric ${round(pt)}px padding`,
            cause: `last child ${describe(last)} has margin-bottom: ${round(lastMb)}px stacking onto card padding-bottom`,
          });
        }
      }
    }

    // 8. SILENT_CLIP (text-bearing elements sliced by overflow:hidden without ellipsis)
    for (const el of qAll("*")) {
      if (!isVisible(el)) continue;
      if (el.matches("svg, svg *, html, body, img, video, canvas, input, select, textarea")) continue;
      const cs = getComputedStyle(el);
      const clipX = (cs.overflowX === "hidden" || cs.overflowX === "clip") && cs.textOverflow !== "ellipsis";
      if (!clipX || el.scrollWidth <= el.clientWidth + 1.5) continue;
      if (el.clientWidth >= vpW * 0.85 && el.children.length > 0) continue;
      const hasDirectText = Array.from(el.childNodes).some(
        (n) => n.nodeType === 3 && (n.textContent || "").trim().length > 0
      );
      if (!hasDirectText) continue;
      findings.push({
        check: "SILENT_CLIP",
        severity: "error",
        viewport: vpW,
        selector: describe(el),
        message: `Content silently clipped horizontally (${el.scrollWidth}px content in ${el.clientWidth}px box) with no ellipsis`,
        cause: `overflow-x: ${cs.overflowX}; text-overflow: ${cs.textOverflow}; max-width: ${cs.maxWidth}`,
      });
    }

    // 9. Collect compact opaque controls for deterministic 2x DPR pixel-ink centering check
    const inkCandidates: InkCandidate[] = [];
    for (const el of qAll("button, .status-pill, [role='button']")) {
      if (!isVisible(el)) continue;
      const r = el.getBoundingClientRect();
      if (r.height > 56 || r.width < 16 || r.height < 16) continue;
      const cs = getComputedStyle(el);
      if (!hasOpaqueBackground(cs)) continue;

      const isIconOnly = !(el.textContent || "").trim() && Boolean(el.querySelector("svg"));
      let textDescent = 0;
      const labelText = (el.textContent || "").replace(/\s+/g, " ").trim();
      if (labelText) {
        measureCtx.font = `${cs.fontStyle} ${cs.fontWeight} ${cs.fontSize} ${cs.fontFamily}`;
        textDescent = Math.max(0, measureCtx.measureText(labelText).actualBoundingBoxDescent || 0);
      }

      let insetRing = 0;
      if (cs.boxShadow && cs.boxShadow.includes("inset")) {
        const pxNums = Array.from(cs.boxShadow.matchAll(/(-?\d+(?:\.\d+)?)px/g)).map((x) =>
          parseFloat(x[1])
        );
        if (pxNums.length >= 4) insetRing = Math.max(0, pxNums[3] + Math.max(0, pxNums[2]));
      }

      inkCandidates.push({
        selector: describe(el),
        isIconOnly,
        textDescent: round(textDescent),
        paddingTop: cs.paddingTop,
        paddingBottom: cs.paddingBottom,
        paddingLeft: cs.paddingLeft,
        paddingRight: cs.paddingRight,
        clip: {
          x: r.left + window.scrollX,
          y: r.top + window.scrollY,
          width: r.width,
          height: r.height,
        },
        border: {
          top: (parseFloat(cs.borderTopWidth) || 0) + insetRing,
          bottom: (parseFloat(cs.borderBottomWidth) || 0) + insetRing,
          left: (parseFloat(cs.borderLeftWidth) || 0) + insetRing,
          right: (parseFloat(cs.borderRightWidth) || 0) + insetRing,
          radius: parseFloat(cs.borderTopLeftRadius) || 0,
        },
      });
    }

    return { findings, railSummary, inkCandidates };
}

function buildDomAuditExpression(viewportWidth: number, rootSelector: string | null): string {
  return `(${domAudit.toString()})(${viewportWidth}, ${JSON.stringify(rootSelector)})`;
}

function inspectDom(sel: string) {
    const el = document.querySelector(sel);
    if (!el) return null;
    const r = el.getBoundingClientRect();
    const cs = getComputedStyle(el);
    const round = (n: number) => Math.round(n * 100) / 100;

    let prevGap: { dx: number; dy: number } | null = null;
    let nextGap: { dx: number; dy: number } | null = null;
    if (el.parentElement) {
      const sibs = Array.from(el.parentElement.children).filter((c) => {
        const cr = c.getBoundingClientRect();
        return cr.width > 1.5 && cr.height > 1.5;
      });
      const idx = sibs.indexOf(el);
      if (idx > 0) {
        const pr = sibs[idx - 1].getBoundingClientRect();
        prevGap = { dx: round(r.left - pr.right), dy: round(r.top - pr.bottom) };
      }
      if (idx >= 0 && idx < sibs.length - 1) {
        const nr = sibs[idx + 1].getBoundingClientRect();
        nextGap = { dx: round(nr.left - r.right), dy: round(nr.top - r.bottom) };
      }
    }

    let insetRing = 0;
    if (cs.boxShadow && cs.boxShadow.includes("inset")) {
      const pxNums = Array.from(cs.boxShadow.matchAll(/(-?\d+(?:\.\d+)?)px/g)).map((x) =>
        parseFloat(x[1])
      );
      if (pxNums.length >= 4) insetRing = Math.max(0, pxNums[3] + Math.max(0, pxNums[2]));
    }

    return {
      tag: el.tagName.toLowerCase(),
      rect: {
        x: round(r.left),
        y: round(r.top),
        right: round(r.right),
        bottom: round(r.bottom),
        width: round(r.width),
        height: round(r.height),
      },
      boxModel: {
        margin: `${cs.marginTop} ${cs.marginRight} ${cs.marginBottom} ${cs.marginLeft}`,
        border: `${cs.borderTopWidth} ${cs.borderRightWidth} ${cs.borderBottomWidth} ${cs.borderLeftWidth}`,
        padding: `${cs.paddingTop} ${cs.paddingRight} ${cs.paddingBottom} ${cs.paddingLeft}`,
        borderRadius: cs.borderRadius,
        boxShadow: cs.boxShadow,
        lineHeight: cs.lineHeight,
        fontSize: cs.fontSize,
        fontFamily: cs.fontFamily.split(",")[0].replace(/['"]/g, "").trim(),
        display: cs.display,
      },
      clip: {
        x: r.left + window.scrollX,
        y: r.top + window.scrollY,
        width: r.width,
        height: r.height,
      },
      borderNums: {
        top: (parseFloat(cs.borderTopWidth) || 0) + insetRing,
        bottom: (parseFloat(cs.borderBottomWidth) || 0) + insetRing,
        left: (parseFloat(cs.borderLeftWidth) || 0) + insetRing,
        right: (parseFloat(cs.borderRightWidth) || 0) + insetRing,
        radius: parseFloat(cs.borderTopLeftRadius) || 0,
      },
      overflow: {
        scrollWidth: el.scrollWidth,
        clientWidth: el.clientWidth,
        scrollHeight: el.scrollHeight,
        clientHeight: el.clientHeight,
        clippedX: el.scrollWidth > el.clientWidth + 1,
      },
      neighborGaps: { prevGap, nextGap },
    };
}

function buildInspectExpression(selector: string): string {
  return `(${inspectDom.toString()})(${JSON.stringify(selector)})`;
}

async function auditUrl(
  browser: CdpBrowser,
  targetUrl: string,
  viewports: number[],
  rootSelector: string | null,
  theme?: "light" | "dark"
): Promise<{ findings: Finding[]; rails: Record<number, RailEntry[]> }> {
  const dpr = 2;
  const allFindings: Finding[] = [];
  const rails: Record<number, RailEntry[]> = {};

  for (const vpW of viewports) {
    const { targetId, sessionId } = await browser.openPage(targetUrl, vpW, 900, dpr, theme);
    try {
      const { findings, railSummary, inkCandidates } = await browser.evaluate<{
        findings: Finding[];
        railSummary: RailEntry[];
        inkCandidates: InkCandidate[];
      }>(sessionId, buildDomAuditExpression(vpW, rootSelector));

      rails[vpW] = railSummary;
      allFindings.push(...findings);

      if (vpW === viewports[0]) {
        for (const c of inkCandidates.slice(0, 25)) {
          if (c.clip.width < 4 || c.clip.height < 4) continue;
          let pngBuf: Buffer;
          try {
            pngBuf = await browser.captureClipPng(sessionId, c.clip);
          } catch {
            continue;
          }
          const ink = analyzeControlInk(pngBuf, dpr, c.border);
          if (!ink) continue;

          const opticalBottomGap = Number((ink.bottomInkGap + c.textDescent).toFixed(2));
          const opticalDelta = Number((ink.topInkGap - opticalBottomGap).toFixed(2));
          if (Math.abs(ink.verticalDelta) > 2.0 && Math.abs(opticalDelta) > 2.0) {
            allFindings.push({
              check: "CONTROL_INK_IMBALANCE",
              severity: "warn",
              viewport: vpW,
              selector: c.selector,
              message: `Rendered ink is optically off-center vertically (top gap ${ink.topInkGap}px vs bottom ${opticalBottomGap}px${c.textDescent ? ` [raw ${ink.bottomInkGap}px + ${c.textDescent}px descender]` : ""}, delta ${opticalDelta > 0 ? "+" : ""}${opticalDelta}px)`,
              cause: `computed padding-top=${c.paddingTop}, padding-bottom=${c.paddingBottom}`,
            });
          }
          if (c.isIconOnly && Math.abs(ink.horizontalDelta) > 2.0) {
            allFindings.push({
              check: "CONTROL_INK_IMBALANCE",
              severity: "warn",
              viewport: vpW,
              selector: c.selector,
              message: `Icon-only button ink is off-center horizontally (left gap ${ink.leftInkGap}px vs right gap ${ink.rightInkGap}px)`,
              cause: `computed padding-left=${c.paddingLeft}, padding-right=${c.paddingRight}`,
            });
          }
        }
      }
    } finally {
      await browser.closePage(targetId);
    }
  }

  const dedup = new Map<string, Finding>();
  for (const f of allFindings) {
    const key = `${f.check}|${f.selector}|${f.message}`;
    const existing = dedup.get(key);
    if (!existing) {
      dedup.set(key, { ...f, viewports: [f.viewport] });
    } else if (!existing.viewports!.includes(f.viewport)) {
      existing.viewports!.push(f.viewport);
    }
  }
  return { findings: Array.from(dedup.values()), rails };
}

function buildSelftestHtml(buggy: boolean): string {
  return `<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8" />
<style>
  *, *::before, *::after { box-sizing: border-box; }
  body { margin: 0; font: 14px/20px -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif; color: #18181b; background: #fafafa; }
  .topbar { background: #fff; border-bottom: 1px solid #e4e4e7; }
  .topbar-inner { max-width: 960px; margin: 0 auto; padding: 0 24px; height: 52px; display: flex; align-items: center; justify-content: space-between; gap: 16px; }
  .brand { font-size: 16px; line-height: 1; white-space: nowrap; }
  .brand-a { font-family: Georgia, serif; font-style: italic; font-size: ${buggy ? "22px" : "16px"}; }
  .brand-b { font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif; font-weight: 600; font-size: 16px; }
  .nav { display: flex; gap: 4px; }
  .nav a { padding: 6px 10px; font-size: 13px; line-height: 18px; color: #52525b; text-decoration: none; ${buggy ? "" : "white-space: nowrap;"} }
  ${buggy ? "" : "@media (max-width: 680px) { .topbar-inner { padding: 0 12px; gap: 8px; } .nav a { padding: 6px 6px; font-size: 12px; } }"}
  .icon-btn { width: 32px; height: 32px; border: 1px solid #e4e4e7; border-radius: 8px; background: #fff; display: inline-flex; align-items: center; justify-content: center; padding: ${buggy ? "5px 0 0 0" : "0"}; }
  .page { max-width: 960px; margin: 0 auto; padding: 24px; }
  .head { display: flex; align-items: center; justify-content: space-between; margin-bottom: 20px; }
  .head h1 { margin: 0; font-size: 20px; line-height: 26px; }
  .toolbar { display: flex; align-items: center; gap: 12px; margin-bottom: 20px; ${buggy ? "margin-left: 3px;" : ""} }
  .toolbar input { flex: 1; height: 36px; padding: 7px 12px; border: 1px solid #e4e4e7; border-radius: 8px; background: #fff; font: inherit; }
  .toolbar button { display: inline-flex; align-items: center; gap: 6px; height: ${buggy ? "38px" : "36px"}; padding: ${buggy ? "8px 14px" : "7px 14px"}; border: 1px solid #18181b; border-radius: 8px; background: #18181b; color: #fff; font: 500 14px/20px inherit; }
  .cards { display: flex; gap: 16px; margin-bottom: 20px; }
  .card { flex: 1; background: #fff; border: 1px solid #e4e4e7; border-radius: 12px; padding: 16px; }
  .card.third { ${buggy ? "margin-left: 5px;" : ""} }
  .card p { margin: 0; }
  .card .note { margin: 8px 0 ${buggy ? "8px" : "0"} 0; font-size: 12px; color: #71717a; }
  .panel { background: #fff; border: 1px solid #e4e4e7; border-radius: ${buggy ? "16px" : "20px"}; padding: ${buggy ? "16px" : "12px"}; margin-bottom: 20px; }
  .row { display: flex; justify-content: space-between; padding: 12px; background: #fafafa; border: 1px solid #e4e4e7; border-radius: ${buggy ? "16px" : "8px"}; }
  .branch { max-width: ${buggy ? "90px" : "260px"}; overflow: hidden; white-space: nowrap; ${buggy ? "" : "text-overflow: ellipsis;"} }
  .form-card { background: #fff; border: 1px solid #e4e4e7; border-radius: 12px; padding: 16px; }
  .field { display: flex; flex-direction: column; margin-bottom: 16px; }
  .field:last-child { margin-bottom: 0; }
  .field label { margin-bottom: 6px; font-weight: 500; }
  .field input { height: 34px; padding: 6px 10px; border: 1px solid #e4e4e7; border-radius: 6px; font: inherit; }
  .subhead { font-size: 14px; margin: ${buggy ? "10px 0 20px 0" : "20px 0 12px 0"}; }
</style>
</head>
<body>
  <header class="topbar">
    <div class="topbar-inner">
      <div class="brand"><span class="brand-a">Inside</span> <span class="brand-b">Console</span></div>
      <nav class="nav">
        <a href="#">Overview</a>
        <a href="#">Deployments</a>
        <a href="#">Analytics</a>
        <a href="#">Environment Variables</a>
        <a href="#">Settings</a>
      </nav>
      <button class="icon-btn" aria-label="Menu">
        <svg width="16" height="16" viewBox="0 0 16 16" fill="none"><path d="M3 5h10M3 8h10M3 11h10" stroke="#18181b" stroke-width="1.5" stroke-linecap="round"/></svg>
      </button>
    </div>
  </header>
  <main class="page">
    <div class="head"><h1>Deployments</h1></div>
    <div class="toolbar">
      <input type="text" placeholder="Filter..." />
      <button>
        <svg width="16" height="16" viewBox="0 0 16 16" fill="none"><path d="${buggy ? "M8 6.5v8M4 10.5h8" : "M8 4v8M4 8h8"}" stroke="#fff" stroke-width="1.8" stroke-linecap="round"/></svg>
        <span>Deploy</span>
      </button>
    </div>
    <section class="cards">
      <article class="card"><p>99.4%</p></article>
      <article class="card"><p>42s</p></article>
      <article class="card third"><p>14</p><p class="note">Updated recently</p></article>
    </section>
    <section class="panel">
      <div class="row"><span class="branch">feat/checkout-stripe-webhooks-v2</span><span>4m ago</span></div>
    </section>
    <section class="form-card">
      <div class="field"><label for="a">Branch</label><input id="a" value="main" /></div>
      <h3 class="subhead">Runtime</h3>
      <div class="field"><label for="b">Command</label><input id="b" value="npm run build" /></div>
    </section>
  </main>
</body>
</html>`;
}

async function runSelftest(): Promise<void> {
  const dir = mkdtempSync(path.join(tmpdir(), "layout-check-selftest-"));
  const buggyPath = path.join(dir, "buggy.html");
  const cleanPath = path.join(dir, "clean.html");
  writeFileSync(buggyPath, buildSelftestHtml(true));
  writeFileSync(cleanPath, buildSelftestHtml(false));

  const browser = await CdpBrowser.launch();
  try {
    const buggyRes = await auditUrl(browser, pathToFileURL(buggyPath).href, [1280, 620], null);
    const cleanRes = await auditUrl(browser, pathToFileURL(cleanPath).href, [1280, 620], null);

    const expected = [
      "NEAR_MISS_ALIGNMENT",
      "SIBLING_HEIGHT_MISMATCH",
      "SIBLING_GAP_INCONSISTENCY",
      "PEER_WRAP_MISMATCH",
      "OPTICAL_CENTER_DRIFT",
      "MIXED_FONT_CAP_MISMATCH",
      "PROXIMITY_VIOLATION",
      "NON_CONCENTRIC_RADIUS",
      "PADDING_ASYMMETRY",
      "SILENT_CLIP",
      "CONTROL_INK_IMBALANCE",
    ];
    const seen = new Set(buggyRes.findings.map((f) => f.check));
    const missing = expected.filter((c) => !seen.has(c));

    if (missing.length > 0) {
      console.error(`selftest FAIL: buggy fixture missed checks: ${missing.join(", ")}`);
      console.error("Reported:", Array.from(seen).join(", "));
      process.exitCode = 1;
      return;
    }
    if (cleanRes.findings.length > 0) {
      console.error(`selftest FAIL: clean fixture reported ${cleanRes.findings.length} unexpected finding(s):`);
      for (const f of cleanRes.findings) console.error(`  [${f.check}] ${f.selector}: ${f.message}`);
      process.exitCode = 1;
      return;
    }
    console.log(
      `selftest PASS: buggy fixture triggered all ${expected.length}/${expected.length} checks (${buggyRes.findings.length} findings); clean fixture reported 0 findings`
    );
  } finally {
    await browser.close();
    rmSync(dir, { recursive: true, force: true });
  }
}

async function main(): Promise<void> {
  const args = process.argv.slice(2);
  if (args.length === 0 || args.includes("--help") || args.includes("-h")) {
    console.log(docText());
    return;
  }
  if (args.includes("--selftest")) {
    await runSelftest();
    return;
  }

  const cmd = args[0];
  if (cmd !== "audit" && cmd !== "inspect") {
    console.error(`Unknown command: ${cmd}\nRun with --help for usage.`);
    process.exitCode = 2;
    return;
  }

  const targetArg = args[1];
  if (!targetArg || targetArg.startsWith("-")) {
    console.error("Missing <file|url> argument.\nRun with --help for usage.");
    process.exitCode = 2;
    return;
  }

  const flagValue = (name: string): string | undefined => {
    const idx = args.indexOf(name);
    return idx !== -1 && idx + 1 < args.length ? args[idx + 1] : undefined;
  };

  const jsonOut = args.includes("--json");
  const rootSelector = flagValue("--root") ?? null;
  const themeRaw = flagValue("--theme");
  const theme = themeRaw === "light" || themeRaw === "dark" ? themeRaw : undefined;
  if (themeRaw && !theme) {
    console.error(`Invalid --theme value: ${themeRaw} (expected light or dark)`);
    process.exitCode = 2;
    return;
  }

  const targetUrl = resolveTargetUrl(targetArg);
  const t0 = performance.now();
  const browser = await CdpBrowser.launch();

  const onSignal = () => {
    browser.close().finally(() => process.exit(130));
  };
  process.once("SIGINT", onSignal);
  process.once("SIGTERM", onSignal);

  try {
    if (cmd === "inspect") {
      const selector = args[2];
      if (!selector || selector.startsWith("-")) {
        console.error("Missing <selector> argument for inspect.");
        process.exitCode = 2;
        return;
      }
      const vpW = parseInt(flagValue("--viewport") || "1280", 10) || 1280;
      const dpr = 2;
      const { targetId, sessionId } = await browser.openPage(targetUrl, vpW, 900, dpr, theme);
      try {
        const info = await browser.evaluate<any>(sessionId, buildInspectExpression(selector));
        if (!info) {
          console.error(`Selector not found: ${selector}`);
          process.exitCode = 2;
          return;
        }
        const pngBuf = await browser.captureClipPng(sessionId, info.clip);
        info.pixelInk = analyzeControlInk(pngBuf, dpr, info.borderNums);
        delete info.borderNums;
        delete info.clip;
        console.log(JSON.stringify(info, null, 2));
      } finally {
        await browser.closePage(targetId);
      }
      return;
    }

    const vpRaw = flagValue("--viewports") || "1280,768";
    const viewports = vpRaw
      .split(",")
      .map((s) => parseInt(s.trim(), 10))
      .filter((n) => Number.isFinite(n) && n > 0);
    if (!viewports.length) {
      console.error(`Invalid --viewports value: ${vpRaw}`);
      process.exitCode = 2;
      return;
    }

    const { findings, rails } = await auditUrl(browser, targetUrl, viewports, rootSelector, theme);
    const elapsedMs = Math.round(performance.now() - t0);

    if (jsonOut) {
      console.log(
        JSON.stringify(
          { target: targetArg, elapsedMs, viewports, theme: theme ?? "default", findings, rails },
          null,
          2
        )
      );
    } else {
      console.log(
        `layout-check audit: ${targetArg} (${elapsedMs}ms, viewports: ${viewports.join(", ")}${theme ? `, theme: ${theme}` : ""}${rootSelector ? `, root: ${rootSelector}` : ""})`
      );
      const primaryRails = rails[viewports[0]] || [];
      if (primaryRails.length) {
        console.log(`\nLeft rails (${viewports[0]}px):`);
        for (const r of primaryRails) {
          console.log(`  X=${r.x}px (${r.count}): ${r.elements.join(", ")}`);
        }
      }
      console.log(`\nFindings: ${findings.length}`);
      for (const f of findings) {
        const tag = f.severity === "error" ? "ERR " : "WARN";
        console.log(`\n[${tag}] ${f.check}  @ ${(f.viewports || [f.viewport]).join(",")}px`);
        console.log(`  target: ${f.selector}`);
        console.log(`  issue:  ${f.message}`);
        console.log(`  cause:  ${f.cause}`);
      }
    }

    process.exitCode = findings.length > 0 ? 1 : 0;
  } finally {
    await browser.close();
  }
}

main().catch((err) => {
  console.error(err instanceof Error ? err.message : String(err));
  process.exitCode = 2;
});
