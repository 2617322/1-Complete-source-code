# AI-Study · C 语言学习辅导 AI 助教

面向《C 语言程序设计》的**闭环式学习助教**：讲懂知识点 → 记下错题 → 针对薄弱点再练 → 看到进度。
不做"什么都能问"的通用助手，只服务一门课。

> 当前仓库进度：**第 3 部分（出题与判题约束）已完成可运行骨架**，其余部分按下列接口接入。

## 目录结构

```
AI-Study/
├─ app/
│  ├─ main.py          FastAPI 入口
│  ├─ router.py        4 个接口：health / 知识点 / 出题 / 判题
│  ├─ schemas.py       Exercise（内部）、ExercisePublic（对外）、JudgeResult
│  ├─ prompts.py       出题提示词（system + user + 重试消息）
│  ├─ generator.py     调模型 → 解析 → 校验 → 自检 → 重试
│  ├─ judge.py         三类题型判题 + 参考答案自检
│  ├─ sandbox.py       gcc 编译运行（超时 / 资源限制 / 目录隔离）
│  ├─ catalog.py       加载 B 的知识点 JSON
│  ├─ llm.py           OpenAI 兼容接口调用（httpx，无 SDK 依赖）
│  ├─ store.py         内存存储（等 A 换成 SQLite，接口不变）
│  └─ config.py        .env / 环境变量
├─ data/knowledge_points.json   示例 8 条（等 B 换成 18 条）
├─ tests/              40 条用例：schema / 判题 / 生成 / 接口
├─ scripts/demo_cli.py 不开前端也能出题+判题
├─ scripts/mock_llm_server.py  假模型，无 Key 联调
├─ scripts/eval_generation.py  批量评测：成功率 / 延迟 / 失败原因
├─ scripts/make_part3_slides.py  生成 3 页答辩 PPT
├─ docs/part3-design.md  第 3 部分设计说明（可直接用于答辩）
├─ docs/part3-3页.pptx   答辩用 3 页（出题 / 判题 / 数据）
└─ docs/eval-mock.md     评测报告样例（mock 数据）
```

## 快速开始

```bash
# 1. 创建虚拟环境
python -m venv .venv
# Windows
.venv\Scripts\activate
# macOS / Linux
source .venv/bin/activate

# 2. 安装依赖
pip install -r requirements.txt

# 3. 配置模型（任意 OpenAI 兼容服务）
copy .env.example .env      # macOS/Linux: cp .env.example .env
# 编辑 .env，填入 LLM_BASE_URL / LLM_API_KEY / LLM_MODEL

# 4. 启动
uvicorn app.main:app --reload
```

打开 <http://127.0.0.1:8000/docs> 可以直接在 Swagger 里点按钮测试。

### 判题需要 C 编译器

- Linux / Docker：`apt install gcc`（E 的镜像里加一行即可）
- Windows：`winget install BrechtSanders.WinLibs.POSIX.UCRT`
- 找不到编译器时，`/api/health` 会返回 `compiler: false`，编程题判题返回 **503**（不会误判学生）。

## 跑测试

```bash
pytest -q
```

- 不需要 API Key，也不需要联网：模型调用全部用 monkeypatch 假造。
- 没有 gcc 时，编程题相关的用例会自动 skip（会显示 skip 原因）。

## 评测（换模型 / 改提示词后必做）

```bash
# 接真模型
python scripts/eval_generation.py --n 30 --out docs/eval-real.md

# 或者先指向假模型，验证脚本本身
python scripts/mock_llm_server.py --port 8130
set LLM_BASE_URL=http://127.0.0.1:8130/v1 & set LLM_API_KEY=mock
python scripts/eval_generation.py --n 20 --types single_choice,code
```

输出一份 Markdown 报告：总成功率、首轮通过率、平均尝试次数、P95 延迟、失败原因 Top5 与逐条明细。
样例见 `docs/eval-mock.md`（mock 数据，接真模型后重跑替换）。

## 试试看

### 没有 API Key 也能跑（推荐先用这个验证链路）

