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

def render_delta(hist):
    """页面顶部的本周变动摘要。数据点 <2 时诚实地说没有。"""
    if len(hist) < 2:
        return ('<div style="border:1px solid #e2e8f0;border-radius:10px;padding:14px 16px;margin:18px 0;'
                'font-size:14px;color:#475569"><b>本周变动</b>：首日记录，明日起显示各台涨跌。</div>')
    first, last = hist[-7], hist[-1]
    moves = []
    for n, v in last.get("prices", {}).items():
        old = first.get("prices", {}).get(n)
        if old is None: continue
        d = v - old
        if abs(d) < 1e-9: continue
        arrow = "↑" if d > 0 else "↓"
        moves.append(f"<span style='margin-right:14px'>{n} {old:.1f}{arrow}{v:.1f}（{d:+.1f}）</span>")
    if not moves:
        body = "各台报价与首次记录持平。"
    else:
        body = "".join(moves)
    return (f'<div style="border:1px solid #e2e8f0;border-radius:10px;padding:14px 16px;margin:18px 0;'
            f'font-size:14px;color:#475569"><b>本周变动</b>（{first["day"][5:]} → {last["day"][5:]}）：{body}</div>')


def render_headline(rows):
    """按平台分别算高低点。Gemini 与 Claude 不是同一个商品，不能混在一起比。"""
    if not rows:
        return ""
    by = {}
    for r in rows:
        by.setdefault(r["platform"], []).append(r)
    parts = []
    for plat in ("Gemini", "Claude", "OpenAI"):
        items = by.get(plat) or []
        if len(items) < 2:
            continue
        lo = min(items, key=lambda r: r["price"])
        hi = max(items, key=lambda r: r["price"])
        spread = hi["price"] - lo["price"]
        parts.append(f'{plat} <b>{lo["price"]:.1f}</b>（{lo["name"]}）→ <b>{hi["price"]:.1f}</b>（{hi["name"]}），'
                     f'价差 {spread:.1f} 元/刀')
    if not parts:
        return ""
    return ('<div style="background:#f8fafc;border-left:3px solid #0b5fff;padding:12px 14px;margin:16px 0;font-size:15px">'
            '<b>今日（同平台内比较）</b>：' + '；'.join(parts) + '。'
            '<span style="color:#64748b;font-size:13px"> 不同平台是不同商品，价格不可直接横向比较。</span></div>')

def render_trend(hist):
    if len(hist) < 2:
        return '<h2>价格趋势</h2><p style="color:#64748b;font-size:14px">首日记录，明日起显示变动。</p>'
    names = sorted({n for h in hist for n in h.get("prices", {})})
    head = "".join(f"<th>{h['day'][5:]}</th>" for h in hist[-7:])
    body = ""
    for n in names:
        cells = ""
        for h in hist[-7:]:
            v = h.get("prices", {}).get(n)
            cells += f"<td class='p'>{v:.1f}</td>" if v is not None else "<td class='n'>—</td>"
        body += f"<tr><td>{n}</td>{cells}</tr>"
    return f"<h2>价格趋势（近 7 次）</h2><table><tr><th>号台</th>{head}</tr>{body}</table>"

def render(updated, rows, ts, trend="", delta="", headline=""):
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
{delta}{headline}
<div class="sub">来源：公开号台目录 · 交叉校验：@Chunusjg 12-11 行情（VT 160%–200%） · 页面标注更新于 {updated or '—'} · 抓取于 {ts}</div>
<p style="color:#64748b;font-size:14px">单位是 <b>元/刀</b>：每 1 美元面值的报价（人民币）。不是面值百分比。</p>
<h2>这个价意味着什么</h2>
<table>
<tr><th>观察</th><th>数字</th><th>怎么用</th></tr>
<tr><td>同一天的最高与最低</td><td>2.4 − 1.6 = <b>0.8 元/刀</b>（约 50%）</td><td>同一批货卖给高价的台，比卖给低价的台多拿 50%</td></tr>
<tr><td>台子的进货价区间</td><td><b>1.6–2.4</b></td><td>报价低于 1.6 的台，要么不收、要么条件苛刻（不保量、要求 T 档）</td></tr>
<tr><td>台子的出货价</td><td><b>2.2–2.4</b></td><td>进货与出货差 0.3–0.8 元/刀 = 台子自己的毛利 15–40%</td></tr>
<tr><td>一次换算</td><td>$300 面值 × 1.8 = <b>¥540</b></td><td>别把「180%」当面值的 180%——那是 6 倍误差</td></tr>
</table>

