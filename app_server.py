import streamlit as st
import cv2
import numpy as np
import pytesseract
from PIL import Image
from collections import Counter
import os
import math
import re
import time
from datetime import datetime

# Importar el módulo de aprendizaje
from aprendizaje import cargar_datos, registrar_ronda, obtener_estadisticas

# ==========================================
# CONFIGURACIÓN DE TESSERACT (Windows)
# ==========================================
if os.name == 'nt':
    pytesseract.pytesseract.tesseract_cmd = r'C:\Program Files\Tesseract-OCR\tesseract.exe'

st.set_page_config(page_title="Roulette AI Pro", page_icon="🎰", layout="wide")

# ==========================================
# CSS PARA DISEÑO MODERNO
# ==========================================
st.markdown("""
<style>
    /* Ocultar menús */
    #MainMenu {visibility: hidden;} footer {visibility: hidden;} header {visibility: hidden;}
    
    /* Fondo general más suave */
    .stApp { background: linear-gradient(180deg, #0E1117 0%, #161B22 100%); }

    /* Botones principales */
    div.stButton > button:first-child {
        background: linear-gradient(90deg, #00FFCC 0%, #00B3A6 100%);
        color: #0E1117; border-radius: 30px; border: none; padding: 12px 24px;
        font-weight: 800; font-size: 18px; box-shadow: 0px 4px 15px rgba(0, 255, 204, 0.4);
        transition: all 0.3s ease; width: 100%;
    }
    div.stButton > button:first-child:hover { transform: translateY(-2px); box-shadow: 0px 6px 20px rgba(0, 255, 204, 0.6); }

    /* Tarjetas (Cards) */
    div[data-testid="stVerticalBlock"] > div[style*="flex-direction: column;"] > div[data-testid="stVerticalBlock"] {
        background-color: #1E2329; border-radius: 15px; padding: 20px; border: 1px solid #30363D;
    }

    /* Métricas (Números grandes) */
    div[data-testid="stMetricValue"] { font-size: 32px; font-weight: 900; color: #00FFCC; }

    /* Textos de etiquetas */
    label, .stMarkdown, p, .stText { color: #E6EDF3 !important; }

    /* Textos dentro de inputs */
    .stTextInput input, .stNumberInput input, .stTextArea textarea {
        color: #E6EDF3 !important;
        background-color: #0D1117 !important;
        border: 1px solid #30363D !important;
    }

    /* Textos de expanders */
    .streamlit-expanderHeader { color: #E6EDF3 !important; }
    .streamlit-expanderContent { color: #E6EDF3 !important; }

    /* Textos de pestañas */
    button[data-baseweb="tab"] { color: #888 !important; }
    button[data-baseweb="tab"][aria-selected="true"] { color: #00FFCC !important; border-bottom: 2px solid #00FFCC; }

    /* Textos del sidebar */
    .css-1d391kg, .css-1d391kg p, .css-1d391kg label { color: #E6EDF3 !important; }

    /* Textos de alertas */
    .stAlert p { color: #E6EDF3 !important; }
</style>
""", unsafe_allow_html=True)

# Inicializar variables de sesión
if 'calientes_actuales' not in st.session_state: st.session_state['calientes_actuales'] = []
if 'frios_actuales' not in st.session_state: st.session_state['frios_actuales'] = []
if 'contador_tiradas' not in st.session_state: st.session_state['contador_tiradas'] = 0
if 'capital_actual' not in st.session_state: st.session_state['capital_actual'] = 100.0

# ==========================================
# SECTORES FÍSICOS (7 CUÑAS)
# ==========================================
CUÑAS = {
    1: [0, 32, 15, 19, 4, 21], 2: [2, 25, 17, 34, 6], 3: [27, 13, 36, 11, 30],
    4: [8, 23, 10, 5, 24], 5: [16, 33, 1, 20, 14], 6: [31, 9, 22, 18, 29],
    7: [7, 28, 12, 35, 3, 26]
}

def finde_cuna(numero):
    for cuna_id, numeros in CUÑAS.items():
        if numero in numeros: return cuna_id
    return None

