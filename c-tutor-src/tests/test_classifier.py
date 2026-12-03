# -*- coding: utf-8 -*-
"""归类服务的单元测试：不联网、不需要密钥，靠注入假模型跑完所有分支。

    python -m unittest discover -s tests -v
"""
from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.core.config import Settings                    # noqa: E402
from app.db.repository import Repository               # noqa: E402
from app.services.classifier import Classifier         # noqa: E402
from app.services.llm_client import LLMError           # noqa: E402


class FakeLLM:
    """按脚本返回预设内容；脚本用尽后重复最后一个。"""

    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = 0
        self.last_latency_ms = 0
        self.last_cached = False

    def call(self, system, prompt, temperature=0.0):
        self.calls += 1
        value = self.responses[min(self.calls - 1, len(self.responses) - 1)]
        if isinstance(value, Exception):
            raise value
        return value


def make_payload(**kwargs):
    base = {"kp_id": "C05", "qtype": "output_prediction", "difficulty": 2,
            "reason_tag": "逻辑错", "confidence": 0.88,
            "evidence": "边界条件多跑一次", "out_of_scope": False}
    base.update(kwargs)
    return json.dumps(base, ensure_ascii=False)


class ClassifierTest(unittest.TestCase):
    def setUp(self):
        # 直接放在 data/ 下：不碰系统临时目录（部分环境对它有额外限制）
        self.db_path = ROOT / "data" / "test_classifier.db"
        for suffix in ("", "-wal", "-shm"):
            Path(str(self.db_path) + suffix).unlink(missing_ok=True)
        self.settings = Settings.load(require_key=False)
        object.__setattr__(self.settings, "db_path", self.db_path)
        self.repo = Repository(self.db_path)

    def tearDown(self):
        self.repo.close()
        for suffix in ("", "-wal", "-shm"):
            Path(str(self.db_path) + suffix).unlink(missing_ok=True)

    def build(self, responses):
        self.fake = FakeLLM(responses)
        return Classifier(settings=self.settings, repo=self.repo, llm=self.fake)

    def test_normal_case(self):
        result = self.build([make_payload()]).classify("for(i=0;i<=n;i++) 越界")
        self.assertEqual(result.kp_id, "C05")
        self.assertFalse(result.need_review)
        self.assertIsNotNone(result.mistake_id)
        self.assertEqual(len(self.repo.list_mistakes("demo")), 1)

    def test_retry_after_invalid_kp(self):
        """模型编了个不存在的知识点 -> 带上错误原因重试，第二次成功。"""
        classifier = self.build([make_payload(kp_id="C99"), make_payload(kp_id="C08")])
        result = classifier.classify("int a[5] 越界了")
        self.assertEqual(result.kp_id, "C08")
        self.assertEqual(result.attempts, 2)
        self.assertEqual(self.fake.calls, 2)

    def test_all_invalid_goes_to_fallback(self):
        """三次都不合法 -> 兜底 + 强制复核，不能把脏数据当正确答案。"""
        classifier = self.build([make_payload(kp_id="C99")] * 3)
        result = classifier.classify("指针到处乱指，程序随机崩溃")
        self.assertTrue(result.degraded)
        self.assertTrue(result.need_review)
        self.assertIn(result.kp_id, {"C11", "C18"})
        self.assertLessEqual(result.confidence, 0.5)

    def test_llm_error_is_degraded_not_crash(self):
        classifier = self.build([LLMError("network down")] * 3)
        result = classifier.classify("malloc 之后没有 free")
        self.assertTrue(result.degraded)
        self.assertTrue(result.need_review)

    def test_low_confidence_enters_review(self):
        result = self.build([make_payload(confidence=0.42)]).classify("这题为什么输出不对")
        self.assertTrue(result.need_review)

    def test_fallback_kp_always_reviewed(self):
        result = self.build([make_payload(kp_id="C18", confidence=0.9)]).classify("综合题，好几处都不对")
        self.assertEqual(result.kp_id, "C18")
        self.assertTrue(result.need_review, "C18 是兜底桶，必须人工确认")

    def test_out_of_scope_not_persisted(self):
        result = self.build([make_payload(kp_id=None, out_of_scope=True)]).classify("Java 的 ArrayList 怎么用")
        self.assertTrue(result.out_of_scope)
        self.assertIsNone(result.kp_id)
        self.assertEqual(self.repo.list_mistakes("demo"), [])

    def test_markdown_wrapped_json_is_parsed(self):
        fence = chr(96) * 3
        wrapped = fence + "json\n" + make_payload(kp_id="C10") + "\n" + fence
        result = self.build([wrapped]).classify('char s[5]="hello" 输出乱码')
        self.assertEqual(result.kp_id, "C10")

    def test_short_stem_rejected(self):
        with self.assertRaises(ValueError):
            self.build([make_payload()]).classify("不懂")

    def test_manual_review_updates_and_leaves_queue(self):
        result = self.build([make_payload(confidence=0.3)]).classify("switch 忘了 break")
        self.assertTrue(result.need_review)
        self.assertTrue(self.repo.update_kp(result.mistake_id, "C04"))
        self.assertEqual(self.repo.list_mistakes("demo", only_review=True), [])

    def test_unknown_kp_rejected_on_confirm(self):
        """人工复核也不能传入不存在的知识点：校验放在服务层，数据层只存。"""
        classifier = self.build([make_payload()])
        result = classifier.classify("for 循环边界")
        with self.assertRaises(ValueError):
            classifier.confirm(result.mistake_id, "C99")
        self.assertTrue(classifier.confirm(result.mistake_id, "C05"))

    def test_weakness_counts_ignore_review_queue(self):
        self.build([make_payload(kp_id="C05")]).classify("循环多跑一次")
        self.build([make_payload(kp_id="C05", confidence=0.3)]).classify("循环死循环")
        counts = self.repo.weakness_counts("demo")
        self.assertEqual(counts[0]["kp_id"], "C05")
        self.assertEqual(counts[0]["n"], 1, "低置信度不应计入薄弱点统计")


if __name__ == "__main__":
    unittest.main(verbosity=2)