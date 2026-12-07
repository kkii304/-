# 公网部署

项目提供两种公网运行方式：

1. Windows 本机临时公网入口：适合立即验收，不需要域名或云服务器。
2. Linux + Docker + 域名：适合持续运行、备份和正式内测。

## 方式一：Windows 本机临时公网入口

前提是电脑保持开机，应用和隧道进程保持运行。

```powershell
cd D:\知识库项目
.\scripts\public_deploy.ps1
```

脚本会完成以下工作：

- 生成生产配置 `.env.public`。
- 启动 KnowledgeHub、后台资料 Worker 和协同编辑服务。
- 启动仅监听本机的 Caddy 反向代理。
- 创建 HTTPS 公网隧道并验证 `/api/health`。
- 把当前地址写入 `.public-run/PUBLIC_URL.txt`。

停止服务：

```powershell
.\scripts\public_stop.ps1
```

对当前公网地址执行注册、上传、检索引用和注销清理的端到端验收：

```powershell
$env:PUBLIC_URL = Get-Content .public-run\PUBLIC_URL.txt
.\.venv\Scripts\python.exe scripts\public_smoke.py
```

默认使用 `Tunnelmole`，也可以选择：

```powershell
.\scripts\public_deploy.ps1 -TunnelProvider localtunnel
.\scripts\public_deploy.ps1 -TunnelProvider cloudflare
.\scripts\public_deploy.ps1 -TunnelProvider localhostrun
```

临时隧道地址在重启后会变化，免费隧道没有可用性保证，不适合作为正式 GA 域名。用户数据和上传文件仍持久保存在本机 `data` 目录。

本机公网模式自动启用 `COLLAB_TRANSPORT=http`。多人协作通过同源 HTTP 增量同步，不依赖隧道对 WebSocket 协议升级的支持。Docker + 域名模式继续使用原生 WebSocket。

如果已经通过 Cloudflare Named Tunnel、Ngrok 或其他稳定隧道取得 HTTPS 地址，可以直接将该地址交给本地生产启动器：

```powershell
.\scripts\public_deploy.ps1 -PublicUrl https://knowledge.your-domain.com
```

Cloudflare Named Tunnel 示例：

```powershell
cloudflared tunnel login
cloudflared tunnel create knowledgehub
cloudflared tunnel route dns knowledgehub knowledge.your-domain.com
```

配置 `C:\Users\<用户>\.cloudflared\config.yml`：

```yaml
tunnel: <tunnel-id>
credentials-file: C:\Users\<用户>\.cloudflared\<tunnel-id>.json
ingress:
  - hostname: knowledge.your-domain.com
    service: http://127.0.0.1:8080
  - service: http_status:404
```

启动 KnowledgeHub 后运行 `cloudflared tunnel run knowledgehub`，或使用 `cloudflared service install` 注册为系统服务。

## 方式二：Linux + Docker + 稳定域名

建议配置：

- Linux 服务器：4 核、8 GB 内存、80 GB 以上磁盘。
- 域名 A 记录指向服务器公网 IP。
- 防火墙开放 80 和 443。
- Docker Engine 与 Docker Compose V2。

创建配置：

```bash
cd /opt
git clone <你的仓库地址> knowledgehub
cd knowledgehub
cp .env.production.example .env
```

至少填写：

```dotenv
DOMAIN=knowledge.your-domain.com
POSTGRES_PASSWORD=<独立强密码>
COLLAB_SECRET=<openssl rand -base64 48 的输出>
LLM_BASE_URL=https://your-openai-compatible-endpoint/v1
LLM_API_KEY=<模型密钥>
LLM_MODEL=<模型名>
```

生产环境如果开启邮箱验证，必须同时配置 SMTP；手机号登录必须配置 `SMS_WEBHOOK_URL`。正式对象存储建议配置 S3-compatible 参数，避免附件只保存在单台服务器磁盘。

启动并验收：

```bash
bash scripts/deploy_linux.sh
curl -fsS https://knowledge.your-domain.com/api/health
```

健康检查必须同时满足：

```json
{
  "status": "ok",
  "checks": {
    "database": "ok",
    "worker": "ok"
  }
}
```

查看日志：

```bash
docker compose ps
docker compose logs -f --tail=200 app caddy db
```

## 备份与恢复

创建数据库和持久文件备份：

```bash
bash scripts/backup_linux.sh
```

恢复会覆盖当前数据，必须显式确认：

```bash
bash scripts/restore_linux.sh backups/20261207T120000Z
```

`.env`、SMTP 授权码、短信密钥和对象存储密钥不进入默认备份，需要放入服务器的密钥管理系统或独立安全备份。

## 正式 GA 前仍需完成

- 使用正式域名并连续运行观察。
- 使用两台不同网络设备验收登录、上传、检索、引用和协同编辑。
- 配置 SMTP、短信供应商和真实 S3-compatible 存储。
- 完成 PostgreSQL、对象存储和备份恢复演练。
- 完成 500 题评测、跨租户权限红队、并发与故障演练。
- 使用正式证书签名 Windows/macOS 安装器。
- 完成企业隐私、备案和数据处理合规结论。
