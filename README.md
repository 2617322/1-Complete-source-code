# C 语言学习辅导 AI 助教

一个面向《C 语言程序设计》的闭环学习助手：**知识点问答 → 错题归类 → 针对性练习 → 学习统计**。

本项目原来有两个独立后端（C 的出题/判题、A 的错题/问答）和一组静态 HTML。现在已合并为：

- **一个 FastAPI 应用**：`main.py`，端口 `8000`，保留原有全部 API 路径
- **一个 Streamlit 多页应用**：`frontend/app.py`，端口 `8501`
- **一个 SQLite 数据库**：`data/c_tutor.db`
- **一个启动命令**：`bash run.sh`（Linux/macOS/Git Bash）或 `run.bat`（Windows）

---

## 1. 快速开始

### 1.1 安装依赖

要求 Python **3.10+**（当前开发环境为 3.14.10）。

```bash
python -m venv .venv

# Windows
.venv\Scripts\activate
# macOS / Linux
source .venv/bin/activate

pip install -r requirements.txt
```

### 1.2 配置模型（可选）

```bash
cp .env.example .env
# Windows: copy .env.example .env
```

编辑 `.env`：

```dotenv
LLM_BASE_URL=https://api.deepseek.com/v1
LLM_API_KEY=你的 Key
LLM_MODEL=deepseek-chat
ALLOW_RULE_FALLBACK=true
```

- **填了 Key**：自动走真实模型。
- **没填 Key 且 `ALLOW_RULE_FALLBACK=true`**：进入**离线演示模式**，题目/归类/问答使用确定性占位内容；前端会显示明显标识。
- **没填 Key 且 `ALLOW_RULE_FALLBACK=false`**：出题/问答等需要模型的功能返回 503，但错题列表、统计等仍可使用。

### 1.3 一键启动

```bash
# Linux / macOS / Windows Git Bash
bash run.sh
```

Windows 原生命令行：

```bat
run.bat
```

启动后：

| 服务 | 地址 |
|---|---|
| Streamlit 前端 | <http://127.0.0.1:8501> |
| FastAPI 后端 | <http://127.0.0.1:8000> |
| Swagger 文档 | <http://127.0.0.1:8000/docs> |
| 健康检查 | <http://127.0.0.1:8000/api/health> |

> `run.sh` / `run.bat` 会同时启动后端和前端；按 `Ctrl+C` 会同时停止（`run.bat` 会关闭后端窗口）。
> 如果端口被占用，可以设置环境变量：`BACKEND_PORT=8010 STREAMLIT_PORT=8510 bash run.sh`。

### 1.4 Docker 启动

```bash
docker compose up --build
```

Docker 网络里前端不能写 `127.0.0.1` 访问后端，因此 `docker-compose.yml` 给 `frontend` 服务注入了：

```yaml
environment:
  - BACKEND_URL=http://backend:8000
```

`frontend/common.py` 的解析顺序是：

1. `BACKEND_URL`（Docker Compose）
2. `C_TUTOR_API_BASE`（本地 `run.sh`）
3. `http://127.0.0.1:8000`（本机默认）

如果页面仍显示“无法连接后端”，先检查：

```bash
docker compose ps
docker compose logs -f backend
docker compose exec frontend python -c "import os; print(os.getenv('BACKEND_URL'))"
```

---

## 2. 目录结构

```text
.
├─ main.py                     # 唯一 FastAPI 入口（挂载 C + A 全部路由）
├─ app/                        # C 域：出题、判题、沙箱、SQLite store
│  ├─ c_api.py                 # /api/* 路由
│  ├─ db.py                    # 统一 SQLite schema
│  ├─ generator.py             # 出题流水线（含离线兜底）
│  ├─ store.py                 # 题目/判题记录持久化
│  ├─ catalog.py               # 18 知识点 + 旧 8 id 别名
│  ├─ config.py                # 统一配置
│  └─ ...
├─ ctutor/                     # A 域：错题归类、问答、旧接口
│  ├─ api.py                   # /wrong-question /ask /weak-points ...
│  ├─ services/classifier.py   # 18 知识点分类器
│  ├─ db/repository.py         # 统一 wrong_questions 表访问
│  └─ ...
├─ frontend/                   # Streamlit 多页应用
│  ├─ app.py                   # st.navigation + st.Page
│  ├─ common.py                # HTTP 客户端 / 状态 / 展示工具
│  ├─ style.css                # 少量主题 CSS
│  └─ pages/                   # home / ask / mistake_add / mistakes / practice / stats
├─ .streamlit/config.toml      # 深色主题
├─ data/
│  ├─ knowledge_points.json    # 18 个 C01–C18（主数据）
│  └─ c_tutor.db               # 运行时生成，不提交
├─ prompts/classify.md         # 错题归类提示词
├─ legacy_html/                # 原 6 个 HTML + 旧 style.css 备份
├─ legacy_backend/             # 根目录误放副本 + 旧 C main 备份
├─ c-tutor-src/                # 合并前的 A 模块资料（legacy，不参与运行）
├─ run.sh
├─ run.bat
├─ requirements.txt
└─ CHANGELOG.md
```

