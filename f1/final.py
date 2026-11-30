# -*- coding: utf-8 -*-
"""Pestaña Final: el podio de la temporada y "Tu temporada" de cada uno.

Se desbloquea sola cuando se puntúa la última carrera del calendario. Hasta
entonces muestra cuánto falta y quién sigue con chances matemáticas.

Para revisarla antes de tiempo, con los datos de hoy como si la temporada
hubiera terminado: abrir la página con `?final=1` al final de la dirección.

Los cálculos (funciones sin HTML) están separados del armado, para poder
probarlos con datos chicos.
"""

import html
import json
from collections import Counter
from datetime import datetime
from typing import Dict, List, Optional

import pandas as pd

from .analisis import MAXIMO_POR_CARRERA, cara_a_cara, carreras_totales, proyeccion_titulo
from .calendario import carreras_en_orden
from .config import CALENDARIO, COL_PUESTOS
from .normalizacion import normalizar_piloto
from .paleta import color_participante, hex_a_rgba
from .scoring import (acerto_colapinto, acerto_posicion, acerto_vuelta_rapida,
                      calcular_historial_posiciones, cuantas_posiciones_exactas,
                      pilotos_fuera_del_top10)


# ---- Cálculos ---------------------------------------------------------------

def temporada_terminada(carreras_jugadas: int) -> bool:
    return carreras_jugadas >= carreras_totales()


def ganadores_por_carrera(all_rankings: pd.DataFrame) -> Dict[str, List[str]]:
    """Quién ganó cada carrera (más de uno si empataron arriba)."""
    ganadores = {}
    for carrera, sub in all_rankings.groupby("Carrera"):
        maximo = sub["Puntos"].max()
        ganadores[carrera] = sorted(sub.loc[sub["Puntos"] == maximo, "Participante"])
    return ganadores


def resumen_podio(ranking_acumulado: pd.DataFrame, all_rankings: pd.DataFrame,
                  badges: Dict[str, List[Dict]]) -> List[Dict]:
    """Los tres primeros, con lo que se muestra al tocar cada escalón."""
    ganadores = ganadores_por_carrera(all_rankings)
    podio = []
    for fila in ranking_acumulado.sort_values("Posición").head(3).itertuples(index=False):
        nombre = str(fila.Participante)
        # reset_index: all_rankings junta una tabla por carrera y repite los
        # índices, así que idxmax() podía devolver varias filas.
        suyas = all_rankings[all_rankings["Participante"] == nombre].reset_index(drop=True)
        mejor = suyas.loc[suyas["Puntos"].idxmax()] if not suyas.empty else None
        podio.append({
            "posicion": int(fila.Posición),
            "participante": nombre,
            "puntos": int(fila.Puntos),
            "carreras_ganadas": sum(1 for g in ganadores.values() if nombre in g),
            "logros": len(badges.get(nombre, [])),
            "mejor_carrera": None if mejor is None else str(mejor["Carrera"]),
            "mejor_puntos": None if mejor is None else int(mejor["Puntos"]),
        })
    return podio


