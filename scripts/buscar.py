"""Busca empresas nicho aplicando los cinco filtros a cuentas públicas. Escribe data/radar.json."""
import json, sys, urllib.parse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from actualizar import AHORA, AN, HOY, RAIZ, baja, intenta, precio

SALIDA = RAIZ / "data/radar.json"
CADA_DIAS, CUANTAS = 1, 8
LISTAS = ["growth_technology_stocks", "small_cap_gainers", "aggressive_small_caps", "undervalued_growth_stocks"]
# Lista de partida: tecnología especializada. Se amplía sola con las listas públicas de arriba.
SEMILLA = """OSS MASS GUER IONQ RGTI QBTS QUBT RKLB LUNR RDW PL BKSY SPIR ASTS KTOS AVAV ONDS RCAT UMAC POET LITE AAOI COHR
LASR LPTH AEHR CAMT NVTS INDI AMBA CEVA SITM CRDO ALAB MXL PDFS ACLS ICHR UCTT NVEC MPTI BKTI POWL AMSC NNE OKLO SMR LEU ASPI
EOSE FLNC ENVX AMPX QS SLDP BE SES SERV SYM CGNX OUST HSAI ARBE MVIS KOPN VUZI IRTC TMDX PRCT AXGN SIBN GKOS BFLY HYPR CLPT TEM
QSI PACB TXG SOUN BBAI INOD APLD MP USAR ATOM SSYS PRLB MITK INTT ASYS PLAB VECO COHU FORM ONTO NVMI CLFD ADTN GILT SATL VSAT
JEN.DE DNR.MI SOI.PA ALRIB.PA ELG.DE AIXA.DE SMHN.DE LPK.DE BESI.AS EXA.PA EXENS.PA R3NK.DE HAG.DE OHB.DE MELE.BR XFAB.PA IBAB.BR""".split()
TIPOS = ["TotalRevenue", "GrossProfit", "Goodwill", "CashCashEquivalentsAndShortTermInvestments", "FreeCashFlow", "DilutedAverageShares", "OperatingRevenue", "CostOfRevenue", "BasicAverageShares", "OrdinarySharesNumber", "ShareIssued"]
FUERA = ("Biotechnology", "Drug", "Shell", "Bank", "Insurance", "REIT", "Capital Markets", "Credit", "Asset Management", "Oil", "Gold", "Real Estate")
SECTOR = {"Semiconductors": "Semiconductores", "Semiconductor Equipment & Materials": "Equipos y materiales para chips", "Aerospace & Defense": "Defensa y espacio",
 "Medical Devices": "Aparatos médicos", "Medical Instruments & Supplies": "Instrumental médico", "Scientific & Technical Instruments": "Instrumentos científicos",
 "Computer Hardware": "Hardware informático", "Electronic Components": "Componentes electrónicos", "Communication Equipment": "Equipos de comunicaciones",
 "Software - Application": "Software", "Software - Infrastructure": "Software de infraestructura", "Information Technology Services": "Servicios informáticos",
 "Electrical Equipment & Parts": "Equipos eléctricos", "Specialty Industrial Machinery": "Maquinaria especializada", "Diagnostics & Research": "Diagnóstico e investigación",
 "Health Information Services": "Tecnología sanitaria", "Solar": "Solar", "Uranium": "Uranio", "Other Industrial Metals & Mining": "Metales especiales", "Specialty Chemicals": "Química especializada",
 "Consumer Electronics": "Electrónica de consumo", "Auto Parts": "Componentes para coches", "Internet Content & Information": "Internet", "Utilities - Independent Power Producers": "Energía"}

def lista(i):
    q = json.loads(baja(f"https://query1.finance.yahoo.com/v1/finance/screener/predefined/saved?scrIds={i}&count=100"))["finance"]["result"][0]["quotes"]
    return [x["symbol"] for x in q if 5e7 < (x.get("marketCap") or 0) < 1e10 and x.get("quoteType") == "EQUITY"]

