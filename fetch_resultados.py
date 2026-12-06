"""
fetch_resultados.py
-------------------
Consulta la API Jolpica y guarda solo lo necesario:
- Top 11 de la carrera
- Vuelta rápida
- Posición de Colapinto

Si Jolpica todavía no cargó una carrera que ya se corrió (suele tardar horas),
la toma de OpenF1, que la tiene apenas termina. Cuando Jolpica la carga, el
resultado de Jolpica reemplaza al de OpenF1 (y si difiere, se avisa como
cualquier corrección).
"""

import json
import re
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

from f1.avisos import anotar
from f1.config import CALENDARIO
from f1.consola import configurar_salida_utf8
from f1.normalizacion import normalizar_nombre_carrera

ARCHIVO_RESULTADOS = Path("resultados.json")
BASE_URL = "https://api.jolpi.ca/ergast/f1/2026"
OPENF1_URL = "https://api.openf1.org/v1"

COLAPINTO_NUMBER = "43"

def fetch_json(url, intentos=3):
    # Jolpica contesta 429 ("demasiados pedidos") si se la consulta seguido:
    # se espera y se reintenta, en vez de tomarlo como "no hay datos".
    for intento in range(intentos):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "FantasyF1/1.0"})
            with urllib.request.urlopen(req, timeout=10) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            if e.code == 429 and intento < intentos - 1:
                time.sleep(4 * (intento + 1))
                continue
            print(f"  ERROR: {e}")
            return None
        except Exception as e:
            print(f"  ERROR: {e}")
            return None
    return None

def get_resultado_carrera(round_num):
    """Devuelve (top11, vuelta_rapida, pos_colapinto)"""
    url = f"{BASE_URL}/{round_num}/results.json?limit=25"
    data = fetch_json(url)
    if not data:
        return None

    try:
        races = data["MRData"]["RaceTable"]["Races"]
        if not races:
            return None

        results = races[0]["Results"]
        results_sorted = sorted(results, key=lambda r: int(r["position"]))

        top11 = []
        vuelta_rapida = ""
        pos_colapinto = "0"

        for r in results_sorted:
            given = r['Driver'].get('givenName', '')
            family = r['Driver'].get('familyName', '')
            nombre = f"{given} {family}".strip()

            # Top 11
            if len(top11) < 11:
                top11.append(nombre)

            # Vuelta Rápida
            if r.get("FastestLap", {}).get("rank") == "1":
                vuelta_rapida = nombre

            # Colapinto
            number = r['Driver'].get('permanentNumber')
            if number == COLAPINTO_NUMBER or family.lower() == "colapinto":
                pos_colapinto = r.get("position", "0")

        # Si no encontró vuelta rápida, tomar el primero como fallback (por si la API no la marca)
        if not vuelta_rapida and results:
            vuelta_rapida = f"{results[0]['Driver']['givenName']} {results[0]['Driver']['familyName']}"

        return top11, vuelta_rapida, pos_colapinto

    except Exception as e:
        print(f"  ERROR parseando round {round_num}: {e}")
        return None

def nombres_jolpica():
    """{sigla: "Nombre Apellido"} tal como los escribe Jolpica (VER -> Max Verstappen).

    OpenF1 escribe los nombres a su manera ("Kimi Antonelli", "Hulkenberg"
    sin diéresis) y los números no sirven para emparejar (el campeón corre
    con el 1). La sigla de tres letras es la misma en las dos.
    """
    return nombres_de(fetch_json(f"{BASE_URL}/drivers.json?limit=60"))


def nombres_de(data):
    try:
        pilotos = data["MRData"]["DriverTable"]["Drivers"]
    except (KeyError, TypeError):
        return {}
    return {d["code"]: f"{d['givenName']} {d['familyName']}".strip() for d in pilotos if d.get("code")}


def sesion_openf1(fecha_utc, sesiones):
    """La sesión de carrera de OpenF1 que se corrió ese día (UTC), o None."""
    for s in sesiones or []:
        if s.get("is_cancelled"):
            continue
        if str(s.get("date_start", ""))[:10] == fecha_utc:
            return s["session_key"]
    return None