def tu_temporada(participante: str, all_rankings: pd.DataFrame,
                 all_dfs: List[pd.DataFrame], ranking_acumulado: pd.DataFrame) -> Dict:
    """La tarjeta de fin de año de una persona."""
    suyas = all_rankings[all_rankings["Participante"] == participante].reset_index(drop=True)
    filas = [df[df["Participante"] == participante] for df in all_dfs]
    filas = pd.concat(filas) if filas else pd.DataFrame()

    # Piloto fetiche: a quién puso primero más veces.
    primeros = Counter(normalizar_piloto(str(p)).strip()
                       for p in filas.get("Primer puesto", pd.Series(dtype=str)).dropna()
                       if str(p).strip())
    fetiche = primeros.most_common(1)[0] if primeros else None

    # El que más lo traicionó: lo puso en su top 10 y terminó afuera.
    traiciones = Counter(p for d in filas.get("Detalles", pd.Series(dtype=str))
                         for p in pilotos_fuera_del_top10(d))
    traidor = traiciones.most_common(1)[0] if traiciones else None

    exactos = sum(cuantas_posiciones_exactas(d) for d in filas.get("Detalles", []))
    exactos_de_todos = {}
    for df in all_dfs:
        for p, d in zip(df["Participante"], df["Detalles"]):
            exactos_de_todos[p] = exactos_de_todos.get(p, 0) + cuantas_posiciones_exactas(d)
    promedio = (sum(exactos_de_todos.values()) / len(exactos_de_todos)) if exactos_de_todos else 0

    ganadores = ganadores_por_carrera(all_rankings)

    # Némesis: el rival contra el que más carreras perdió (si le ganó menos).
    rivales = cara_a_cara(all_rankings).get(participante, [])
    contra = [r for r in rivales if r["perdio"] > r["gano"]]
    nemesis = max(contra, key=lambda r: (r["perdio"] - r["gano"], r["perdio"]), default=None)

    puesto = ranking_acumulado.loc[ranking_acumulado["Participante"] == participante, "Posición"]

    return {
        "participante": participante,
        "puesto": int(puesto.iloc[0]) if not puesto.empty else None,
        "puntos": int(suyas["Puntos"].sum()),
        "carreras": int(len(suyas)),
        "carreras_ganadas": sum(1 for g in ganadores.values() if participante in g),
        "mejor": None if suyas.empty else (str(suyas.loc[suyas["Puntos"].idxmax(), "Carrera"]),
                                           int(suyas["Puntos"].max())),
        "peor": None if suyas.empty else (str(suyas.loc[suyas["Puntos"].idxmin(), "Carrera"]),
                                          int(suyas["Puntos"].min())),
        "fetiche": fetiche,
        "traidor": traidor,
        "exactos": exactos,
        "exactos_promedio": round(promedio, 1),
        "nemesis": nemesis,
    }


def _los_maximos(cuenta: Dict) -> tuple:
    """(valor máximo, quiénes lo tienen ordenados). (0, []) si no hay nada."""
    if not cuenta:
        return 0, []
    maximo = max(cuenta.values())
    return maximo, sorted(k for k, v in cuenta.items() if v == maximo)


def _contar(all_dfs: List[pd.DataFrame], acierto) -> Counter:
    """Cuántas carreras cumplió cada participante con `acierto(detalles)`."""
    cuenta = Counter()
    for df in all_dfs:
        for p, d in zip(df["Participante"], df["Detalles"]):
            if acierto(d):
                cuenta[p] += 1
    return cuenta


