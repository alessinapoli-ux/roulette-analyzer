import json
import os
from collections import Counter, defaultdict

ARCHIVO_APRENDIZAJE = "aprendizaje.json"

# Pesos iniciales (los que ya usamos)
PESOS_DEFAULT = {
    "cuña": 3.0,
    "suma": 4.0,
    "frecuencia": 2.0,
    "calientes": 2.0,
    "frios": 2.0
}

# Límites para que no se vuelvan locos
PESO_MIN = 0.5
PESO_MAX = 4.0

# Cuánto suben o bajan los pesos
DELTA_ACIERTO = 0.15   # +10% al acertar
DELTA_FALLO = -0.10    # -5% al fallar


def cargar_datos():
    """Carga los datos de aprendizaje desde el archivo JSON."""
    if os.path.exists(ARCHIVO_APRENDIZAJE):
        with open(ARCHIVO_APRENDIZAJE, "r", encoding="utf-8") as f:
            return json.load(f)
    return {
        "pesos": PESOS_DEFAULT.copy(),
        "historial_rondas": [],   # Lista de dicts: {prediccion, resultado, aciertos}
        "total_rondas": 0,
        "total_aciertos": 0
    }


def guardar_datos(datos):
    """Guarda los datos en el archivo JSON."""
    with open(ARCHIVO_APRENDIZAJE, "w", encoding="utf-8") as f:
        json.dump(datos, f, indent=2, ensure_ascii=False)


def ajustar_pesos(datos, criterios_ganadores, criterios_perdedores):
    """
    Ajusta los pesos según qué criterios acertaron y cuáles fallaron.
    - criterios_ganadores: lista de strings (ej. ["cuña", "frecuencia"])
    - criterios_perdedores: lista de strings (ej. ["suma", "frios"])
    """
    pesos = datos["pesos"]
    for criterio in criterios_ganadores:
        if criterio in pesos:
            pesos[criterio] = min(PESO_MAX, pesos[criterio] + DELTA_ACIERTO)
    for criterio in criterios_perdedores:
        if criterio in pesos:
            pesos[criterio] = max(PESO_MIN, pesos[criterio] + DELTA_FALLO)
    datos["pesos"] = pesos
    return datos


def registrar_ronda(datos, prediccion, resultado, criterios_acertados):
    """
    Registra una ronda completa.
    - prediccion: lista de números que la app recomendó
    - resultado: número real que salió
    - criterios_acertados: lista de criterios que apuntaban al número correcto
    """
    acierto = resultado in prediccion
    datos["total_rondas"] += 1
    if acierto:
        datos["total_aciertos"] += 1

    datos["historial_rondas"].append({
        "prediccion": prediccion,
        "resultado": resultado,
        "acierto": acierto,
        "criterios_acertados": criterios_acertados
    })

    # Ajustar los pesos según los criterios
    if acierto:
        ajustar_pesos(datos, criterios_acertados, [])
    else:
        ajustar_pesos(datos, [], criterios_acertados)  # Si falló, bajan los que apuntaban mal

    guardar_datos(datos)
    return datos


def obtener_estadisticas(datos):
    """Devuelve un resumen de la precisión de la app."""
    total = datos["total_rondas"]
    aciertos = datos["total_aciertos"]
    porcentaje = (aciertos / total * 100) if total > 0 else 0
    return {
        "total_rondas": total,
        "total_aciertos": aciertos,
        "porcentaje_acierto": round(porcentaje, 2),
        "pesos_actuales": datos["pesos"]
    }