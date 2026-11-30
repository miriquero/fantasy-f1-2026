# -*- coding: utf-8 -*-
"""Puntos por carrera y armado del ranking acumulado."""

import re

import numpy as np
import pandas as pd
from typing import Dict, List, Tuple

from .calendario import carreras_en_orden
from .config import COL_PUESTOS
from .normalizacion import normalizar_piloto
from .participantes import COLUMNA_PARTICIPANTE, nombre_participante


# ---- Lectura de los detalles -----------------------------------------------
#
# Los logros necesitan saber QUE acerto cada uno, y lo unico que queda guardado
# es el texto que arma calcular_puntos_y_detalles(). Estas funciones son el
# unico lugar que lo interpreta, y viven al lado del codigo que lo escribe para
# que una y otra cosa no se separen.
#
# Se pusieron aca despues de que ese acoplamiento rompiera tres cosas en
# silencio:
#   - al reformatear "Colapinto: EXACTO" a "Colapinto: Exacto en P9", el logro
#     de Colapinto quedo inalcanzable para siempre;
#   - y esa misma linea empezo a contarse como acierto de posicion de un
#     piloto, porque contiene "Exacto en P9", inflando otro logro;
#   - buscar "Exacto en P1" con `in` tambien matchea "Exacto en P10", asi que
#     los aciertos del decimo puesto se contaban como aciertos del ganador.
# Ninguna de las tres fallaba: los logros simplemente daban mal.

SEPARADOR_DETALLE = "<br>"
PREFIJO_COLAPINTO = "Colapinto:"
PREFIJO_VUELTA_RAPIDA = "Vuelta rápida:"


def lineas_detalle(detalles) -> List[str]:
    """Las lineas del detalle de una carrera, sin las vacias."""
    return [l for l in str(detalles).split(SEPARADOR_DETALLE) if l.strip()]


def lineas_de_pilotos(detalles) -> List[str]:
    """Solo las posiciones del top 10: sin vuelta rapida ni Colapinto."""
    return [l for l in lineas_detalle(detalles)
            if not l.startswith((PREFIJO_COLAPINTO, PREFIJO_VUELTA_RAPIDA))]


def acerto_posicion(detalles, posicion: int) -> bool:
    """Si clavo exacto el piloto de esa posicion del top 10.

    El \\b es lo que evita que P10 cuente como P1.
    """
    marca = re.compile(rf"Exacto en P{posicion}\b")
    return any(marca.search(l) for l in lineas_de_pilotos(detalles))


def cuantas_posiciones_exactas(detalles) -> int:
    """Cuantos pilotos del top 10 clavo exactos en esa carrera."""
    return sum(1 for l in lineas_de_pilotos(detalles) if "Exacto en P" in l)


def pilotos_fuera_del_top10(detalles) -> List[str]:
    """Los pilotos que puso en su top 10 y terminaron afuera (0 puntos)."""
    marca = ": No terminó la carrera en el top 10"
    return [l.split(marca)[0] for l in lineas_de_pilotos(detalles) if marca in l]


def acerto_colapinto(detalles) -> bool:
    """Si acerto la posicion exacta de Colapinto en esa carrera."""
    return any(l.startswith(f"{PREFIJO_COLAPINTO} Exacto")
               for l in lineas_detalle(detalles))


def acerto_vuelta_rapida(detalles) -> bool:
    """Si acerto quien hizo la vuelta rapida en esa carrera."""
    return any(l.startswith(PREFIJO_VUELTA_RAPIDA) and l.endswith("(+10)")
               for l in lineas_detalle(detalles))


def puntos_posicion(predicha: int, real: int) -> int:
    """Puntos por un piloto, segun donde lo pusiste y donde termino.

    Es la regla del torneo escrita en un solo lugar:
      - clavarla exacta ............ 10
      - errarle por un puesto ......  5  (solo si terminó en el top 10)
      - solo acertar que entraba ...  1
      - el resto ...................  0
    """
    if real > 10:
        return 0
    if predicha == real:
        return 10
    if abs(predicha - real) == 1:
        return 5
    if real <= 10:
        return 1
    return 0


