# C 语言 AI 助教（C Tutor）

> 选题 B：学习辅导 AI 助教（C 语言方向）  
> 面向 C 语言初学者的闭环式学习辅助系统：AI 问答 → 错题录入与归类 → 薄弱点统计 → 针对性练习 → 判题反馈 → 学习进度。

---

## 一、项目说明

### 1.1 项目背景与定位

通用大模型直接当助教，效果往往停留在“这道题答案是什么”。真正的学习过程需要重复：

> 讲懂知识点 → 记下错题 → 针对薄弱点再练 → 看到进度

本项目只服务《C 语言程序设计》一门课，不做一个“什么都能问”的通用助手。系统把大模型放进有约束的流水线中：知识点枚举、提示词约束、Pydantic 强校验、重试、自检、降级、人工复核、SQL 确定性统计、字符串精确判题，共同保证数据可信、演示可复现。

### 1.2 做了什么

系统覆盖课程要求的最小功能集（MVP）四项：

| MVP | 本项目实现 |
|---|---|
| 知识点问答 | `POST /ask`，回答限定在 C 语言范围；无 API Key 时按规则降级 |
| 错题录入与自动归类 | `POST /wrong-question` / `POST /api/mistakes`，支持题目、答案、错因、知识点；归类服务输出 `kp_id`、`qtype`、`confidence`、`evidence` |
| 根据薄弱点生成练习 | `GET /weak-points` + `POST /generate-exercise` / `POST /api/exercises`，按错题分布和知识点出题，可作答、可判定 |
| 学习进度 / 掌握度记录 | 错题数按知识点聚合；练习正确率写入 `localStorage`，统计页展示正确率与掌握程度 |

### 1.3 面向场景

- 学生课后录入 C 语言错题，系统自动归类到 18 个知识点之一。
- 按知识点统计错题数量，输出薄弱点排名，作为针对性练习候选池。
- 根据薄弱知识点和难度生成单选题、填空题、编程题。
- 编程题通过 gcc 沙箱编译运行，按测试用例通过率给分。
- 低置信度分类进入人工复核队列，确认后才进入掌握度统计。
- 答辩现场支持 mock 假模型离线演示“出题 → 判题 → 422/503”链路；接真模型只改 `.env`。

---

## 二、团队分工

| 角色 | 成员 | 主要职责 | 主要产出 |
|---|---|---|---|
| A 后端/数据库 | 曾凯悦 261732233 | FastAPI、SQLite、统计接口、判题函数、数据校验、LLM 调用封装 | `app/main.py`、`app/database.py`、`app/models.py`、`app/services/stats.py`、`app/services/judge.py`、`app/llm_client.py`、`seed_data.py` |
| B 知识点体系与错题归类 | 金首齐 261735308 | 18 个知识点 JSON、示例错题、归类提示词、归类服务、标注规范、评测集与评测报告 | `data/knowledge_points.json`、`prompts/classify.md`、`app/services/classifier.py`、`app/services/llm_client.py`、`app/db/repository.py`、`docs/eval_report.md`、`docs/labeling_guide.md` |
| C 出题与判题约束 | 黄振锋 261735309 | 出题提示词、`ExerciseResponse` 结构、422 校验、判题逻辑、gcc 沙箱、自检与重试 | `app/schemas.py`、`app/prompts.py`、`app/generator.py`、`app/judge.py`、`app/sandbox.py`、`scripts/eval_generation.py` |
| D 前端/演示 | 高睿桐 261543307 | 6 个可视化页面、三个演示场景、现场操作、错题本/复核页体验、422/503 展示文案 | `frontend/index.html`、`asksanswer.html`、`mistake-add.html`、`mistake-list.html`、`practice.html`、`stats.html`、`style.css` |
| E 工程化/测试/文档/协调 | 汤宇轩 261732226 | Docker、Git、README、测试清单、回归测试、CI、PPT 统稿 | `requirements.txt`、`Dockerfile`、`docker-compose.yml`、CI 配置、合并后的 README、项目文档 |

