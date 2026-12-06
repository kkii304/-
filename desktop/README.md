# 知汇桌面客户端

Electron 客户端连接与 Web 端相同的后端，不单独保存一套知识库数据。

## 开发运行

先确保后端运行在 `http://127.0.0.1:8000`，然后：

```powershell
cd D:\知识库项目\desktop
npm.cmd install
npm.cmd start
```

## 指定服务器

```powershell
$env:ZHIHUI_APP_URL="https://zhihui.example.com"
npm.cmd start
```

安装包默认连接 `http://127.0.0.1:8000`。正式发布前应使用构建环境变量指向公网 HTTPS 域名。

## 打包

```powershell
npm.cmd run build:win
```

Windows 未签名安装包可能触发 SmartScreen。发布前需要配置代码签名证书；macOS 需要 Apple Developer 证书和 notarization。
