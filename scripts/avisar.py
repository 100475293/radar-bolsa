"""Convierte los datos del día en novedades del radar y las recomendaciones. Escribe data/avisos.json."""
import json
from actualizar import AHORA, AN, HOY, RAIZ

def lee(f): return json.loads((RAIZ / "data" / f).read_text())
def pc(x): return f"{abs(x):.0f}%"

def novedades(D, R, hoy):
    out, dia = [], D["dia"]
    recs = {e["id"] for e in AN["recomendaciones"]}
    def pon(tipo, i, n, t, x): out.append({"tipo": tipo, "id": i, "n": n, "t": t, "x": x, "en": "recs" if i in recs else "radar"})
    for e in R["empresas"]:
        if e["alta"] == hoy:
            pon("mirar", e["id"], e["n"], "entra en el radar", f"Vende un {pc(e['crece'])} más que hace un año y cumple {e['s'].count('si')} de los 5 filtros. Antes de nada, comprueba de cuántos clientes depende.")
        elif e.get("cuentas_f") == hoy:
            pon("mirar", e["id"], e["n"], "presenta cuentas nuevas", f"Sigue pasando los filtros: vende un {pc(e['crece'])} más que hace un año.")
    for e in R["salen"]:
        if e["f"] == hoy: pon("ojo", e.get("id"), e["n"], "sale del radar", e["x"])
    vistas = {}
    for e in R["empresas"]: vistas[e["id"]] = (e["n"], e["p"], None)
    for e in AN["radar"] + AN["recomendaciones"]:
        if D["precios"].get(e["id"]): vistas[e["id"]] = (e["n"], D["precios"][e["id"]], e.get("v"))
    for i, (n, p, v) in vistas.items():
        # solo la última sesión, y solo si el movimiento es raro para esa empresa
        if p["fecha"] < dia: continue
        raro = abs(p["z"]) >= 2
        if p["d1"] <= -7 and raro: pon("ojo", i, n, f"cae un {pc(p['d1'])} en un día", "Busca el motivo antes de pensar que está barata: puede haber cambiado algo en el negocio.")
        elif p["d1"] >= 7 and raro: pon("ojo", i, n, f"sube un {pc(p['d1'])} en un día", "Mira qué la ha movido. Después de un salto así es fácil llegar tarde.")
        elif v != "pasar" and p["p"] <= p["min"] * 1.02 and p["d1"] < 0: pon("mirar", i, n, "toca su precio más bajo en un año", "Si el negocio sigue igual, es buen momento para releer su ficha. Si ha empeorado, no.")
    return sorted(out, key=lambda x: x["tipo"] != "mirar")[:8]

if __name__ == "__main__":
    l = novedades(lee("datos.json"), lee("radar.json"), HOY)
    (RAIZ / "data/avisos.json").write_text(json.dumps({"hecho": AHORA.isoformat(timespec="minutes"), "lista": l}, ensure_ascii=False, separators=(",", ":")))
    print("avisos:", [(x["n"], x["t"]) for x in l])
