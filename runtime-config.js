window.KNOWLEDGEHUB_API_BASE = 'https://experimental-judge-patent-houses.trycloudflare.com';
(() => {
  const rawBase = String(window.KNOWLEDGEHUB_API_BASE || "").trim();
  const apiBase = rawBase.replace(/\/+$/, "");

  window.KnowledgeHubConfig = {
    apiBase,
    apiUrl(path) {
      const value = String(path || "");
      if (/^https?:\/\//i.test(value)) return value;
      const normalized = value.startsWith("/") ? value : `/${value}`;
      return `${apiBase}${normalized}`;
    },
  };
})();
