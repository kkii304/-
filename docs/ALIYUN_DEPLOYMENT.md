# 阿里云 ECS 部署

部署目标：

- 地域：华南3（广州）B
- 公网 IP：`8.163.3.78`
- 系统：Ubuntu 22.04
- 应用目录：`/opt/knowledgehub`
- 数据目录：`/opt/knowledgehub/data`
- 公网 HTTPS 地址：`https://8-163-3-78.sslip.io`
- 前端地址：`https://kkii304.github.io/RAG-app/`

## 架构

```text
浏览器
  -> Caddy 80/443
  -> FastAPI 8000
  -> 本地 SQLite / 本地文件

Caddy 443 /collaboration
  -> Node collaboration server 8090
```

## 安全组

必须开放：

- `22/tcp`：仅允许管理 IP
- `80/tcp`：Caddy HTTP 和证书验证
- `443/tcp`：HTTPS

不要开放 `8000` 和 `8090`。

当前安全组已开放公网 `80` 和 `443`，`8000/8090` 仅供 Docker 内部访问。

## 国内构建镜像

阿里云 Docker 构建使用以下内网镜像：

```text
APT_MIRROR=mirrors.cloud.aliyuncs.com
PIP_INDEX_URL=http://mirrors.cloud.aliyuncs.com/pypi/simple
NPM_REGISTRY=https://registry.npmmirror.com
```

ECS 内网镜像比公网镜像明显更快。

## 启动

```bash
cd /opt/knowledgehub
docker compose --env-file .env up -d --build
```

## 检查

```bash
docker compose ps
docker compose logs -f app caddy
curl -fsS http://127.0.0.1/api/health
```

数据库和上传文件位于 `/opt/knowledgehub/data`。升级前应备份该目录。

## 已验证

- Caddy 已通过 Let's Encrypt 获取有效证书
- 公网健康检查返回 `200`
- GitHub Pages 跨域登录返回 `200`
- 临时账号注册、令牌登录、知识库读取、文件上传和原文件下载均通过
