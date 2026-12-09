# 阿里云 ECS 部署

部署目标：

- 地域：华南3（广州）B
- 公网 IP：`8.163.3.78`
- 系统：Ubuntu 22.04
- 应用目录：`/opt/knowledgehub`
- 数据目录：`/opt/knowledgehub/data`
- 临时 HTTPS 域名：`8-163-3-78.sslip.io`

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
