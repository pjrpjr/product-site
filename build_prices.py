#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""抓 paofu.one 的号台报价，生成 prices/index.html + prices/data.json（可日更）。"""
import re, json, subprocess, os
from datetime import datetime, timezone, timedelta

def fetch(url):
    p = subprocess.run(["curl","-sL","-m","25","-A","Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7)",
                        "--compressed", url], capture_output=True, text=True)
    return p.stdout

def parse(html):
    t = re.sub(r"<script.*?</script>", "", html, flags=re.S)
    t = re.sub(r"<style.*?</style>", "", t, flags=re.S)
    t = re.sub(r"<[^>]+>", " ", t)
    t = re.sub(r"\s+", " ", t)
    m = re.search(r"信息更新于\s*([0-9/]+\s*[0-9:]+)", t)
    updated = m.group(1).strip() if m else ""
    rows = []
    for plat in ("Gemini", "Claude", "OpenAI"):
        pass
    # 每条形如：<平台> 收量中 <台名> <说明> <价> / 刀 ...
    pat = re.compile(r"(Gemini|Claude|OpenAI)\s*收量中\s*([A-Za-z0-9\-\u4e00-\u9fa5]+)\s*(.{0,60}?)\s*([0-9]+(?:\.[0-9]+)?)\s*(?:↑\s*)?/\s*刀", re.S)
    anchors = []
    for m in pat.finditer(t):
        r = {"platform": m.group(1), "name": m.group(2).strip(),
             "note": re.sub(r"\s+"," ",m.group(3)).strip()[:40],
             "price": float(m.group(4))}
        rows.append(r); anchors.append((m.start(), r))
    # 多档报价按位置归属到最近的上一行（别串行）
    for m in re.finditer(r"(保量\d*W?额度|不保量)\s*([0-9]+(?:\.[0-9]+)?)\s*/\s*刀", t):
        owner = None
        for pos, r in anchors:
            if pos <= m.start(): owner = r
            else: break
        if owner is not None:
            owner.setdefault("tiers", []).append({"tier": m.group(1), "price": float(m.group(2))})
    return updated, rows

def render(updated, rows, ts):
    by = {}
    for r in rows: by.setdefault(r["platform"], []).append(r)
    def block(plat):
        items = by.get(plat, [])
        if not items: return ""
        trs = "".join(
            f"<tr><td>{r['name']}</td><td class='p'>{r['price']:.1f}</td>"
            f"<td class='n'>{r.get('note','')}</td></tr>" for r in items)
        return f"<h2>{plat}</h2><table><tr><th>号台</th><th>元/刀</th><th>备注</th></tr>{trs}</table>"
    return f"""<!doctype html><html lang="zh"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>跑付台价盘 · {ts[:10]}</title>
<meta name="description" content="每日 AI 额度跑付台报价：Gemini / Claude 的元每刀价格，来源公开号台目录。">
<style>
:root{{--ink:#0f172a;--mut:#64748b;--line:#e2e8f0;--acc:#0b5fff}}
body{{margin:0;font:16px/1.6 -apple-system,Inter,Segoe UI,sans-serif;color:var(--ink);background:#fff}}
.wrap{{max-width:760px;margin:0 auto;padding:56px 22px}}
h1{{font-size:30px;margin:0 0 6px;letter-spacing:-.02em}}
.sub{{color:var(--mut);font-size:14px;margin-bottom:26px}}
h2{{font-size:17px;margin:26px 0 8px}}
table{{border-collapse:collapse;width:100%;font-size:15px}}
td,th{{border-bottom:1px solid var(--line);padding:9px 6px;text-align:left}}
th{{color:var(--mut);font-weight:600;font-size:13px}}
td.p{{font-variant-numeric:tabular-nums;font-weight:600}}
td.n{{color:var(--mut);font-size:13px}}
footer{{margin-top:36px;padding-top:16px;border-top:1px solid var(--line);color:var(--mut);font-size:13px}}
a{{color:var(--acc)}}
</style>
<div class="wrap">
<h1>跑付台价盘</h1>
<div class="sub">来源：公开号台目录 · 页面标注更新于 {updated or '—'} · 抓取于 {ts}</div>
<p style="color:#64748b;font-size:14px">单位是 <b>元/刀</b>：每 1 美元面值的报价（人民币）。不是面值百分比。</p>
{block("Gemini")}{block("Claude")}{block("OpenAI")}
<footer>每日更新 · 数据来自公开目录，仅作行情参考 · <a href="/">capcheck</a></footer>
</div></html>"""

if __name__ == "__main__":
    html = fetch("https://paofu.one/")
    updated, rows = parse(html)
    ts = datetime.now(timezone(timedelta(hours=8))).strftime("%Y-%m-%d %H:%M")
    os.makedirs("prices", exist_ok=True)
    out = render(updated, rows, ts)
    open("prices/index.html","w",encoding="utf-8").write(out)
    json.dump({"updated":updated,"fetched_at":ts,"rows":rows},
              open("prices/data.json","w",encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"parsed {len(rows)} rows | updated={updated} | fetched={ts}")
    for r in rows[:12]:
        print(f"  {r['platform']:<7} {r['name']:<14} {r['price']:>4} /刀  {r.get('note','')[:30]}")
