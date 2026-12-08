# 本地数据库模式

本地模式使用：

- `local-data/zhihui.db`：SQLite 数据库
- `local-data/uploads/`：上传文件
- `local-data/collab/`：协作快照
- `local-data/.model_secret`：模型密钥加密秘密

Supabase 数据不会被删除，迁移脚本只读取云端数据。

## 迁移

如果 PostgreSQL 池连接不可用，在项目根目录创建 `.env.migration`：

```text
SUPABASE_URL=https://你的项目引用.supabase.co
SUPABASE_SERVICE_ROLE_KEY=仅保存在本机的服务端密钥
```

该文件已被 `.gitignore` 忽略，迁移后应删除。

```powershell
.\.venv\Scripts\python.exe scripts\migrate_supabase_to_local.py
```

脚本会重试 Supabase 池连接，下载现有文件，并在完整写入后通过重命名切换到
`local-data`。目标目录已存在时默认拒绝覆盖。

## 启动

```powershell
.\scripts\start_preview_backend.ps1 `
  -PublicUrl "https://当前后端域名" `
  -UseLocalData
```

本地模式必须在启动前设置 `USE_LOCAL_DATA=true`，应用会忽略 `.env` 中的
`DATABASE_URL` 和 S3 配置。

## 限制

- 电脑关机、休眠或断网时网站不可用。
- 必须定期备份 `local-data`。
- SQLite 适合个人和小团队，不适合高并发或跨机器多副本。
