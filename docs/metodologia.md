# Metodología Hidrológica, Ecuaciones y Supuestos

**Motor:** `hydrology-engine` (`Motor de simulación v1.0.0`)  
**Unidades del sistema:** Sistema Internacional (m, m.s.n.m., $\text{m}^2$, ha, mm, mm/h, min, $\text{m}^3$, $\text{m}^3/\text{s}$).

> **Advertencia fundamental:** Toda salida producida por el motor se etiqueta como **RESULTADO ESTIMADO** (distinguiéndola explícitamente de los **DATOS MEDIDOS** y de los conjuntos **DEMO SINTÉTICO**). La precisión depende de la resolución del DEM, la densidad de puntos topográficos, la calidad de la lluvia y la caracterización local de suelo y cobertura vegetal.

---

## 1. Proyección Cartográfica y Cálculo de Superficie (`crs.py`)

- **Almacenamiento vectorial:** WGS 84 geográfico (`EPSG:4326`).
- **Cálculos métricos:** reproyección automática a la zona UTM WGS 84 del centroide de la parcela:
  $$\text{zona} = \left\lfloor \frac{\text{lon} + 180}{6} \right\rfloor + 1, \quad \text{EPSG} = \begin{cases} 32600 + \text{zona} & \text{si lat} \ge 0 \\ 32700 + \text{zona} & \text{si lat} < 0 \end{cases}$$
- Para Querétaro, México ($\approx 20.66^\circ\text{ N}, -100.34^\circ\text{ O}$), corresponde a **UTM Zona 14N (`EPSG:32614`)**.
- Superficie: $A_{\text{ha}} = A_{\text{m}^2} / 10\,000$.

---

## 2. Generación de DEM y Análisis Topográfico (`interpolation.py`, `terrain.py`)

### 2.1 Interpolación de DEM desde puntos
1. **IDW (Inverse Distance Weighting):**
   $$\hat{z}(x_0) = \frac{\sum_{i=1}^{k} w_i z_i}{\sum_{i=1}^{k} w_i}, \qquad w_i = \frac{1}{d(x_0, x_i)^p}$$
   con $p = 2.0$ por defecto y $k \le 12$ vecinos más cercanos (`cKDTree`).
2. **TIN lineal:** triangulación de Delaunay con interpolación baricéntrica (`LinearNDInterpolator`) y vecino más cercano fuera del envolvente convexo; si los puntos son colineales o tienen coordenadas XY duplicadas (`QhullError`), respalda automáticamente con IDW.
3. **Kriging ordinario local:** variograma esférico estimado automáticamente desde la varianza muestral y extensión espacial, resolviendo el sistema de Kriging ordinario por vecindario local ($k \le 16$).

### 2.2 Pendiente (Operador de Horn, 1981)
Sobre una ventana $3 \times 3$ en grilla métrica de paso $\Delta x$:
$$\frac{\partial z}{\partial x} = \frac{(z_3 + 2z_6 + z_9) - (z_1 + 2z_4 + z_7)}{8\,\Delta x}, \qquad \frac{\partial z}{\partial y} = \frac{(z_7 + 2z_8 + z_9) - (z_1 + 2z_2 + z_3)}{8\,\Delta x}$$
$$\theta_{\text{deg}} = \arctan\!\left(\sqrt{\left(\frac{\partial z}{\partial x}\right)^2 + \left(\frac{\partial z}{\partial y}\right)^2}\right) \cdot \frac{180}{\pi}, \qquad S_{\%} = 100 \cdot \tan(\theta)$$

### 2.3 Detección de depresiones y Pit Filling (Barnes et al., 2014)
Se emplea el algoritmo **Priority-Flood** con cola de prioridad mínima desde la frontera del polígono:
- Profundidad de depresión: $\Delta z = \max(0, z_{\text{filled}} - z_{\text{raw}})$.
- Volumen potencial de encharcamiento: $V_{\text{dep}} = \sum_{\Delta z > 0.01} \Delta z \cdot \Delta x^2$.
- En hidrología espacial se añade un gradiente mínimo ($\epsilon = 10^{-4}\text{ m}$) para resolver planicies. Dado que el DEM se persiste en `float32` —cuya resolución entre $1024$ y $2048\text{ m}$ (como en Querétaro, $\approx 1900\text{ m.s.n.m.}$) es de $\approx 1.22 \times 10^{-4}\text{ m} > 10^{-4}\text{ m}$—, cada celda elevada se avanza mediante `np.nextafter` (`_next_float32_above`) para garantizar que quede estrictamente por encima de su predecesora en `float32` y evitar planicies sin dirección D8.
- Opcionalmente, `preserve_depressions=True` conserva depresiones reales con profundidad $\ge h_{\min}$ como sumideros de encharcamiento.

