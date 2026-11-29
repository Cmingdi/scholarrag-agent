# 公网隧道试用

## 本次实际结果（2026-11-04）

- Cloudflare 官方 `cloudflared 2026.10.7` 下载完成，Authenticode 发布者签名为 Valid / Cloudflare, Inc.；SHA256 保存在工具目录 `release.json`。
- 首次启动脚本在旧 Windows PowerShell 子进程中无法加载签名模块，已改为优先使用本机 PowerShell 7，签名检查通过，未跳过校验。
- 已创建随机管理员，验证登录与退出；匿名身份/知识库接口均为 401。
- 临时地址：https://example.invalid
- 公网首页和前端健康检查均为 HTTP 200；浏览器通过公网地址已渲染用户名/密码表单，Streamlit WebSocket 页面链路可用。截图：`logs/public-trial-online.jpg`。
- 未通过公网提交管理员凭据或上传用户论文；公网登录后的上传/问答和异地网络速度尚待用户实际试用，不能以首页成功替代完整验收。
- 当前前后端和隧道均已在后台运行，勿重复启动。当前链接也保存于 `logs/PUBLIC_TRIAL_URL.txt`；验收记录：`logs/public-trial-check.json`。

项目通过 Cloudflare Quick Tunnel 向固定测试成员提供临时 HTTPS 链接，不需要对方安装软件，不需要购买服务器或域名。电脑和前后端必须保持运行；不要休眠。此方案仅用于试用，没有稳定性承诺；重新启动后网址可能变化。国内实际访问效果需由异地成员验证。

## 登录

已将 `.env` 切换为 `RAG_AUTH_MODE=accounts`。随机管理员凭据保存在根目录 `PRIVATE_ACCESS.txt`，该文件和 `.env` 均被 Git 忽略。不要把这两个文件发送给别人，不要分享管理员账号。首次创建后，修改 `.env` 的初始密码不会重设数据库中的账号密码。

登录后在“访问与审计”创建单独的普通成员账号，并仅授权需要共享的知识库。不要将私密论文所在知识库授予试用成员。

## 启动与停止

先启动 PyCharm 的 `RAG - All Services`。若已启动无需重复运行，避免端口冲突。然后在项目根目录 PowerShell 执行：

```powershell
.\.venv\Scripts\python.exe scripts\start_public_trial.py
```

脚本先验证账号模式、匿名 API 返回 401、前端健康及 Cloudflare 发布者签名，任何一项失败都拒绝开启隧道。控制台出现 `https://…trycloudflare.com` 才有试用链接。只转发前端 8501，不转发后端 8000。

在隧道控制台按 Ctrl+C 结束公网访问，不影响本地服务；关闭本地前后端也会让链接失效。不要把临时链接当作长期域名。

也可在项目根目录的另一个终端安全关闭本项目记录的隧道：

```powershell
.\.venv\Scripts\python.exe scripts\start_public_trial.py --stop
```

脚本先核对进程路径与转发目标，不会结束其他项目的隧道进程。

## 数据流与边界

浏览器上传、登录和问答流量经过 Cloudflare 反向代理。PDF/向量库/聊天记录保存在本机，问答证据仍发往选定模型平台。获得资料所有者允许后再上传；先用合成材料试用。

保留 Streamlit 的 CORS/XSRF 保护，不为连通性关闭安全配置。Quick Tunnel 官方限制 200 个进行中的请求，不支持 SSE；本项目当前普通请求问答不是 SSE。WebSocket、上传和异地访问必须另外实测。

工具位于 `tools/cloudflared/`，不安装系统服务、不改系统 PATH 或路由器。官方 GitHub API 曾遇到限流、PowerShell 下载曾中断，改用官方 release 链接经 curl 重试。下载完成后验证发布者签名，记录本地 SHA256。

参考：https://developers.cloudflare.com/tunnel/get-started/quick-tunnels/

参考：https://developers.cloudflare.com/tunnel/downloads/