# ==========================================
# MATEMÁTICAS: CHI-CUADRADO Y KELLY
# ==========================================
def test_chi_cuadrado(historial):
    if len(historial) < 30: return 0, "⚠️ Necesitas al menos 30 tiradas para un análisis fiable."
    total = len(historial)
    esperado = total / 37.0
    contador = Counter(historial)
    chi2 = sum(((contador.get(n, 0) - esperado) ** 2) / esperado for n in range(37))
    
    if chi2 > 51.0: return chi2, f"🔴 **SESGO DETECTADO (Chi² = {chi2:.1f})**. Hay ventaja matemática real."
    else: return chi2, f"🟢 **Ruleta Equilibrada (Chi² = {chi2:.1f})**. Sin ventaja estadística."

def calcular_kelly(prob_exito, cuota=35.0, fraccion=0.25):
    p = prob_exito; q = 1 - p; b = cuota
    f_estrella = (b * p - q) / b
    return f_estrella * fraccion if f_estrella > 0 else 0.0

# ==========================================
# LÓGICA DE PREDICCIÓN (5 CRITERIOS)
# ==========================================
def berechne_empfehlung(historie, anzahl, calientes=None, frios=None):
    VENTANA = 11
    if len(historie) > VENTANA: historie = historie[-VENTANA:]
    if not historie or len(historie) < 3: return CUÑAS[1][:anzahl], "Fallback", {}, {}

    if calientes is None: calientes = []
    if frios is None: frios = []

    datos = cargar_datos()
    pesos = datos["pesos"]

    # 1. Cuñas
    contador_cuñas = Counter(finde_cuna(n) for n in historie if finde_cuna(n))
    puntos_cuña = Counter({n: contador_cuñas[finde_cuna(n)] * pesos["cuña"] for n in range(37) if finde_cuna(n)})

    # 2. Suma
    suma_actual = (historie[-2] + historie[-1]) % 37
    nums_post = [historie[i+2] for i in range(len(historie)-2) if (historie[i]+historie[i+1])%37 == suma_actual]
    puntos_suma = Counter({n: f * pesos["suma"] for n, f in Counter(nums_post).items()})

    # 3. Frecuencia
    contador_directo = Counter(historie)
    puntos_freq = Counter({n: f * pesos["frecuencia"] for n, f in contador_directo.items()})

    # 4. Calientes
    puntos_calientes = Counter({n: pesos["calientes"] for n in calientes if 0<=n<=36})

    # 5. Fríos
    max_freq = max(contador_directo.values()) if contador_directo else 1
    puntos_frios = Counter({n: (max_freq - contador_directo.get(n, 0)) * pesos["frios"] for n in range(37)})
    for n in frios: puntos_frios[n] += pesos["frios"] * 1.5

    # Total
    total_puntos = {n: puntos_cuña[n]+puntos_suma[n]+puntos_freq[n]+puntos_calientes[n]+puntos_frios[n] for n in range(37)}
    suma_total = sum(total_puntos.values())
    probs = {n: (total_puntos[n]/suma_total*100) if suma_total>0 else 0 for n in range(37)}
    
    ranking = sorted(probs.items(), key=lambda x: (-x[1], x[0]))
    recomendacion = [n for n, _ in ranking[:anzahl]]
    
    criterios = {n: [c for c, pts in [("cuña", puntos_cuña[n]), ("suma", puntos_suma[n]), ("frecuencia", puntos_freq[n]), ("calientes", puntos_calientes[n]), ("frios", puntos_frios[n])] if pts > 0] for n in recomendacion}
    cuna_ganadora = max(contador_cuñas.items(), key=lambda x: x[1])[0] if contador_cuñas else "-"
    
    return recomendacion, f"Cuña {cuna_ganadora} | Suma {suma_actual}", probs, criterios