def cuentas(s):
    u = (f"https://query1.finance.yahoo.com/ws/fundamentals-timeseries/v1/finance/timeseries/{s}?symbol={s}&type="
         + ",".join("quarterly" + t for t in TIPOS) + f"&period1={int(AHORA.timestamp()) - 86400*640}&period2={int(AHORA.timestamp())}")
    out = {t: {} for t in TIPOS}
    for r in json.loads(baja(u))["timeseries"]["result"]:
        k = r["meta"]["type"][0]
        for x in r.get(k) or []:
            if x: out[k[9:]][x["asOfDate"][:7]] = x["reportedValue"]["raw"]
    # Yahoo no siempre rellena el mismo campo
    if not c_ok(out["TotalRevenue"]):
        g, k = out["GrossProfit"], out["CostOfRevenue"]
        out["TotalRevenue"] = out["OperatingRevenue"] if c_ok(out["OperatingRevenue"]) else {m: g[m] + k[m] for m in g if m in k}
    for t in ("OrdinarySharesNumber", "ShareIssued", "BasicAverageShares"):
        if not c_ok(out["DilutedAverageShares"]): out["DilutedAverageShares"] = out[t]
    return out

def c_ok(d): return len(d) >= 4

def hace_un_ano(serie, mes):
    a, m = map(int, mes.split("-"))
    for d in (0, 1, -1):   # algunos trimestres fiscales se mueven un mes
        i = (a - 1) * 12 + m - 1 + d
        v = serie.get(f"{i // 12}-{i % 12 + 1:02d}")
        if v is not None: return v

MOTIVOS = Counter()
def no(m): MOTIVOS[m] += 1

def evalua(s):
    c = cuentas(s); v = c["TotalRevenue"]
    if not v: return no("sin ventas trimestrales")
    mes = max(v); ant = hace_un_ano(v, mes)
    meses = (AHORA.year - int(mes[:4])) * 12 + AHORA.month - int(mes[5:])
    if not ant or ant <= 0 or v[mes] <= 0 or meses > 7: return no(f"sin comparación anual ({len(v)} trim.)")
    crece = (v[mes] / ant - 1) * 100
    if crece < 25: return no("crece poco")
    margen = c["GrossProfit"].get(mes); margen = margen / v[mes] * 100 if margen is not None else None
    if v[mes] < 5e6 or margen is None or margen < 20: return no("ventas o margen bajos")
    gw = c["Goodwill"]; g1, g0 = gw.get(mes), hace_un_ano(gw, mes)
    if g1 and g0 is None and len(gw) < 4: compra = None
    else: compra = (g1 or 0) - (g0 or 0) > .05 * ant * 4
    ult = [v[k] for k in sorted(v)]
    salto = max(b / a for a, b in zip(ult, ult[1:]) if a > 0)   # cambio brusco: compra, venta de división o dato raro
    f1 = "si" if compra is False and salto < 1.6 else "duda"
    fcl = [c["FreeCashFlow"][k] for k in sorted(c["FreeCashFlow"])[-4:]]
    caja = c["CashCashEquivalentsAndShortTermInvestments"].get(mes)
    anual = sum(fcl) / len(fcl) * 4 if len(fcl) >= 2 else None
    if anual is None or caja is None: f3, anos = "duda", None
    elif anual >= 0: f3, anos = "si", None
    else: anos = caja / -anual; f3 = "si" if anos >= 2 else "no"
    a1, a0 = c["DilutedAverageShares"].get(mes), hace_un_ano(c["DilutedAverageShares"], mes)
    dil = (a1 / a0 - 1) * 100 if a1 and a0 else None
    f4 = "duda" if dil is None or 8 < dil <= 15 else "si" if dil <= 8 else "no"
    if "no" in (f3, f4): return no("sin caja" if f3 == "no" else "emite acciones")
    p = precio(s)
    if p["a1"] >= 300 or p["p"] < 1 or (a1 and not 5e7 < a1 * p["p"] < 5e9): return no("precio o tamaño")
    s5 = [f1, "si", f3, f4, "si"]
    pts = 20 * s5.count("si") + min(crece, 100) / 4 + min(margen, 80) / 8 + (5 if anual and anual > 0 else 0) - max(0, p["m1"] - 30) / 5
    vale = a1 * p["p"] if a1 else None
    pts += 8 if vale and vale < 1e9 else 4 if vale and vale < 2.5e9 else 0
    return {"id": s, "vale": vale, "s": s5, "pts": round(pts, 1), "mes": mes, "ventas": v[mes], "crece": round(crece, 1), "margen": round(margen, 1),
            "caja": caja, "anual": anual, "anos": round(anos, 1) if anos else None, "dil": round(dil, 1) if dil is not None else None, "p": p}

