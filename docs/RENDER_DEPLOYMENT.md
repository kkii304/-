# Render 公网部署

Render 使用单个 Docker Web Service 运行 FastAPI、静态网页和后台资料 Worker。数据库与文件分别使用 Supabase PostgreSQL 和私有 Storage。

## 部署结构

- 正式分支：`master`
- 自动部署：`master` 推送后由 Render 重新构建
- 协作方式：`COLLAB_TRANSPORT=http`，不需要额外 WebSocket 端口
- 文件上传：Supabase Storage，单文件限制 50 MB
- 数据库：Supabase PostgreSQL
- 健康检查：`/api/health`

## 配置项

Blueprint 文件为仓库根目录的 `render.yaml`。

数据库和 Storage 密钥使用 `sync: false`，必须登录 Render 后手工填写，不能进入 GitHub：

```text
DATABASE_URL
S3_BUCKET=zhihui-files
S3_ENDPOINT_URL
S3_REGION
S3_ACCESS_KEY_ID
S3_SECRET_ACCESS_KEY
```

`COLLAB_SECRET` 和 `MODEL_ENCRYPTION_KEY` 由 Render 自动生成。

## 分支流程

1. 每个功能从 `master` 创建独立分支。
2. 推送功能分支，并在本地或已有 CI 环境运行测试。
3. 完成本地或预览验收并等待确认。
4. 合并到 `master` 后，Render 自动部署正式环境。