# ==========================================
# OCR (VISIÓN ARTIFICIAL + CALIENTES)
# ==========================================
def extraer_datos_de_imagen(imagen_pil):
    img = np.array(imagen_pil)
    img = cv2.cvtColor(img, cv2.COLOR_RGB2BGR)
    h, w = img.shape[:2]
    
    # 1. Extraer HISTORIA
    roi_historia = img[int(h*0.1):int(h*0.9), int(w*0.15):int(w*0.25)]
    gris_hist = cv2.cvtColor(roi_historia, cv2.COLOR_BGR2GRAY)
    _, umbral_hist = cv2.threshold(gris_hist, 150, 255, cv2.THRESH_BINARY_INV)
    texto_hist = pytesseract.image_to_string(umbral_hist, config='--psm 6 -c tessedit_char_whitelist=0123456789')
    numeros_historia = [int(p) for p in texto_hist.split() if p.isdigit() and 0 <= int(p) <= 36]

    # 2. Extraer CALIENTES (Zona superior derecha)
    roi_calientes = img[int(h*0.25):int(h*0.35), int(w*0.55):int(w*0.95)]
    hsv = cv2.cvtColor(roi_calientes, cv2.COLOR_BGR2HSV)
    lower_red1 = np.array([0, 100, 100]); upper_red1 = np.array([10, 255, 255])
    lower_red2 = np.array([160, 100, 100]); upper_red2 = np.array([180, 255, 255])
    mask_red = cv2.bitwise_or(cv2.inRange(hsv, lower_red1, upper_red1), cv2.inRange(hsv, lower_red2, upper_red2))
    
    texto_calientes = pytesseract.image_to_string(mask_red, config='--psm 6 -c tessedit_char_whitelist=0123456789')
    numeros_calientes = [int(p) for p in texto_calientes.split() if p.isdigit() and 0 <= int(p) <= 36]

    return numeros_historia, numeros_calientes

# ==========================================
# INTERFAZ PRINCIPAL
# ==========================================
st.title("🎰 Roulette AI Pro")
st.caption("Análisis Estadístico, Chi-cuadrado y Gestión de Riesgo")

# --- BARRA LATERAL: RISK MANAGEMENT ---
st.sidebar.header("🛡️ Risk Management")
capital_inicial = st.sidebar.number_input("Capital Inicial (€)", min_value=10.0, value=100.0, step=10.0)
if st.session_state['capital_actual'] == 100.0 and capital_inicial != 100.0:
    st.session_state['capital_actual'] = capital_inicial

riesgo_porcentaje = st.sidebar.slider("Riesgo por jugada (%)", 0.5, 5.0, 1.0, 0.1)
stop_win = st.sidebar.slider("Stop Win (%)", 10, 100, 50)
stop_loss = st.sidebar.slider("Stop Loss (%)", 10, 50, 20)

capital_actual = st.session_state['capital_actual']
limite_ganancia = capital_inicial * (1 + stop_win/100)
limite_perdida = capital_inicial * (1 - stop_loss/100)

st.sidebar.metric("Capital Actual", f"{capital_actual:.2f} €", delta=f"{capital_actual - capital_inicial:.2f} €")

if capital_actual >= limite_ganancia: st.sidebar.success("🎉 ¡Stop Win alcanzado! Retírate.")
elif capital_actual <= limite_perdida: st.sidebar.error("⚠️ ¡Stop Loss alcanzado! Deja de jugar hoy.")
else: st.sidebar.info("✅ Riesgo controlado.")

