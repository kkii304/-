const token = new URLSearchParams(window.location.search).get("token");
const form = document.querySelector("#reset-form");
const error = document.querySelector("#reset-error");
const success = document.querySelector("#reset-success");
const apiUrl = (path) => window.KnowledgeHubConfig?.apiUrl(path) || path;

if (!token) {
  error.textContent = "重置链接缺少令牌，请重新申请。";
  error.hidden = false;
  form.querySelector("button").disabled = true;
}

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  error.hidden = true;
  const password = document.querySelector("#new-password").value;
  const confirmation = document.querySelector("#confirm-password").value;
  if (password !== confirmation) {
    error.textContent = "两次输入的密码不一致";
    error.hidden = false;
    return;
  }
  const response = await fetch(apiUrl("/api/auth/password/reset"), {
    method: "POST",
    credentials: "include",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ token, password }),
  });
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    error.textContent = data.detail || "密码重置失败";
    error.hidden = false;
    return;
  }
  form.querySelectorAll("input, button").forEach((element) => {
    element.disabled = true;
  });
  success.hidden = false;
});
