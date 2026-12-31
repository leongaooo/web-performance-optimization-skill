// 两版共用同一份逻辑，唯一差别是 data-mode 决定的启动时机。
const mode = document.documentElement.dataset.mode;

function reveal() {
  document.getElementById("placeholder").hidden = true;
  document.getElementById("login").hidden = false;
  document.getElementById("status").textContent = "已就绪";
  performance.mark("usable");
  window.__usable = true;
}

function boot() {
  performance.mark("first-request");
  fetch("/api/session")
    .then((response) => response.json())
    .then(reveal)
    .catch(() => {
      document.getElementById("status").textContent = "准备失败";
    });
}

if (mode === "guarded") {
  // 问题就在这里：把“等待某个初始化”当成业务请求的前置条件，串行排了 3 秒。
  setTimeout(boot, 3000);
} else {
  boot();
}
