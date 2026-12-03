# -*- coding: utf-8 -*-
"""页面渲染：纯字符串拼接 + html.escape，不依赖模板引擎。

为什么不用 Jinja2：
    评审 clone 下来要能直接跑；少一个依赖就少一个"在你机器上能跑"的变量。
    需要换 Jinja2 时，把这几个函数改成模板即可，路由层不用动。
所有用户输入都必须经过 esc()，这是 XSS 的唯一防线。
"""
from __future__ import annotations

import html

STYLE = """
:root{--bg:#f7f7f5;--card:#fff;--line:#e3e3df;--ink:#1f2328;--muted:#6b7280;
      --ok:#15803d;--warn:#b45309;--bad:#b91c1c;--brand:#2563eb}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);
     font:15px/1.6 -apple-system,"Segoe UI","Microsoft YaHei",sans-serif}
header{background:var(--card);border-bottom:1px solid var(--line);padding:14px 24px;
       display:flex;align-items:center;gap:24px;flex-wrap:wrap}
header h1{font-size:17px;margin:0;font-weight:600}
nav a{color:var(--muted);text-decoration:none;margin-right:18px;padding:4px 0}
nav a.active{color:var(--brand);border-bottom:2px solid var(--brand)}
nav .pill{background:var(--warn);color:#fff;border-radius:9px;padding:0 7px;
          font-size:12px;margin-left:5px}
main{max-width:1000px;margin:24px auto;padding:0 20px}
.card{background:var(--card);border:1px solid var(--line);border-radius:10px;
      padding:18px 20px;margin-bottom:18px}
h2{font-size:15px;margin:0 0 12px;font-weight:600}
textarea,input[type=text]{width:100%;border:1px solid var(--line);border-radius:8px;
      padding:10px 12px;font:inherit;background:#fcfcfb}
textarea{min-height:78px;resize:vertical}
button{border:0;border-radius:8px;background:var(--brand);color:#fff;
       padding:9px 18px;font:inherit;cursor:pointer}
button:hover{filter:brightness(.94)}
button.ghost{background:#eef1f7;color:var(--brand)}
table{width:100%;border-collapse:collapse}
th,td{text-align:left;padding:10px 8px;border-bottom:1px solid var(--line);
      vertical-align:top;font-size:14px}
th{color:var(--muted);font-weight:500;font-size:13px}
.kp{display:inline-block;background:#eef1f7;color:var(--brand);border-radius:6px;
    padding:1px 7px;font-size:12px;white-space:nowrap}
.tag{display:inline-block;border-radius:6px;padding:1px 7px;font-size:12px}
.tag.warn{background:#fef3c7;color:var(--warn)}
.tag.ok{background:#dcfce7;color:var(--ok)}
.tag.bad{background:#fee2e2;color:var(--bad)}
.muted{color:var(--muted);font-size:13px}
.flash{padding:10px 14px;border-radius:8px;margin-bottom:16px;font-size:14px}
.flash.ok{background:#dcfce7;color:var(--ok)}
.flash.warn{background:#fef3c7;color:var(--warn)}
.flash.bad{background:#fee2e2;color:var(--bad)}
select{border:1px solid var(--line);border-radius:8px;padding:7px 9px;font:inherit;
       background:#fcfcfb;min-width:230px}
.empty{color:var(--muted);padding:26px 0;text-align:center}
form.inline{display:flex;gap:10px;align-items:center}
footer{color:var(--muted);font-size:12px;text-align:center;padding:26px}
"""


def esc(value) -> str:
    return html.escape("" if value is None else str(value), quote=True)


def _nav(active: str, pending: int) -> str:
    badge = f'<span class="pill">{pending}</span>' if pending else ""
    items = [("/", "错题本", "list"), ("/review", "待确认" + badge, "review")]
    links = "".join(
        f'<a href="{url}" class="{"active" if key == active else ""}">{label}</a>'
        for url, label, key in items
    )
    return f"<nav>{links}</nav>"