# --- PASO 1: ENTRADA DE DATOS ---
with st.container(border=True):
    st.subheader("1. Entrada de Datos")
    tab_foto, tab_manual = st.tabs(["📸 Foto scannen", "⌨️ Manuell eingeben"])
    
    with tab_foto:
        foto = st.file_uploader("Foto del panel hochladen", type=["jpg", "jpeg", "png"], label_visibility="collapsed")
        if foto is not None:
            imagen = Image.open(foto)
            st.image(imagen, caption="Hochgeladenes Bild", use_column_width=True)
            if st.button("🔍 Bild analysieren (OCR)", type="primary", key="btn_ocr"):
                with st.spinner("KI liest Zahlen und Kalientes..."):
                    numeros, calientes_auto = extraer_datos_de_imagen(imagen)
                
                if len(numeros) < 3: st.error(f"❌ Nur {len(numeros)} Zahlen in der Historie erkannt. Bitte manuell eingeben.")
                else:
                    st.success(f"✅ {len(numeros)} Zahlen erkannt!")
                    st.session_state['numeros_ocr'] = numeros
                    st.session_state['calientes_ocr'] = calientes_auto
                    st.rerun()

    if 'numeros_ocr' in st.session_state:
        st.info("👉 **Bitte überprüfe die erkannten Zahlen und korrigiere sie, falls nötig.**")
        texto_numeros = ", ".join(map(str, st.session_state['numeros_ocr']))
        numeros_corregidos = st.text_area("Historie (Zahlen mit Komma trennen):", value=texto_numeros, height=100, key="editor_historial")
        
        texto_calientes = ", ".join(map(str, st.session_state['calientes_ocr']))
        calientes_corregidos = st.text_input("🔥 Calientes (automatisch erkannt):", value=texto_calientes, key="editor_calientes")
        
        if st.button("✅ Zahlen bestätigen und übernehmen", type="primary", key="btn_confirmar"):
            try:
                lista_numeros = [int(x.strip()) for x in numeros_corregidos.split(",") if x.strip().isdigit()]
                lista_calientes = [int(x.strip()) for x in calientes_corregidos.split(",") if x.strip().isdigit()]
                if len(lista_numeros) < 3: st.error("Bitte mindestens 3 Zahlen eingeben.")
                else:
                    st.session_state['historial'] = lista_numeros
                    st.session_state['calientes_actuales'] = lista_calientes
                    st.success("✅ Zahlen übernommen!")
                    del st.session_state['numeros_ocr'] # Limpiar para la próxima foto
                    st.rerun()
            except Exception as e: st.error(f"Fehler: {e}")

    with tab_manual:
        st.write("Gib die letzten Zahlen ein (getrennt durch Komma oder Leerzeichen).")
        manual_input = st.text_area("Zahlen", height=100, placeholder="17, 32, 12, 2, 7...", label_visibility="collapsed")
        if st.button("✅ Zahlen übernehmen", type="primary", key="btn_manual"):
            if manual_input:
                zahlen_als_text = re.findall(r'\b([0-9]|[1-2][0-9]|3[0-6])\b', manual_input)
                numeros = [int(z) for z in zahlen_als_text]
                if len(numeros) < 3: st.error("Bitte mindestens 3 gültige Zahlen (0-36) eingeben.")
                else:
                    st.success(f"✅ {len(numeros)} Zahlen manuell übernommen!")
                    st.session_state['historial'] = numeros
                    st.rerun()

# --- PASO 2: ANÁLISIS Y APUESTA ---
if 'historial' in st.session_state and len(st.session_state['historial']) >= 3:
    with st.container(border=True):
        st.subheader("2. Análisis Estadístico y Apuesta")
        
        chi_val, msg_chi = test_chi_cuadrado(st.session_state['historial'])
        if chi_val > 51.0: st.success(msg_chi)
        else: st.warning(msg_chi)

        st.divider()
        
        calientes_actuales = st.session_state.get('calientes_actuales', [])
        calientes_input = st.text_input("🔥 Calientes (coma)", value=", ".join(map(str, calientes_actuales)) if calientes_actuales else "20, 23, 33, 2, 9")
        
        try: calientes = [int(x.strip()) for x in calientes_input.split(",") if x.strip().isdigit()]
        except: calientes = []
        st.session_state['calientes_actuales'] = calientes

        if st.button("🎯 Calcular recomendación", type="primary"):
            empfehlung, grund, probabilidades, criterios_por_numero = berechne_empfehlung(
                st.session_state['historial'], 10, calientes, [] # Calculamos 10 para tener núcleo y satélites
            )
            st.session_state['recomendacion_actual'] = empfehlung
            st.session_state['criterios_por_numero'] = criterios_por_numero
            st.rerun()

# --- PASO 2.5: MOSTRAR RECOMENDACIÓN Y SISTEMA DE APUESTAS ---
if 'recomendacion_actual' in st.session_state:
    with st.container(border=True):
        st.subheader("🎯 Sistema de Apuestas: Núcleo y Satélites")
        
        recomendacion_completa = st.session_state['recomendacion_actual']
        nucleo = recomendacion_completa[:5] # Los 5 con más tendencia
        satelites = recomendacion_completa[5:10] # Los 5 de cobertura
        
        presupuesto_total = st.number_input("Presupuesto total para esta tirada (€)", min_value=1.0, value=10.0, step=1.0, key="presupuesto")
        
        # División 70% / 30%
        presupuesto_nucleo = presupuesto_total * 0.70
        presupuesto_satelites = presupuesto_total * 0.30
        
        apuesta_nucleo = presupuesto_nucleo / len(nucleo) if nucleo else 0
        apuesta_satelite = presupuesto_satelites / len(satelites) if satelites else 0
        
        col1, col2 = st.columns(2)
        with col1:
            st.success("🎯 **NÚCLEO (Máxima Tendencia)**")
            st.write(f"Números: {', '.join(map(str, nucleo))}")
            st.metric("Apuesta por número", f"{apuesta_nucleo:.2f} €")
            st.caption(f"Inversión total: {presupuesto_nucleo:.2f} €")
            st.write(f"Ganancia si acierta: **+{(35 * apuesta_nucleo) - presupuesto_total:.2f} €**")

        with col2:
            st.info("🔵 **SATÉLITES (Cobertura)**")
            st.write(f"Números: {', '.join(map(str, satelites))}")
            st.metric("Apuesta por número", f"{apuesta_satelite:.2f} €")
            st.caption(f"Inversión total: {presupuesto_satelites:.2f} €")
            st.write(f"Ganancia si acierta: **{(35 * apuesta_satelite) - presupuesto_total:.2f} €**")