def premios_temporada(ranking_acumulado: pd.DataFrame, all_rankings: pd.DataFrame,
                      all_dfs: List[pd.DataFrame]) -> List[Dict]:
    """Los premios de fin de año: [{icono, titulo, quienes, detalle}].

    Un premio que empatan más de tres no dice nada y no se muestra.
    """
    lista = []

    def agregar(icono, titulo, quienes, detalle):
        if quienes and len(quienes) <= 3:
            lista.append({"icono": icono, "titulo": titulo, "quienes": quienes, "detalle": detalle})

    if ranking_acumulado.empty or all_rankings.empty:
        return lista

    orden = ranking_acumulado.sort_values("Posición")
    lider = orden.iloc[0]
    agregar("🏆", "Campeón", [str(p) for p in orden.loc[orden["Puntos"] == lider["Puntos"], "Participante"]],
            f"{int(lider['Puntos'])} puntos")

    n, quienes = _los_maximos(_contar_suma(all_dfs, cuantas_posiciones_exactas))
    if n:
        agregar("🎯", "Francotirador", quienes, f"{n} posiciones exactas")

    tope = int(all_rankings["Puntos"].max())
    mejores = all_rankings[all_rankings["Puntos"] == tope]
    carreras = carreras_en_orden_de(mejores["Carrera"])
    agregar("🔥", "La fecha del año", sorted(set(mejores["Participante"])),
            f"{tope} puntos en {' y '.join(carreras)}")

    n, quienes = _los_maximos(Counter(p for g in ganadores_por_carrera(all_rankings).values() for p in g))
    agregar("🥇", "Rey de las fechas", quienes, f"{n} fechas ganadas")

    # La remontada: de su peor puesto en la tabla al de hoy. Se cuenta desde la
    # tercera fecha: en las dos primeras la tabla es casi un sorteo.
    historial = calcular_historial_posiciones(all_rankings)
    if not historial.empty and historial["Carrera"].nunique() > 2:
        orden_carreras = list(dict.fromkeys(historial["Carrera"]))
        desde = historial[historial["Carrera"].isin(orden_carreras[2:])]
        final_pos = desde[desde["Carrera"] == orden_carreras[-1]].set_index("Participante")["Posición"]
        subida = {p: int(desde.loc[desde["Participante"] == p, "Posición"].max() - pos)
                  for p, pos in final_pos.items()}
        n, quienes = _los_maximos(subida)
        if n > 0:
            agregar("📈", "La gran remontada", quienes, f"subió {n} puestos desde su peor momento")

    n, quienes = _los_maximos(_contar(all_dfs, acerto_vuelta_rapida))
    if n:
        agregar("⏱️", "Cronómetro en la mano", quienes, f"{n} vueltas rápidas acertadas")

    n, quienes = _los_maximos(_contar(all_dfs, acerto_colapinto))
    if n:
        agregar("🇦🇷", "Hincha de Franco", quienes, f"clavó el puesto de Colapinto {n} veces")

    n, quienes = _los_maximos(_contar(all_dfs, lambda d: acerto_posicion(d, 1)))
    if n:
        agregar("🔮", "El oráculo", quienes, f"{n} ganadores acertados")

    primeros = Counter(normalizar_piloto(str(p)).strip()
                       for df in all_dfs for p in df.get("Primer puesto", pd.Series(dtype=str)).dropna()
                       if str(p).strip())
    n, quienes = _los_maximos(primeros)
    if n:
        lista.append({"icono": "❤️", "titulo": "El preferido de la familia", "quienes": quienes,
                      "detalle": f"lo pusieron primero {n} veces"})

    fallas = Counter(p.strip() for df in all_dfs for d in df["Detalles"] for p in pilotos_fuera_del_top10(d))
    n, quienes = _los_maximos(fallas)
    if n:
        lista.append({"icono": "💔", "titulo": "El que más falló", "quienes": quienes,
                      "detalle": f"{n} veces votado y fuera del top 10"})
    return lista


def _contar_suma(all_dfs: List[pd.DataFrame], cuanto) -> Counter:
    """Suma de `cuanto(detalles)` de cada participante en todas las carreras."""
    cuenta = Counter()
    for df in all_dfs:
        for p, d in zip(df["Participante"], df["Detalles"]):
            cuenta[p] += cuanto(d)
    return cuenta


def carreras_en_orden_de(serie: pd.Series) -> List[str]:
    return carreras_en_orden(list(dict.fromkeys(str(c) for c in serie)))


def pelea_por_el_titulo(ranking_acumulado: pd.DataFrame, jugadas: int) -> List[Dict]:
    """Quién puede salir campeón y, en palabras, qué necesita."""
    filas = proyeccion_titulo(ranking_acumulado, jugadas)
    if not filas:
        return []
    filas.sort(key=lambda f: -f["puntos"])
    restan = max(0, carreras_totales() - jugadas)
    en_juego = restan * MAXIMO_POR_CARRERA
    lider = filas[0]["puntos"]
    segundo = filas[1]["puntos"] if len(filas) > 1 else 0
    for i, f in enumerate(filas):
        f["posicion"] = 1 + sum(1 for o in filas if o["puntos"] > f["puntos"])
        if i == 0:
            f["necesita"] = ("Ya es campeón: nadie lo puede alcanzar." if lider - segundo > en_juego
                             else f"Es campeón si nadie le saca más de {lider - segundo} puntos.")
        elif not f["vivo"]:
            f["necesita"] = "Ya no puede alcanzar al líder."
        elif f["diferencia"] == 0:
            f["necesita"] = "Empatado con el líder: gana el que sume más."
        elif restan == 1:
            f["necesita"] = (f"Tiene que sacarle {f['diferencia'] + 1} puntos al líder en la final "
                             f"(empate con {f['diferencia']}).")
        else:
            f["necesita"] = f"Le faltan {f['diferencia']} puntos con {restan} carreras por correr."
    return filas


