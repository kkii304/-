const { contextBridge, ipcRenderer } = require("electron");

contextBridge.exposeInMainWorld("zhihuiDesktop", {
  getServerUrl: () => ipcRenderer.invoke("app:getServerUrl"),
  getVersion: () => ipcRenderer.invoke("app:getVersion"),
  setServerUrl: (value) => ipcRenderer.invoke("app:setServerUrl", value),
});