---

## 3. Dirección y Acumulación de Flujo (`flow.py`)

- **Dirección D8:** selecciona entre los 8 vecinos el de máximo gradiente descendente $(z_c - z_n) / d_{cn}$ (con $d = \Delta x$ en cardinales y $\sqrt{2}\,\Delta x$ en diagonales), codificado en potencias de 2 (`1=E, 2=SE, 4=S, 8=SW, 16=W, 32=NW, 64=N, 128=NE`, `0=salida/sumidero`).
- **Acumulación de flujo:** ordenamiento topológico de **Kahn** en tiempo $O(N)$, propagando exactamente el número de celdas aguas abajo.
- **Red de drenaje:** celdas con acumulación $\ge \text{umbral configurable}$; convergencias definidas como celdas de cauce con $\ge 2$ afluentes de cauce; salidas/puntos de concentración ordenados por área drenante.

---

## 4. Número de Curva y Simulación del Escurrimiento (`cn_mapping.py`, `scs_cn.py`, `rational.py`, `routing.py`)

### 4.1 CN compuesto ponderado por área
$$CN_c = \frac{\sum_{i} w_i \, CN_i}{\sum_{i} w_i}$$
donde cada $CN_i$ proviene de la tabla configurable NRCS TR-55 cruzando condición de superficie, práctica agrícola (`convencional`, `conservacion`, `contorno`, `terrazas`) y Grupo Hidrológico del Suelo (**HSG A/B/C/D**).

### 4.2 Método SCS-CN (NRCS TR-55)
$$S = \frac{25400}{CN} - 254 \quad [\text{mm}], \qquad I_a = \lambda \cdot S \quad (\lambda = 0.2 \text{ por defecto, configurable})$$
$$Q = \begin{cases} \dfrac{(P - I_a)^2}{P - I_a + S} & \text{si } P > I_a \\ 0 & \text{si } P \le I_a \end{cases} \quad [\text{mm}]$$
- **Volumen de escurrimiento:** $V_Q = Q \cdot 10 \cdot A_{\text{ha}}\;[\text{m}^3]$.
- **Balance de pérdidas:** $I_{a,\text{eff}} = \min(P, I_a)$, infiltración continuada $F_a = P - I_{a,\text{eff}} - Q$, pérdidas totales $= P - Q$.
- **Ajuste por humedad antecedente AMC I y III** (Chow et al., 1988):
  $$CN_{\text{I}} = \frac{4.2\,CN_{\text{II}}}{10 - 0.058\,CN_{\text{II}}}, \qquad CN_{\text{III}} = \frac{23\,CN_{\text{II}}}{10 + 0.13\,CN_{\text{II}}}$$
- **Ajuste opcional por pendiente** (Sharpley & Williams, 1990):
  $$CN_{\text{II}\alpha} = \frac{CN_{\text{III}} - CN_{\text{II}}}{3}\left(1 - 2\,e^{-13.86\,\alpha}\right) + CN_{\text{II}}$$

### 4.3 Método Racional y Tiempo de Concentración
$$Q_p = \frac{C \cdot i \cdot A}{360} \quad [\text{m}^3/\text{s}], \quad i \text{ en mm/h}, \; A \text{ en ha}$$
- **Kirpich (1940):** $t_c = 0.0195 \, L^{0.77} \, S^{-0.385}\;[\text{min}]$ ($L$ en m, $S$ en m/m).
- **SCS Lag (NRCS):** $t_L = 0.001362 \, L^{0.8} \, \left(\frac{1000}{CN} - 9\right)^{0.7} Y^{-0.5}\;[\text{h}]$ (donde $0.001362 = 3.28084^{0.8}/1900$ convierte la ecuación imperial en pies a $L$ en metros), $t_c = (t_L / 0.6)\cdot 60\;[\text{min}]$ ($Y$ pendiente en %).
- **Validaciones automáticas y casos límite:**
  - Se emiten advertencias explícitas si $A > A_{\max}$ (80 ha por defecto, configurable) o si la duración de la tormenta $D < t_c$.
  - La fórmula empírica **SCS Lag** es válida para $CN \in [30, 99]$. Si el ajuste por humedad antecedente (AMC I o III) lleva el CN fuera de ese intervalo (p. ej., $CN_{\text{II}}=50$ en AMC I $\Rightarrow 29.6$), el servicio de simulación acota el valor usado en $t_c$ a $[30, 99]$ y agrega una advertencia explícita en `warnings_json` en lugar de abortar el cálculo.