def quien(s):
    for q in json.loads(baja(f"https://query1.finance.yahoo.com/v1/finance/search?q={urllib.parse.quote(s)}&quotesCount=5&newsCount=0"))["quotes"]:
        if q.get("symbol") == s: return {"n": q.get("longname") or q.get("shortname") or s, "i": q.get("industry") or ""}
    return {"n": s, "i": ""}

def main():
    prev = json.loads(SALIDA.read_text()) if SALIDA.exists() else {}
    if prev and "--ya" not in sys.argv and (AHORA.date() - datetime.fromisoformat(prev["hecho"]).date()).days < CADA_DIAS:
        return print("Reciente: no toca buscar")
    escritas = {e["id"] for e in AN["recomendaciones"]}
    uni = list(dict.fromkeys(SEMILLA + [s for i in LISTAS for s in intenta(lista, i) or []]))
    uni = [s for s in uni if s not in escritas]
    fallos = []
    def prueba(s):
        try: return evalua(s)
        except Exception as e: fallos.append(f"{s}:{type(e).__name__}"); return None
    with ThreadPoolExecutor(3) as ex: r = [x for x in ex.map(prueba, uni) if x]
    print(len(uni), "miradas,", len(fallos), "con fallo,", len(r), "pasan;", " ".join(fallos[:25]), dict(MOTIVOS))
    if not r: sys.exit("Nadie pasa: se queda el radar anterior")
    if len(fallos) > len(uni) / 3: sys.exit("Demasiados fallos: se queda el radar anterior")
    antes = {e["id"]: e for e in prev.get("empresas", [])}
    top = []
    for e in sorted(r, key=lambda e: -e["pts"]):
        q = intenta(quien, e["id"]) or {"n": e["id"], "i": ""}
        if any(f in q["i"] for f in FUERA): continue
        e.update(n=q["n"], q=SECTOR.get(q["i"], q["i"]), alta=antes.get(e["id"], {}).get("alta", HOY))
        a = antes.get(e["id"])
        e["cuentas_f"] = None if not a else HOY if a["mes"] != e["mes"] else a.get("cuentas_f"); top.append(e)
        if len(top) == CUANTAS: break
    ids = {e["id"] for e in top}; pasan = {e["id"] for e in r}
    salen = [{"id": i, "n": e["n"], "f": HOY, "x": "Sigue pasando los filtros, pero hay otras mejores." if i in pasan else "Ya no pasa los filtros."} for i, e in antes.items() if i not in ids]
    SALIDA.write_text(json.dumps({"hecho": AHORA.isoformat(timespec="minutes"), "miradas": len(uni) - len(fallos), "pasan": len(r), "empresas": top,
                                  "salen": (salen + prev.get("salen", []))[:10]}, ensure_ascii=False, separators=(",", ":")))
    for e in top: print(e["id"], e["n"], "|", e["q"], e["pts"], e["s"], e["mes"], e["ventas"], e["crece"], e["margen"], e["caja"], e["anual"], e["dil"], e["p"]["m1"], e["p"]["a1"], round((e["vale"] or 0)/1e6))

if __name__ == "__main__": main()
