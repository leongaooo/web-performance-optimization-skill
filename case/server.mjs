// 最小可复现案例：同一份页面，只改一处守卫，其余条件完全一致。
import http from "node:http";
import fs from "node:fs/promises";
import path from "node:path";
import { fileURLToPath } from "node:url";

const ROOT = path.join(path.dirname(fileURLToPath(import.meta.url)), "site");
const PORT = 4173;

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

const types = {
  ".html": "text/html; charset=utf-8",
  ".js": "application/javascript; charset=utf-8",
  ".svg": "image/svg+xml",
};

const server = http.createServer(async (req, res) => {
  const url = new URL(req.url, `http://localhost:${PORT}`);
  const route = url.pathname;

  if (route === "/api/session") {
    await sleep(250); // 固定的后端响应时间，两版一致
    res.writeHead(200, { "content-type": "application/json; charset=utf-8" });
    res.end(JSON.stringify({ user: "demo", token: "t-1" }));
    return;
  }

  const file =
    route === "/" || route === "/index.html"
      ? path.join(ROOT, "index.guarded.html")
      : route === "/fixed.html"
        ? path.join(ROOT, "index.fixed.html")
        : path.join(ROOT, route.replace(/^\//, ""));

  try {
    const body = await fs.readFile(file);
    if (route.endsWith(".js")) await sleep(300); // 固定的静态资源延迟，两版一致
    res.writeHead(200, { "content-type": types[path.extname(file)] ?? "application/octet-stream" });
    res.end(body);
  } catch {
    res.writeHead(404, { "content-type": "text/plain; charset=utf-8" });
    res.end("not found");
  }
});

server.listen(PORT, () => console.log(`case server on http://localhost:${PORT}`));