### 4.4 Hidrograma Unitario Sintético SCS y Tirante en Cauce
- Hietogramas sintéticos: distribución **Uniforme**, **Bloques Alternos** y **NRCS SCS Tipo II**.
- Convolución de lluvia efectiva incremental SCS-CN con el **Hidrograma Unitario Triangular SCS** ($T_p = \Delta t / 2 + 0.6\,t_c$, $T_b = 2.67\,T_p$, $q_p = 0.208\,A_{\text{km}^2}/T_p$).
- **Tirante estimado en sección transversal (Manning):** se resuelve numéricamente (bisección) el tirante $h$ tal que:
  $$Q(h) = \frac{1}{n} A(h) R_h(h)^{2/3} S^{1/2} \approx Q_p$$
  con $n = 0.035$ por defecto (cauce agrícola natural).
- **Lluvia sin escurrimiento directo ($P \le I_a \Rightarrow Q = 0$):** cuando el balance SCS-CN no produce escurrimiento directo y no existe `runoff_c_override`, el caudal efectivo enrutado se fija en $0\;\text{m}^3/\text{s}$, evitando reportar tirantes o velocidades artificiales en el cauce (el caudal Racional queda solo como referencia informativa en `summary_metrics`).

---

## 5. Susceptibilidad a Inundación y Erosión (`risk.py`)

### 5.1 Susceptibilidad a inundación / encharcamiento (5 clases)
Índice compuesto normalizado $[0, 1]$ ponderando:
- **TWI (Topographic Wetness Index):** $\text{TWI} = \ln\left(\dfrac{A_{\text{dren}}/\Delta x}{\tan\beta + 0.005}\right)$.
- Volumen acumulado de escurrimiento $\ln(1 + V_{\text{acc}})$.
- Profundidad de encharcamiento en depresiones.
- Baja pendiente relativa.

Clasificado por defecto en 5 niveles configurables con umbrales `[0.20, 0.40, 0.60, 0.80]`: *Muy baja, Baja, Media, Alta, Muy alta*.

### 5.2 Erosión hídrica (Índice relativo LS-RUSLE simplificado)
$$LS = \left(\frac{A_{\text{dren}}/\Delta x}{22.13}\right)^{0.4} \left(\frac{\sin\beta}{0.0896}\right)^{1.3}, \qquad C = 1 - 0.88\left(\frac{\text{Cob}_{\%}}{100}\right)$$
$$\text{Índice}_{\text{erosión}} = \text{clip}\!\left(\frac{\ln(1 + LS \cdot C)}{\ln(1 + 4.5)},\; 0,\; 1\right)$$

> **Limitación explícita:** Este indicador es un **índice semicuantitativo relativo** para priorizar sectores con mayor energía erosiva; **no sustituye** un cálculo RUSLE calibrado en $\text{t}\cdot\text{ha}^{-1}\cdot\text{año}^{-1}$ con factores $R$ y $K$ medidos en laboratorio.

---

## 6. Supuestos y Limitaciones Generales

1. El método SCS-CN asume lluvia espacialmente uniforme sobre la parcela y no modela flujo subsuperficial ni drenaje entubado artificial.
2. El enrutamiento espacial D8 acumula volumen de forma estacionaria (enrutamiento cinemático/dinámico 2D completo queda preparado como extensión mediante la interfaz `DistributedHydrologyModel`).
3. El tirante de Manning asume flujo uniforme en la sección extraída del DEM; su precisión depende directamente de la resolución espacial del DEM.
4. Las láminas de periodo de retorno predefinidas son sintéticas de referencia académica y deben calibrarse con curvas IDF locales (CONAGUA/estaciones cercanas) para ingeniería de diseño.

---

## 7. Referencias Bibliográficas

- **USDA-NRCS (1986).** *Urban Hydrology for Small Watersheds*, Technical Release 55 (TR-55).
- **Chow, V. T., Maidment, D. R., & Mays, L. W. (1988).** *Applied Hydrology*. McGraw-Hill.
- **Kirpich, Z. P. (1940).** Time of concentration of small agricultural watersheds. *Civil Engineering*, 10(6), 362.
- **Horn, B. K. P. (1981).** Hill shading and the reflectance map. *Proceedings of the IEEE*, 69(1), 14–47.
- **Barnes, R., Lehman, C., & Mulla, D. (2014).** Priority-Flood: An optimal depression-filling and watershed-labeling algorithm for digital elevation models. *Computers & Geosciences*, 62, 117–127.
- **Moore, I. D., & Burch, G. J. (1986).** Physical basis of the length-slope factor in the Universal Soil Loss Equation. *Soil Science Society of America Journal*, 50(5), 1294–1298.
- **Sharpley, A. N., & Williams, J. R. (1990).** *EPIC — Erosion/Productivity Impact Calculator: 1. Model Documentation*. USDA Technical Bulletin No. 1768.
