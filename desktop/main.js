const { app, BrowserWindow, dialog, ipcMain, Menu, session, shell } = require("electron");
const fs = require("fs");
const path = require("path");

const DEFAULT_SERVER_URL = process.env.ZHIHUI_APP_URL || "http://127.0.0.1:8000";
const configPath = () => path.join(app.getPath("userData"), "config.json");

function readServerUrl() {
  try {
    const config = JSON.parse(fs.readFileSync(configPath(), "utf8"));
    return new URL(config.serverUrl || DEFAULT_SERVER_URL).origin;
  } catch {
    return new URL(DEFAULT_SERVER_URL).origin;
  }
}

function writeServerUrl(serverUrl) {
  const normalized = new URL(serverUrl);
  if (!["http:", "https:"].includes(normalized.protocol)) {
    throw new Error("服务器地址必须使用 http:// 或 https://");
  }
  fs.mkdirSync(path.dirname(configPath()), { recursive: true });
  fs.writeFileSync(
    configPath(),
    JSON.stringify({ serverUrl: normalized.origin }, null, 2),
    "utf8",
  );
  return normalized.origin;
}

let mainWindow = null;

async function createWindow() {
  mainWindow = new BrowserWindow({
    width: 1360,
    height: 900,
    minWidth: 900,
    minHeight: 680,
    backgroundColor: "#f5f4ee",
    title: "知汇 KnowledgeHub",
    icon: path.join(__dirname, "icon.png"),
    webPreferences: {
      preload: path.join(__dirname, "preload.js"),
      contextIsolation: true,
      nodeIntegration: false,
      sandbox: true,
      webSecurity: true,
    },
  });

  mainWindow.webContents.setWindowOpenHandler(({ url }) => {
    if (/^https?:\/\//i.test(url)) shell.openExternal(url);
    return { action: "deny" };
  });

  mainWindow.webContents.on("will-navigate", (event, url) => {
    const allowed = new URL(readServerUrl());
    const target = new URL(url);
    if (target.origin !== allowed.origin) {
      event.preventDefault();
      if (/^https?:\/\//i.test(url)) shell.openExternal(url);
    }
  });

  const permissionHandler = (_webContents, permission, callback) => {
    callback(permission === "notifications");
  };
  mainWindow.webContents.session.setPermissionRequestHandler(permissionHandler);

  try {
    await mainWindow.loadURL(readServerUrl());
  } catch {
    await mainWindow.loadFile(path.join(__dirname, "connect.html"));
  }
  buildMenu();
}

function buildMenu() {
  const template = [
    {
      label: "知汇",
      submenu: [
        {
          label: "重新加载",
          accelerator: "CmdOrCtrl+R",
          click: () => mainWindow?.reload(),
        },
        {
          label: "设置服务器地址",
          click: configureServer,
        },
        { type: "separator" },
        { role: "quit", label: "退出" },
      ],
    },
    {
      label: "编辑",
      submenu: [
        { role: "undo", label: "撤销" },
        { role: "redo", label: "重做" },
        { type: "separator" },
        { role: "cut", label: "剪切" },
        { role: "copy", label: "复制" },
        { role: "paste", label: "粘贴" },
        { role: "selectAll", label: "全选" },
      ],
    },
    {
      label: "视图",
      submenu: [
        { role: "resetZoom", label: "实际大小" },
        { role: "zoomIn", label: "放大" },
        { role: "zoomOut", label: "缩小" },
        { role: "togglefullscreen", label: "全屏" },
      ],
    },
  ];
  Menu.setApplicationMenu(Menu.buildFromTemplate(template));
}

async function configureServer() {
  const result = await dialog.showMessageBox(mainWindow, {
    type: "question",
    title: "服务器地址",
    message: "当前服务器",
    detail: readServerUrl(),
    buttons: ["修改地址", "取消"],
    defaultId: 1,
    cancelId: 1,
  });
  if (result.response !== 0) return;
  // Electron does not expose a native text prompt; use the loaded app's account
  // settings in a future release. Environment variable remains the supported
  // provisioning path for managed devices.
  dialog.showMessageBox(mainWindow, {
    type: "info",
    title: "配置方式",
    message: "请通过环境变量或安装配置指定服务器地址",
    detail: `当前：${readServerUrl()}\n环境变量：ZHIHUI_APP_URL=https://你的域名`,
  });
}

ipcMain.handle("app:getServerUrl", () => readServerUrl());
ipcMain.handle("app:getVersion", () => app.getVersion());
ipcMain.handle("app:setServerUrl", (_event, value) => {
  const normalized = writeServerUrl(value);
  mainWindow?.loadURL(normalized);
  return normalized;
});

const lock = app.requestSingleInstanceLock();
if (!lock) {
  app.quit();
} else {
  app.on("second-instance", () => {
    if (mainWindow) {
      if (mainWindow.isMinimized()) mainWindow.restore();
      mainWindow.focus();
    }
  });
  app.whenReady().then(createWindow);
}

app.on("window-all-closed", () => {
  if (process.platform !== "darwin") app.quit();
});

app.on("activate", () => {
  if (BrowserWindow.getAllWindows().length === 0) createWindow();
});

