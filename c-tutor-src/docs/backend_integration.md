# 后端接入说明（给 C）

> 归类模块已经能独立运行，C 只需要做三件事：在启动时创建单例、挂两个路由、把复核队列接到前端。

---

## 一、模块边界

| 归属 | 内容 |
|---|---|
| B 负责（已完成） | `app/services/classifier.py`、`app/services/llm_client.py`、`app/prompts.py`、`app/schemas.py`、`app/db/repository.py`、`prompts/classify.md` |
| C 负责（待做） | FastAPI 启动装配、路由、模板页面、复核队列交互、与出题模块对接 |

**不要改这几个文件的内部逻辑**，改提示词只改 `prompts/classify.md`。要加字段就改 `schemas.ClassifyResult` 和 `db/schema.sql`，并同步 `mistakes_labeled.jsonl` 的评测脚本。

---

## 二、启动装配

```python
# app/main.py
from contextlib import asynccontextmanager
from fastapi import FastAPI

from app.core.config import Settings
from app.db.repository import Repository
from app.services.classifier import Classifier, load_knowledge_points

@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = Settings.load()              # 缺密钥在这里就报错，不要等第一次请求
    repo = Repository(settings.db_path)
    repo.sync_knowledge_points(load_knowledge_points())   # 幂等，每次启动同步
    app.state.classifier = Classifier(settings=settings, repo=repo)
    yield

app = FastAPI(title="C 语言 AI 助教", lifespan=lifespan)
```

要点：
- **单例**：Classifier 里有连接池和提示词缓存，每个请求 new 一个会拖慢；
- **启动校验**：`Settings.load()` 在缺 `LLM_API_KEY` 时直接抛错退出，评审一眼看出配置问题的位置；
- **幂等同步**：`sync_knowledge_points` 可以反复执行，容器重启不会重复插入。

---

## 三、两个路由

```python
# app/api/mistakes.py
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

router = APIRouter(prefix="/api/mistakes", tags=["mistakes"])

class MistakeIn(BaseModel):
    stem: str
    answer: str | None = None
    user_id: str = "demo"

class ConfirmIn(BaseModel):
    kp_id: str

@router.post("")
def create_mistake(payload: MistakeIn, request: Request):
    """录入错题 -> 自动归类。out_of_scope 用 422 返回，前端提示换题。"""
    classifier = request.app.state.classifier
    try:
        result = classifier.classify(payload.stem, payload.answer, user_id=payload.user_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if result.out_of_scope:
        raise HTTPException(status_code=422, detail="这看起来不是 C 语言的题目")
    return result.to_dict()

@router.get("/review")
def review_queue(request: Request, user_id: str = "demo"):
    """待人工确认的分类：置信度 < 0.6、落到 C18、或模型降级。"""
    return request.app.state.classifier.review_queue(user_id)

@router.post("/{mistake_id}/confirm")
def confirm(mistake_id: int, payload: ConfirmIn, request: Request):
    """人工改正知识点，同时清掉复核标记，让这条数据重新进入掌握度统计。"""
    try:
        ok = request.app.state.classifier.confirm(mistake_id, payload.kp_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if not ok:
        raise HTTPException(status_code=404, detail="错题不存在")
    return {"ok": True}
```

---

## 四、数据表字段（`app/db/schema.sql`）

| 字段 | 含义 | 谁写 |
|---|---|---|
| `kp_id` | 归类结果，18 个 id 之一 | 模型 / 人工复核 |
| `qtype` | 题型，供出题模块挑同题型变体 | 模型 |
| `reason_tag` | 错因，供薄弱点画像 | 模型 |
| `confidence` | 0~1，低于阈值进复核 | 模型 |
| `evidence` | 模型给的一句话依据，答辩时能当场展示"它为什么这么判" | 模型 |
| `need_review` | 1 表示待人工确认，**不计入掌握度统计** | 服务层自动置位 |
| `degraded` | 1 表示模型不可用、走的规则兜底 | 服务层自动置位 |
| `source` | llm / rule / manual | 服务层 |

---

## 五、复核队列的交互设计（前端）

1. 列表页每条错题后面，如果 `need_review=1` 就显示一个黄色角标「待确认」；
2. 点开是一个下拉框，选项就是 18 个知识点（`id + name`），默认选中当前预测值；
3. 选完点「确认」，调 `POST /api/mistakes/{id}/confirm`；
4. 确认后 `need_review` 变 0，这条才进入 `weakness_counts` 的统计。

**为什么值得做**：低置信度的分类如果直接算进掌握度，"学生明明会循环却被判成薄弱点"，整套推荐就不可信了。这一步是"数据可信"的开关。

---

## 六、给"针对性练习"的接口（功能③直接用）

```python
counts = repo.weakness_counts(user_id)
# [{'kp_id': 'C11', 'n': 5}, {'kp_id': 'C05', 'n': 4}, ...]
```

- 已经排除了 `need_review=1` 的脏数据；
- 按错题数降序，直接作为出题模块的候选池；
- 出题还要乘上"掌握度"，掌握度由 `attempts` 表算（那块归 A/B 分工里的另一块），错题数只是先验权重。

---

## 七、降级与错误约定（答辩会被问）

| 情况 | 系统行为 | 前端表现 |
|---|---|---|
| 模型超时 / 401 / 5xx | 重试 3 次后走关键词兜底 | 正常返回，但带 `degraded=true`，提示「本次为离线判定，请确认」 |
| 模型连续 3 次返回非法 JSON / 非法 kp_id | 同上，且 `need_review=true` | 黄色角标 |
| 题目不属于 C 语言 | 不入库，返回 422 | 提示「这看起来不是 C 语言的题目」 |
| 题干少于 4 字 | 400 | 输入框下方提示 |
| 数据库写失败 | 抛异常，不吞 | 500 + 日志带 request_id |

**原则：分类失败不能让录入失败。** 学生录一道题，最差也要存进去、标上待复核，而不是弹一个"服务异常"。

---

## 八、C 的验收清单

- [ ] `python -m unittest discover -s tests` 全绿（12 个用例）
- [ ] `python scripts/try_classify.py "for 循环多跑一次" --save` 能落库
- [ ] `python scripts/try_classify.py --review` 能看到待复核条目
- [ ] 容器里 `data/` 已挂载，重启后数据还在
- [ ] 前端复核页能改分类并刷新列表
