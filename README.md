# C语言错题AI助教 —— 后端与数据库模块设计文档 (A部分)

## 一、 模块定位
后端与数据库模块（A部分）是整个系统的核心枢纽，负责为前端界面提供稳定、高效的数据交互支持。本模块主要采用 FastAPI 与 SQLite 构建，核心目标包括：
1. 提供标准化的 RESTful API 接口。
2. 实现错题数据的持久化与确定性查询。
3. 构建严格的数据校验层，拦截非法输入与大模型异常输出，保障系统数据一致性。

## 二、 核心代码架构
本模块涉及的目录与核心代码文件如下：

| 文件路径                | 核心作用                                         |
| :---------------------- | :----------------------------------------------- |
| `app/main.py`           | API 路由定义，业务逻辑编排，全局异常处理。       |
| `app/database.py`       | SQLite 数据库连接管理、上下文控制与自动建表。    |
| `app/models.py`         | 基于 Pydantic 的请求/响应模型定义与数据强校验。  |
| `app/services/stats.py` | 薄弱点统计的 SQL 聚合查询实现。                  |
| `app/services/judge.py` | 答案字符串归一化与精确匹配判题。                 |
| `app/llm_client.py`     | 大模型 API 调用的底层封装、JSON 提取与重试机制。 |
| `seed_data.py`          | 示例数据的初始化导入脚本。                       |

## 三、 关键技术实现方案

### 1. 确定性统计机制 (`stats.py`)
*   **设计目标**：规避大模型生成统计结果的不稳定性，确保答辩演示或日常使用的数据一致。
*   **实现方案**：不依赖任何 AI 模型，直接利用 SQLite 的聚合函数执行原生 SQL 语句（`SELECT knowledge_point_id, COUNT(*) ... GROUP BY knowledge_point_id`）。以错题数量作为薄弱度的代理指标，确保每次查询结果 100% 可复现。

### 2. 确定性判题逻辑 (`judge.py`)
*   **设计目标**：提供零延迟、绝对准确的客观题判分功能。
*   **实现方案**：采用纯逻辑判断。通过 `_to_letter` 函数将不同格式的答案（如 "A", "A. ...", 完整选项文本）统一归一化为 A/B/C/D 单字母，随后进行字符串精确匹配（`==`），彻底杜绝大模型判分的幻觉问题。

### 3. 数据一致性保障：Pydantic 强校验 (`models.py`)
*   **设计目标**：防止大模型返回不符合规范的 JSON 结构（如选项不足 4 个、答案格式错误）导致前端崩溃。
*   **实现方案**：定义 `ExerciseResponse` 模型。在 `/generate-exercise` 接口出口处进行强校验：
    *   校验 `options` 数组长度必须严格等于 4。
    *   通过自定义 Validator 校验 `correct_option` 是否属于合法集合（A/B/C/D）。
    *   若校验失败，接口直接返回 `422 Unprocessable Entity`，阻断脏数据传递给前端。

### 4. 大模型调用的高可用设计 (`llm_client.py`)
*   **设计目标**：解决大模型输出格式不稳定（如包含 Markdown 标记、乱答知识点 ID）的问题。
*   **实现方案**：
    *   **正则提取**：实现 `_extract_json` 函数，兼容处理被代码块包裹的 JSON 文本。
    *   **强制重试**：若解析失败或返回的 `knowledge_point_id` 不在系统设定的 18 个合法 ID 内，自动追加提示词触发重试（最多 2 次）。
    *   **异常阻断**：若两次重试均失败，返回 500 状态码，拒绝脏数据入库，确保数据库的纯净度。

## 四、 对外 API 接口清单

系统基于 FastAPI 自动生成 Swagger 文档（`/docs`），对外提供以下核心接口：

1.  `GET /ping`：服务健康检查。
2.  `POST /wrong-question`：接收错题数据，触发归类逻辑并持久化至数据库。
3.  `GET /weak-points`：基于 SQL 聚合返回各知识点错题数量排名。
4.  `POST /generate-exercise`：接收知识点参数，生成并校验题目结构后返回给前端。
5.  `POST /ask`：处理知识问答请求。

## 五、 质量验证与测试清单
为确保后端模块的健壮性，已完成以下测试验证：
1.  **环境隔离测试**：通过 `.env` 与 `python-dotenv` 加载 API 密钥，验证无硬编码泄露风险。
2.  **异常拦截测试**：构造非法字段的请求体，验证接口能否正确触发 422 错误码。
3.  **主链路闭环测试**：完成“录入错题 → 统计数量验证 → 生成题目 → 判题”的全链路联调，确认各接口数据流转无误。
4.  **数据库持久化测试**：验证 SQLite 数据在服务重启后的存活情况，确保自动建表逻辑（`init_db`）的幂等性。