> 注：B 模块的错题本/待确认页与 D 的前端 6 页面可并存；实际提交以仓库目录和 commit 记录为准。

---

## 三、技术栈与架构简述

### 3.1 技术栈

| 层次 | 技术 |
|---|---|
| 后端框架 | Python + FastAPI + Uvicorn |
| 数据校验 | Pydantic |
| 数据库 | SQLite，WAL 模式，短连接，自动建表 |
| 大模型调用 | OpenAI 兼容接口 / DeepSeek，httpx，无 SDK 依赖；`.env` + `python-dotenv` |
| 判题沙箱 | gcc 编译运行，超时/资源限制/目录隔离 |
| 前端 | HTML5 + CSS3 + 原生 JavaScript（无框架、无构建）；可选 Streamlit |
| 接口文档 | FastAPI 自动生成 Swagger（`/docs`） |
| 测试 | pytest / unittest，monkeypatch 假模型，不联网可跑 |
| 工程化 | requirements.txt、Dockerfile / docker-compose、CI 规划、评测脚本 |

### 3.2 架构简述

```text
浏览器 / Streamlit（D 前端 6 页面、错题本、复核页）
        │ fetch (HTTP / JSON)
        ▼
FastAPI 路由层
  ├─ A 服务 :8001：/ask、/wrong-question、/wrong-questions、/weak-points
  ├─ C 服务 :8000：/api/health、/api/knowledge-points、/api/exercises、/api/exercises/{id}/submit
  ├─ B 归类：/api/mistakes、/api/mistakes/review、/api/mistakes/{id}/confirm
        │
        ▼
服务层
  ├─ A：SQLite 连接、SQL 聚合统计、判题归一化、Pydantic 强校验
  ├─ B：classifier 归类、llm_client 调用、repository 数据访问、复核队列
  ├─ C：generator 出题、judge 判题、sandbox 编译运行、prompts 提示词
        │
        ▼
外部依赖
  ├─ SQLite 持久化
  ├─ OpenAI 兼容大模型 API（可切换 mock）
  └─ gcc 编译器（仅编程题判题需要）
```

设计原则：

- **确定性优先**：统计用 SQL 聚合，判题用字符串归一化 + 精确匹配，不依赖模型生成统计/判分。
- **坏数据不进库**：请求参数和模型输出双层校验，失败返回 422/502/503，不写脏数据。
- **答案不出服务端**：`ExercisePublic` 与 `Exercise` 分离，前端拿不到 `answer`、`test_cases`、`explanation`。
- **分类失败不能让录入失败**：模型不可用时降级 + 强制复核，最差也能存题。
- **低置信度隔离**：`need_review=1` 的数据不进入薄弱点统计。
- **可复现**：`temperature=0`、固定标注集、固定提示词版本、脚本生成评测报告。

---

## 四、环境搭建与启动步骤

### 4.1 环境要求

- Python 3.10+
- 现代浏览器（Chrome / Edge）
- 可选：gcc（仅编程题判题需要）
- 可选：Docker / Docker Compose

### 4.2 创建虚拟环境与安装依赖

```bash
python -m venv .venv

# Windows
.venv\Scripts\activate

# macOS / Linux
source .venv/bin/activate

pip install -r requirements.txt
```

### 4.3 配置环境变量

```bash
copy .env.example .env      # Windows
cp .env.example .env        # macOS / Linux
```

编辑 `.env`，至少配置：

```text
LLM_BASE_URL=...
LLM_API_KEY=...
LLM_MODEL=...
```

说明：`LLM_BASE_URL` 是否需要带 `/v1` 取决于服务商；密钥不硬编码、不进 Git、不返回前端。未配置 Key 时 A 服务走规则降级，C 服务出题返回 `LLM_UNAVAILABLE`，前端改用内置题库兜底。

### 4.4 安装 C 编译器（编程题判题需要）

- Linux / Docker：`apt install gcc`
- Windows：`winget install BrechtSanders.WinLibs.POSIX.UCRT`
- 找不到编译器时，`/api/health` 返回 `compiler: false`，编程题判题返回 503；选择题/填空题照常。