# --- PASO 3: APRENDIZAJE Y AUTO-REFRESCO ---
if 'recomendacion_actual' in st.session_state:
    with st.container(border=True):
        st.subheader("3. 🧠 Aprendizaje y Auto-Refresco")
        datos = cargar_datos()
        stats = obtener_estadisticas(datos)

        col1, col2, col3 = st.columns(3)
        col1.metric("Rondas Totales", stats["total_rondas"])
        col2.metric("Aciertos", stats["total_aciertos"])
        col3.metric("Tiradas en esta racha", f"{st.session_state['contador_tiradas']} / 5")

        numero_real = st.number_input("¿Qué número salió?", min_value=0, max_value=36, value=0, step=1, key=f"num_{stats['total_rondas']}")

        if st.button("📝 Registrar resultado", type="primary", key=f"btn_reg_{stats['total_rondas']}"):
            criterios_acertados = st.session_state['criterios_por_numero'].get(numero_real, ["general"])
            datos = registrar_ronda(datos, st.session_state['recomendacion_actual'], numero_real, criterios_acertados)
            st.session_state['contador_tiradas'] += 1

            if numero_real in st.session_state['recomendacion_actual']:
                st.success(f"🎉 ¡Acierto! El **{numero_real}** estaba en la lista.")
            else:
                st.error(f"❌ Fallo. El **{numero_real}** no estaba.")

                        # AUTO-REFRESCO (Cada 3 tiradas - CORREGIDO)
            if st.session_state['contador_tiradas'] >= 3:
                st.warning("🔄 **¡Tendencia Expirada!** Recalculando con los nuevos datos...")
                
                # 1. Cogemos los últimos 3 resultados reales del historial de aprendizaje
                nuevos_numeros = [r["resultado"] for r in datos["historial_rondas"][-3:]]
                
                # 2. CONSTRUIMOS UN HISTORIAL LIMPIO: 
                # Cogemos los últimos 10 números del historial original + los 3 nuevos.
                # Así la ventana deslizante (de 11) siempre tiene datos frescos.
                historial_base = st.session_state.get('historial_original', st.session_state['historial'])
                historial_actualizado = (historial_base + nuevos_numeros)[-11:] # Solo los últimos 11
                
                # 3. Guardamos este historial "limpio" en una variable separada para no corromperlo
                if 'historial_original' not in st.session_state:
                    st.session_state['historial_original'] = historial_base
                
                # 4. Recalculamos
                calientes_actuales = st.session_state.get('calientes_actuales', [])
                nueva_empfehlung, nuevo_grund, nuevas_probs, nuevos_criterios = berechne_empfehlung(
                    historial_actualizado, 10, calientes_actuales, []
                )
                
                # 5. Actualizamos el estado
                st.session_state['historial'] = historial_actualizado
                st.session_state['recomendacion_actual'] = nueva_empfehlung
                st.session_state['criterios_por_numero'] = nuevos_criterios
                st.session_state['contador_tiradas'] = 0
                
                st.success(f"**¡Nueva tendencia!** Nuevos números: {', '.join(map(str, nueva_empfehlung[:3]))}")
                st.rerun()

# --- PIE DE PÁGINA LEGAL ---
st.divider()
st.caption("""
⚠️ **AVISO LEGAL:** Roulette AI Pro es una herramienta de análisis estadístico y simulación. 
No garantiza ganancias ni predice el futuro. La ruleta es un juego de azar. 
El uso de dispositivos fotográficos en casinos está sujeto a sus normas internas. 
Juega con responsabilidad. Prohibido para menores de 18 años.
""")