"""Resultado de OpenF1 cuando Jolpica todavía no cargó la carrera.

Se prueba con respuestas reales de OpenF1 de Singapur 2026 y se compara con
lo que dio Jolpica para esa misma carrera (resultados.json).
"""

import json
from pathlib import Path

import fetch_resultados as fr

DATOS = Path(__file__).parent / "openf1"


def _leer(nombre):
    return json.loads((DATOS / f"{nombre}.json").read_text(encoding="utf-8"))


def _nombres():
    return fr.nombres_de(_leer("jolpica_drivers_2026"))


def test_la_sesion_se_busca_por_fecha():
    sesiones = _leer("sessions_2026")
    assert fr.sesion_openf1("2026-10-11", sesiones) == 11388      # Singapur
    assert fr.sesion_openf1("2026-12-06", sesiones) == 11436      # Abu Dhabi
    assert fr.sesion_openf1("2026-12-07", sesiones) is None


def test_singapur_da_lo_mismo_que_jolpica():
    jolpica = json.loads(Path("resultados.json").read_text(encoding="utf-8"))["Singapur"]
    top11, vr, colapinto = fr.armar_resultado_openf1(
        _leer("session_result_11388"), _leer("drivers_11388"), _leer("laps_11388"), _nombres())
    assert top11 == jolpica["resultado_carrera"]
    assert vr == jolpica["vuelta_rapida"]
    # Colapinto abandonó: Jolpica le da el puesto 21 por vueltas dadas.
    assert colapinto == jolpica["colapinto"]


def test_sin_clasificacion_todavia_no_hay_resultado():
    assert fr.armar_resultado_openf1([], [], [], {}) is None
    a_medias = [{"position": 1, "driver_number": 3}] + [{"position": None, "driver_number": n} for n in range(20)]
    assert fr.armar_resultado_openf1(a_medias, [], [], {}) is None


def test_los_nombres_son_los_de_jolpica():
    """OpenF1 dice "Kimi Antonelli" y "Hulkenberg"; el torneo usa los de Jolpica."""
    top11, _, _ = fr.armar_resultado_openf1(
        _leer("session_result_11388"), _leer("drivers_11388"), _leer("laps_11388"), _nombres())
    assert "Andrea Kimi Antonelli" in top11 and "Nico Hülkenberg" in top11


def test_main_toma_openf1_y_despues_lo_reemplaza_jolpica(tmp_path, monkeypatch):
    """Abu Dhabi: primero solo OpenF1; cuando aparece en Jolpica, manda Jolpica."""
    from datetime import datetime, timezone
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(fr, "ARCHIVO_RESULTADOS", tmp_path / "resultados.json")
    monkeypatch.setattr(fr, "fetch_calendario_api", lambda: {"2026-12-06": (25, "Abu Dhabi Grand Prix")})
    monkeypatch.setattr(fr, "rounds_del_torneo", lambda _: {"ABU DHABI": 25})
    monkeypatch.setattr(fr, "fechas_del_torneo", lambda: {"ABU DHABI": datetime(2026, 12, 6, 13, tzinfo=timezone.utc)})
    monkeypatch.setattr(fr, "time", type("T", (), {"sleep": staticmethod(lambda _: None)}))
    avisos = []
    monkeypatch.setattr(fr, "anotar", lambda *a: avisos.append(a))
    sesiones = [{"session_key": 11436, "date_start": "2026-12-06T13:00:00+00:00"}]
    jolpica = {"hay": False}

    def fetch(url):
        if url.startswith(fr.OPENF1_URL):
            if "sessions?" in url:
                return sesiones
            ruta = url.split("/v1/")[1].split("?")[0]
            return _leer(f"{ruta}_11388")
        if "/drivers.json" in url:
            return _leer("jolpica_drivers_2026")
        return None

    monkeypatch.setattr(fr, "fetch_json", fetch)
    jolpica_top = ["Max Verstappen"] * 11
    monkeypatch.setattr(fr, "get_resultado_carrera",
                        lambda r: (jolpica_top, "Charles Leclerc", "21") if jolpica["hay"] else None)

    fr.main()
    guardado = json.loads((tmp_path / "resultados.json").read_text(encoding="utf-8"))
    abu = next(iter(guardado.values()))
    assert abu["_fuente"] == "openf1" and abu["resultado_carrera"][0] == "Max Verstappen"

    jolpica["hay"] = True
    fr.main()
    abu = next(iter(json.loads((tmp_path / "resultados.json").read_text(encoding="utf-8")).values()))
    assert "_fuente" not in abu and abu["resultado_carrera"] == jolpica_top