### 4.5 初始化数据库与示例数据

```bash
python seed_data.py
```

或 B 模块数据自检：

```bash
python scripts/check_dataset.py
```

建表使用 `CREATE TABLE IF NOT EXISTS`，种子脚本按唯一键先查后插或 `INSERT OR IGNORE`，保证可重复执行。数据库文件运行时自动生成，不提交仓库。

### 4.6 启动后端服务

**A 服务（问答 / 错题，端口 8001）**：

```bash
cd c-tutor-src
uvicorn app.main:app --port 8001 --reload
```

**C 服务（出题 / 判题，端口 8000）**：

```bash
uvicorn app.main:app --port 8000 --reload
```

打开 Swagger 验证：

```text
http://127.0.0.1:8001/docs
http://127.0.0.1:8000/docs
```

### 4.7 打开前端

前端为静态 HTML，双击即可用浏览器打开，无需构建、无需安装前端依赖。

- 问答、录错题、错题列表：需 A 服务（8001）已启动。
- 巩固练习、学习统计：不依赖后端，双击即可演示。
- B 模块页面可用标准库服务器：`python scripts/serve.py`；有 FastAPI 时也可走 `uvicorn app.main:app --port 8000`。

### 4.8 无 API Key 的离线演示

```bash
# 终端 1：启动假模型（OpenAI 兼容）
python scripts/mock_llm_server.py --port 8130

# 终端 2：指向假模型
set LLM_BASE_URL=http://127.0.0.1:8130/v1   # macOS/Linux: export ...
set LLM_API_KEY=mock
set LLM_MODEL=mock

python scripts/demo_cli.py --kp loop --difficulty 2 --answer A
python scripts/demo_cli.py --kp loop --difficulty 3 --type code --code @my_solution.c
```

### 4.9 Docker 复现

```bash
docker compose up --build
```

要求：

- Dockerfile 基于 `python:3.11-slim`，安装 `requirements.txt`，镜像内加 gcc。
- `docker-compose.yml` 把 `./data/` 挂载到容器内数据库目录，容器重启后数据仍在。
- `.gitignore` 包含 `.env`、`__pycache__/`、`*.db`、`.venv/`。
- README 启动命令与实际一致，评审按文档从零执行。

### 4.10 跑测试

```bash
pytest -q
```

B 模块也可：

```bash
python -m unittest discover -s tests -v
```

测试不需要 API Key 和联网，模型调用用 monkeypatch 假造；没有 gcc 时编程题相关用例自动 skip。

### 4.11 评测

```bash
# 出题评测：接真模型
python scripts/eval_generation.py --n 30 --out docs/eval-real.md

# 归类评测：关键词基线
python scripts/eval_classify.py --engine rule --verbose

# 归类评测：真实模型
python scripts/eval_classify.py --engine llm --verbose
```

真实模型准确率必须自己跑，不要抄文档示例值。`docs/eval-mock.md` 是 mock 数据样例，接真模型后必须重跑替换。

---

## 五、功能清单与验证方式

