# -*- coding: utf-8 -*-
"""
LLM 客户端：DeepSeek（OpenAI 兼容）。

设计要点：
- 归类：提示词中注入 18 个知识点 + 少样本，强制只返回 kp_XX
- 出题：提示词约束为概念/语法判断题，输出强约束 JSON
- 问答：提示词把 18 个知识点作为范围边界
- 校验：knowledge_point_id 必须在集合内；JSON 解析失败/字段不合法 → 重试一次
- 配置：Key / BaseURL / Model 统一由 app.config 从项目根 .env 读取，
  缺配置抛 ConfigError，不做重试（重试也没用），由 main.py 转 503
- 兜底：ALLOW_RULE_FALLBACK=true 且没有 Key 时用规则兜底（仅供离线调试）
"""
import json
import re
from pathlib import Path
from typing import Any, Dict, List

from app import config
from app.config import ConfigError
from app.models import ExerciseResponse

DATA_DIR = Path(__file__).parent / "data"
with open(DATA_DIR / "knowledge_points.json", encoding="utf-8") as f:
    KNOWLEDGE_POINTS: List[Dict[str, Any]] = json.load(f)

VALID_IDS = {kp["id"] for kp in KNOWLEDGE_POINTS}

# ---------------------------------------------------------------------------
# LLM 客户端
# ---------------------------------------------------------------------------
_client = None
_client_signature = None


def reset_client() -> None:
    """改完 .env 后可调用，让下一次请求重建客户端。"""
    global _client, _client_signature
    _client = None
    _client_signature = None


def _get_client():
    global _client, _client_signature
    api_key = config.get_llm_api_key()
    if not api_key:
        raise ConfigError(config.missing_key_message())

    base_url = config.get_llm_base_url()
    signature = (api_key, base_url)
    if _client is not None and _client_signature == signature:
        return _client

    try:
        from openai import OpenAI
    except ImportError as exc:  # pragma: no cover
        raise ConfigError(
            "缺少 openai 依赖，请执行：pip install -r requirements.txt"
        ) from exc

    _client = OpenAI(
        api_key=api_key,
        base_url=base_url,
        timeout=config.get_llm_timeout(),
    )
    _client_signature = signature
    return _client


def test_llm() -> str:
    """最小连通性测试：验证 Key / BaseURL / Model 是否真的可用。"""
    reset_client()
    return _call_llm(
        "你是连接测试助手。",
        "只回复两个字母：OK",
        temperature=0.0,
        max_tokens=8,
    )


def _translate_openai_error(e: Exception) -> Exception:
    """把 OpenAI SDK 的异常翻译成人能看懂的提示（按类名判断，避免硬依赖）。"""
    name = type(e).__name__
    model = config.get_llm_model()
    base_url = config.get_llm_base_url()
    if name == "AuthenticationError":
        return ConfigError(
            "大模型认证失败（401）：LLM_API_KEY 无效、已过期或不属于该 BaseURL\n"
            f"  当前 BaseURL：{base_url}\n"
            "  请检查 .env 中的 LLM_API_KEY / LLM_BASE_URL 是否配套"
        )
    if name == "PermissionDeniedError":
        return ConfigError(
            f"大模型拒绝访问（403）：该 Key 没有调用模型 {model} 的权限"
        )
    if name == "NotFoundError":
        return ConfigError(
            "大模型接口或模型不存在（404）\n"
            f"  当前 BaseURL：{base_url}\n"
            f"  当前 Model：{model}\n"
            "  请检查 .env 中的 LLM_BASE_URL（通常以 /v1 结尾）与 LLM_MODEL 拼写"
        )
    return e


def _call_llm(system_prompt: str,
              user_prompt: str,
              temperature: float = 0.2,
              max_tokens: int = 900) -> str:
    client = _get_client()
    try:
        resp = client.chat.completions.create(
            model=config.get_llm_model(),
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            temperature=temperature,
            max_tokens=max_tokens,
        )
    except ConfigError:
        raise
    except Exception as e:
        translated = _translate_openai_error(e)
        if translated is e:
            raise
        raise translated from e
    return (resp.choices[0].message.content or "").strip()