def armar_resultado_openf1(resultado, pilotos, vueltas, nombres):
    """(top11, vuelta_rapida, pos_colapinto) con las respuestas de OpenF1, o None.

    Mismo criterio que Jolpica: primero los clasificados por su puesto y
    detrás los que abandonaron, por vueltas dadas.
    """
    if not resultado or sum(1 for r in resultado if r.get("position") is not None) < 10:
        return None                        # todavía no está la clasificación

    def nombre(numero):
        p = next((x for x in pilotos if x.get("driver_number") == numero), {})
        return nombres.get(p.get("name_acronym")) or f"{p.get('first_name', '')} {p.get('last_name', '')}".strip() or str(numero)

    orden = sorted(enumerate(resultado), key=lambda ir: (
        ir[1].get("position") is None, ir[1].get("position") or 0,
        -(ir[1].get("number_of_laps") or 0), ir[0]))
    clasificacion = [r for _, r in orden]
    top11 = [nombre(r["driver_number"]) for r in clasificacion[:11]]

    con_tiempo = [v for v in vueltas or [] if v.get("lap_duration")]
    vuelta_rapida = nombre(min(con_tiempo, key=lambda v: v["lap_duration"])["driver_number"]) if con_tiempo else ""

    pos_colapinto = "0"
    for i, r in enumerate(clasificacion, start=1):
        p = next((x for x in pilotos if x.get("driver_number") == r["driver_number"]), {})
        if p.get("name_acronym") == "COL" or str(p.get("last_name", "")).lower() == "colapinto":
            pos_colapinto = str(i)
    return top11, vuelta_rapida, pos_colapinto


def get_resultado_openf1(fecha_utc, sesiones, nombres):
    clave = sesion_openf1(fecha_utc, sesiones)
    if clave is None:
        return None
    resultado = fetch_json(f"{OPENF1_URL}/session_result?session_key={clave}")
    if not resultado:
        return None
    pilotos = fetch_json(f"{OPENF1_URL}/drivers?session_key={clave}") or []
    vueltas = fetch_json(f"{OPENF1_URL}/laps?session_key={clave}") or []
    return armar_resultado_openf1(resultado, pilotos, vueltas, nombres)


def describir_correccion(antes, ahora):
    """Primera posicion en la que el resultado cambio, en texto."""
    for i, (a, b) in enumerate(zip(antes, ahora), start=1):
        if a != b:
            return f"P{i}: {a} → {b}"
    if len(antes) != len(ahora):
        return "cambió la cantidad de clasificados"
    return "cambió el orden"


def fetch_calendario_api():
    """Calendario de la temporada segun la API: {fecha_utc: (round, nombre)}."""
    data = fetch_json(f"{BASE_URL}.json?limit=40")
    try:
        carreras = data["MRData"]["RaceTable"]["Races"]
    except (KeyError, TypeError):
        return None
    return {c["date"]: (int(c["round"]), c["raceName"]) for c in carreras}


def fechas_del_torneo():
    """{carrera: fecha UTC de la largada} de las carreras del torneo."""
    fechas = {}
    for entrada in CALENDARIO:
        iso = entrada.get("FechaISO")
        if iso:
            nombre = re.sub(r"<[^>]+>", "", entrada["Carrera"]).strip()
            fechas[nombre] = datetime.fromisoformat(iso)
    return fechas


def rounds_del_torneo(calendario_api):
    """Empareja cada carrera del torneo con su round real, por fecha.

    Antes los numeros de round estaban escritos a mano aca, y se desfasaron:
    la FIA sumo el "Bahrain Grand Prix in Malaysia" como round 16 y todo lo
    posterior corrio un lugar. Con la tabla vieja, el 11 de octubre el script
    hubiera pedido el round 16, recibido la carrera de Malasia y guardado esos
    resultados bajo el nombre "Singapur", puntuando a todos contra la carrera
    equivocada sin que saltara ningun error.

    Emparejar por fecha se arregla solo la proxima vez que cambie el calendario.
    """
    mapa = {}
    for entrada in CALENDARIO:
        iso = entrada.get("FechaISO")
        if not iso:
            continue                       # carrera tachada del torneo
        nombre = re.sub(r"<[^>]+>", "", entrada["Carrera"]).strip()
        fecha = datetime.fromisoformat(iso).astimezone(timezone.utc).date().isoformat()
        if fecha in calendario_api:
            mapa[nombre] = calendario_api[fecha][0]
        else:
            print(f"  AVISO: '{nombre}' ({fecha}) no figura en el calendario de la API.")
    return mapa