| 功能 | 说明 | 验证方式 |
|---|---|---|
| 健康检查 | 服务状态、编译器是否可用 | `GET /api/health` 或 `/ping` |
| 知识点列表 | 前端下拉框数据源 | `GET /api/knowledge-points` |
| AI 问答 | 输入 C 语言问题，返回回答；无 Key 降级 | `POST /ask`；Swagger |
| 错题录入 | 题目、我的答案、正确答案、错因、知识点 | `POST /wrong-question`；前端录入页 |
| 错题列表 | 回看全部错题，知识点中文展示 | `GET /wrong-questions`；前端列表页 |
| 自动归类 | 返回 `kp_id`、`qtype`、`confidence`、`evidence` | `POST /api/mistakes`；`scripts/try_classify.py` |
| 人工复核队列 | 低置信度/C18/降级数据待确认 | `GET /api/mistakes/review`；页面 `GET /review` |
| 复核确认 | 人工改正知识点，清复核标记 | `POST /api/mistakes/{id}/confirm` |
| 薄弱点统计 | SQL 聚合错题数量排名，排除 `need_review=1` | `GET /weak-points` 或 `/api/stats` |
| 出题 | 按知识点/难度生成题目，不返回答案 | `POST /generate-exercise` / `POST /api/exercises` |
| 判题 | 单选/填空/编程题判题，返回可解释结果 | `POST /api/exercises/{id}/submit` |
| 编程题沙箱 | gcc 编译运行，超时/资源限制/目录隔离 | 编程题用例；无 gcc 返回 503 |
| 数据强校验 | 选项必须 4 个、答案 A/B/C/D、题型字段匹配 | schema 测试；非法请求 422 |
| 学习统计 | 练习次数、答对次数、正确率、掌握程度 | `stats.html` 读取 `localStorage` |
| 页面演示 | 首页、问答、录错题、错题列表、巩固练习、统计 | 双击 HTML；`python scripts/serve.py`；XSS/404 测试 |
| 评测报告 | 归类准确率、分知识点 P/R/F1、混淆对、难例 | `docs/eval_report.md`；`eval_classify.py` |
| 出题评测 | 成功率、首轮通过率、P95、失败原因 | `scripts/eval_generation.py` |
| 环境隔离 | 密钥通过 `.env` 加载 | 检查 `.env` 未进 Git；启动校验 |
| 数据库持久化 | 重启后数据存活，自动建表幂等 | 重启服务验证；`init_db` 幂等测试 |

核心错误码约定：

- `422`：参数/生成结果不合法，可重试；前端显示“换一题”或提示改参数。
- `404`：题目/错题不存在。
- `502`：模型不可用。
- `503`：服务器缺编译器，只影响编程题。
- `500`：代码 bug 或数据库写失败，详细堆栈只写日志，不泄露密钥与 SQL。

---

## 六、目录结构

```text
project/
├── app/
│   ├── main.py              # FastAPI 入口
│   ├── database.py          # SQLite 连接与建表
│   ├── models.py            # Pydantic 模型
│   ├── llm_client.py        # LLM 调用、JSON 提取、重试
│   ├── schemas.py           # Exercise / ExercisePublic / JudgeResult
│   ├── prompts.py           # 出题提示词
│   ├── generator.py         # 出题 → 解析 → 校验 → 自检 → 重试
│   ├── judge.py             # 三类题型判题
│   ├── sandbox.py           # gcc 编译运行
│   ├── catalog.py           # 加载知识点 JSON
│   ├── store.py             # 内存存储占位，等 SQLite 替换
│   ├── services/
│   │   ├── stats.py         # SQL 聚合统计
│   │   ├── judge.py         # 答案归一化与精确判题
│   │   ├── classifier.py    # 归类主流程 + 降级 + 复核队列
│   │   └── llm_client.py    # 超时/重试/缓存/耗时统计
│   ├── db/
│   │   ├── schema.sql
│   │   └── repository.py
│   └── ui/
│       └── streamlit_app.py
├── frontend/
│   ├── index.html
│   ├── asksanswer.html
│   ├── mistake-add.html
│   ├── mistake-list.html
│   ├── practice.html
│   ├── stats.html
│   └── style.css
├── data/
│   ├── knowledge_points.json
│   ├── mistakes_labeled.jsonl
│   ├── out_of_scope.jsonl
│   └── sample_wrong_questions.json
├── prompts/classify.md
├── scripts/
├── tests/
├── docs/
├── Dockerfile
├── docker-compose.yml
├── requirements.txt
├── .env.example
└── README.md
```

> 实际目录名可能因仓库而异（如 `1-Complete-source-code/`、`2.Dockerfile/`、`3.Sample data and usage/`、`5.Project documents/`、`6.Defense presentation PPT/`），以仓库实际结构为准。

---

## 七、示例数据与演示场景

### 7.1 示例数据