def layout(title: str, body: str, active: str = "list", pending: int = 0) -> str:
    return (
        "<!doctype html><html lang=\"zh-CN\"><head><meta charset=\"utf-8\">"
        "<meta name=\"viewport\" content=\"width=device-width,initial-scale=1\">"
        f"<title>{esc(title)} · C 语言错题助教</title><style>{STYLE}</style></head><body>"
        f"<header><h1>C 语言错题助教</h1>{_nav(active, pending)}</header>"
        f"<main>{body}</main>"
        "<footer>知识点归类由大模型完成，低置信度结果需人工确认后才计入掌握度</footer>"
        "</body></html>"
    )


def flash(message: str, kind: str = "ok") -> str:
    return "" if not message else f'<div class="flash {kind}">{esc(message)}</div>'


def _kp_name(kp_id: str, kps: list) -> str:
    for kp in kps:
        if kp["id"] == kp_id:
            return f'{kp["id"]} {kp["name"]}'
    return kp_id or "未归类"


def index_page(mistakes: list, kps: list, pending: int, message: str = "", kind: str = "ok") -> str:
    rows = []
    for item in mistakes:
        tags = []
        if item["need_review"]:
            tags.append('<span class="tag warn">待确认</span>')
        elif item["degraded"]:
            tags.append('<span class="tag bad">规则兜底</span>')
        else:
            tags.append('<span class="tag ok">已归类</span>')
        stem = esc(item["raw_stem"])
        if len(stem) > 60:
            stem = stem[:60] + "…"
        rows.append(
            "<tr>"
            f'<td><span class="kp">{esc(_kp_name(item["kp_id"], kps))}</span></td>'
            f'<td>{stem}<div class="muted">{esc(item["evidence"])}</div></td>'
            f'<td>{item["confidence"]:.0%}</td>'
            f'<td>{"".join(tags)}</td>'
            f'<td class="muted">{esc(item["created_at"][:16])}</td>'
            "</tr>"
        )
    table = (
        "<table><thead><tr><th>知识点</th><th>题干</th><th>置信度</th><th>状态</th><th>时间</th>"
        "</tr></thead><tbody>" + "".join(rows) + "</tbody></table>"
        if rows else '<div class="empty">还没有错题。把一道做错的题粘到上面试试。</div>'
    )
    form = (
        '<div class="card"><h2>录入一道错题</h2>'
        '<form method="post" action="/mistakes">'
        '<textarea name="stem" placeholder="粘贴题干，或描述你怎么错的（可以带代码片段）" required></textarea>'
        '<div style="height:10px"></div>'
        '<input type="text" name="answer" placeholder="你当时的作答（可选）">'
        '<div style="height:12px"></div>'
        '<button type="submit">自动归类</button>'
        "</form></div>"
    )
    return layout("错题本", flash(message, kind) + form + f'<div class="card"><h2>我的错题</h2>{table}</div>',
                  "list", pending)


def review_page(rows: list, kps: list, pending: int, message: str = "", kind: str = "ok") -> str:
    if not rows:
        body = '<div class="card"><div class="empty">没有待确认的错题，归类结果都很确定。</div></div>'
        return layout("待确认", flash(message, kind) + body, "review", pending)

    options = "".join(
        f'<option value="{esc(kp["id"])}">{esc(kp["id"])} {esc(kp["name"])}</option>' for kp in kps
    )
    items = []
    for row in rows:
        chosen = row["kp_id"] or ""
        opts = options.replace(f'value="{esc(chosen)}"', f'value="{esc(chosen)}" selected', 1)
        items.append(
            '<div class="card">'
            f'<div style="margin-bottom:8px">{esc(row["raw_stem"])}</div>'
            f'<div class="muted">模型判断：{esc(_kp_name(chosen, kps))} · 置信度 {row["confidence"]:.0%}'
            f' · 依据：{esc(row["evidence"])}</div>'
            '<div style="height:10px"></div>'
            f'<form class="inline" method="post" action="/review/{row["id"]}">'
            f'<select name="kp_id">{opts}</select>'
            '<button type="submit">确认归类</button>'
            "</form></div>"
        )
    intro = ('<div class="card"><h2>为什么要人工确认</h2><div class="muted">'
             "置信度低于 60%、落到兜底知识点 C18、或模型降级的结果不会被计入掌握度统计。"
             "确认之后，这条错题才会参与「薄弱点 → 针对性练习」的计算。</div></div>")
    return layout("待确认", flash(message, kind) + intro + "".join(items), "review", pending)
