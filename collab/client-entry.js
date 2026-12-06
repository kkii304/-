import * as Y from "yjs";
import { HocuspocusProvider } from "@hocuspocus/provider";

function createConnection({ url, pageId, token, userName, onSynced, onStatus, onAwareness }) {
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
  return {
    document,
    provider,
    text: document.getText("content"),
    destroy() {
      provider.destroy();
      document.destroy();
    },
  };
}

window.ZhihuiCollab = { createConnection };

