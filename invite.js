const params = new URLSearchParams(window.location.search);
const token = params.get("token");
const message = document.querySelector("#invite-message");
const action = document.querySelector("#invite-action");
const apiUrl = (path) => window.KnowledgeHubConfig?.apiUrl(path) || path;
const authToken = () => {
  try {
    return window.localStorage.getItem("zhihui_session_token") || "";
  } catch {
    return "";
  }
};
const authHeaders = () => {
  const token = authToken();
  return token ? { Authorization: `Bearer ${token}` } : {};
};

async function acceptInvitation() {
  if (!token) {
    message.textContent = "邀请链接缺少必要参数。";
    action.hidden = true;
    return;
  }
  action.href = `/?invite_token=${encodeURIComponent(token)}`;
  const me = await fetch(apiUrl("/api/auth/me"), {
    credentials: "include",
    headers: authHeaders(),
  });
  if (!me.ok) {
    message.textContent = "请先使用受邀邮箱登录或注册，登录后会自动接受邀请。";
    action.textContent = "登录或注册";
    return;
  }
  const response = await fetch(apiUrl("/api/invitations/accept"), {
    method: "POST",
    credentials: "include",
    headers: { "Content-Type": "application/json", ...authHeaders() },
    body: JSON.stringify({ token }),
  });
  const result = await response.json().catch(() => ({}));
  if (!response.ok) {
    message.textContent = result.detail || "邀请无法接受。";
    action.textContent = "返回知汇";
    action.href = "./";
    return;
  }
  message.textContent = "邀请已接受，你现在可以进入团队知识库。";
  action.textContent = "进入团队空间";
  action.href = "./";
}

acceptInvitation().catch(() => {
  message.textContent = "邀请检查失败，请稍后重试。";
});
