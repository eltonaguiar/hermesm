#!/usr/bin/env python3
"""Generate bench_results.html: sortable speed + smartness tables from results/*.json.

Usage: python make_bench_html.py [results_dir] [out.html]
Reads the same per-model JSON files the BENCH_*.MD aggregation uses:
  speed_*.json    -> {rows: [{tps_e2e, ...}, ...]}   (or list of runs)
  mermaid_*.json  -> [{valid: bool, attempts: int, ...}, ...]
Emits a self-contained HTML file with click-to-sort columns, grouped by host
(Windows / Linux). Verify by opening in a browser and clicking a column header.
"""
import json, os, sys, html

RES = sys.argv[1] if len(sys.argv) > 1 else "results"
OUT = sys.argv[2] if len(sys.argv) > 2 else "bench_results.html"

def load(p):
    try:
        with open(p, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return None

speed_rows, mermaid_rows = [], []
for fn in sorted(os.listdir(RES)):
    if fn.startswith("speed_") and fn.endswith(".json"):
        d = load(os.path.join(RES, fn))
        rows = (d or {}).get("rows") or []
        rows = [r for r in rows if r.get("tps_e2e")]
        if not rows:
            continue
        tps = [r["tps_e2e"] for r in rows]
        name = fn.replace("speed_", "").replace(".json", "")
        host = "Windows" if "win" in name else "Linux"
        engine = "Strata" if "strata" in name else ("Ollama" if "ollama" in name else "vLLM")
        speed_rows.append({"name": name, "host": host, "engine": engine,
                          "tps_mean": round(sum(tps)/len(tps), 1),
                          "tps_lo": round(min(tps), 1), "tps_hi": round(max(tps), 1),
                          "n": len(rows)})
    elif fn.startswith("mermaid_") and fn.endswith(".json"):
        d = load(os.path.join(RES, fn))
        if not isinstance(d, list):
            continue
        solved = [r for r in d if r.get("valid")]
        attempts = [r["attempts"] for r in d if r.get("attempts")]
        name = fn.replace("mermaid_", "").replace(".json", "")
        host = "Windows" if "win" in name else "Linux"
        engine = "Strata" if "strata" in name else ("Ollama" if "ollama" in name else "vLLM")
        mermaid_rows.append({"name": name, "host": host, "engine": engine,
                            "solved": len(solved), "cases": len(d),
                            "attempts_mean": round(sum(attempts)/len(attempts), 2) if attempts else None})

def esc(x):
    return html.escape(str(x))

rows_html = []
for r in sorted(speed_rows, key=lambda x: (x["host"], -x["tps_mean"])):
    rows_html.append(f"<tr><td>{esc(r['engine'])}</td><td>{esc(r['name'])}</td>"
                     f"<td>{esc(r['host'])}</td><td class='num'>{r['tps_mean']}</td>"
                     f"<td class='num'>{r['tps_lo']}–{r['tps_hi']}</td><td class='num'>{r['n']}</td></tr>")
speed_tbody = "\n".join(rows_html)

rows_html = []
for r in sorted(mermaid_rows, key=lambda x: (x["host"], -x["solved"])):
    att = r["attempts_mean"] if r["attempts_mean"] is not None else "—"
    rows_html.append(f"<tr><td>{esc(r['engine'])}</td><td>{esc(r['name'])}</td>"
                     f"<td>{esc(r['host'])}</td><td class='num'>{r['solved']}/{r['cases']}</td>"
                     f"<td class='num'>{att}</td></tr>")
mermaid_tbody = "\n".join(rows_html)

page = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Strata vs Fleet Bench — Windows / gx10</title>
<style>
  body {{ font-family: system-ui, -apple-system, Segoe UI, Roboto, sans-serif; margin: 2rem; background: #0f1115; color: #e6e8ee; }}
  h1 {{ font-size: 1.4rem; margin-bottom: .25rem; }}
  .sub {{ color: #8b93a7; font-size: .9rem; margin-bottom: 1.5rem; }}
  h2 {{ font-size: 1.05rem; margin: 2rem 0 .5rem; color: #ffffff; }}
  table {{ border-collapse: collapse; width: 100%; max-width: 820px; background: #171a21; border-radius: 8px; overflow: hidden; }}
  th, td {{ padding: .55rem .8rem; text-align: left; font-size: .88rem; }}
  thead th {{ background: #1f2430; color: #b9c2d4; cursor: pointer; user-select: none; white-space: nowrap; }}
  thead th:hover {{ color: #fff; }}
  tbody tr:nth-child(even) {{ background: #1b1f28; }}
  tbody tr:hover {{ background: #232936; }}
  td.num {{ text-align: right; font-variant-numeric: tabular-nums; }}
  .pill {{ display: inline-block; padding: .1rem .5rem; border-radius: 999px; font-size: .78rem; font-weight: 600; }}
  .pill.strata {{ background: #2b3a67; color: #bcd0ff; }}
  .pill.ollama {{ background: #3a2b67; color: #e0cfff; }}
  .pill.vllm {{ background: #2b5f3a; color: #bfffd9; }}
  .host {{ color: #9aa4bd; }}
  .note {{ color: #8b93a7; font-size: .82rem; margin-top: 1.5rem; max-width: 820px; line-height: 1.5; }}
</style>
</head>
<body>
<h1>Strata vs Fleet — Windows / gx10</h1>
<div class="sub">Hermes Agent end-to-end benchmark · generated from results/*.json</div>

<h2>Speed — end-to-end TPS (220 max tokens, temp 0, warm-up + 3 measured)</h2>
<table id="speed">
  <thead><tr>
    <th data-k="engine">Engine</th><th data-k="name">Model</th><th data-k="host">Host</th>
    <th data-k="tps_mean" class="num">TPS mean</th><th data-k="range" class="num">Range</th>
    <th data-k="n" class="num">Runs</th>
  </tr></thead>
  <tbody>{speed_tbody}</tbody>
</table>

<h2>Smarts — BROKENMERMAIDTEST (6 broken mermaid cases, mermaid@10.9.1, ≤3 attempts)</h2>
<table id="mermaid">
  <thead><tr>
    <th data-k="engine">Engine</th><th data-k="name">Model</th><th data-k="host">Host</th>
    <th data-k="solved" class="num">Solved</th><th data-k="attempts_mean" class="num">Attempts mean</th>
  </tr></thead>
  <tbody>{mermaid_tbody}</tbody>
</table>

<div class="note">
  Click any column header to sort (asc/desc toggles). Host column groups by Linux/Windows.
</div>

<script>
const tables = document.querySelectorAll('table');
tables.forEach(tbl => {{
  const tbody = tbl.querySelector('tbody');
  const ths = [...tbl.querySelectorAll('thead th')];
  let lastK = null, lastDir = 1;
  ths.forEach(th => {{
    th.addEventListener('click', () => {{
      const k = th.dataset.k;
      const dir = (k === lastK) ? -lastDir : 1;
      lastK = k; lastDir = dir;
      const rows = [...tbody.querySelectorAll('tr')];
      rows.sort((a, b) => {{
        const va = a.children[ths.indexOf(th)].textContent.trim();
        const vb = b.children[ths.indexOf(th)].textContent.trim();
        let cmp;
        if (k === 'tps_mean' || k === 'solved' || k === 'n' || k === 'attempts_mean') {{
          const na = parseFloat(va); const nb = parseFloat(vb);
          cmp = (isNaN(na) ? -1 : na) - (isNaN(nb) ? -1 : nb);
        }} else {{
          cmp = va.localeCompare(vb);
        }}
        return cmp * dir;
      }});
      rows.forEach(r => tbody.appendChild(r));
    }});
  }});
}});
</script>
</body>
</html>
"""

with open(OUT, "w", encoding="utf-8") as f:
    f.write(page)
print(f"wrote {OUT}: {len(speed_rows)} speed rows, {len(mermaid_rows)} mermaid rows")