def historia(t: Dict, rivales: List[Dict], premios: List[Dict]) -> List[Dict]:
    """"Tu temporada" en historias: una pantalla por dato, como en 2027.

    `t` es lo que arma tu_temporada(); `rivales`, su cara a cara.
    """
    def paso(clave, titulo, grande, chico=""):
        return {"clave": clave, "titulo": titulo, "grande": str(grande), "chico": chico}

    s = lambda n: "" if n == 1 else "s"
    jugadas = lambda r: r["gano"] + r["perdio"] + r["empato"]
    victima = max(rivales, key=lambda r: (r["gano"] / jugadas(r), r["gano"] - r["perdio"]), default=None)
    # Ante la misma proporción, la némesis es contra quien peor le fue (como en la tarjeta).
    nemesis = max(rivales, key=lambda r: (r["perdio"] / jugadas(r), r["perdio"] - r["gano"]), default=None)
    mios = [p for p in premios if t["participante"] in p["quienes"]]
    return [
        paso("puesto", "TERMINASTE", f"P{t['puesto']}" if t["puesto"] else "—",
             f"{t['puntos']} puntos en {t['carreras']} fecha{s(t['carreras'])}"),
        paso("mejor", "TU MEJOR FECHA", t["mejor"][1] if t["mejor"] else "—",
             f"en {t['mejor'][0]}" if t["mejor"] else ""),
        paso("ganadas", "FECHAS GANADAS", t["carreras_ganadas"],
             "nadie sumó más que vos esas fechas" if t["carreras_ganadas"] else "el año que viene se viene"),
        paso("exactos", "POSICIONES EXACTAS", t["exactos"], f"la familia promedió {t['exactos_promedio']}"),
        paso("fetiche", "TU PILOTO FETICHE", t["fetiche"][0] if t["fetiche"] else "—",
             f"lo pusiste primero {t['fetiche'][1]} veces" if t["fetiche"] else ""),
        paso("rival", "TU VÍCTIMA FAVORITA", victima["rival"] if victima else "—",
             f"le ganaste {victima['gano']} de {jugadas(victima)} fechas" if victima else ""),
        paso("nemesis", "TU NÉMESIS", nemesis["rival"] if nemesis else "—",
             f"te ganó {nemesis['perdio']} de {jugadas(nemesis)}" if nemesis else ""),
        paso("peor", "LA QUE QUERÉS OLVIDAR", t["peor"][1] if t["peor"] else "—",
             f"en {t['peor'][0]}" if t["peor"] else ""),
        paso("premios", "TUS PREMIOS", " ".join(p["icono"] for p in mios) if mios else "🏁",
             " · ".join(p["titulo"] for p in mios) if mios else "esta vez no, pero la temporada que viene…"),
    ]


# ---- HTML -------------------------------------------------------------------

def _e(texto) -> str:
    return html.escape(str(texto))


