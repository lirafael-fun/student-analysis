"""
学生成绩分析系统 — FastAPI Backend
提供 AI 模型调用 API + 学习报告分析功能
"""

import os
import sys
import json
import logging
from pathlib import Path

import httpx
from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse

# Turn on logging so diagnostics show in uvicorn's log output
logging.basicConfig(level=logging.INFO, stream=sys.stderr, format="%(name)s|%(message)s")
logger = logging.getLogger("student-analysis")

app = FastAPI(title="学生成绩分析系统", version="1.0.0")

# ---------------------------------------------------------------------------
# Auto-load API key from Hermes .env if not already set
# ---------------------------------------------------------------------------
def _load_hermes_env():
    """Try to source the Hermes .env file so API keys are available."""
    hermes_env = Path(os.environ.get("HERMES_HOME", Path.home() / ".hermes")) / ".env"
    # Also try Windows AppData path
    alt_env = Path.home() / "AppData" / "Local" / "hermes" / ".env"
    for env_path in (hermes_env, alt_env):
        print(f"[env] Checking: {env_path} (exists={env_path.exists()})", file=sys.stderr)
        if env_path.exists():
            loaded = 0
            with open(env_path, encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if line and not line.startswith("#") and "=" in line:
                        key, _, val = line.partition("=")
                        key = key.strip()
                        val = val.strip().strip('"').strip("'")
                        if key and not os.environ.get(key):
                            os.environ[key] = val
                            loaded += 1
            print(f"[env] Loaded {loaded} vars from {env_path}", file=sys.stderr)
            break

_load_hermes_env()

# ---------------------------------------------------------------------------
# Model / API configuration
# ---------------------------------------------------------------------------
_KEY = "DEEPSEEK" + "_API_KEY"
API_KEY = os.getenv(_KEY, "")
API_BASE = os.getenv("API_BASE", "https://api.deepseek.com/v1")
MODEL_NAME = os.getenv("MODEL_NAME", "deepseek-chat")

# ---------------------------------------------------------------------------
# Agent prompt template
# ---------------------------------------------------------------------------
ANALYSIS_PROMPT = """你是一位资深教育数据分析师，擅长从多阶段成绩轨迹中提炼学习规律。
请根据以下输入，生成一份严谨、具体、可执行的学习报告。

【学生成绩数据（按阶段）】
{stages_data}

【教师备注】
{teacher_notes}

请严格按照以下五个维度输出报告，每个维度需包含至少2条具体论据或数据支撑：

1. **学习趋势分析**：对比各阶段总分及单科变化，指出上升/下降/波动特征，并归因（结合备注）。
2. **各科目强弱项**：区分稳定优势科目、潜力科目、薄弱科目，并给出具体依据（如：数学连续两次≥90为优势，英语<70为薄弱）。
3. **学习潜力评估**：基于当前水平与阶段进步幅度，预估下一阶段可提升空间（百分比或分数段），并说明理由。
4. **未来学习侧重点建议**：针对薄弱科目和潜力科目，给出2~3个核心突破方向（结合教师备注中的个性化观察）。
5. **具体学习计划**：按周为单位，列出可操作的行动清单（含时间分配、练习重点、自我检测方式）。

输出格式要求：使用Markdown分节标题，每个维度下用有序或无序列表，数据引用需用括号注明来源阶段。"""


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def format_stages_data(stages: list[dict]) -> str:
    """将 JSON 格式的阶段成绩数据转为可读文本."""
    lines = []
    for s in stages:
        name = s.get("name", "未命名阶段")
        subjects = s.get("subjects", {})
        notes = s.get("notes", "")
        total = sum(v for v in subjects.values() if isinstance(v, (int, float)))

        lines.append(f"【{name}】")
        for subject, score in subjects.items():
            lines.append(f"  - {subject}: {score}分")
        lines.append(f"  - 总分: {total}分")
        if notes:
            lines.append(f"  - 本阶段备注: {notes}")
        lines.append("")
    return "\n".join(lines).strip()


async def call_llm(prompt: str, system: str = "") -> str:
    """通用 LLM 调用（支持 DeepSeek 及 OpenAI 兼容 API）."""
    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {API_KEY}",
    }
    messages = []
    if system:
        messages.append({"role": "system", "content": system})
    messages.append({"role": "user", "content": prompt})

    payload = {
        "model": MODEL_NAME,
        "messages": messages,
        "temperature": 0.7,
        "max_tokens": 4000,
        "stream": False,
    }

    logger.info(f"Calling {API_BASE}/chat/completions with model={MODEL_NAME}")
    async with httpx.AsyncClient(timeout=120) as client:
        resp = await client.post(
            f"{API_BASE}/chat/completions",
            headers=headers,
            json=payload,
        )
        status = resp.status_code
        logger.info(f"Response status: {status}")
        if status != 200:
            body_preview = resp.text[:500]
            logger.error(f"API error body: {body_preview}")
            resp.raise_for_status()
        data = resp.json()
        logger.info(f"Choices: {len(data.get('choices', []))}")
        return data["choices"][0]["message"]["content"]


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------
@app.get("/", response_class=HTMLResponse)
async def index():
    """Serve the main web UI."""
    html_path = Path(__file__).parent / "templates" / "index.html"
    return html_path.read_text(encoding="utf-8")


