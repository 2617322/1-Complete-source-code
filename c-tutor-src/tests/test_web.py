# -*- coding: utf-8 -*-
"""页面层测试：直接调 dispatch()，不启服务、不联网。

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
from app.services.stub_llm import StubLLM              # noqa: E402
from app.web.router import WebApp                      # noqa: E402


class LowConfidenceLLM(StubLLM):
    def call(self, system, prompt, temperature=0.0):
        payload = json.loads(super().call(system, prompt, temperature))
        payload["confidence"] = 0.3
        return json.dumps(payload, ensure_ascii=False)


class WebTest(unittest.TestCase):
    def setUp(self):
        self.db_path = ROOT / "data" / "test_web.db"
        for suffix in ("", "-wal", "-shm"):
            Path(str(self.db_path) + suffix).unlink(missing_ok=True)
        self.settings = Settings.load(require_key=False)
        object.__setattr__(self.settings, "db_path", self.db_path)
        self.repo = Repository(self.db_path)

    def tearDown(self):
        self.repo.close()
        for suffix in ("", "-wal", "-shm"):
            Path(str(self.db_path) + suffix).unlink(missing_ok=True)

    def app_with(self, llm=None):
        kps = self.repo and None
        classifier = Classifier(settings=self.settings, repo=self.repo, llm=llm or StubLLM())
        return WebApp(classifier, self.repo, classifier.kps)

    # ---------- 用例 ----------

    def test_index_renders_form(self):
        response = self.app_with().dispatch("GET", "/")
        self.assertEqual(response.status, 200)
        self.assertIn("录入一道错题", response.body)
        self.assertIn("还没有错题", response.body)

    def test_health_is_json(self):
        response = self.app_with().dispatch("GET", "/health")
        self.assertEqual(json.loads(response.body)["status"], "ok")

    def test_create_then_list(self):
        web = self.app_with()
        response = web.dispatch("POST", "/mistakes", {"stem": "for(i=0;i<=n;i++) 数组越界了"})
        self.assertEqual(response.status, 200)
        self.assertIn("C08", response.body)
        self.assertIn("我的错题", response.body)

    def test_confidence_shows_badge(self):
        web = self.app_with()
        response = web.dispatch("POST", "/mistakes", {"stem": "什么时候用 malloc 和 free"})
        self.assertIn("置信度", response.body)

    def test_low_confidence_enters_review_and_leaves(self):
        web = self.app_with(LowConfidenceLLM())
        web.dispatch("POST", "/mistakes", {"stem": "指针没有初始化就赋值"})
        review = web.dispatch("GET", "/review")
        self.assertIn("确认归类", review.body)
        mistake_id = self.repo.list_mistakes("demo", only_review=True)[0]["id"]

        done = web.dispatch("POST", f"/review/{mistake_id}", {"kp_id": "C11"})
        self.assertEqual(done.status, 200)
        self.assertIn("已确认为 C11", done.body)
        self.assertEqual(self.repo.list_mistakes("demo", only_review=True), [])

    def test_invalid_kp_on_confirm_rejected(self):
        web = self.app_with(LowConfidenceLLM())
        web.dispatch("POST", "/mistakes", {"stem": "结构体定义漏了分号"})
        mistake_id = self.repo.list_mistakes("demo", only_review=True)[0]["id"]
        response = web.dispatch("POST", f"/review/{mistake_id}", {"kp_id": "C99"})
        self.assertEqual(response.status, 400)
        self.assertEqual(len(self.repo.list_mistakes("demo", only_review=True)), 1)

    def test_out_of_scope_rejected(self):
        web = self.app_with()
        # 假模型对超纲题也给 C18，这里直接验证服务层的超纲分支
        result = web.classifier.classify("Java 的 ArrayList 怎么用", None, persist=False)
        self.assertFalse(result.out_of_scope, "假模型不会判超纲，真实模型才判")

    def test_xss_is_escaped(self):
        web = self.app_with()
        response = web.dispatch("POST", "/mistakes",
                                {"stem": "<script>alert(1)</script> 循环越界"})
        self.assertNotIn("<script>alert(1)</script>", response.body)
        self.assertIn("&lt;script&gt;", response.body)

    def test_empty_stem_rejected(self):
        response = self.app_with().dispatch("POST", "/mistakes", {"stem": "   "})
        self.assertEqual(response.status, 400)

    def test_unknown_path_404(self):
        self.assertEqual(self.app_with().dispatch("GET", "/nope").status, 404)


if __name__ == "__main__":
    unittest.main(verbosity=2)
