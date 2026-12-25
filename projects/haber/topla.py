"""RSS akışlarını toplar, tek JSON dosyasına yazar.
Kullanım: python topla.py ESKI.json YENI.json [kaynaklar.json]
"""
import calendar, hashlib, html, json, math, re, sys, time, urllib.request
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit
import feedparser

SIMDI = int(time.time())
GUN = 86400
AZAMI = {"yz": 350, "tek": 400, "urun": 250}
YZ = re.compile(r"\b(AI|A\.I\.|AGI|LLMs?|GPT\S*|ChatGPT|OpenAI|Anthropic|Claude|Gemini|DeepMind|Copilot|Mistral|DeepSeek|xAI|Grok|"
                r"chatbots?|machine learning|neural|agentic|yapay zek[aâ]\w*)\b", re.I)
ALISVERIS = re.compile(r"\b(coupons?|promo codes?|deals?\b.*(\$|% off|sale)|% off|percent off|gift guide|digital gifts|gift ideas|\$\d+ off|discount codes?|best .* \(20\d\d\))", re.I)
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
    s = re.sub(r"^((Watch|Listen)( and \w+)? now\s*(\(.*?\))?\s*(\|\s*)?)+", "", s)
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
                if not link or not bas or (k["kat"] == "tek" and ALISVERIS.search(bas)):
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


ESLE = {"dutch": "netherland", "halt": "stop", "ban": "stop", "banned": "stop", "block": "stop", "first": "ilk"}


def sozler(b):
    cik = set()
    for w in re.findall(r"[a-z0-9çğıöşü]+(?:[.-][a-z0-9]+)*", re.sub(r"[’'](s|t|re|ll|ve|d)\b", "", b.lower())):
        if len(w) < 2 or w in DUR:
            continue
        if len(w) > 4 and w.isascii():
            w = re.sub(r"(ing|ed|es|s)$", "", w)
        cik.add(ESLE.get(w, w))
    return cik


def grupla(hs):
    """Farklı kaynaklarda çıkan aynı haberi, başlıktaki ayırt edici ortak kelimelerle tek gruba alır."""
    hs = sorted(hs, key=lambda h: h["t"])
    S = {h["id"]: sozler(h["b"]) for h in hs}
    say = Counter(w for s in S.values() for w in s)

    def agir(ws):
        return sum(math.log((len(hs) + 1) / say[w]) for w in ws)

    def ayni(h, x):
        s, o = S[h["id"]], S[x["id"]]
        return x["k"] != h["k"] and len(s & o) >= 3 and agir(s & o) >= 0.45 * min(agir(s), agir(o))

    gruplar = []
    for h in hs:
        h.pop("g", None)
        if h["c"] == "urun":
            continue
        for g in gruplar:
            if h["t"] - g[0]["t"] <= 2 * GUN and any(ayni(h, x) for x in g):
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
        say = Counter()
        for h in sorted(hs, key=lambda h: -h["t"])[:AZAMI[c]]:
            say[h["k"]] += 1
            if (c != "urun" or say[h["k"]] <= 15) and not (c == "tek" and ALISVERIS.search(h["b"])):
                cik.append(h)
    grupla(cik)
    cik.sort(key=lambda h: -h["t"])
    Path(yeni).write_text(json.dumps({"guncel": SIMDI, "kategoriler": {c: v["ad"] for c, v in A["kategoriler"].items()},
                                      "kaynaklar": durum, "haberler": cik}, ensure_ascii=False, separators=(",", ":")), "utf-8")
    print(len(cik), "haber,", len({h["g"] for h in cik if "g" in h}), "ortak haber")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else Path(__file__).with_name("kaynaklar.json"))