def _podio_html(podio: List[Dict]) -> str:
    medallas = {1: "🥇", 2: "🥈", 3: "🥉"}
    escalones = {}
    for p in podio:
        nombre = p["participante"]
        color = color_participante(nombre)
        mejor = (f"{_e(p['mejor_carrera'])} ({p['mejor_puntos']} pts)"
                 if p["mejor_carrera"] else "—")
        escalones[p["posicion"]] = f"""
        <button class="fin-escalon fin-escalon-{p['posicion']}" type="button"
                style="--c:{color};--c-suave:{hex_a_rgba(color, 0.18)}"
                onclick="this.classList.toggle('abierto')" aria-label="{_e(nombre)}, puesto {p['posicion']}">
            <span class="fin-medalla">{medallas[p['posicion']]}</span>
            <span class="fin-nombre">{_e(nombre)}</span>
            <span class="fin-puntos">{p['puntos']} <small>pts</small></span>
            <span class="fin-bloque"><span class="fin-num">{p['posicion']}</span></span>
            <span class="fin-detalle">
                <span>🏁 {p['carreras_ganadas']} carrera{'s' if p['carreras_ganadas'] != 1 else ''} ganada{'s' if p['carreras_ganadas'] != 1 else ''}</span>
                <span>🏅 {p['logros']} logro{'s' if p['logros'] != 1 else ''}</span>
                <span>⭐ Mejor: {mejor}</span>
            </span>
        </button>"""
    campeon = next((p for p in podio if p["posicion"] == 1), None)
    color_campeon = color_participante(campeon["participante"]) if campeon else "#FFD700"
    titulo = ""
    if campeon:
        titulo = f"""
    <div class="fin-campeon" style="--c:{color_campeon}">
        <span class="fin-campeon-sub">Campeón 2026</span>
        <span class="fin-campeon-nombre">{_e(campeon['participante'])}</span>
        <span class="fin-campeon-pts">{campeon['puntos']} puntos</span>
    </div>"""
    return f"""{titulo}
    <div class="fin-podio" data-confeti="{color_campeon}">
        {escalones.get(2, '')}{escalones.get(1, '')}{escalones.get(3, '')}
    </div>
    <p class="fin-ayuda">Tocá cada escalón para ver su temporada</p>"""


def _tarjeta_html(t: Dict, indice: int) -> str:
    nombre = t["participante"]
    color = color_participante(nombre)
    filas = []

    def fila(icono, titulo, valor):
        filas.append(f'<div class="fin-dato"><span class="fin-dato-ico">{icono}</span>'
                     f'<span class="fin-dato-tit">{titulo}</span>'
                     f'<span class="fin-dato-val">{valor}</span></div>')

    if t["fetiche"]:
        fila("❤️", "Tu piloto fetiche",
             f"{_e(t['fetiche'][0])} <small>· lo pusiste 1º {t['fetiche'][1]} veces</small>")
    if t["traidor"]:
        fila("🗡️", "El que más te traicionó",
             f"{_e(t['traidor'][0])} <small>· {t['traidor'][1]} veces fuera del top 10</small>")
    if t["mejor"]:
        fila("🚀", "Tu mejor carrera", f"{_e(t['mejor'][0])} <small>· {t['mejor'][1]} pts</small>")
    if t["peor"]:
        fila("🧱", "Tu peor carrera", f"{_e(t['peor'][0])} <small>· {t['peor'][1]} pts</small>")
    comparacion = ("arriba" if t["exactos"] > t["exactos_promedio"]
                   else "abajo" if t["exactos"] < t["exactos_promedio"] else "justo en")
    fila("🎯", "Aciertos exactos",
         f"{t['exactos']} <small>· {comparacion} del promedio familiar ({t['exactos_promedio']})</small>")
    if t["nemesis"]:
        n = t["nemesis"]
        fila("😤", "Tu némesis",
             f"{_e(n['rival'])} <small>· te ganó {n['perdio']} de {n['gano'] + n['perdio'] + n['empato']}</small>")
    else:
        fila("😎", "Tu némesis", "Nadie: no hay rival que te haya ganado más de lo que le ganaste")

    puesto = f"{t['puesto']}º" if t["puesto"] else "—"
    return f"""
    <article class="fin-tarjeta" id="fin-tarjeta-{indice}" data-i="{indice}"
             style="--c:{color};--c-suave:{hex_a_rgba(color, 0.16)}" hidden>
        <header class="fin-tarjeta-cab">
            <span class="fin-tarjeta-sub">Tu temporada 2026</span>
            <span class="fin-tarjeta-nombre">{_e(nombre)}</span>
            <span class="fin-tarjeta-resumen">
                <b>{puesto}</b> · {t['puntos']} pts · {t['carreras']} carreras ·
                {t['carreras_ganadas']} ganada{'s' if t['carreras_ganadas'] != 1 else ''}
            </span>
        </header>
        <div class="fin-datos">{''.join(filas)}</div>
        <footer class="fin-tarjeta-pie">F1 Predictions · Torneo familiar</footer>
    </article>"""