def _extract_json(text: str) -> Dict[str, Any]:
    """兼容 ```json 代码块包裹、前后多余文本等情况。"""
    t = text.strip()
    if t.startswith("```"):
        # 去掉首行 ``` 或 ```json
        parts = t.split("\n", 1)
        t = parts[1] if len(parts) > 1 else ""
        if t.endswith("```"):
            t = t[:-3]
    try:
        return json.loads(t)
    except json.JSONDecodeError:
        m = re.search(r"\{.*\}", t, re.DOTALL)
        if m:
            return json.loads(m.group(0))
        raise


def _kp_list_text() -> str:
    return "\n".join(
        f"{kp['id']} {kp['name']}：{kp['description']}"
        f"（典型错误：{'; '.join(kp.get('typical_mistakes', []))}）"
        for kp in KNOWLEDGE_POINTS
    )


# ---------------------------------------------------------------------------
# 归类
# ---------------------------------------------------------------------------
_SYS_CLASSIFY = (
    "你是一名经验丰富的 C 语言教学助教，只能从候选知识点 id 中选择一个。"
    "必须只输出一个 JSON 对象，形如 {\"knowledge_point_id\": \"kp_XX\"}，"
    "不要输出任何其他内容，不要加代码块标记。"
)


def _build_classify_prompt(question_text: str, error_reason: str) -> str:
    return f"""候选知识点（只能从以下 18 个 id 中选择一个）：
{_kp_list_text()}

少样本示例（仅供理解风格）：
- 输入：scanf("%d", x); 漏了 &
  输出：{{"knowledge_point_id": "kp_03"}}
- 输入：char *p = "hello"; p[0] = 'H'; 编译通过但运行崩溃
  输出：{{"knowledge_point_id": "kp_14"}}
- 输入：int a[5]; int *p = a; *(p+2) 等价于哪个元素
  输出：{{"knowledge_point_id": "kp_13"}}
- 输入：char s[] = "abc"; sizeof(s) 是多少
  输出：{{"knowledge_point_id": "kp_08"}}

请对下面这道错题归类：
题干：{question_text}
错误原因：{error_reason or "（未提供）"}

只输出 JSON："""


def classify_knowledge_point(question_text: str, error_reason: str = "") -> str:
    """返回 kp_XX；两次都失败则抛异常（由接口转 500，避免脏数据入库）。"""
    if config.allow_rule_fallback():
        return _rule_classify(question_text + " " + (error_reason or ""))

    config.ensure_llm_ready()  # 配置缺失 → ConfigError，不重试

    prompt = _build_classify_prompt(question_text, error_reason)
    last_err = None
    for attempt in range(2):
        try:
            text = _call_llm(_SYS_CLASSIFY, prompt, temperature=0.1)
            data = _extract_json(text)
            kp = str(data.get("knowledge_point_id", "")).strip()
            if kp in VALID_IDS:
                return kp
            last_err = f"模型返回的 id 不合法: {kp!r}"
        except ConfigError:
            raise
        except Exception as e:
            last_err = e
        prompt += "\n\n【重试提示】只能输出 JSON，且 id 必须在上面列出的 18 个内。"
    raise RuntimeError(f"自动归类失败（已重试 2 次）：{last_err}")


# ---------------------------------------------------------------------------
# 出题
# ---------------------------------------------------------------------------
_SYS_EXERCISE = (
    "你是 C 语言教学助教，负责出一道高质量单项选择题。"
    "必须严格输出 JSON 对象，字段：question, options, correct_option, explanation。"
    "不要输出任何其他内容，不要加代码块标记。"
)


def _find_kp(kp_id: str) -> Dict[str, Any]:
    for kp in KNOWLEDGE_POINTS:
        if kp["id"] == kp_id:
            return kp
    raise ValueError(f"未知知识点: {kp_id}")


