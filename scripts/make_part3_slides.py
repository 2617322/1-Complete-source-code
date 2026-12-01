"""生成第 3 部分的 3 页答辩 PPT（出题 / 判题 / 质量数据）。

依赖：python-pptx（不在后端依赖里，单独装：pip install python-pptx）
用法：python scripts/make_part3_slides.py
输出：docs/part3-3页.pptx
"""

from __future__ import annotations

import sys
from pathlib import Path

from lxml import etree
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.oxml.ns import qn
from pptx.util import Inches, Pt

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "part3-3页.pptx"

FONT = "微软雅黑"
MONO = "Consolas"

NAVY = RGBColor(0x0E, 0x2A, 0x47)
TEAL = RGBColor(0x0F, 0x7C, 0x7B)
TEAL2 = RGBColor(0x2A, 0x9D, 0x8F)
TEAL_L = RGBColor(0xE6, 0xF2, 0xF1)
AMBER = RGBColor(0xD9, 0x8E, 0x2B)
AMBER_L = RGBColor(0xFA, 0xEF, 0xDD)
GRAY = RGBColor(0x4F, 0x60, 0x72)
MUTE = RGBColor(0x8A, 0x9A, 0xAA)
LINE = RGBColor(0xDD, 0xE4, 0xEB)
LGRAY = RGBColor(0xF4, 0xF6, 0xF9)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)
DARK = RGBColor(0x14, 0x22, 0x33)


def set_run(run, size=13, bold=False, color=GRAY, font=FONT):
    f = run.font
    f.name = font
    f.size = Pt(size)
    f.bold = bold
    f.color.rgb = color
    rpr = run._r.get_or_add_rPr()
    ea = rpr.find(qn("a:ea"))
    if ea is None:
        ea = etree.SubElement(rpr, qn("a:ea"))
    ea.set("typeface", FONT)
    latin = rpr.find(qn("a:latin"))
    if latin is not None:
        latin.addnext(ea)


def textbox(slide, x, y, w, h, anchor=MSO_ANCHOR.TOP):
    box = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = box.text_frame
    tf.word_wrap = True
    tf.margin_left = tf.margin_right = 0
    tf.margin_top = tf.margin_bottom = 0
    tf.vertical_anchor = anchor
    return box


def para(tf, text, size=13, bold=False, color=GRAY, before=0, after=0,
         align=PP_ALIGN.LEFT, line=1.2, first=False, font=FONT):
    p = tf.paragraphs[0] if first else tf.add_paragraph()
    p.alignment = align
    p.space_before = Pt(before)
    p.space_after = Pt(after)
    p.line_spacing = line
    run = p.add_run()
    run.text = text
    set_run(run, size, bold, color, font)
    return p


def shape(slide, x, y, w, h, fill=None, line=None, lw=1.0,
          kind=MSO_SHAPE.ROUNDED_RECTANGLE, radius=0.08):
    s = slide.shapes.add_shape(kind, Inches(x), Inches(y), Inches(w), Inches(h))
    if kind == MSO_SHAPE.ROUNDED_RECTANGLE:
        try:
            s.adjustments[0] = radius
        except Exception:
            pass
    if fill is None:
        s.fill.background()
    else:
        s.fill.solid()
        s.fill.fore_color.rgb = fill
    if line is None:
        s.line.fill.background()
    else:
        s.line.color.rgb = line
        s.line.width = Pt(lw)
    s.shadow.inherit = False
    tf = s.text_frame
    tf.word_wrap = True
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    return s


def header(slide, tag, title, page):
    box = textbox(slide, 0.75, 0.36, 9, 0.3)
    para(box.text_frame, tag, 11, True, TEAL, first=True)
    box = textbox(slide, 0.75, 0.62, 11.8, 0.75)
    para(box.text_frame, title, 27, True, NAVY, first=True)
    shape(slide, 0.78, 1.42, 0.55, 0.05, fill=AMBER, kind=MSO_SHAPE.RECTANGLE)
    box = textbox(slide, 0.75, 7.08, 9, 0.22)
    para(box.text_frame, "C 语言学习辅导 AI 助教 · 第 3 部分：出题与判题约束",
         8.5, False, MUTE, first=True)
    box = textbox(slide, 11.9, 7.06, 0.65, 0.22)
    para(box.text_frame, f"{page:02d}", 9, True, MUTE, align=PP_ALIGN.RIGHT, first=True)


