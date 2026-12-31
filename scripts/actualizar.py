"""Descarga cotizaciones y titulares públicos y escribe data/datos.json. Sin claves ni dependencias."""
import json, re, statistics as st, sys, time, unicodedata, urllib.request, urllib.parse
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from zoneinfo import ZoneInfo

RAIZ = Path(__file__).resolve().parent.parent
SALIDA = RAIZ / "data/datos.json"
MAD = ZoneInfo("Europe/Madrid")
AHORA = datetime.now(MAD)
HOY = AHORA.date().isoformat()
AN = json.loads((RAIZ / "data/analisis.json").read_text())
MERCADO = {"^GSPC": "S&P 500", "^IXIC": "Nasdaq", "^IBEX": "Ibex 35", "^STOXX50E": "Euro Stoxx 50",
           "^TNX": "Bono EE. UU. 10 años", "BZ=F": "Petróleo Brent", "GC=F": "Oro", "EURUSD=X": "Euro/dólar"}
SECTORES = {"SOXX": "Semiconductores", "XLF": "Bancos de EE. UU.", "XLE": "Energía", "XLV": "Salud",
            "ITA": "Defensa", "IWM": "Empresas pequeñas", "IGV": "Software", "XLY": "Consumo"}
FEEDS = {
    "Expansión": "https://e00-expansion.uecdn.es/rss/mercados.xml",
    "Google Noticias": "https://news.google.com/rss/search?q=(bolsa+OR+%22Wall+Street%22+OR+%22Ibex+35%22+OR+resultados+empresariales)+when:2d&hl=es&gl=ES&ceid=ES:es",
    "Cinco Días": "https://feeds.elpais.com/mrss-s/pages/ep/site/cincodias.elpais.com/portada",
    "Investing.com": "https://es.investing.com/rss/news_25.rss",
    "CNBC": "https://www.cnbc.com/id/100003114/device/rss/rss.html",
    "MarketWatch": "https://feeds.content.dowjones.io/public/rss/mw_topstories",
}

def baja(url):
    for i in range(3):
        try:
            r = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (radar-bolsa)"})
            return urllib.request.urlopen(r, timeout=20).read()
        except Exception as e:
            err = e; time.sleep(2 * (i + 1))
    raise err

BASES = {e["id"]: e.get("base", AN["base"]) for e in AN["recomendaciones"] + AN["radar"]}
SERIES = {}

def desde(s, dia):
    """Variación desde el último cierre disponible en esa fecha; None si aún no hay sesiones nuevas."""
    serie = SERIES.get(s, {}); f = sorted(serie); b = [x for x in f if x <= dia]
    return round((serie[f[-1]] / serie[b[-1]] - 1) * 100, 1) if b and b[-1] != f[-1] else None

def precio(s):
    u = f"https://query1.finance.yahoo.com/v8/finance/chart/{urllib.parse.quote(s)}?range=1y&interval=1d"
    r = json.loads(baja(u))["chart"]["result"][0]
    off = r["meta"].get("gmtoffset", 0)
    serie = {}
    for t, c in zip(r["timestamp"], r["indicators"]["quote"][0]["close"]):
        d = datetime.fromtimestamp(t + off, timezone.utc).date().isoformat()
        if c is not None and d < HOY:   # solo sesiones ya cerradas
            serie[d] = c
    f = sorted(serie); v = [serie[x] for x in f]
    if len(v) < 30: raise ValueError("serie corta")
    rend = [v[i] / v[i-1] - 1 for i in range(len(v)-61 if len(v) > 61 else 1, len(v)-1)]
    SERIES[s] = serie
    return {"fecha": f[-1], "p": round(v[-1], 4), "mon": r["meta"].get("currency"),
            "d1": round((v[-1]/v[-2]-1)*100, 2), "dif": round(v[-1]-v[-2], 4),
            "m1": round((v[-1]/v[-22]-1)*100, 1), "a1": round((v[-1]/v[0]-1)*100, 1),
            "max": round(max(v), 2), "min": round(min(v), 2),
            "z": round((v[-1]/v[-2]-1) / (st.pstdev(rend) or 1), 2),
            "desde": desde(s, BASES.get(s, AN["base"])),
            "g": [round(x, 3) for x in v[-60:]]}

def plano(t):
    return unicodedata.normalize("NFD", t.lower()).encode("ascii", "ignore").decode()

VACIAS = set("para como este esta tras ante sobre entre desde hasta donde cuando menos bolsa bolsas mercado mercados hoy ayer anos with from that this after stock stocks market markets says will have what your more than here".split())
def claves(t): return {w[:6] for w in re.findall(r"[a-z0-9]{4,}", plano(t)) if w not in VACIAS}

def titulares(nombre, url):
    out = []
    for it in ET.fromstring(baja(url)).iter("item"):
        t = re.sub(r"<[^>]+>", "", it.findtext("title") or "").strip()
        l = (it.findtext("link") or "").strip(); p = it.findtext("pubDate")
        if not (t and l.startswith("http") and p): continue
        try: f = parsedate_to_datetime(p)
        except Exception:
            try: f = datetime.fromisoformat(p.replace("Z", "+00:00"))
            except Exception: continue
        if f.tzinfo is None: f = f.replace(tzinfo=timezone.utc)
        medio = (it.findtext("source") or nombre).strip()
        if t.endswith(" - " + medio): t = t[: -len(medio) - 3]
        out.append({"t": t[:180], "u": l, "m": medio, "f": f.astimezone(MAD).isoformat(timespec="minutes")})
    return out