def calcular_puntos_y_detalles(row, posiciones_reales: Dict, vuelta_rapida_real: str, colapinto_real: int):
    puntos = 0
    detalles = []

    # Esta funcion compara pilotos por nombre canonico, de los dos lados del
    # cruce y sin confiar en que quien la llame ya haya normalizado. Es la
    # unica forma de que un piloto predicho se encuentre con el mismo piloto
    # del resultado: cuando solo se normalizaba una punta, el .get fallaba en
    # silencio y la prediccion se contaba como "no entro al top 10".
    posiciones_reales = {normalizar_piloto(p): pos
                         for p, pos in (posiciones_reales or {}).items()}
    vuelta_rapida_real = normalizar_piloto(vuelta_rapida_real)

    for i, col in enumerate(COL_PUESTOS, 1):
        # Se normaliza el nombre que vino del formulario antes de buscarlo.
        #
        # El resultado de la API ya pasa por normalizar_piloto(), el voto no
        # pasaba, y entonces las dos puntas del cruce no hablaban el mismo
        # idioma: el formulario ofrece "Nico Hülkenberg" con dieresis y "Olie
        # Bearman" con una sola L, mientras la lista del torneo escribe "Nico
        # Hulkenberg" y "Ollie Bearman". El .get fallaba, el calculo concluia
        # que el piloto no habia entrado al top 10 y daba 0 sin avisar nada.
        # Fueron 16 predicciones mal puntuadas en 8 carreras de 2026, incluido
        # un exacto de 10 puntos contado como cero.
        piloto = normalizar_piloto(str(row.get(col, "")).strip())
        if not piloto:
            continue

        posicion_predicha = i
        posicion_real = posiciones_reales.get(piloto)

        if posicion_real is None or posicion_real > 10:
            # Piloto no terminó la carrera (o terminó fuera del top 10 real) → 0 puntos
            detalles.append(f"{piloto}: No terminó la carrera en el top 10 (0 pts)")
            continue

        # Llegado aca el piloto termino dentro del top 10, asi que siempre se
        # cobra algo: 10, 5 o 1. El cero vive todo arriba, en el filtro de
        # "no termino en el top 10", y no hay un cuarto caso.
        ganados = puntos_posicion(posicion_predicha, posicion_real)
        puntos += ganados

        if ganados == 10:
            detalles.append(f"{piloto}: Exacto en P{posicion_predicha} (+10)")
        elif ganados == 5:
            detalles.append(f"{piloto}: Diff 1 (pred P{posicion_predicha}, real P{posicion_real}) (+5)")
        else:
            detalles.append(f"{piloto}: En top 10 (pred P{posicion_predicha}, real P{posicion_real}) (+1)")

    # Vuelta rápida y Colapinto: la línea sale SIEMPRE, se haya acertado o no.
    #
    # Antes solo aparecían al acertar, y eso confundía a los participantes: los
    # pilotos del top 10 muestran su línea aunque den 0 puntos ("Fuera del top
    # 10 real"), así que cuando estas dos desaparecían parecía que el sistema
    # se las había salteado, en vez de que se habían errado.
    vr = normalizar_piloto(str(row.get("Vuelta Rápida", "")).strip())
    if not vuelta_rapida_real:
        detalles.append(
            f"Vuelta rápida: {vr or 'sin predicción'} — sin dato oficial (0 pts)")
    elif vr and vr == vuelta_rapida_real:
        puntos += 10
        detalles.append(f"Vuelta rápida: {vr} (+10)")
    elif vr:
        detalles.append(
            f"Vuelta rápida: {vr} — la hizo {vuelta_rapida_real} (0 pts)")
    else:
        detalles.append(
            f"Vuelta rápida: sin predicción — la hizo {vuelta_rapida_real} (0 pts)")

    pred_colapinto_str = str(row.get("Franco Colapinto", "")).strip()
    try:
        pred_colapinto = convertir_posicion_a_numero(pred_colapinto_str)
    except (ValueError, TypeError):
        # No cargó la predicción, o la escribió de una forma que no sabemos
        # leer. Se atrapa solo eso a propósito; un `except:` pelado tapaba
        # también errores de programación nuestros.
        pred_colapinto = None

    if pred_colapinto is None:
        detalles.append("Colapinto: sin predicción (0 pts)")
    elif not colapinto_real:
        detalles.append(
            f"Colapinto: pred P{pred_colapinto} — no terminó la carrera (0 pts)")
    elif pred_colapinto == colapinto_real:
        puntos += 10
        detalles.append(f"Colapinto: Exacto en P{pred_colapinto} (+10)")
    elif abs(pred_colapinto - colapinto_real) == 1:
        puntos += 5
        detalles.append(
            f"Colapinto: Diff 1 (pred P{pred_colapinto}, real P{colapinto_real}) (+5)")
    else:
        detalles.append(
            f"Colapinto: pred P{pred_colapinto}, terminó P{colapinto_real} (0 pts)")

    detalle_str = "<br>".join(detalles) if detalles else "Sin puntos"
    return puntos, detalle_str