def arrow(slide, x, y, w=0.34, h=0.28):
    shape(slide, x, y, w, h, fill=AMBER, kind=MSO_SHAPE.RIGHT_ARROW)


prs = Presentation()
prs.slide_width = Inches(13.333)
prs.slide_height = Inches(7.5)
BLANK = prs.slide_layouts[6]

# ---------------------------------------------------------------- 第 1 页：出题
s = prs.slides.add_slide(BLANK)
header(s, "03 · 出题与判题约束", "出题：把「随便问」变成「受控生成」", 1)

steps = [
    ("① 提示词", "知识点 + 难度 + 错题\n四类约束写死", TEAL),
    ("② 大模型", "只输出 JSON\n禁止 Markdown", NAVY),
    ("③ 结构校验", "Pydantic 规则\n跨字段一致性", TEAL2),
    ("④ 参考答案自检", "先跑一遍测试用例\n题目必须自洽", AMBER),
    ("⑤ 入库并返回", "前端拿不到答案\n与测试用例", TEAL),
]
x = 0.8
for i, (title, sub, color) in enumerate(steps):
    shape(s, x, 1.78, 2.1, 1.18, fill=LGRAY, line=LINE, lw=0.75)
    shape(s, x, 1.78, 2.1, 0.07, fill=color, kind=MSO_SHAPE.RECTANGLE)
    box = textbox(s, x + 0.16, 1.92, 1.85, 0.35)
    para(box.text_frame, title, 11.5, True, NAVY, first=True)
    box = textbox(s, x + 0.16, 2.28, 1.85, 0.62)
    para(box.text_frame, sub, 8.5, False, GRAY, first=True, line=1.25)
    if i < len(steps) - 1:
        arrow(s, x + 2.15, 2.24)
    x += 2.45

shape(s, 0.8, 3.22, 11.73, 0.52, fill=AMBER_L, line=None)
shape(s, 0.8, 3.22, 0.06, 0.52, fill=AMBER, kind=MSO_SHAPE.RECTANGLE)
box = textbox(s, 1.02, 3.3, 11.3, 0.38, anchor=MSO_ANCHOR.MIDDLE)
para(box.text_frame, "③④ 失败 → 把错误原样回喂给模型重试（≤2 次）→ 仍失败返回 422，坏数据不入库",
     11.5, True, RGBColor(0x8A, 0x5A, 0x14), first=True)

constraints = [
    ("角色约束", "只出题、不聊天；只输出一个 JSON 对象", TEAL),
    ("学科约束", "只考指定知识点；C99 可编译；禁 gets、越界", NAVY),
    ("题型约束", "4 选项唯一正确；干扰项对应典型错误；I/O 只整数", TEAL2),
    ("元数据约束", "知识点 / 难度 / 题型必须与请求一致，否则判失败", AMBER),
]
x = 0.8
for title, desc, color in constraints:
    shape(s, x, 4.02, 2.85, 1.85, fill=WHITE, line=LINE, lw=0.75)
    shape(s, x, 4.02, 0.06, 1.85, fill=color, kind=MSO_SHAPE.RECTANGLE)
    box = textbox(s, x + 0.24, 4.22, 2.45, 0.35)
    para(box.text_frame, title, 12.5, True, NAVY, first=True)
    box = textbox(s, x + 0.24, 4.62, 2.45, 1.05)
    para(box.text_frame, desc, 10, False, GRAY, first=True, line=1.35)
    x += 2.96

box = textbox(s, 0.82, 6.2, 11.7, 0.45)
para(box.text_frame, "所有约束都能被代码逐条检查 —— 这是「受控生成」与「提示词技巧」的区别。",
     11.5, False, MUTE, first=True)
