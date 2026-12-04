# 第 3 部分设计说明：出题与判题约束

> 作者：第 3 部分负责人　｜　范围：`app/schemas.py`、`app/prompts.py`、`app/generator.py`、`app/judge.py`、`app/sandbox.py`

## 1. 这一部分要解决什么

通用大模型当助教，问题不在"答不出"，而在**答案不可控**：题目结构随机、答案和选项对不上、编程题的测试用例是编的。第 3 部分负责把"出题"变成一条**有约束、可校验、可解释**的流水线：

```
薄弱知识点（B） + 难度 + 最近错题
        │
        ▼
   提示词（约束）──► 大模型 ──► JSON
        │                         │
        │                    ┌────┴────┐
        │                    │ 结构校验 │ Pydantic
        │                    │ 自检     │ 参考答案跑用例
        │                    └────┬────┘
        │                  不合规 │ 合规
        │                 重试≤2次▼      ▼
        └──────────────► 422      入库 → 返回前端（不含答案）
```

## 2. 数据结构

### 2.1 内部题目 `Exercise`

| 字段 | 约束 | 说明 |
|---|---|---|
| `knowledge_point_id` | 必须存在于 B 的知识点表 | 统计与错题归类的唯一键 |
| `type` | `single_choice / fill_blank / code` | 三类题型 |
| `difficulty` | 1~5 整数 | 1 概念、3 读代码、5 综合 |
| `stem` | 5~800 字 | 题干 |
| `options` | 2~4 个，key 唯一，A~D | 仅单选题 |
| `answer` | 非空 | 选择题填字母；填空题 `i++\|++i`；编程题是参考程序 |
| `test_cases` | 1~5 个 | 仅编程题，**不返回前端** |
| `explanation` | 5~1500 字 | 判题后才返回 |

跨字段规则写在 `model_validator`：单选题答案必须在选项里、编程题必须有测试用例、题型与字段不能错配。

### 2.2 对外题目 `ExercisePublic`

只有 `exercise_id / knowledge_point_id / type / difficulty / stem / code_snippet / options`。
**没有 answer、test_cases、explanation**——防止前端被抓包直接看答案。

### 2.3 判题结果 `JudgeResult`

```json
{
  "exercise_id": "…",
  "knowledge_point_id": "loop",
  "is_correct": false,
  "score": 0.67,
  "error_type": "wrong_output",
  "message": "通过 2/3 个用例，第 3 个输出不一致",
  "cases": [{"index": 3, "passed": false, "expected": "15", "actual": "14"}],
  "explanation": "…",
  "correct_answer": "…"
}
```

`error_type` 枚举：`none / wrong_answer / compile_error / runtime_error / timeout / wrong_output`。
这个字段同时被 B（错题归类）和 A（统计）使用。

## 3. 两层 422

| 层 | 触发条件 | 返回 | 谁来处理 |
|---|---|---|---|
| 第一层 | 请求参数非法（难度越界、缺字段、知识点不存在） | 422 + 字段错误 | 前端提示用户改参数 |
| 第二层 | 模型输出不合法（重试 2 次仍不合格） | 422 + `code=EXERCISE_SCHEMA_INVALID` | 前端显示"换一题"，不写库 |

区分原则：**422 表示"这次输入/输出不可用，可以重试"；500 表示代码有 bug；502 表示上游模型挂了。**
不要用 `response_model=Exercise` 让 FastAPI 自动校验响应，否则校验失败会变成 500。

## 4. 提示词的四类约束

1. **角色约束**：只出题、不聊天、只输出 JSON。
2. **学科约束**：只考指定知识点；C 代码必须 C99 可编译；禁止 `gets`、越界、未定义行为。
3. **题型约束**：单选题 4 选项且只有一个正确；错误选项要对应常见错误；编程题 I/O 只允许整数/字符/字符串（避免浮点比较）。
4. **元数据约束**：`knowledge_point_id`、`difficulty`、`type` 必须与请求一致（不一致直接判失败，防止"跑题"）。

重试时把上一次的校验错误原样回喂（`build_retry_message`），比无脑重试有效得多。

## 5. 判题规则

| 题型 | 规则 | 特殊处理 |
|---|---|---|
| 单选 | 答案字母比较，忽略大小写 | 模型写成 "A." 时在生成阶段修复 |
| 填空 | 归一化后比较：去空白、忽略大小写、去中文标点 | `answer` 用 `\|` 分隔多个可接受答案 |
| 编程 | 逐用例运行，比对 stdout | 行尾空格、`\r\n`、末尾空行都忽略；按用例通过率给分 |

编程题的 `error_type` 判定顺序：编译错误 → 超时 → 运行时错误 → 输出不一致。

### 自检（题目自洽性）

编程题生成后，先拿题目自带的 `answer`（参考答案）在沙箱里跑一遍 `test_cases`。跑不通说明模型编造了用例或答案，直接判为"生成失败"并重试。这一条能挡掉大部分"题目本身是错的"情况。

### 沙箱边界

- 现在：临时目录 + 编译/运行超时 + POSIX 资源限制（CPU、内存）。
- 上线：放进 E 的 Docker（无网络、非 root、只读挂载、跑完即毁）。
- 找不到编译器时返回 **503**，不能把环境问题算成学生答错。

## 6. 接口契约

### 出题

```http
POST /api/exercises
{"knowledge_point_id": "loop", "difficulty": 2, "type": "single_choice",
 "weak_points": ["循环边界差一"], "recent_stems": ["…"]}
```

200 → `ExercisePublic`；422 → `{"detail": {"code": "EXERCISE_SCHEMA_INVALID", "attempts": 3, "errors": [...]}}`。

### 判题

```http
POST /api/exercises/{exercise_id}/submit
{"answer": "A"}          # 选择题/填空题
{"code": "int main(){}"} # 编程题
```

200 → `JudgeResult`；404 题目不存在；422 缺少作答字段；503 服务器无编译器。

## 7. 测试矩阵

| 类别 | 用例 | 期望 |
|---|---|---|
| schema | 缺 stem / 难度 0 或 6 / 只有 1 个选项 / answer=E / key 重复 / 编程题无用例 | ValidationError |
| 生成 | 首次合法 | attempts=1 |
| 生成 | 首次 answer=E，第二次合法 | attempts=2，成功 |
| 生成 | 模型输出被 ```json 包裹 | 自动剥离后成功 |
| 生成 | 始终不合法 | GenerationError，attempts=3 |
| 生成 | 要求单选却返回编程题 | GenerationError |
| 生成 | 知识点不存在 | 立即失败，不调模型 |
| 判题 | 单选 A / B | 对 / wrong_answer |
| 判题 | 填空 " I++ "、"++i"、"i--" | 对、对、错 |
| 判题 | 代码：正确 / 输出错 / 编译错 / 除零 / 死循环 | none / wrong_output / compile_error / runtime_error / timeout |
| 接口 | 出题响应不含 answer、test_cases、explanation | 断言通过 |
| 接口 | 未知知识点、生成失败、参数越界 | 均 422 |
| 接口 | 重复作答统计 | accuracy 正确 |

## 8. 已知限制

- 内存存储（`store.py`）只是占位，等 A 的 SQLite 替换；接口不变。
- 知识点目前是 8 条示例，等 B 的 18 条 JSON 覆盖。
- 代码判题的精度依赖测试用例质量；浮点题已在提示词里禁止。
- 没有做题目去重（只把最近题干塞进提示词），后续可用题干指纹查重。