def main():
    if ARCHIVO_RESULTADOS.exists():
        with open(ARCHIVO_RESULTADOS, encoding="utf-8") as f:
            resultados = json.load(f)
    else:
        resultados = {}

    ahora_iso = datetime.now(timezone.utc).isoformat()

    corregidas = []

    calendario_api = fetch_calendario_api()
    if not calendario_api:
        print("No se pudo leer el calendario de la API. No se toca resultados.json.")
        return
    print(f"Calendario de la API: {len(calendario_api)} carreras.")

    fechas = fechas_del_torneo()
    openf1 = {}                            # se pide una sola vez, y solo si hace falta

    for carrera, round_num in rounds_del_torneo(calendario_api).items():
        print(f"Consultando {carrera} (round {round_num})...")

        resultado = get_resultado_carrera(round_num)
        fuente = "jolpica"
        largada = fechas.get(carrera)
        # Jolpica tarda horas en cargar la carrera: si ya terminó (2 h desde
        # la largada) y no está, se toma de OpenF1. SOLO para una carrera que
        # todavía no tiene resultado: si Jolpica falla con una que ya lo tiene
        # (el 6/12 contestaba 429), se deja como está. Y solo con los nombres
        # de Jolpica a mano: sin ellos OpenF1 escribe "Kimi Antonelli" y los
        # votos de "Andrea Kimi Antonelli" no suman.
        clave_guardada = normalizar_nombre_carrera(carrera)
        if (resultado is None and clave_guardada not in resultados and largada
                and datetime.now(timezone.utc) > largada + timedelta(hours=2)):
            if not openf1:
                openf1["sesiones"] = fetch_json(f"{OPENF1_URL}/sessions?year=2026&session_name=Race") or []
                openf1["nombres"] = nombres_jolpica()
            if not openf1["nombres"]:
                print("  → Sin la lista de pilotos de Jolpica no se usa OpenF1: se reintenta en la próxima corrida")
            else:
                resultado = get_resultado_openf1(largada.astimezone(timezone.utc).date().isoformat(),
                                                 openf1["sesiones"], openf1["nombres"])
                fuente = "openf1"
                if resultado is not None:
                    print("  → Jolpica todavía no la tiene: se toma de OpenF1")
        if resultado is None:
            print(f"  → Sin datos aún")
            continue

        top11, vr, pos_col = resultado

        # Se normaliza la clave de carrera (misma normalización que usa fantasy_f1.py
        # al leer este archivo) para que no se acumulen entradas casi-duplicadas como
        # "Gran_bretana" y "Gran Bretana" para la misma carrera.
        clave = normalizar_nombre_carrera(carrera)
        nuevo = {
            "resultado_carrera": top11,   # Solo 11 posiciones
            "vuelta_rapida": vr,
            "colapinto": pos_col,
        }

        anterior = resultados.get(clave, {})
        # Corrección cargada a mano ("_fuente": "manual"): una sanción que
        # Jolpica todavía no tiene (6/12, Norris en Abu Dhabi). No se pisa con
        # el orden viejo ni se avisa "penalidad"; cuando Jolpica trae lo mismo,
        # se guarda como un resultado normal.
        if anterior.get("_fuente") == "manual" and any(anterior.get(k) != v for k, v in nuevo.items()):
            print("  → corrección a mano: se espera a que Jolpica la confirme")
            time.sleep(0.4)
            continue
        # Jolpica es lo normal y no se anota; lo de OpenF1 queda marcado para
        # que, cuando llegue Jolpica, se reemplace aunque diga lo mismo.
        misma_fuente = anterior.get("_fuente", "jolpica") == fuente

        # Una carrera que YA tenia resultado y ahora viene distinta significa
        # que la FIA corrigio el orden: casi siempre una penalidad aplicada
        # despues de la bandera a cuadros. Eso mueve los puntos de todos y
        # hasta ahora pasaba en silencio.
        previo = anterior.get("resultado_carrera")
        if previo and previo != top11:
            corregidas.append(f"{carrera} ({describir_correccion(previo, top11)})")
            print(f"  → CORREGIDA por la FIA | {describir_correccion(previo, top11)}")

        if misma_fuente and all(anterior.get(k) == v for k, v in nuevo.items()):
            # Nada cambió: no se toca "_actualizado". Antes se reescribia en
            # cada corrida, asi que el diff de resultados.json mostraba las 22
            # carreras tocadas aunque no hubiera pasado nada y no se podia ver
            # cual habia cambiado de verdad. (El commit se hace igual: el HTML
            # lleva la hora de generacion y cambia siempre.)
            print(f"  → sin cambios | P1: {top11[0] if top11 else '?'}")
            time.sleep(0.4)
            continue

        nuevo["_actualizado"] = ahora_iso
        if fuente != "jolpica":
            nuevo["_fuente"] = fuente
        resultados[clave] = nuevo
        print(f"  → OK ({fuente}) | P1: {top11[0] if top11 else '?'} | VR: {vr or 'N/A'} | Colapinto: P{pos_col}")

        time.sleep(0.4)

    with open(ARCHIVO_RESULTADOS, "w", encoding="utf-8") as f:
        json.dump(resultados, f, ensure_ascii=False, indent=2)
        # Salto de linea final: sin esto, git marca "\ No newline at end
        # of file" y ensucia el diff de cada corrida del bot.
        f.write("\n")

    if corregidas:
        anotar("penalidad", "Cambió el orden oficial de: " + ", ".join(corregidas))

    print("\n✅ Listo. Archivo resultados.json actualizado con Top 11.")

if __name__ == "__main__":
    configurar_salida_utf8()
    main()