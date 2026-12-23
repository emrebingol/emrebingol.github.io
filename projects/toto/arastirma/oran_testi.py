"""Piyasa mı kalabalık mı? Toto oynanma yüzdeleri ile bahis oranlarını gerçek sonuçlara karşı sınar.

Girdi: oranli.json  -> [{"hafta":11,"mac":"Ev – Dep","sonuc":"1|X|2","oyn":[a,b,c],"oran":[h,d,a],"kaynak":"AvgC"}, ...]
Çıktı: index.html (rapor) ve ekrana özet.
Kullanım: python3 oran_testi.py oranli.json
"""
import json, math, sys, html, random
from datetime import datetime, timezone, timedelta

L = "1X2"
rows = json.load(open(sys.argv[1] if len(sys.argv) > 1 else "oranli.json", encoding="utf-8"))
M = []
for r in rows:
    o, q = r["oran"], r["oyn"]
    if not (o and len(o) == 3 and all(x and x > 1 for x in o) and q and len(q) == 3 and sum(q) > 0):
        continue
    a = [1 / x for x in o]; s = sum(a); p = [x / s for x in a]
    t = sum(q); q = [x / t for x in q]
    M.append({"h": r["hafta"], "mac": r["mac"], "y": L.index(r["sonuc"]), "p": p, "q": q})
n = len(M)
if n < 30:
    sys.exit(f"Yetersiz maç: {n}")
haftalar = sorted({m["h"] for m in M})
rnd = random.Random(11)

def ll(pr, ms):  # ortalama log kaybı (düşük = iyi)
    return -sum(math.log(max(m[pr][m["y"]], 1e-9)) for m in ms) / len(ms)
def brier(pr, ms):
    return sum(sum((m[pr][j] - (j == m["y"])) ** 2 for j in range(3)) for m in ms) / len(ms)
def boot(f, B=2000):
    v = []
    for _ in range(B):
        hs = [rnd.choice(haftalar) for _ in haftalar]          # haftaları yeniden örnekle
        ms = [m for h in hs for m in M if m["h"] == h]
        v.append(f(ms))
    v.sort(); return v[int(.025 * B)], v[int(.975 * B)]

# 1) Genel isabet
llp, llq = ll("p", M), ll("q", M)
bp, bq = brier("p", M), brier("q", M)
dlo, dhi = boot(lambda ms: ll("q", ms) - ll("p", ms))

# 2) Karışım: p_w ∝ p^(1-w) q^w ; w=0 piyasa, w=1 kalabalık
def blend_ll(w, ms):
    t = 0
    for m in ms:
        b = [m["p"][j] ** (1 - w) * max(m["q"][j], 1e-6) ** w for j in range(3)]
        t -= math.log(b[m["y"]] / sum(b))
    return t / len(ms)
grid = [i / 20 for i in range(21)]
def best_w(ms): return min(grid, key=lambda w: blend_ll(w, ms))
w_hat = best_w(M); wlo, whi = boot(best_w, B=400)

# 3) Ayrışma kümeleri (sonuç düzeyinde: her maçın 3 sonucu)
O = [(m["p"][j], m["q"][j], 1 if m["y"] == j else 0) for m in M for j in range(3)]
def kume(ad, f):
    k = [x for x in O if f(x)]
    if not k: return None
    ep = sum(x[0] for x in k) / len(k); eq = sum(x[1] for x in k) / len(k); g = sum(x[2] for x in k) / len(k)
    se = math.sqrt(max(g * (1 - g), 1e-4) / len(k))
    return {"ad": ad, "n": len(k), "p": ep, "q": eq, "g": g, "se": se}
K = [kume("Kalabalık çok fazla oynamış (oynanma ≥ piyasa + 12 puan)", lambda x: x[1] - x[0] >= .12),
     kume("Kalabalık fazla oynamış (+5 ile +12 puan)", lambda x: .05 <= x[1] - x[0] < .12),
     kume("Uyumlu (fark 5 puandan az)", lambda x: abs(x[1] - x[0]) < .05),
     kume("Kalabalık az oynamış (−5 ile −12 puan)", lambda x: -.12 < x[1] - x[0] <= -.05),
     kume("Kalabalık çok az oynamış (oynanma ≤ piyasa − 12 puan)", lambda x: x[1] - x[0] <= -.12)]
