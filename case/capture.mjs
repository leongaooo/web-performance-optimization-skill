// 采一次真实的冷启动读数：同一台机器、同一网络、同一构建，只改一处守卫。
// 依赖：puppeteer-core（不自带浏览器，用本机 Chrome）。设 CHROME_PATH 可覆盖路径。
import fs from "node:fs/promises";
import fsSync from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import puppeteer from "puppeteer-core";

const HERE = path.dirname(fileURLToPath(import.meta.url));
const OUT = path.join(HERE, "out");
const BASE = "http://localhost:4173";
const RUNS = 3;

const candidates = [
  process.env.CHROME_PATH,
  "C:/Program Files/Google/Chrome/Application/chrome.exe",
  "C:/Program Files (x86)/Google/Chrome/Application/chrome.exe",
  "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
  "/usr/bin/google-chrome",
  "/usr/bin/chromium",
].filter(Boolean);

const executablePath = candidates.find((p) => fsSync.existsSync(p));
if (!executablePath) {
  console.error("找不到 Chrome，请设置 CHROME_PATH。");
  process.exit(1);
}

function buildHar(events) {
  const entries = new Map();
  for (const event of events) {
    const { requestId } = event.params;
    const record = entries.get(requestId) ?? {};

    if (event.method.endsWith("requestWillBeSent")) {
      record.startedDateTime = new Date(event.params.wallTime * 1000).toISOString();
      record.method = event.params.request.method;
      record.url = event.params.request.url;
      record.type = event.params.type ?? "Other";
    }
    if (event.method.endsWith("responseReceived")) {
      record.status = event.params.response.status;
      record.mimeType = event.params.response.mimeType ?? "";
      record.transferSize = Math.round(event.params.response.encodedDataLength ?? 0);
    }
    if (event.method.endsWith("loadingFinished")) {
      record.transferSize = Math.round(event.params.encodedDataLength ?? record.transferSize ?? 0);
      record.done = true;
    }
    if (event.method.endsWith("loadingFailed")) {
      record.error = event.params.errorText;
      record.cancelled = Boolean(event.params.canceled);
    }
    entries.set(requestId, record);
  }

  const harEntries = [...entries.values()]
    .filter((record) => record.url && /^https?:/.test(record.url))
    .map((record) => {
      const response = {
        status: record.status ?? 0,
        content: { mimeType: record.mimeType ?? "" },
        _transferSize: record.transferSize ?? 0,
      };
      if (record.error) response._error = record.error;
      const entry = {
        startedDateTime: record.startedDateTime,
        request: { method: record.method, url: record.url },
        response,
        _resourceType: (record.type ?? "Other").toLowerCase(),
      };
      if (record.cancelled) entry._cancelled = true;
      return entry;
    })
    .sort((a, b) => Date.parse(a.startedDateTime) - Date.parse(b.startedDateTime));

  return { log: { version: "1.2", creator: { name: "case-capture", version: "1" }, pages: [], entries: harEntries } };
}

async function run(browser, route) {
  const context = await browser.createBrowserContext();
  const page = await context.newPage();
  const session = await page.createCDPSession();
  const events = [];
  const record = (event) => (message) => events.push({ method: event, params: message });

  session.on("Network.requestWillBeSent", record("Network.requestWillBeSent"));
  session.on("Network.responseReceived", record("Network.responseReceived"));
  session.on("Network.loadingFinished", record("Network.loadingFinished"));
  session.on("Network.loadingFailed", record("Network.loadingFailed"));
  await session.send("Network.enable");
  await session.send("Network.setCacheDisabled", { cacheDisabled: true });
  await session.send("Network.clearBrowserCache");

  await page.goto(BASE + route, { waitUntil: "domcontentloaded" });
  await page.waitForFunction("window.__usable === true", { timeout: 30000 });

  const marks = await page.evaluate(() => {
    const out = {};
    for (const mark of performance.getEntriesByType("mark")) out[mark.name] = Math.round(mark.startTime * 10) / 10;
    return out;
  });

  await context.close();
  return { marks, har: buildHar(events) };
}

await fs.mkdir(OUT, { recursive: true });
const browser = await puppeteer.launch({
  executablePath,
  headless: true,
  defaultViewport: { width: 1280, height: 800 },
  args: ["--no-first-run", "--no-default-browser-check"],
});

const result = {};
for (const [name, route] of [
  ["guarded", "/index.html"],
  ["fixed", "/fixed.html"],
]) {
  result[name] = [];
  for (let i = 1; i <= RUNS; i += 1) {
    const observed = await run(browser, route);
    await fs.writeFile(path.join(OUT, `${name}-${i}.har`), JSON.stringify(observed.har, null, 2));
    result[name].push({ run: i, marks: observed.marks });
    console.log(`${name} run ${i}: ${JSON.stringify(observed.marks)}`);
  }
}

await browser.close();
await fs.writeFile(path.join(OUT, "marks.json"), JSON.stringify(result, null, 2));
console.log(`\n写入 ${OUT}`);
