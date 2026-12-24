"""Tussentijdse analyse dec 2026: rekent per bot het resultaat uit op basis van de fills.
Gebruik: python3 rapporten/data/analyse_2026-12.py   (vanuit de hoofdmap van de repo)
Zelfde rekenregel als het dashboard: gemiddelde aankoopprijs, winst/verlies bij elke verkoop."""
import json, subprocess, os
from collections import defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
bots = json.loads(subprocess.run(["node", "-e", "global.window={};require('./docs/bots.js');console.log(JSON.stringify(window.BOTS))"],
                                 capture_output=True, text=True, check=True).stdout)
norm = lambda s: s.replace("/", "").upper()
bot_of = {norm(s): b["name"] for b in bots for s in b["symbols"]}

fills = []
for line in open(os.path.join(HERE, "fills_2026-11-12_2026-12-23.txt")):
    if line.startswith("#") or not line.strip():
        continue
    d, t, sym, side, q, p = line.split()
    fills.append({"t": d + t, "sym": sym, "side": side, "q": float(q), "p": float(p)})
fills.sort(key=lambda f: f["t"])
pos = {}
for line in open(os.path.join(HERE, "positions_2026-12-24.txt")):
    if line.startswith("#") or not line.strip():
        continue
    s, q, p = line.split()
    pos[s] = (float(q), float(p))

# per aandeel: gemiddelde kostprijs, round trips
st = defaultdict(lambda: {"q": 0.0, "cost": 0.0, "real": 0.0, "trip": 0.0, "trips": [], "buys": 0.0, "first": None})
for f in fills:
    s = st[f["sym"]]
    s["first"] = s["first"] or f["t"]
    if f["side"] == "B":
        s["q"] += f["q"]; s["cost"] += f["q"] * f["p"]; s["buys"] += f["q"] * f["p"]
    else:
        avg = s["cost"] / s["q"]
        sold = min(f["q"], s["q"])
        pnl = (f["p"] - avg) * sold
        s["real"] += pnl; s["trip"] += pnl; s["cost"] -= avg * sold; s["q"] -= sold
        if s["q"] < 1e-6:
            s["trips"].append(s["trip"]); s["trip"] = 0.0; s["q"] = 0.0; s["cost"] = 0.0

out = {}
for b in bots:
    r = {"realized": 0.0, "unreal": 0.0, "open_value": 0.0, "trips": [], "first": None, "buys": 0}
    for sym in b["symbols"]:
        k = norm(sym)
        s = st.get(k)
        if s:
            r["realized"] += s["real"]; r["trips"] += s["trips"]
            r["first"] = min(filter(None, [r["first"], s["first"]])) if r["first"] else s["first"]
            if k in pos:
                q, p = pos[k]
                r["open_value"] += q * p
                r["unreal"] += q * p - s["cost"]
    r["total"] = r["realized"] + r["unreal"]
    t = r["trips"]
    wins = [x for x in t if x > 0]; losses = [x for x in t if x <= 0]
    r.update(n_trips=len(t), wins=len(wins), winrate=(len(wins) / len(t) if t else None),
             avg_win=(sum(wins) / len(wins) if wins else None), avg_loss=(sum(losses) / len(losses) if losses else None),
             worst=(min(t) if t else None), best=(max(t) if t else None),
             profit_factor=(sum(wins) / -sum(losses) if losses and sum(losses) < 0 else None),
             pct=r["realized"] / b["budget"] + r["unreal"] / b["budget"])
    out[b["name"]] = r

# Benchmark-vergelijking: VOO van de start van elke bot tot nu (24 dec, 677.391)
VOO_NOW = 677.391
VOO_START = {"1112": 693.92, "1113": 695.046, "1117": 678.29}   # slot 12 nov, aankoop Benchmark 13 nov, slot 16 nov (IEX-dagkoersen)
start_key = {"Trendbot": "1112", "Scalper": "1112", "Benchmark": "1113", "Dip-koper": "1113", "Sector-rotatie": "1113",
             "Crypto-trend": "1113", "Crypto-mix": "1117", "Dual momentum": "1117", "Hefboom-trend": "1117", "Momentum-jager": "1117"}
fees = [0.01,0.05,0.04,0.01,0.08,0.01,0.05,0.01,0.01,0.07,0.01,0.07,0.02,0.01,0.03,0.01,0.01,0.02,0.01,0.09,0.01,0.09,0.01,0.01,
        0.04,0.01,0.04,0.01,0.12,0.01,0.07,0.01,0.12,0.02,0.01,0.01,0.01,0.01,0.06,0.01,0.02,0.01,0.05,0.01,0.04]

print(f"{'Bot':16}{'Totaal':>10}{'%budget':>9}{'VOO zelfde periode':>20}{'Verschil':>10}{'Trips':>7}{'Win%':>7}{'Gem.winst':>10}{'Gem.verlies':>12}{'Slechtste':>10}{'PF':>6}")
for name, r in out.items():
    voo = VOO_NOW / VOO_START[start_key[name]] - 1
    r["voo"] = voo; r["vs_voo"] = r["pct"] - voo
    f = lambda v, fmt: (fmt % v) if v is not None else "-"
    print(f"{name:16}{r['total']:>10.2f}{r['pct']*100:>8.2f}%{voo*100:>19.2f}%{r['vs_voo']*100:>9.2f}%{r['n_trips']:>7}"
          f"{f(r['winrate'] and r['winrate']*100, '%.0f'):>7}{f(r['avg_win'], '%.2f'):>10}{f(r['avg_loss'], '%.2f'):>12}{f(r['worst'], '%.2f'):>10}{f(r['profit_factor'], '%.2f'):>6}")
tot = sum(r["total"] for r in out.values())
print(f"\nTotaal alle bots: {tot:.2f}   regelgeld/fees: {-sum(fees):.2f}   samen: {tot - sum(fees):.2f}")
print("Accountwaarde volgens Alpaca: 99773.34 -> verschil met start: -226.66")
json.dump({k: {kk: vv for kk, vv in v.items() if kk != "trips"} | {"trips": v["trips"]} for k, v in out.items()},
          open(os.path.join(HERE, "resultaten_2026-12.json"), "w"), indent=1)