prs.slides[-1].notes_slide.notes_text_frame.text = (
    "这一页讲流水线：提示词只是第一步，真正决定质量的是后面的结构校验和自检。"
    "重点强调 422 的位置——在入库之前。"
)

# ---------------------------------------------------------------- 第 2 页：判题
s = prs.slides.add_slide(BLANK)
header(s, "03 · 出题与判题约束", "判题：能判、判得准、可追溯", 2)

cards = [
    ("单选题", "答案字母比对，忽略大小写",
     ["模型写成「A.」在生成阶段修复", "错选 → wrong_answer", "判完一并返回解析与正确答案"], TEAL),
    ("填空题", "归一化后比较",
     ["去空白、忽略大小写、去中文标点", "answer 用 | 分隔多个可接受答案", "「i++」与「 I++ 」视为同一答案"], TEAL2),
    ("编程题", "编译 → 逐用例运行 → 比对输出",
     ["忽略行尾空格与末尾空行", "按用例通过率给分（0~1）", "编译错误直接回传 stderr"], AMBER),
]
x = 0.8
for title, rule, bullets, color in cards:
    shape(s, x, 1.75, 3.8, 2.35, fill=LGRAY, line=LINE, lw=0.75)
    shape(s, x, 1.75, 3.8, 0.07, fill=color, kind=MSO_SHAPE.RECTANGLE)
    box = textbox(s, x + 0.24, 1.9, 3.3, 0.35)
    para(box.text_frame, title, 13, True, NAVY, first=True)
    box = textbox(s, x + 0.24, 2.28, 3.35, 0.35)
    para(box.text_frame, rule, 9.5, True, color, first=True)
    box = textbox(s, x + 0.24, 2.65, 3.35, 1.35)
    for k, b in enumerate(bullets):
        para(box.text_frame, "· " + b, 9.5, False, GRAY, first=(k == 0), before=(0 if k == 0 else 6), line=1.25)
    x += 3.97

flow = ["gcc -std=c99", "运行（2s 超时）", "归一化比对", "通过率 / 错误类型"]
x = 0.8
for i, text in enumerate(flow):
    shape(s, x, 4.35, 2.35, 0.6, fill=WHITE, line=TEAL, lw=1.0)
    box = textbox(s, x + 0.1, 4.46, 2.15, 0.4, anchor=MSO_ANCHOR.MIDDLE)
    para(box.text_frame, text, 10, True, TEAL, align=PP_ALIGN.CENTER, first=True)
    if i < len(flow) - 1:
        arrow(s, x + 2.42, 4.5, 0.3, 0.3)
    x += 2.75

shape(s, 0.8, 5.22, 7.6, 1.55, fill=DARK, line=None)
box = textbox(s, 0.98, 5.34, 7.3, 1.35)
para(box.text_frame, '{ "is_correct": false, "score": 0.67,', 10, False, RGBColor(0xC9, 0xD6, 0xE2), first=True, font=MONO)
para(box.text_frame, '  "error_type": "wrong_output",', 10, False, RGBColor(0xC9, 0xD6, 0xE2), line=1.3, font=MONO)
para(box.text_frame, '  "message": "通过 2/3 个用例，第 3 个输出不一致",', 10, False, RGBColor(0xC9, 0xD6, 0xE2), line=1.3, font=MONO)
para(box.text_frame, '  "cases": [ { "index": 3, "expected": "15", "actual": "14" } ] }', 10, False, RGBColor(0xC9, 0xD6, 0xE2), line=1.3, font=MONO)

shape(s, 8.65, 5.22, 3.9, 1.55, fill=TEAL_L, line=None)
box = textbox(s, 8.85, 5.34, 3.5, 0.3)
para(box.text_frame, "error_type 五种枚举", 10, True, TEAL, first=True)
box = textbox(s, 8.85, 5.66, 3.55, 1.0)
para(box.text_frame, "none / wrong_answer / compile_error / runtime_error / timeout / wrong_output",
     8.5, False, GRAY, first=True, line=1.45)