K = [k for k in K if k]

# 4) Değer sonuçları (piyasa ÷ oynanma ≥ 1,20): adil oranla oynansaydı lira başına getiri
V = [x for x in O if x[1] > 0 and x[0] / x[1] >= 1.2]
vg = sum(x[2] for x in V) / len(V) if V else 0
vp = sum(x[0] for x in V) / len(V) if V else 0
roi = sum(x[2] / x[0] for x in V) / len(V) if V else 0   # piyasa adil oranıyla 1 TL'lik bahis

kim = "piyasa" if llp < llq else "kalabalık"
anlamli = (dlo > 0) or (dhi < 0)
print(f"{n} maç, {len(haftalar)} hafta: {haftalar}")
print(f"Log kaybı piyasa {llp:.4f} / kalabalık {llq:.4f} (fark kal-piy %95 GA {dlo:+.4f}..{dhi:+.4f}); Brier {bp:.4f} / {bq:.4f}")
print(f"En iyi karışım ağırlığı (kalabalık payı) w={w_hat:.2f} (%95 GA {wlo:.2f}-{whi:.2f})")
for k in K: print(f"  {k['ad']}: n={k['n']} piyasa %{k['p']*100:.1f} oynanma %{k['q']*100:.1f} gelen %{k['g']*100:.1f} ±{196*k['se']:.1f}")
print(f"Değer sonuçları: n={len(V)} piyasa %{vp*100:.1f} gelen %{vg*100:.1f}, adil oranla getiri {roi:.2f}")

# ---------- rapor ----------
e = html.escape
tr = lambda x, d=1: f"{x:.{d}f}".replace(".", ",")
now = datetime.now(timezone(timedelta(hours=3))).strftime("%d.%m.%Y %H:%M")
satirlar = "".join(
    f"<tr><td>{e(k['ad'])}</td><td>{k['n']}</td><td>%{tr(k['p']*100)}</td><td>%{tr(k['q']*100)}</td>"
    f"<td><b>%{tr(k['g']*100)}</b> <small>±{tr(196*k['se'])}</small></td>"
    f"<td>{'piyasa' if abs(k['g']-k['p']) < abs(k['g']-k['q']) else 'kalabalık'}</td></tr>" for k in K)
if anlamli:
    sonuc = f"Piyasa (bahis oranları) maç sonuçlarını kalabalıktan {'daha iyi' if kim=='piyasa' else 'daha kötü'} tahmin etti ve fark istatistiksel olarak anlamlı."
else:
    sonuc = f"Ortalamada {kim} biraz daha iyi tahmin etti, ama fark bu örneklemde istatistiksel olarak anlamlı değil."
if whi <= .25:
    karisim = "Piyasa ihtimaline kalabalığın görüşünü eklemek tahmini iyileştirmiyor: uyumsuzluk sonuç hakkında ek bilgi taşımıyor, yalnızca ikramiye paylaşımı hakkında bilgi taşıyor."
elif wlo >= .25:
    karisim = "Kalabalığın görüşü piyasanın bilmediği bir bilgi taşıyor gibi: ikisini karıştırmak tahmini iyileştiriyor."
else:
    karisim = "Kalabalığın görüşünün ek bilgi taşıyıp taşımadığı bu örneklemde belirsiz; daha çok hafta gerekiyor."
