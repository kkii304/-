# GitHub Pages 前端部署

GitHub Pages 只托管 `static/` 中的 HTML、CSS 和 JavaScript，登录、检索、问答、文件上传等请求仍由 FastAPI 后端处理。

## 前置条件

后端必须启用跨域访问：

```text
APP_ENV=production
APP_PUBLIC_URL=https://你的后端域名
COOKIE_SECURE=true
COOKIE_SAMESITE=none
CORS_ALLOW_ORIGINS=https://<github-user>.github.io
TRUSTED_PROXY_HEADERS=true
```

`CORS_ALLOW_ORIGINS` 只填写 Pages 的源，不带仓库路径。例如：

```text
https://kkii304.github.io
```

## 发布

在后端可访问后运行：

```powershell
.\scripts\deploy_github_pages.ps1 `
  -ApiBase "https://你的后端域名"
```

脚本会：

1. 生成相对路径的静态站点。
2. 将后端地址写入 `runtime-config.js`。
3. 发布到独立 `gh-pages` 分支。
4. 不修改功能分支或正式 `master`。

项目 Pages 地址通常为：

```text
https://<github-user>.github.io/<repository>/
```

## 临时隧道限制

当前临时隧道地址变化后，必须使用新的后端地址重新执行发布脚本。正式长期使用时，应先获得稳定后端域名。

## 安全说明

- GitHub Pages 前端不包含数据库密码、对象存储密钥或模型 API Key。
- 后端只接受 `CORS_ALLOW_ORIGINS` 中的来源。
- 跨域登录需要 HTTPS；`SameSite=None` 必须与 `Secure` Cookie 一起使用。