```bash
# 终端 1：启动假模型（OpenAI 兼容）
python scripts/mock_llm_server.py --port 8130

# 终端 2：把请求指向它
set LLM_BASE_URL=http://127.0.0.1:8130/v1   # macOS/Linux: export ...
set LLM_API_KEY=mock
set LLM_MODEL=mock

python scripts/demo_cli.py --kp loop --difficulty 2 --answer A
python scripts/demo_cli.py --kp loop --difficulty 3 --type code --code @my_solution.c
```

假模型会按题型返回固定题目，用来验证"出题 → 判题 → 422/503"整条链路；接真模型时只改 `.env` 三行。

### 接真模型

```bash
# 命令行：出一道题
python scripts/demo_cli.py --kp loop --difficulty 2

# 加上答案，顺便判题
python scripts/demo_cli.py --kp loop --difficulty 2 --answer A

# 编程题（代码放文件里）
python scripts/demo_cli.py --kp loop --difficulty 3 --type code --code @my_solution.c
```

```bash
# HTTP 方式
curl -X POST http://127.0.0.1:8000/api/exercises \
  -H "Content-Type: application/json" \
  -d "{\"knowledge_point_id\":\"loop\",\"difficulty\":2}"
```

## 接口一览

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/health` | 服务状态、编译器是否可用 |
| GET | `/api/knowledge-points` | 知识点列表（前端下拉框） |
| POST | `/api/exercises` | 生成一道题（**不返回答案**） |
| POST | `/api/exercises/{id}/submit` | 判题（返回解析与正确答案） |
| GET | `/api/stats` | 临时统计（等 A 的 SQLite 版替换） |

错误码：`422` 参数/生成结果不合法（可重试）；`404` 题目不存在；`502` 模型不可用；`503` 服务器缺编译器。

## 和队友怎么对接

| 队友 | 需要你提供 | 你需要对方提供 |
|---|---|---|
| A 后端/数据库 | `Exercise` / `JudgeResult` 字段；`store.py` 的 4 个函数签名 | 把 `store.py` 换成 SQLite 实现（接口不变），统计接口 |
| B 知识点/错题 | 判题结果里的 `knowledge_point_id` + `error_type` + `cases` 作为归类输入 | `data/knowledge_points.json`（18 条，字段见 `app/catalog.py` 顶部注释） |
| C 你 | — | — |
| D 前端/演示 | `/docs` 里的接口契约；422/503 的展示文案 | 三个演示场景的页面流程 |
| E 工程化 | `requirements.txt`、`pytest`、`docs/part3-design.md` | Docker 镜像里加 `gcc`；README 合并；CI 跑 `pytest` |

## 设计要点（答辩可讲）

1. **两层 422**：请求参数错误由 FastAPI 自动拦；模型输出不合规由 `generator` 拦，重试 2 次仍失败才返回 422，坏数据永远进不了库。
2. **自检门禁**：编程题生成后先用参考答案跑一遍测试用例，跑不通说明题目自相矛盾，直接重试——防止"模型编题"。
3. **答案不出服务端**：`ExercisePublic` 与 `Exercise` 分离，前端拿不到 `answer` / `test_cases`。
4. **判题可解释**：每个用例返回期望值、实际值、错误类型，直接喂给错题归类与统计。

## 常见问题

- **`422 EXERCISE_SCHEMA_INVALID` 一直出现？** 换一个更强的模型，或把 `GEN_MAX_RETRIES` 调大；错误详情在响应的 `detail.errors` 里。
- **`502 LLM_UNAVAILABLE`？** 检查 `.env` 的 base_url 是否带 `/v1`、key 是否有效、网络是否可达。
- **`503 COMPILER_UNAVAILABLE`？** 没装 gcc，见上文；只影响编程题，选择题/填空题照常。
- **判题和本地运行结果不一致？** 检查换行符（Windows `\r\n`）和行尾空格，判题已做归一化，但输出中间的空白差异仍会判错。

## 后续计划

- [ ] 接 B 的 18 个知识点（替换 `data/knowledge_points.json`）
- [ ] 接 A 的 SQLite（替换 `app/store.py`）
- [ ] 题干去重（相似度或指纹）
- [ ] 判题迁入 Docker（无网络、非 root）
- [ ] 前端三个演示场景（D）
