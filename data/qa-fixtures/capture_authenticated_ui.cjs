const { spawn } = require("node:child_process");
const fs = require("node:fs");
const WebSocket = require("ws");

const chromePath = "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe";
const outputPath = "D:\\RAG\\production-rag\\data\\qa-fixtures\\authenticated-1440x900.png";
const port = 9333;
const chrome = spawn(
  chromePath,
  [
    "--headless=new",
    "--disable-gpu",
    "--hide-scrollbars",
    "--no-first-run",
    "--remote-debugging-port=" + port,
    "--user-data-dir=C:\\tmp\\policylens-qa-chrome",
    "--window-size=1440,900",
    "http://localhost:3000/sign-in",
  ],
  { stdio: "ignore", windowsHide: true },
);

const sleep = (milliseconds) => new Promise((resolve) => setTimeout(resolve, milliseconds));

async function target() {
  for (let attempt = 0; attempt < 50; attempt += 1) {
    try {
      const targets = await fetch(`http://127.0.0.1:${port}/json/list`).then((response) => response.json());
      const page = targets.find((item) => item.type === "page");
      if (page) return page;
    } catch {}
    await sleep(200);
  }
  throw new Error("Chrome DevTools target did not become ready");
}

async function main() {
  const page = await target();
  const socket = new WebSocket(page.webSocketDebuggerUrl);
  await new Promise((resolve, reject) => {
    socket.addEventListener("open", resolve, { once: true });
    socket.addEventListener("error", reject, { once: true });
  });
  let sequence = 0;
  const pending = new Map();
  socket.addEventListener("message", (event) => {
    const message = JSON.parse(event.data);
    if (message.id && pending.has(message.id)) {
      pending.get(message.id)(message);
      pending.delete(message.id);
    }
  });
  const send = (method, params = {}) => new Promise((resolve) => {
    sequence += 1;
    pending.set(sequence, resolve);
    socket.send(JSON.stringify({ id: sequence, method, params }));
  });
  await send("Runtime.evaluate", {
    expression: `sessionStorage.setItem('policylens.dev.access-token','dev-owner'); sessionStorage.setItem('policylens.active-workspace','916ad4e2-8aef-4d89-97d8-cc6b65c580b4');`,
  });
  await send("Network.setCookie", {
    name: "policylens_session",
    value: "1",
    url: "http://localhost:3000/",
    path: "/",
    sameSite: "Lax",
  });
  await send("Page.navigate", { url: "http://localhost:3000/" });
  await sleep(6000);
  const metrics = await send("Runtime.evaluate", {
    expression: `JSON.stringify({url:location.href, viewport:[innerWidth,innerHeight], scrollWidth:document.documentElement.scrollWidth, clientWidth:document.documentElement.clientWidth, scrollHeight:document.documentElement.scrollHeight, text:document.body.innerText})`,
    returnByValue: true,
  });
  const screenshot = await send("Page.captureScreenshot", {
    format: "png",
    captureBeyondViewport: false,
  });
  fs.writeFileSync(outputPath, Buffer.from(screenshot.result.data, "base64"));
  const values = JSON.parse(metrics.result.result.value);
  console.log(JSON.stringify({
    url: values.url,
    viewport: values.viewport,
    horizontalOverflow: values.scrollWidth > values.clientWidth,
    pageHeight: values.scrollHeight,
    developmentWarning: values.text.includes("Development authentication is active"),
    workspaceVisible: values.text.includes("Manual Full Project Test"),
    uploadVisible: values.text.includes("Upload a policy document"),
    searchVisible: values.text.includes("Search policy evidence"),
    answersVisible: values.text.includes("Ask documents"),
    conversationsVisible: values.text.includes("Conversations"),
    evaluationVisible: values.text.includes("Evaluation"),
    accessVisible: values.text.includes("Workspace access"),
  }));
  socket.close();
}

main().finally(() => chrome.kill());