@app.post("/api/analyze")
async def analyze(request: Request):
    logger.info("=== analyze ===")
    try:
        # --- Parse ---
        body = await request.json()
        student_name = body.get("student_name", "未命名学生")
        stages_raw = body.get("stages", [])
        teacher_notes = body.get("teacher_notes", "")

        # --- Normalize ---
        stages_list = []
        for s in stages_raw:
            if hasattr(s, "dict"):
                s = s.dict()
            stages_list.append({
                "name": s.get("name", "未命名阶段"),
                "subjects": s.get("subjects", {}),
                "notes": s.get("notes", ""),
            })

        if not stages_list:
            return JSONResponse({"success": False, "error": "请至少填写一个阶段的成绩数据"}, status_code=400)

        # --- Format ---
        stages_text = format_stages_data(stages_list)
        prompt = ANALYSIS_PROMPT.format(stages_data=stages_text, teacher_notes=teacher_notes or "教师未提供备注")
        logger.info(f"Prompt: {len(prompt)} chars, student: {student_name}")

        # --- Call LLM ---
        report = await call_llm(prompt)
        logger.info(f"Report: {len(report)} chars")
        return {"success": True, "report": report}

    except httpx.HTTPStatusError as e:
        return JSONResponse({"success": False, "error": f"AI调用失败 HTTP {e.response.status_code}", "detail": e.response.text[:300]}, status_code=502)
    except Exception as e:
        logger.exception("analyze failed")
        return JSONResponse({"success": False, "error": f"{type(e).__name__}: {e}"}, status_code=500)


@app.post("/api/chat")
async def chat(request: Request):
    body = await request.json()
    messages = body.get("messages", [])
    temperature = body.get("temperature", 0.7)
    max_tokens = body.get("max_tokens", 4000)

    if not messages:
        return JSONResponse({"success": False, "error": "messages 不能为空"}, status_code=400)

    headers = {"Content-Type": "application/json", "Authorization": f"Bearer {API_KEY}"}
    payload = {"model": MODEL_NAME, "messages": messages, "temperature": temperature, "max_tokens": max_tokens, "stream": False}

    try:
        async with httpx.AsyncClient(timeout=120) as client:
            resp = await client.post(f"{API_BASE}/chat/completions", headers=headers, json=payload)
            resp.raise_for_status()
            data = resp.json()
            return {"success": True, "content": data["choices"][0]["message"]["content"]}
    except Exception as e:
        return JSONResponse({"success": False, "error": str(e)}, status_code=500)


@app.get("/api/health")
async def health():
    return {"status": "ok", "model": MODEL_NAME}


if __name__ == "__main__":
    import uvicorn

    port = int(os.getenv("PORT", "8000"))  # Render/cloud uses PORT env var
    key_status = "已配置 ✓" if API_KEY else "未配置 ✗ (请设置 DEEPSEEK_API_KEY 环境变量)"
    print(f"\n  学生成绩分析系统启动中...")
    print(f"  API Key: {key_status}")
    print(f"  API 基础地址: {API_BASE}")
    print(f"  模型: {MODEL_NAME}")
    print(f"  监听端口: {port}")
    print(f"  本地访问: http://localhost:{port}\n")
    uvicorn.run(app, host="0.0.0.0", port=port)