box = textbox(s, 0.82, 6.78, 11.7, 0.3)
para(box.text_frame, "同一份结果直接喂给 B（错题归类）和 A（统计），前端不用二次加工。",
     10, False, MUTE, first=True)
prs.slides[-1].notes_slide.notes_text_frame.text = (
    "判题的核心是确定性：归一化规则、错误类型、用例级证据。"
    "编程题的结果里带 expected/actual，学生和错题归类都能直接用。"
)

# ---------------------------------------------------------------- 第 3 页：数据
s = prs.slides.add_slide(BLANK)
header(s, "03 · 出题与判题约束", "质量：用数据说话", 3)

metrics = [
    ("40", "条自动化测试", "pytest，2.2s 跑完"),
    ("13", "条 schema 边界用例", "100% 被拦截"),
    ("20/20", "mock 生成成功率", "首轮通过率 100%"),
    ("327ms", "P95 延迟（mock）", "含编译与自检"),
]
x = 0.8
for value, label, sub in metrics:
    shape(s, x, 1.72, 2.85, 1.55, fill=LGRAY, line=LINE, lw=0.75)
    box = textbox(s, x + 0.24, 1.86, 2.4, 0.55)
    para(box.text_frame, value, 30, True, TEAL, first=True)
    box = textbox(s, x + 0.24, 2.45, 2.45, 0.3)
    para(box.text_frame, label, 10, True, NAVY, first=True)
    box = textbox(s, x + 0.24, 2.75, 2.45, 0.35)
    para(box.text_frame, sub, 8.5, False, MUTE, first=True)
    x += 2.96

data = [
    ["测试类别", "数量", "覆盖点"],
    ["schema", "13", "缺字段、难度越界、答案不在选项、题型错配"],
    ["生成流水线", "6", "重试成功、Markdown 包裹、题型不符、知识点不存在"],
    ["判题", "11", "对/错、多答案、编译错误、运行错误、超时、输出不一致"],
    ["接口", "10", "脱敏、404 / 422 / 502、统计聚合"],
]
rows, cols = len(data), 3
gf = s.shapes.add_table(rows, cols, Inches(0.8), Inches(3.55), Inches(11.73), Inches(2.2))
tb = gf.table
tb.columns[0].width = Inches(2.1)
tb.columns[1].width = Inches(1.1)
tb.columns[2].width = Inches(8.53)
for r in range(rows):
    tb.rows[r].height = Inches(0.44)
    for c in range(cols):
        cell = tb.cell(r, c)
        cell.margin_left = Inches(0.1)
        cell.margin_top = Inches(0.02)
        cell.margin_bottom = Inches(0.02)
        cell.vertical_anchor = MSO_ANCHOR.MIDDLE
        cell.fill.solid()
        cell.fill.fore_color.rgb = NAVY if r == 0 else (WHITE if r % 2 else LGRAY)
        tf = cell.text_frame
        p = tf.paragraphs[0]
        run = p.add_run()
        run.text = data[r][c]
        set_run(run, 9.5, r == 0 or c == 0, WHITE if r == 0 else (NAVY if c == 0 else GRAY))

box = textbox(s, 0.82, 5.95, 11.7, 0.8)
para(box.text_frame, "接真模型后运行 scripts/eval_generation.py --n 30，"
     "自动生成同样的报告（成功率、首轮通过率、P95 延迟、失败原因 Top5），把这张表换成真实数据即可。",
     10, False, MUTE, first=True, line=1.4)
para(box.text_frame, "沙箱边界：本机为超时 + 资源限制；上线迁入 Docker（无网络、非 root、跑完即毁）。",
     10, False, MUTE, before=4, line=1.4)
prs.slides[-1].notes_slide.notes_text_frame.text = (
    "数据分两类：40 条测试与 422 拦截是真实跑出来的；生成成功率与延迟是 mock 联调数据，"
    "接真模型后重跑脚本替换。主动说明数据来源，比夸大规模更加分。"
)

prs.save(OUT)
print("saved:", OUT, "slides:", len(prs.slides))