### 关于 `c-tutor-src/`

它保留了合并前的 A 模块文档、数据、提示词和测试，方便追溯；**运行时不导入它**。
新的 A 运行时代码在 `ctutor/`，新数据在根目录 `data/`，新提示词在 `prompts/`。

---

## 3. 页面

| Streamlit 页面 | 原 HTML | 功能 |
|---|---|---|
| `frontend/pages/home.py` | `index.html` | 首页、快捷入口、后端/模型状态、接口自检 |
| `frontend/pages/ask.py` | `askanswer.html` | 输入 C 语言问题，调用 `/ask`，展示回答 |
| `frontend/pages/mistake_add.py` | `mistake-add.html` | 自动归类或手动指定知识点，调用 `/wrong-question` |
| `frontend/pages/mistakes.py` | `mistake-list.html` | 错题列表、知识点筛选、刷新 |
| `frontend/pages/practice.py` | `pratice.html` | 按知识点/薄弱点生成单选题，提交判题，兼容旧接口 |
| `frontend/pages/stats.py` | `stats.html` | 正确率、知识点统计、薄弱点、清空练习记录 |

原 HTML 已移到 `legacy_html/`，没有删除。原 `pratice.html` 的空题库问题已由后端 `/api/exercises` 替代。

### JS 交互的等价实现

| 原交互 | Streamlit 实现 |
|---|---|
| `onclick` / `onload` | `st.button` / 页面 rerun |
| `fetch` | 服务端 `httpx` 调用（`frontend/common.py`） |
| 输入表单 | `st.form` / `st.text_area` / `st.selectbox` |
| 当前题目、当前回答 | `st.session_state` |
| `alert` / `confirm` | `st.warning` / `st.error` / 勾选确认 |
| `innerHTML` 卡片 | `st.container(border=True)` + `st.write`（自动转义） |
| `localStorage` 进度 | 后端 SQLite `attempts` 表 |
| 清空记录 | `POST /api/stats/reset` + 勾选确认 |

**没有使用 iframe**，所有页面都是原生 Streamlit 组件。

---

## 4. API

统一后端端口 `8000`。原有路径全部保留。

### 4.1 C：出题 / 判题

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/` | 服务信息 |
| GET | `/api/health` | 健康检查、编译器、18 知识点、离线模式 |
| GET | `/api/knowledge-points` | 18 个知识点（C01–C18） |
| POST | `/api/exercises` | 生成题目；`{knowledge_point_id, difficulty:1-5, type?, weak_points?, recent_stems?}` |
| POST | `/api/exercises/{exercise_id}/submit` | 判题；选择题传 `answer`，编程题传 `code` |
| GET | `/api/stats` | 按知识点聚合练习正确率 |
| POST | `/api/stats/reset` | 清空练习记录（新增，供前端“清空记录”使用） |

### 4.2 A：错题 / 问答

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/ping` | 健康检查 |
| GET | `/config` | 配置脱敏信息（是否离线、模型、数据库路径） |
| GET | `/config/test` | 模型连通性测试；离线时返回 `ok=false` 而不是 500 |
| POST | `/wrong-question` | 录入错题；`knowledge_point_id` 为空时自动归类 |
| GET | `/weak-points` | 错题按知识点计数 |
| POST | `/generate-exercise` | 旧版出题接口（返回 4 个字符串选项） |
| POST | `/judge` | 旧版判题接口（A/B/C/D 归一化） |
| POST | `/ask` | C 语言问答 |
| GET | `/wrong-questions?limit=50` | 错题列表 |

