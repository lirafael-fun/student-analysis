# 学生成绩分析系统 — 云部署

## 方式一：Render 部署（推荐，免费）

1. 把项目文件夹 `student-analysis-app` 上传到 GitHub
2. 打开 [render.com](https://render.com) 注册（用 GitHub 登录）
3. 点 "New +" → "Web Service" → 选择你的仓库
4. 设置：
   - **Build Command**: `pip install -r requirements.txt`
   - **Start Command**: `uvicorn app:app --host 0.0.0.0 --port $PORT`
5. 在 Environment 中添加：
   - `DEEPSEEK_API_KEY` = 你的密钥
6. 点 "Deploy" → 几分钟后获得 `https://xxx.onrender.com` 公网地址

## 方式二：ngrok 隧道（临时分享）

下载 ngrok → 注册 → 运行：
```bash
ngrok http 8000
```
得到 `https://xxx.ngrok-free.app` 临时公网地址（免费版每次重启会变）

## 方式三：Cloudflare Tunnel（免费固定域名）

```bash
cloudflared tunnel --url http://localhost:8000
```
