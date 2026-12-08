# Hugging Face Spaces 公网部署

Hugging Face Spaces 使用免费 `CPU Basic` 环境运行当前 Docker 应用：

- `2 vCPU`
- `16 GB` 内存
- 不需要信用卡
- 免费空间长时间无人访问后会休眠，再次访问时需要冷启动
- 数据仍保存在 Supabase PostgreSQL 和私有 Storage，不依赖空间临时磁盘

## 部署配置

仓库根目录 `README.md` 已包含 Docker Space 配置：

```yaml
sdk: docker
app_port: 8000
```

创建 Space 后，在 `Settings > Variables and secrets` 中配置以下 Secrets：

```text
DATABASE_URL
S3_BUCKET
S3_ENDPOINT_URL
S3_REGION
S3_ACCESS_KEY_ID
S3_SECRET_ACCESS_KEY
COLLAB_SECRET
MODEL_ENCRYPTION_KEY
```

建议同时配置以下 Variables：

```text
APP_ENV=production
DATA_DIR=/tmp/zhihui-data
COOKIE_SECURE=true
TRUSTED_PROXY_HEADERS=true
COLLAB_ENABLED=false
COLLAB_TRANSPORT=http
REQUIRE_EMAIL_VERIFICATION=false
MAX_UPLOAD_MB=50
OCR_BACKEND=tesseract
OCR_LANGUAGE=chi_sim+eng
SEVEN_ZIP_PATH=/usr/bin/7z
```

`APP_PUBLIC_URL` 可以不填，应用会自动使用 Spaces 提供的 `SPACE_HOST`。

## 自动同步

可使用 Hugging Face 官方 `huggingface/hub-sync` GitHub Action，将正式分支内容同步到 Space。同步只在代码合并到 `master` 后执行，功能分支不会直接更新公网环境。

官方说明：
<https://huggingface.co/docs/hub/spaces-github-actions>