def convertir_posicion_a_numero(pos_str: str) -> int:
    mapa = {
        "Primero": 1, "Segundo": 2, "Tercer": 3, "Cuarto": 4, "Quinto": 5,
        "Sexto": 6, "Séptimo": 7, "Septimo": 7, "Octavo": 8, "Noveno": 9,
        "Décimo": 10, "Decimo": 10, "Undécimo": 11, "Duodécimo": 12,
        "Décimo Primer": 11, "Décimo Primero": 11,
        "Décimo Segundo": 12, "Décimo Tercer": 13, "Décimo Tercero": 13,
        "Décimo Cuarto": 14, "Décimo Quinto": 15, "Décimo Sexto": 16,
        "Décimo Séptimo": 17, "Décimo Octavo": 18, "Décimo Noveno": 19, "Vigésimo": 20,
    }
    pos_str_lower = pos_str.lower().replace("puesto", "").strip()
    # Probar primero las frases más largas para que "Décimo Segundo" no
    # matchee por error con "Segundo" o "Décimo" sueltos.
    for key in sorted(mapa, key=len, reverse=True):
        if key.lower() in pos_str_lower:
            return mapa[key]
    return int(pos_str)


def procesar_carrera(nombre_carrera: str, archivo_csv: str, resultados: Dict) -> Tuple[pd.DataFrame, pd.DataFrame]:
    df = pd.read_csv(archivo_csv)
    df.columns = df.columns.str.strip().str.replace(r'\s+', ' ', regex=True)
    # Traduccion a apodo apenas entra el dato: de aca para adelante ningun
    # mail viaja hacia el HTML publicado (ver f1/participantes.py).
    df[COLUMNA_PARTICIPANTE] = df[COLUMNA_PARTICIPANTE].map(nombre_participante)
    resultado_carrera = resultados.get("resultado_carrera", [])
    vuelta_rapida_real = resultados.get("vuelta_rapida", "")
    colapinto_real = resultados.get("colapinto", 0)
    if isinstance(colapinto_real, str):
        try:
            colapinto_real = convertir_posicion_a_numero(colapinto_real)
        except (ValueError, TypeError):
            colapinto_real = 0
    posiciones_reales = {piloto: i+1 for i, piloto in enumerate(resultado_carrera)}
    df[["Puntos", "Detalles"]] = df.apply(
        lambda row: pd.Series(calcular_puntos_y_detalles(
            row, posiciones_reales, vuelta_rapida_real, colapinto_real)),
        axis=1
    )
    df["Carrera"] = nombre_carrera
    ranking = df.groupby("Participante", as_index=False).agg({
        "Puntos": "sum",
        "Detalles": lambda x: "<br><br>".join(x)
    }).sort_values("Puntos", ascending=False).reset_index(drop=True)
    ranking["Posición"] = ranking.index + 1
    ranking = ranking[["Posición", "Participante", "Puntos", "Detalles"]]
    ranking["Carrera"] = nombre_carrera
    return ranking, df


def calcular_cambios_posiciones(all_rankings: pd.DataFrame, ranking_acumulado: pd.DataFrame) -> pd.DataFrame:
    if len(all_rankings['Carrera'].unique()) < 2:
        ranking_acumulado['Cambio'] = '-'
        return ranking_acumulado
    carreras = carreras_en_orden(all_rankings['Carrera'].unique().tolist())
    prev_rankings = all_rankings[all_rankings['Carrera'] != carreras[-1]]
    if prev_rankings.empty:
        acum_prev = pd.Series()
    else:
        acum_prev = prev_rankings.groupby("Participante")["Puntos"].sum()\
            .sort_values(ascending=False).reset_index()
        acum_prev["Posición"] = acum_prev.index + 1
        acum_prev = acum_prev.set_index('Participante')['Posición']
    cambios = {}
    for participante in ranking_acumulado['Participante']:
        pos_actual = ranking_acumulado[
            ranking_acumulado['Participante'] == participante]['Posición'].values[0]
        pos_prev = acum_prev.get(participante, None)
        if pos_prev is None or not np.isfinite(pos_prev):
            cambios[participante] = '<span class="trend-neutral">—</span>'
            continue
        diff = pos_prev - pos_actual
        if diff > 0:
            cambios[participante] = f'<span class="trend-up">▲{int(diff)}</span>'
        elif diff < 0:
            cambios[participante] = f'<span class="trend-down">▼{int(-diff)}</span>'
        else:
            cambios[participante] = '<span class="trend-neutral">—</span>'
    ranking_acumulado['Cambio'] = ranking_acumulado['Participante'].map(cambios)
    return ranking_acumulado


def calcular_historial_posiciones(all_rankings: pd.DataFrame) -> pd.DataFrame:
    if all_rankings.empty:
        return pd.DataFrame()
    carreras = carreras_en_orden(all_rankings['Carrera'].unique().tolist())
    rows = []
    for i, carrera in enumerate(carreras):
        subset = all_rankings[all_rankings['Carrera'].isin(carreras[:i+1])]
        acum = subset.groupby("Participante")["Puntos"].sum()\
            .sort_values(ascending=False).reset_index()
        acum["Posición"] = acum.index + 1
        acum["Carrera"] = carrera
        rows.append(acum)
    return pd.concat(rows, ignore_index=True) if rows else pd.DataFrame()