def _tabla_final_html(ranking_acumulado: pd.DataFrame) -> str:
    filas = "".join(
        f'<li class="fin-fila{" fin-fila-lider" if i == 0 else ""}" style="--i:{i}">'
        f'<span class="fin-fila-pos">{int(f.Posición)}</span>'
        f'<span class="fin-fila-franja" style="background:{color_participante(str(f.Participante))}"></span>'
        f'<span class="fin-fila-nombre">{_e(f.Participante)}</span>'
        f'<span class="fin-fila-pts">{int(f.Puntos)}</span></li>'
        for i, f in enumerate(ranking_acumulado.sort_values("Posición").itertuples(index=False)))
    return f"""
        <div class="divider"></div>
        <h3 class="subsection-heading">Tabla final</h3>
        <ol class="fin-tabla">{filas}</ol>"""


def _pelea_html(ranking_acumulado: pd.DataFrame, jugadas: int) -> str:
    filas = pelea_por_el_titulo(ranking_acumulado, jugadas)
    vivos = [f for f in filas if f["vivo"]]
    afuera = [f for f in filas if not f["vivo"]]
    faltan = carreras_totales() - jugadas
    ultima = max((e for e in CALENDARIO if e.get("FechaISO")),
                 key=lambda e: datetime.fromisoformat(e["FechaISO"]), default=None)
    lider = filas[0]["puntos"] or 1 if filas else 1
    lista = "".join(f"""
        <li class="{'fin-pelea-lider' if i == 0 else ''}" style="--i:{i}">
            <div class="fin-pelea-fila">
                <span class="fin-fila-pos">{f['posicion']}</span>
                <span class="fin-fila-franja" style="background:{color_participante(f['participante'])}"></span>
                <b>{_e(f['participante'])}</b>
                <span class="fin-fila-pts">{f['puntos']}{f' <small>−{f["diferencia"]}</small>' if i else ''}</span>
            </div>
            <div class="fin-pelea-barra"><span style="width:{round(100 * f['puntos'] / lider)}%;background:{color_participante(f['participante'])}"></span></div>
            <p>{_e(f['necesita'])}</p>
        </li>""" for i, f in enumerate(vivos))
    sin_chances = ""
    if afuera:
        sin_chances = f"""
        <details class="fin-sin-chances"><summary>Ya sin chances ({len(afuera)})</summary>
            <p>{' · '.join(f"{_e(f['participante'])} {f['puntos']}" for f in afuera)}</p></details>"""
    titulo = "Ya hay campeón" if len(vivos) == 1 else f"{len(vivos)} pueden ser campeones"
    arriba = "La gran final · 2026" if faltan == 1 else f"Quedan {faltan} carreras"
    return f"""
    <div class="fin-pelea">
        <div class="fin-pelea-cab">
            <small>{arriba}</small>
            <h3>{_e(ultima['Carrera']) if ultima else ''}</h3>
            <small>Larga el <span data-fecha="{ultima['FechaISO'] if ultima else ''}"></span></small>
        </div>
        <div class="fin-cuenta" role="timer" data-hasta="{ultima['FechaISO'] if ultima else ''}">
            <span><b>--</b><small>Días</small></span><span><b>--</b><small>Hs</small></span>
            <span><b>--</b><small>Min</small></span><span><b>--</b><small>Seg</small></span>
        </div>
        <h3 class="fin-pelea-tit">{titulo}</h3>
        <ol class="fin-pelea-lista">{lista}</ol>
        {sin_chances}
        <div class="fin-cerrado"><b>🏆 Premios y tu temporada</b>
            <p>Se destapan solos cuando termine la final.</p></div>
    </div>"""