page = f"""<!DOCTYPE html><html lang="tr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Piyasa mı kalabalık mı? · Toto araştırması</title>
<link href="https://fonts.googleapis.com/css2?family=Barlow+Condensed:wght@700&family=Inter:wght@400;600&display=swap" rel="stylesheet">
<style>:root{{color-scheme:light dark;--bg:light-dark(#f4f6f1,#0c1410);--card:light-dark(#fff,#15211a);--ink:light-dark(#13201a,#e7efe9);--mute:light-dark(#5d6b63,#93a39a);--line:light-dark(#dfe6e0,#24342b);--pitch:#0b3d2e;--chalk:#f3f7f2;--acc:#f5c400}}
*{{box-sizing:border-box;min-width:0}}body{{margin:0;background:var(--bg);color:var(--ink);font:15px/1.55 Inter,system-ui,sans-serif}}a{{color:inherit}}
header{{background:var(--pitch);color:var(--chalk);padding:20px 16px 16px}}.wrap{{max-width:820px;margin:0 auto}}h1,h2{{font-family:"Barlow Condensed",sans-serif;line-height:1.05;margin:0}}h1{{font-size:34px}}h2{{font-size:24px;margin:22px 0 8px}}
header p,header a{{color:#cfe0d6;font-size:14px}}main{{padding:8px 16px 40px}}.c{{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:12px}}
.big{{border-left:4px solid var(--acc)}}.tw{{overflow-x:auto}}table{{border-collapse:collapse;width:100%;font-size:13px}}th,td{{padding:7px 6px;border-bottom:1px solid var(--line);text-align:left;vertical-align:top}}th{{color:var(--mute);font-weight:600}}small,.m{{color:var(--mute)}}</style></head>
<body><header><div class="wrap"><a href="../">← Toto bu hafta</a><h1>Piyasa mı kalabalık mı?</h1><p>{n} maç · {len(haftalar)} hafta ({haftalar[0]}–{haftalar[-1]}. haftalar) · hesaplandı {now}</p></div></header>
<main><div class="wrap">
<h2>Sonuç</h2><div class="c big"><p>{e(sonuc)}</p><p>{e(karisim)}</p></div>
<h2>1. Kim daha iyi tahmin etti?</h2><div class="c"><p>Log kaybı (düşük olan iyi): piyasa <b>{tr(llp,3)}</b>, kalabalık <b>{tr(llq,3)}</b>. Brier skoru: piyasa {tr(bp,3)}, kalabalık {tr(bq,3)}.</p>
<p class="m">Farkın %95 güven aralığı (kalabalık − piyasa): {tr(dlo,3)} ile {tr(dhi,3)}. Aralık sıfırı içeriyorsa fark anlamlı değildir.</p></div>
<h2>2. Uyumsuzluk ne anlatıyor?</h2><div class="c tw"><table><thead><tr><th>Durum</th><th>n</th><th>Piyasa</th><th>Oynanma</th><th>Gelen</th><th>Kim yakın</th></tr></thead><tbody>{satirlar}</tbody></table>
<p class="m">Her maçın üç sonucu ayrı sayıldı. "Gelen" o gruptaki sonuçların gerçekleşme oranı; ± değeri %95 güven payı.</p></div>
<h2>3. İkisini karıştırmak işe yarar mı?</h2><div class="c"><p>En iyi tahmin, kalabalığa <b>%{round(w_hat*100)}</b> ağırlık verildiğinde çıkıyor (%95 aralık %{round(wlo*100)}–%{round(whi*100)}). %0 = yalnız piyasa, %100 = yalnız kalabalık.</p></div>
<h2>4. Değerli sonuçlar</h2><div class="c"><p>Piyasa ihtimali oynanmasının 1,2 katı ve üstü olan {len(V)} sonuç: piyasa ortalama %{tr(vp*100)} veriyordu, <b>%{tr(vg*100)}</b>'i geldi. Adil oranla oynansaydı lira başına {tr(roi,2)} geri dönerdi.</p>
<p class="m">Bu, sonucun tahmin değil fiyat ölçüsüdür: Toto'da değer, tutunca ikramiyeyi daha az kişiyle paylaşmak demektir.</p></div>
<h2>Yöntem</h2><div class="c m"><p>Oynanma yüzdeleri: sportotokazan.com (Nesine + Misli ortalaması). Oranlar: football-data.co.uk ortalama kapanış oranları (yoksa açılış), marj çıkarılarak ihtimale çevrildi. Milli maçlar ve Avrupa kupası maçları dosyada olmadığı için dışarıda kaldı. Oynanma yüzdeleri bozuk görünen 17. ve 20. haftalar alınmadı. Güven aralıkları haftalar yeniden örneklenerek hesaplandı.</p></div>
</div></main></body></html>"""
open("index.html", "w", encoding="utf-8").write(page)
print("index.html yazıldı")