def _build_exercise_prompt(kp: Dict[str, Any], difficulty: str) -> str:
    return f"""知识点：{kp['id']} {kp['name']}
知识点说明：{kp['description']}
典型易错点：{'; '.join(kp.get('typical_mistakes', []))}
难度：{difficulty}

请基于上述知识点出一道单项选择题，输出要求：
1. 严格输出 JSON 对象，字段：
   question (字符串，题干，中文)
   options (长度 4 的字符串数组，每项形如 "A. ...")
   correct_option ("A" / "B" / "C" / "D")
   explanation (字符串，简短中文解析)
2. 题目和选项使用中文，代码片段使用 C 语言语法，不要出现 C++ 或 Java 写法
3. 只出概念理解题和语法判断题；不要出"以下代码输出什么"类题目
4. 不要输出任何 JSON 之外的内容，不要加代码块标记

示例输出格式：
{{"question": "以下关于...的说法，正确的是？", "options": ["A. ...", "B. ...", "C. ...", "D. ..."], "correct_option": "B", "explanation": "..."}}

现在请出题："""


def generate_exercise(kp_id: str, difficulty: str = "medium") -> Dict[str, Any]:
    """返回已通过 ExerciseResponse 校验的 dict；两次失败抛异常。"""
    kp = _find_kp(kp_id)

    if config.allow_rule_fallback():
        return _fallback_exercise(kp, difficulty)

    config.ensure_llm_ready()

    prompt = _build_exercise_prompt(kp, difficulty)
    last_err = None
    for attempt in range(2):
        try:
            text = _call_llm(_SYS_EXERCISE, prompt, temperature=0.8)
            data = _extract_json(text)
            data["difficulty"] = difficulty
            validated = ExerciseResponse(**data)
            return validated.model_dump()
        except ConfigError:
            raise
        except Exception as e:
            last_err = e
        prompt += "\n\n【重试提示】上次输出不是合法 JSON 或字段不合规，请严格按格式返回。"
    raise RuntimeError(f"出题失败（已重试 2 次）：{last_err}")


# ---------------------------------------------------------------------------
# 问答
# ---------------------------------------------------------------------------
def answer_question(question: str) -> str:
    if config.allow_rule_fallback():
        return _fallback_ask(question)

    config.ensure_llm_ready()

    sys_prompt = (
        "你是 C 语言助教，只能回答 C 语言相关问题。"
        "如果问题与 C 语言无关，礼貌拒绝并提示只回答 C 语言内容。"
    )
    user_prompt = f"""可回答的知识点范围：
{_kp_list_text()}

请用简洁中文回答，200 字以内。

问题：{question}
"""
    return _call_llm(sys_prompt, user_prompt, temperature=0.3, max_tokens=500)


# ---------------------------------------------------------------------------
# 规则兜底（仅供离线调试，默认关闭）
# ---------------------------------------------------------------------------
_RULES = [
    ("scanf", "kp_03"), ("printf", "kp_03"),
    ("sizeof", "kp_08"), ("strlen", "kp_08"),
    ("swap", "kp_10"),
    ("malloc", "kp_16"), ("free", "kp_16"),
    ("switch", "kp_04"), ("break", "kp_04"),
    ("指针", "kp_12"), ("*p", "kp_12"),
    ("->", "kp_15"), ("struct", "kp_15"),
    ("a[", "kp_06"), ("数组", "kp_06"),
    ("fopen", "kp_17"), ("#define", "kp_18"),
]


def _rule_classify(text: str) -> str:
    for kw, kp in _RULES:
        if kw in text:
            return kp
    return "kp_01"


def _fallback_exercise(kp: Dict[str, Any], difficulty: str) -> Dict[str, Any]:
    return {
        "question": f"关于「{kp['name']}」，下列说法正确的是？",
        "options": [
            "A. 该知识点与 C 语言无关",
            "B. 该知识点属于 C 语言基础语法的一部分",
            "C. 该知识点只能在 C++ 中使用",
            "D. 该知识点不考试可以跳过",
        ],
        "correct_option": "B",
        "explanation": f"本题为 {kp['id']} 的占位示例（离线兜底模式）。",
        "difficulty": difficulty,
    }


def _fallback_ask(question: str) -> str:
    return (
        "【离线兜底回复】\n\n"
        "sizeof 是运算符，在编译期计算对象字节数（字符串含 '\\0'）；"
        "strlen 是函数，运行期从首地址数到 '\\0'（不含 '\\0'）。"
    )