def de_empresa(e):
    q = urllib.parse.quote(f'"{e["n"]}" (stock OR shares OR acciones OR results) when:21d')
    r = titulares(e["n"], f"https://news.google.com/rss/search?q={q}&hl=en-US&gl=US&ceid=US:en")
    nombre = plano(e["n"]).split()[0]
    r = [x for x in r if nombre in plano(x["t"])]
    unicos = {}
    for x in sorted(r, key=lambda x: x["f"], reverse=True):
        if not RUIDO.search(x["t"]): unicos.setdefault(plano(x["t"])[:40], x)
    return list(unicos.values())[:2]

MEDIOS = re.compile(r"expansi|economista|cinco d|el pa[ií]s|europa press|infobae|bolsaman|investing|reuters|bloomberg|\befe\b|la vanguardia|el mundo|\babc\b|el confidencial|estrategias de|capital|invertia|el espa[ñn]ol|la raz|forbes|yahoo|finanzas\.com", re.I)
RUIDO = re.compile(r"call \(|put \(|share price$|market cap|stock price, news|\bindia\b", re.I)

def intenta(fn, *a):
    try: return fn(*a)
    except Exception as e:
        print("FALLO", a[0], type(e).__name__, str(e)[:120]); return None

def main():
    prev = json.loads(SALIDA.read_text()) if SALIDA.exists() else {}
    ids = [e["id"] for e in AN["recomendaciones"] + AN["radar"]]
    simb = list(dict.fromkeys([*MERCADO, *SECTORES, *ids]))
    with ThreadPoolExecutor(4) as ex:
        res = dict(zip(simb, ex.map(lambda s: intenta(precio, s), simb)))
        fichas = AN["recomendaciones"] + AN["radar"]
        propias = {e["id"]: r for e, r in zip(fichas, ex.map(lambda e: intenta(de_empresa, e), fichas)) if r}
        notic = list(ex.map(lambda x: intenta(titulares, *x), FEEDS.items()))
    nuevos = {s: p for s, p in res.items() if p}
    if len(nuevos) < len(simb) / 2: sys.exit("Demasiados fallos: no se toca datos.json")
    precios = {s: nuevos.get(s) or prev.get("precios", {}).get(s) for s in simb}
    precios = {s: p for s, p in precios.items() if p}
    if "^GSPC" in SERIES:
        for s in ids:
            if s in nuevos: precios[s]["spd"] = desde("^GSPC", BASES[s])
    sp = precios.get("^GSPC", {})
    dia = sp.get("fecha")
    nombres = {**MERCADO, **SECTORES}
    mov = sorted((s for s in nombres if s in nuevos and nuevos[s]["fecha"] == dia), key=lambda s: -abs(nuevos[s]["z"]))[:3]
    # titulares del día anterior; se agrupan los que cuentan lo mismo
    ayer = (AHORA.date() - timedelta(days=1)).isoformat()
    todos = [n for l in notic if l for n in l if n["m"] in FEEDS or MEDIOS.search(n["m"])]
    sel = [n for n in todos if n["f"][:10] == ayer]
    if len(sel) < 6: sel = [n for n in todos if n["f"] >= (AHORA - timedelta(hours=48)).isoformat()]
    grupos = []
    for n in sorted(sel, key=lambda n: n["f"], reverse=True):
        k = claves(n["t"])
        for g in grupos:
            if len(k & g["k"]) >= 3 and len(k & g["k"]) / max(1, min(len(k), len(g["k"]))) >= .4:
                if n["m"] not in [x["m"] for x in g["n"]]: g["n"].append(n)
                break
        else: grupos.append({"k": k, "n": [n]})
    tema = re.compile(r"bolsa|ibex|acci|wall st|nasdaq|fed\b|bce|tipos|inflaci|resultad|benefici|chip|petrol|bono|banco|empresa|stock|rate|inflation|earning|oil|treasur|nvidia|tariff|arancel|opa\b|econom")
    grupos.sort(key=lambda g: (-len(g["n"]), not tema.search(plano(g["n"][0]["t"]))))
    buenos = [g for g in grupos if tema.search(plano(g["n"][0]["t"]))]
    if len(buenos) >= 5: grupos = buenos
    elegidas, por = [], {}
    for g in grupos:
        m = g["n"][0]["m"]
        if por.get(m, 0) >= 2: continue
        por[m] = por.get(m, 0) + 1
        elegidas.append({"t": g["n"][0]["t"], "u": g["n"][0]["u"], "m": [x["m"] for x in g["n"]]})
        if len(elegidas) == 8: break
    datos = {"hecho": AHORA.isoformat(timespec="minutes"), "dia": dia, "noticias_dia": ayer,
             "nombres": nombres, "mercado": list(MERCADO), "sectores": list(SECTORES),
             "movimientos": mov, "precios": precios, "empresas": propias or prev.get("empresas", {}), "noticias": elegidas or prev.get("noticias", [])}
    SALIDA.write_text(json.dumps(datos, ensure_ascii=False, separators=(",", ":")))
    print("OK", len(nuevos), "de", len(simb), "precios;", len(todos), "titulares leídos;", len(elegidas), "elegidos; sesión", dia)

if __name__ == "__main__": main()