def _premios_html(premios: List[Dict]) -> str:
    if not premios:
        return ""
    cartas = "".join(f"""
        <button class="fin-premio" type="button" onclick="this.classList.toggle('dada')"
                style="--i:{i}" aria-label="{_e(p['titulo'])}: tocá para ver quién lo ganó">
            <span class="fin-premio-cara fin-premio-frente">
                <span class="fin-premio-ico">{p['icono']}</span>
                <span class="fin-premio-tit">{_e(p['titulo'])}</span>
                <span class="fin-premio-toca">tocá para ver</span>
            </span>
            <span class="fin-premio-cara fin-premio-dorso">
                <span class="fin-premio-tit">{_e(p['titulo'])}</span>
                <span class="fin-premio-quien">{' · '.join(_e(q) for q in p['quienes'])}</span>
                <span class="fin-premio-det">{_e(p['detalle'])}</span>
            </span>
        </button>""" for i, p in enumerate(premios))
    return f"""
        <div class="divider"></div>
        <h3 class="subsection-heading">Premios de la temporada</h3>
        <p class="section-label" style="margin-bottom:12px;">Tocá cada carta para ver quién se lo llevó</p>
        <div class="fin-premios">{cartas}</div>"""


def generar_panel_final(ranking_acumulado: pd.DataFrame, all_rankings: pd.DataFrame,
                        all_dfs: List[pd.DataFrame], badges: Dict[str, List[Dict]]) -> str:
    """La pestaña entera. Vacía si todavía no hay ninguna carrera."""
    if ranking_acumulado.empty or all_rankings.empty:
        return ""

    jugadas = all_rankings["Carrera"].nunique()
    terminada = temporada_terminada(jugadas)

    podio = resumen_podio(ranking_acumulado, all_rankings, badges)
    participantes = list(ranking_acumulado.sort_values("Posición")["Participante"])
    tarjetas = [tu_temporada(p, all_rankings, all_dfs, ranking_acumulado) for p in participantes]
    premios = premios_temporada(ranking_acumulado, all_rankings, all_dfs)
    rivales = cara_a_cara(all_rankings)
    historias = [{"nombre": t["participante"], "color": color_participante(t["participante"]),
                  "pasos": historia(t, rivales.get(t["participante"], []), premios)} for t in tarjetas]
    # Va como JSON adentro del HTML: "</" se escapa para que no cierre el <script>.
    historias_json = json.dumps(historias, ensure_ascii=False).replace("</", "<\\/")

    selector = "".join(
        f'<button class="fin-chip" type="button" onclick="finHistoria({i})" '
        f'style="--c:{color_participante(t["participante"])}">{_e(t["participante"])}</button>'
        for i, t in enumerate(tarjetas))

    contenido = f"""
    <div class="fin-contenido">
        {_podio_html(podio)}
        {_tabla_final_html(ranking_acumulado)}
        {_premios_html(premios)}
        <div class="divider"></div>
        <h3 class="subsection-heading">Tu temporada</h3>
        <p class="section-label" style="margin-bottom:12px;">Tocá tu nombre: tu año en historias, y al final la imagen para mandar al grupo</p>
        <div class="fin-chips">{selector}</div>
        <div class="fin-tarjetas">{''.join(_tarjeta_html(t, i) for i, t in enumerate(tarjetas))}</div>
        <div class="export-bar" style="margin-top:12px;">
            <button class="export-btn primary" id="fin-bajar" type="button" onclick="finBajar()" hidden>⬇ Bajar mi tarjeta</button>
        </div>
        <button class="fin-repetir" type="button" onclick="finRepetir()">↺ Ver la coronación de nuevo</button>
        <script type="application/json" id="fin-historias">{historias_json}</script>
    </div>"""

    espera = "" if terminada else _pelea_html(ranking_acumulado, jugadas)

    return f"""
<div id="panel-final" class="tab-panel" data-terminada="{'1' if terminada else '0'}">
    <h2 class="section-heading">La <span>Final</span></h2>
    <p class="section-label" style="margin-bottom:18px;">Temporada 2026 · {jugadas} de {carreras_totales()} carreras</p>
    {espera}
    <div class="fin-revelado" {'' if terminada else 'hidden'}>{contenido}</div>
</div>"""
