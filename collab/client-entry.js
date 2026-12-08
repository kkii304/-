import * as Y from "yjs";
import { HocuspocusProvider } from "@hocuspocus/provider";

function apiUrl(path) {
  return window.KnowledgeHubConfig?.apiUrl(path) || path;
}

function authHeaders() {
  try {
    const token = window.localStorage.getItem("zhihui_session_token");
    return token ? { Authorization: `Bearer ${token}` } : {};
  } catch {
    return {};
  }
}

function createWebsocketConnection({
  url,
  pageId,
  token,
  userName,
  onSynced,
  onStatus,
  onAwareness,
}) {
  const document = new Y.Doc();
  const provider = new HocuspocusProvider({
    url,
    name: pageId,
    token,
    document,
    onSynced: () => onSynced?.(),
    onStatus: ({ status }) => onStatus?.(status),
    onAuthenticationFailed: ({ reason }) => onStatus?.("unauthorized", reason),
  });
  provider.setAwarenessField("user", { name: userName });
  if (onAwareness && provider.awareness) {
    const reportAwareness = () => {
      const users = [...provider.awareness.getStates().values()]
        .map((state) => state.user?.name)
        .filter(Boolean);
      onAwareness([...new Set(users)]);
    };
    provider.awareness.on("change", reportAwareness);
    reportAwareness();
  }
  const text = document.getText("content");
  return {
    document,
    provider,
    text,
    replaceText(value) {
      const current = text.toString();
      document.transact(() => {
        if (current) text.delete(0, current.length);
        if (value) text.insert(0, value);
      }, "version-restore");
    },
    destroy() {
      provider.destroy();
      document.destroy();
    },
  };
}

function bytesToBase64(bytes) {
  let binary = "";
  const block = 0x8000;
  for (let index = 0; index < bytes.length; index += block) {
    binary += String.fromCharCode(...bytes.subarray(index, index + block));
  }
  return btoa(binary);
}

function base64ToBytes(value) {
  const binary = atob(value);
  const bytes = new Uint8Array(binary.length);
  for (let index = 0; index < binary.length; index += 1) {
    bytes[index] = binary.charCodeAt(index);
  }
  return bytes;
}

function createHttpConnection({
  pageId,
  userName,
  canEdit,
  onSynced,
  onStatus,
  onAwareness,
}) {
  const document = new Y.Doc();
  const text = document.getText("content");
  const seen = new Set();
  const queue = [];
  let destroyed = false;
  let synced = false;
  let sending = false;
  let pollTimer = null;
  let sendTimer = null;

  function applyUpdates(items = []) {
    let changed = false;
    for (const item of items) {
      if (seen.has(item.id)) continue;
      seen.add(item.id);
      Y.applyUpdate(document, base64ToBytes(item.update_data), "remote");
      changed = true;
    }
    if (!synced) {
      synced = true;
      onSynced?.();
    }
    onStatus?.("connected");
  }

  async function poll() {
    if (destroyed) return;
    try {
      const response = await fetch(apiUrl(`/api/collab-pages/${pageId}/http-state`), {
        credentials: "include",
        headers: authHeaders(),
        cache: "no-store",
      });
      if (!response.ok) throw new Error(`HTTP collaboration ${response.status}`);
      applyUpdates((await response.json()).items || []);
    } catch {
      onStatus?.("disconnected");
    }
  }

  async function flushQueue() {
    if (sending || destroyed || !queue.length) return;
    sending = true;
    try {
      while (queue.length && !destroyed) {
        const update = queue.shift();
        const response = await fetch(apiUrl(`/api/collab-pages/${pageId}/http-updates`), {
          method: "POST",
          credentials: "include",
          headers: { "Content-Type": "application/json", ...authHeaders() },
          body: JSON.stringify({ update: bytesToBase64(update) }),
        });
        if (!response.ok) throw new Error(`HTTP collaboration ${response.status}`);
      }
      onStatus?.("connected");
    } catch {
      onStatus?.("disconnected");
    } finally {
      sending = false;
      if (queue.length) sendTimer = setTimeout(flushQueue, 200);
    }
  }

  document.on("update", (update, origin) => {
    if (origin === "remote" || !canEdit || destroyed) return;
    queue.push(update);
    clearTimeout(sendTimer);
    sendTimer = setTimeout(flushQueue, 120);
  });

  onStatus?.("connecting");
  onAwareness?.([userName]);
  poll().then(() => {
    if (destroyed) return;
    pollTimer = setInterval(poll, 1200);
  });

  return {
    document,
    provider: null,
    text,
    replaceText(value) {
      const current = text.toString();
      document.transact(() => {
        if (current) text.delete(0, current.length);
        if (value) text.insert(0, value);
      }, "version-restore");
    },
    destroy() {
      destroyed = true;
      clearInterval(pollTimer);
      clearTimeout(sendTimer);
      document.destroy();
    },
  };
}

function createConnection(options) {
  return options.transport === "http"
    ? createHttpConnection(options)
    : createWebsocketConnection(options);
}

window.ZhihuiCollab = { createConnection };