## 六、遇到的问题与解决方式

### 1. SQLite 并发写入报 `database is locked`

**场景**：多个请求同时写入错题数据时，接口偶发 500 或响应变慢。

**解决方式**：

- 使用短连接，写完立即提交并释放连接，避免长事务。
- 连接时设置 `timeout`（如 5 秒），并启用 WAL 模式：`PRAGMA journal_mode=WAL;`。
- 写操作集中、快速提交；读多写少场景下 WAL 可显著降低锁冲突。

### 2. 大模型返回带 Markdown 代码块的 JSON，解析失败

**场景**：模型返回 `json ...` 包裹的内容，直接 `json.loads` 抛异常，接口 500。

**解决方式**：

- 保留 `_extract_json` 正则提取，兼容代码块标记与首尾空白。
- 解析失败时追加提示词触发重试（最多 2 次）；仍失败返回 500，不写入脏数据。
- 为 LLM 请求设置超时，避免重试叠加导致前端长时间等待。

### 3. 模型返回非法知识点 ID 或选项不足 4 个

**场景**：模型编造不存在的 `knowledge_point_id`，或 `options` 少于 4 个，导致前端崩溃。

**解决方式**：

- 将 18 个合法知识点 ID 集中为常量集合，返回后立即校验，非法则重试。
- 在 `/generate-exercise` 出口用 `ExerciseResponse` 强校验：`options` 长度必须为 4，`correct_option` 必须属于 A/B/C/D。
- 校验失败返回 422，阻断脏数据传给前端，也不入库。

### 4. 判题时答案格式不统一导致误判

**场景**：用户提交 `a`、`A.` 或完整选项文本，与标准答案 `A` 精确比较失败。

**解决方式**：

- 判题前统一 `strip()` 并转大写。
- `_to_letter` 继续兼容单字母、带标点字母、完整选项文本三种格式，归一化为 A/B/C/D 后再 `==` 比较。
- 对多选、填空等不支持题型明确返回提示，避免误判。

### 5. 换目录启动后数据库“变空”或种子数据重复

**场景**：在项目根目录运行正常，换目录启动后生成新的空库；或多次执行 `seed_data.py` 导致示例数据重复。

**解决方式**：

- 数据库路径基于项目根目录或 `.env` 中的绝对路径配置，不用裸相对路径；启动日志打印实际 DB 路径。
- 建表使用 `CREATE TABLE IF NOT EXISTS`，保证 `init_db` 幂等。
- 种子脚本按唯一键先查后插，或使用 `INSERT OR IGNORE`，保证可重复执行。

### 6. API 密钥未加载或跨域请求失败

**场景**：启动后 `/generate-exercise` 返回 401/500；前端本地调试报 CORS 错误。

**解决方式**：

- 通过 `.env` + `python-dotenv` 加载密钥，启动时检查关键环境变量是否存在；密钥不硬编码、不入库、不返回前端。
- 在 FastAPI 中配置 `CORSMiddleware`，开发环境允许前端地址，生产环境收敛白名单。
- 对外统一错误结构，详细堆栈只写日志，避免泄露密钥与 SQL。

# C 语言学习辅导 AI 助教 · 第 3 部分（出题与判题约束）

面向《C 语言程序设计》的**闭环式学习助教**：讲懂知识点 → 记下错题 → 针对薄弱点再练 → 看到进度。
不做“什么都能问”的通用助手，只服务一门课。

> 本仓库是小组项目仓库。第 3 部分的代码位于仓库根目录（`app/ tests/ scripts/ data/`），
> 设计说明在 `5,Project documents/`。
> 其余部分（A 后端/数据库、B 知识点、D 前端、E 工程化）按下列接口接入。

## 目录结构

```
（仓库根目录，第 3 部分相关）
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
├─ scripts/            命令行演示、假模型、批量评测
├─ docs/eval-mock.md   评测报告样例（mock 数据）
└─ 5,Project documents/第3部分-出题与判题-设计说明.md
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
| E 工程化 | `requirements.txt`、`pytest`、`5,Project documents/第3部分-出题与判题-设计说明.md` | Docker 镜像里加 `gcc`；README 合并；CI 跑 `pytest` |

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