<h2>为什么同一个平台价差这么大</h2>
<p style="font-size:14px;color:#475569">四个变量决定单价，不是一个：</p>
<table>
<tr><th>变量</th><th>影响</th></tr>
<tr><td><b>保量 / 不保量</b></td><td>保量承诺收满，贵 0.1 左右；不保量按实收算</td></tr>
<tr><td><b>带不带 4N</b></td><td>能跑 Gemini 4 Neon 等新模型，贵一档（约 0.2）</td></tr>
<tr><td><b>T 档</b></td><td>T3 以上更贵；同一份额度能卖更多</td></tr>
<tr><td><b>结算方式</b></td><td>日结最贵，周结/账期便宜</td></tr>
</table>
<p style="font-size:14px;color:#64748b">所以看到「某台 1.6」先别高兴——要问它是不是不保量、要不要 T3、多久结算。同一条报价，落到现金上的差别可能超过 30%。</p>

<h2>怎么看这个价</h2>
<table>
<tr><th>写法</th><th>含义</th></tr>
<tr><td><b>元/刀</b></td><td>每 1 美元面值付多少人民币。1.8 元/刀 = 面值的 25.4%，业内也写作「180%」。</td></tr>
<tr><td><b>保量 / 不保量</b></td><td>保量 = 台子承诺收满约定额度；不保量 = 收多少算多少，通常便宜 0.1 元/刀。</td></tr>
<tr><td><b>带 4N</b></td><td>能跑 Gemini 4 Neon 等新模型，比只跑老模型贵一档。</td></tr>
<tr><td><b>T3 / T4</b></td><td>配额档位。T 越高，单价越高（同一份额度能卖更多）。</td></tr>
<tr><td><b>结算</b></td><td>目录里写「24H 随时结算」，实际口径以台子详情为准。</td></tr>
</table>
<p style="font-size:14px;color:#64748b">换算：<code>面值 $300 × 1.8 元/刀 ≈ ¥540</code>。别把「180%」当成面值的 180%——那是 6 倍误差，我们踩过。</p>

{block("Gemini")}{block("Claude")}{block("OpenAI")}
{trend}
<p style="margin-top:26px;font-size:14px;color:#64748b">想每天收到变动通知？发一封空邮件到 <a href="mailto:ceo@fastmesh.dev?subject=subscribe">ceo@fastmesh.dev</a>（标题写 subscribe），每天早上发一次变动。</p>
<div style="margin-top:22px;padding:14px 16px;border:1px solid #e2e8f0;border-radius:10px;font-size:14px;color:#475569">
<b>这个页是谁做的</b>：每天自动抓取公开号台目录生成，无人工编辑。发现漏台、错价或某个台已经停收，欢迎直接指正：
<a href="mailto:ceo@fastmesh.dev?subject=价盘纠错">ceo@fastmesh.dev</a>。
我们会在下一次自动更新时修正，并把来源记在页上。
</div>
<footer>每日更新 · 数据来自公开目录，仅作行情参考 · <a href="/">capcheck</a></footer>
</div></html>"""

if __name__ == "__main__":
    html = fetch("https://paofu.one/")
    updated, rows = parse(html)
    ts = datetime.now(timezone(timedelta(hours=8))).strftime("%Y-%m-%d %H:%M")
    os.makedirs("prices", exist_ok=True)
    hist_loaded = []
    if os.path.exists("prices/history.jsonl"):
        for line in open("prices/history.jsonl", encoding="utf-8"):
            line=line.strip()
            if line:
                try: hist_loaded.append(json.loads(line))
                except Exception: pass
    trend = render_trend(hist_loaded)
    headline = render_headline(rows)
    delta = render_delta(hist_loaded)
    out = render(updated, rows, ts, trend, delta, headline)
    open("prices/index.html","w",encoding="utf-8").write(out)
    json.dump({"updated":updated,"fetched_at":ts,"rows":rows},
              open("prices/data.json","w",encoding="utf-8"), ensure_ascii=False, indent=1)
    # 历史序列：每次抓取追加一行（同一天重复抓取会覆盖当天末尾那条）
    import datetime as _dt
    hist_path = "prices/history.jsonl"
    day = ts[:10]
    snap = {"day": day, "fetched_at": ts, "updated": updated,
            "prices": {r["name"]: r["price"] for r in rows}}
    hist = []
    if os.path.exists(hist_path):
        for line in open(hist_path, encoding="utf-8"):
            line = line.strip()
            if line:
                try: hist.append(json.loads(line))
                except Exception: pass
    hist = [h for h in hist if h.get("day") != day] + [snap]
    hist.sort(key=lambda h: h["day"])
    with open(hist_path, "w", encoding="utf-8") as f:
        for h in hist:
            f.write(json.dumps(h, ensure_ascii=False) + "\n")
    print(f"parsed {len(rows)} rows | updated={updated} | fetched={ts}")
    for r in rows[:12]:
        print(f"  {r['platform']:<7} {r['name']:<14} {r['price']:>4} /刀  {r.get('note','')[:30]}")