### 4.3 知识点兼容

主数据是 **18 个 C01–C18**。旧 8 个英文 id 仍可作为入参：

```text
var_type → C01    operator → C02    io → C03       branch → C04
loop     → C05    array    → C08    string → C10   function → C06
```

`/api/knowledge-points` 与 `/weak-points` 统一返回 C01–C18。

---

## 5. 数据与统计

- 数据库：`data/c_tutor.db`（首次启动自动创建）
- 表：
  - `wrong_questions`：错题、归类结果、人工指定、复核标记
  - `exercises`：生成题目
  - `attempts`：判题记录
  - `knowledge_points`：18 知识点同步
  - `llm_cache`：分类器 LLM 缓存
- 统计页读取 `/api/stats`（练习正确率）和 `/weak-points`（错题计数），不再使用浏览器 `localStorage`。
- 重启服务后错题、题目、练习记录仍然存在。
- 建议只跑 **1 个 uvicorn worker**：SQLite 与进程内缓存更适合单 worker 的课堂演示。

---

## 6. 主题

- `.streamlit/config.toml` 设置深色主题：深海军蓝背景 + 蓝紫主色。
- `frontend/style.css` 只处理颜色、字体、圆角、按钮和卡片边框；**没有用 `!important` 改 DOM 布局**。
- 卡片统一使用 `st.container(border=True)`，不依赖脆弱的 Streamlit 内部 class。

当前项目没有参考截图；首版按“深色、卡片、留白”实现，可根据截图继续调整。

---

## 7. 测试

```bash
pytest -q
```

当前结果（Windows，已安装 gcc）：

```text
45 passed
```

未安装 gcc 时，6 条编程题用例会自动跳过，其余测试仍会执行。`pytest.ini` 只收集根目录 `tests/`；`c-tutor-src/tests` 是合并前资料，不参与新测试。

### 编译器 / 编程题

Windows 开发机已安装 gcc，`/api/health` 返回 `compiler: true`。Docker 基础镜像默认不带 gcc，因此容器里的编程题提交会返回 **503 COMPILER_UNAVAILABLE**；如果需要在容器里判编程题，应在 Dockerfile 中额外安装 gcc。影响范围：

- 编程题提交返回 **503 COMPILER_UNAVAILABLE**；
- 选择题、填空题、问答、错题、统计均不受影响。

安装 gcc 后重启后端即可；Windows 可以用：

```powershell
winget install BrechtSanders.WinLibs.POSIX.UCRT
```

---

## 8. 已知限制

1. **离线模式是确定性占位内容**，不是真实模型回答；前端会显示“离线演示模式”。
2. **没有 gcc 时不能判编程题**，但本项目的 Streamlit 练习页只使用单选题。
3. **没有用户系统**：错题和统计固定使用 `user_id="demo"`。
4. **没有鉴权**：CORS 为开发方便放开 `*`，不要直接暴露到公网。
5. **单进程演示优先**：不建议多 worker 同时写 SQLite。
6. **旧 `c-tutor-src/` 不参与运行**；它的旧测试与旧 `app` 包不会再被根目录 `pytest` 收集。
7. **原 HTML 是浅色主题**，已归档到 `legacy_html/`；新 Streamlit 前端是深色主题。

---

## 9. 常见问题

### `bash run.sh` 提示找不到 Python / 依赖

```bash
python -m pip install -r requirements.txt
# 或指定解释器
PYTHON=/path/to/python bash run.sh
```

Windows 如果 `bash` 指向 WSL 且 WSL 不可用，请直接运行 `run.bat`。

### 端口被占用

```bash
BACKEND_PORT=8010 STREAMLIT_PORT=8510 bash run.sh
```

### 后端启动但页面显示“无法连接后端”

确认 `http://127.0.0.1:8000/api/health` 可访问；Streamlit 通过服务端请求后端，默认使用 `http://127.0.0.1:8000`。如果改了端口，`run.sh` 会自动设置 `C_TUTOR_API_BASE`。

### 页面显示“离线演示模式”

没有配置 `LLM_API_KEY`。填入 `.env` 后重启后端即可；不需要改前端。

### 数据库想重置

停止服务后删除 `data/c_tutor.db`，再启动会自动重建。该文件已在 `.gitignore` 中。
