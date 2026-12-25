"""RSS akışlarını toplar, tek JSON dosyasına yazar.
Kullanım: python topla.py ESKI.json YENI.json [kaynaklar.json]
"""
import calendar, hashlib, html, json, re, sys, time, urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit
import feedparser

SIMDI = int(time.time())
GUN = 86400
AZAMI = {"yz": 350, "tek": 400, "urun": 250}
YZ = re.compile(r"\b(AI|A\.I\.|AGI|LLMs?|GPT\S*|ChatGPT|OpenAI|Anthropic|Claude|Gemini|DeepMind|Copilot|Mistral|DeepSeek|xAI|Grok|"
                r"chatbots?|machine learning|neural|agentic|yapay zek[aâ]\w*)\b", re.I)
DUR = set("the a an and or of to in on for with from by at is are was be its it this that as new how why what will has have you your "
          "says said after over into more than can now just about up out not but their they his her who we us our gets get "
          "ve ile bir bu için olarak yeni daha da de".split())


def indir(url):
    r = urllib.request.Request(url, headers={
        "User-Agent": "Mozilla/5.0 (compatible; HaberMasasi/1.0; +https://emrebingol.github.io/projects/haber/)",
        "Accept": "application/rss+xml, application/atom+xml, application/xml, text/xml, */*;q=0.5"})
    with urllib.request.urlopen(r, timeout=25) as y:
        return y.read(8_000_000)


def duz(s, n):
    s = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", s or "", flags=re.S | re.I)
    s = html.unescape(html.unescape(re.sub(r"<[^>]+>", " ", s)))
    s = re.sub(r"<[^>]+>", " ", s)
    s = re.sub(r"\s+", " ", s).strip()
    s = re.sub(r"\s*(The post .{0,200} appeared first on .*|\[(…|\.\.\.)\]|Read (the )?full (story|article).*|Continue reading.*)$", "", s)
    return s if len(s) <= n else s[:n].rsplit(" ", 1)[0].rstrip(",;:.–- ") + "…"


def temiz_link(u):
    p = urlsplit((u or "").strip())
    if p.scheme not in ("http", "https") or not p.netloc:
        return None
    q = [(k, v) for k, v in parse_qsl(p.query, keep_blank_values=True) if not k.lower().startswith("utm_")]
    return urlunsplit((p.scheme, p.netloc, p.path, urlencode(q), ""))


def oku(k):
    hata = "?"
    for url in k["url"]:
        try:
            f = feedparser.parse(indir(url))
            cik = []
            for e in f.entries[:60]:
                link, bas = temiz_link(e.get("link")), duz(e.get("title"), 220)
                if not link or not bas:
                    continue
                t = e.get("published_parsed") or e.get("updated_parsed")
                t = min(calendar.timegm(t), SIMDI) if t else None
                oz = "" if k["ad"] == "Hacker News" else duz(e.get("summary"), 180)
                h = {"id": hashlib.sha1(link.encode()).hexdigest()[:12], "b": bas, "o": "" if oz == bas else oz,
                     "u": link, "k": k["ad"], "c": k["kat"], "t": t}
                if k["ad"] == "Hacker News" and str(e.get("comments", "")).startswith("https://news.ycombinator.com/"):
                    h["y"] = e["comments"]
                if k.get("dil"):
                    h["d"] = k["dil"]
                if h["c"] == "tek" and YZ.search(bas):
                    h["c"] = "yz"
                cik.append(h)
            if cik:
                return k["ad"], cik, None
            hata = "akış boş"
        except Exception as x:
            hata = f"{type(x).__name__}: {x}"[:140]
    return k["ad"], [], hata


def sozler(b):
    return {w for w in re.findall(r"[a-z0-9çğıöşü]+", b.lower().replace("’s", "").replace("'s", "")) if len(w) > 1 and w not in DUR}


def grupla(hs):
    """Farklı kaynaklarda çıkan aynı haberi, başlık benzerliğiyle tek gruba alır."""
    gruplar = []
    for h in sorted(hs, key=lambda h: h["t"]):
        h.pop("g", None)
        if h["c"] == "urun":
            continue
        s = sozler(h["b"])
        for g in gruplar:
            if h["t"] - g[0]["t"] > 2 * GUN or any(x["k"] == h["k"] for x in g):
                continue
            ilk = sozler(g[0]["b"])
            ort = len(s & ilk)
            if ort >= 3 and ort / len(s | ilk) >= 0.4:
                g.append(h)
                break
        else:
            gruplar.append([h])
    for g in gruplar:
        if len(g) > 1:
            for h in g:
                h["g"] = g[0]["id"]


def main(eski, yeni, ayar):
    A = json.loads(Path(ayar).read_text("utf-8"))
    try:
        E = json.loads(Path(eski).read_text("utf-8"))
    except Exception:
        E = {}
    adlar = {k["ad"] for k in A["kaynaklar"]}
    hepsi = {h["id"]: h for h in E.get("haberler", []) if h["k"] in adlar}
    durum, eski_durum = [], {d["ad"]: d for d in E.get("kaynaklar", [])}
    with ThreadPoolExecutor(8) as p:
        for ad, hs, hata in p.map(oku, A["kaynaklar"]):
            for h in hs:
                o = hepsi.get(h["id"])
                h["e"] = o["e"] if o else SIMDI
                h["t"] = h["t"] or (o["t"] if o else SIMDI)
                if not (o and o["k"] != ad):
                    hepsi[h["id"]] = h
            durum.append({"ad": ad, "ok": not hata, "n": len(hs), "hata": hata,
                          "son": SIMDI if not hata else eski_durum.get(ad, {}).get("son")})
            print(f"{'OK  ' if not hata else 'HATA'} {ad}: {len(hs)} {hata or ''}")
    if not any(d["ok"] for d in durum):
        sys.exit("Hiçbir kaynak okunamadı; eski veri korunuyor.")
    cik = []
    for c, v in A["kategoriler"].items():
        hs = [h for h in hepsi.values() if h["c"] == c and SIMDI - h["t"] < v["gun"] * GUN]
        cik += sorted(hs, key=lambda h: -h["t"])[:AZAMI[c]]
    grupla(cik)
    cik.sort(key=lambda h: -h["t"])
    Path(yeni).write_text(json.dumps({"guncel": SIMDI, "kategoriler": {c: v["ad"] for c, v in A["kategoriler"].items()},
                                      "kaynaklar": durum, "haberler": cik}, ensure_ascii=False, separators=(",", ":")), "utf-8")
    print(len(cik), "haber,", len({h["g"] for h in cik if "g" in h}), "ortak haber")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else Path(__file__).with_name("kaynaklar.json"))