- `data/sample_wrong_questions.json`：至少 12~15 条 C 语言错题，覆盖 6~8 个知识点。
- 高频易错点：`scanf` 漏 `&`、`sizeof` 与 `strlen` 区别、`swap` 值传递、指针未初始化、数组越界、`switch` 漏 `break`、`char *` 字符串不可修改。
- `data/knowledge_points.json`：18 个知识点，包含 `id`、`name`、`description`、`typical_mistakes`、分组。
- `data/mistakes_labeled.jsonl`：60 条标注错题，含 16 条难例；`data/out_of_scope.jsonl`：6 条超纲样本。

### 7.2 答辩演示流程

| 步骤 | 操作 | 预期效果 |
|---|---|---|
| 1 | 打开首页 `index.html` | 展示功能入口 |
| 2 | 进入 AI 问答，输入“指针和数组有什么区别？” | 返回回答，展示即时答疑 |
| 3 | 录入错题：`char s[] = "hello"; printf("%d", strlen(s));` 答案是 5 还是 6？ | 归类到 `kp_08`（字符数组与字符串），保存成功 |
| 4 | 错题列表刷新 | 看到刚录错题，知识点显示中文 |
| 5 | 薄弱点展示 | 展示 `kp_08: 3, kp_12: 2, kp_03: 2`，说明字符串和指针最薄弱 |
| 6 | 选择 `kp_08` 生成练习 | 返回关于 `sizeof` 与 `strlen` 区别的选择题 |
| 7 | 作答并提交 | 显示对错与解析 |
| 8 | 学习统计刷新 | 表格显示练习次数、正确率、掌握程度 |

演示话术要点：

- 强调“错题 → 定位薄弱知识点 → 针对性练习 → 统计反馈”的闭环。
- 知识点页面用中文、传后端用英文代号；18 个知识点不是教材目录，而是 C 语言真实易错点。
- 统计和判分用 SQL 和精确匹配，保证每次演示结果一致；大模型只做“错题文本 → 标签”和“标签 → 受约束选择题”。
- 无 API Key 时问答走规则降级，C 服务不可用时前端用内置题库兜底，主流程仍可完整演示。

---

## 八、已知限制与后续计划

- 内存存储 `store.py` 目前是占位，等 A 的 SQLite 实现替换，接口保持不变。
- 知识点目前有 8 条示例，等 B 的 18 条 JSON 覆盖。
- 题干去重尚未实现，目前只把最近题干塞进提示词。
- 判题沙箱目前是临时目录 + 超时 + POSIX 资源限制，后续迁入 Docker。
- D 前端 6 页面已完成；B 的错题本/复核页可独立运行，后续统一入口。
- 归类评测集目标扩到 120 条，每知识点 ≥5 条，C05/C18 各 ≥10 条。
- `docs/eval.md` 中轮次 1~3 的真实模型准确率、Kappa 等待填。
- `docs/eval-mock.md` 是 mock 数据样例，接真模型后必须重跑替换。
- 练习进度存 `localStorage`，跨设备同步需后端新增进度接口。

---

## 九、快速验收清单

- [ ] `pytest -q` 全绿。
- [ ] B 模块 `python -m unittest discover -s tests` 全绿。
- [ ] `python scripts/check_dataset.py` 通过。
- [ ] `python scripts/serve.py` 能打开错题本和待确认页，完成一次录入 + 一次确认。
- [ ] Swagger `/docs` 可完成“出题 → 判题”链路。
- [ ] 无 API Key 时可用 mock 模型演示 422/503。
- [ ] `.env` 未进 Git，`.env.example` 在。
- [ ] `docs/eval_report.md` 的数字是最后一次脚本跑出来的，不是手写。
- [ ] 容器重启后 SQLite 数据仍在，`init_db` 幂等。
- [ ] 归类复核页能改分类并刷新列表。
- [ ] 前端 6 个页面可打开，录错题 → 列表 → 练习 → 统计闭环可演示。
- [ ] Docker 镜像内加 gcc；无 gcc 时编程题返回 503，不误判。