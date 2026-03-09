# Steel Takeoff - Documentacion Tecnica Completa

## Que es esta solucion?

**Steel Takeoff** es un sistema automatizado que extrae, cuantifica y reporta todo el acero estructural contenido en un juego de planos PDF de ingenieria estructural. Toma como entrada un PDF de planos y produce como salida un takeoff completo con designaciones, cantidades, longitudes, pesos y tonelaje — listo para cotizacion o revision.

El sistema reemplaza el proceso manual que tipicamente realiza un estimador o ingeniero de costos: abrir cada pagina del PDF, identificar cada perfil de acero, medir su longitud, buscar su peso en tablas AISC, multiplicar por cantidad de pisos, y compilar todo en una hoja de calculo.

---

## Problema que resuelve

### El proceso manual tradicional

Un takeoff de acero estructural manual sigue estos pasos:

1. **Abrir el juego de planos** (tipicamente 20-40 paginas)
2. **Clasificar cada pagina**: identificar cuales son plantas de framing, cuales son elevaciones, cuales son detalles de conexion, cuales son notas generales
3. **En cada planta de framing**: identificar cada viga, columna y arriostramiento con su designacion (W14X22, HSS4X4X3/8, L4X3X1/4, etc.)
4. **Medir la longitud** de cada elemento usando la escala del plano
5. **Buscar en tablas AISC** el peso por pie lineal de cada designacion
6. **Calcular el peso**: longitud x peso/ft x cantidad
7. **Multiplicar por pisos**: si el edificio tiene pisos tipicos repetidos
8. **Extraer datos de schedules**: tablas de columnas, vigas, conexiones que aparecen en los planos
9. **Compilar todo** en Excel con subtotales por familia, categoria y designacion
10. **Verificar** que los numeros tengan sentido (no hay vigas de 200 pies, no hay columnas de 1 pie, etc.)

Este proceso toma entre **8 y 40 horas** dependiendo de la complejidad del proyecto, la experiencia del estimador, y el numero de paginas. Es tedioso, propenso a errores, y requiere atencion sostenida durante horas.

### Lo que hace esta solucion

Automatiza los 10 pasos anteriores en un **pipeline de 9 etapas** que se ejecuta en menos de 2 minutos. El usuario solo necesita correr un comando:

```bash
python -m steel_takeoff --pdf planos.pdf --debug
```

Y obtiene como salida:
- Excel formateado con hojas por categoria (Beams, Columns, ColdFormed, Plates, Summary)
- CSV de detalle y resumen para importar a otros sistemas
- JSON completo para integracion programatica
- Reporte de validacion con advertencias y outliers
- Log completo del proceso para trazabilidad

---

## Arquitectura del Sistema

### Estructura de archivos

```
steel_takeoff/
├── __init__.py                    # Paquete Python
├── __main__.py                    # Entry point: python -m steel_takeoff
├── main.py                        # CLI con argparse y logging con colores
├── pipeline.py                    # Orquestador principal (9 pasos)
├── config.py                      # Constantes, umbrales y rutas
├── models.py                      # Modelos de datos (dataclasses + enums)
│
├── modules/                       # Modulos funcionales (1 por paso)
│   ├── geometry_extractor.py      # Paso 1: Extraccion de vectores y texto
│   ├── page_classifier.py         # Paso 2: Clasificacion de paginas
│   ├── table_extractor.py         # Paso 3: Extraccion de tablas/schedules
│   ├── profile_detector.py        # Paso 4: Deteccion de perfiles con regex
│   ├── scale_calibrator.py        # Paso 5: Calibracion de escala (px → ft)
│   ├── spatial_matcher.py         # Paso 6: Emparejamiento espacial
│   ├── quantity_engine.py         # Paso 7: Calculo de cantidades y pesos
│   ├── validation_engine.py       # Paso 8: Validacion y deteccion de outliers
│   └── ai_helper.py              # Auxiliar: Claude API para tareas complejas
│
├── data/
│   ├── aisc_shapes_v16.csv        # Base de datos AISC v16 (928 perfiles)
│   └── page_type_keywords.json    # Keywords ponderados para clasificacion
│
├── tests/                         # Suite de pruebas
│   ├── conftest.py
│   ├── test_profile_detector.py
│   ├── test_quantity_engine.py
│   ├── test_scale_calibrator.py
│   └── test_spatial_matcher.py
│
└── output/                        # Archivos generados
```

### Dependencias externas

| Libreria | Funcion |
|----------|---------|
| **PyMuPDF (fitz)** | Lectura del PDF: extraccion de vectores, texto y renderizado a imagen |
| **Shapely** | Indice espacial STRtree para emparejamiento O(log n) de perfiles con lineas |
| **NumPy** | Operaciones estadisticas: mediana, desviacion estandar, z-score |
| **openpyxl** | Generacion de Excel formateado con estilos, filtros y freeze panes |
| **anthropic** | Cliente de la API de Claude para fallback con vision AI |
| **python-dotenv** | Carga de ANTHROPIC_API_KEY desde archivo .env |

---

## El Pipeline: 9 Pasos en Detalle

### Paso 1: Extraccion de Geometria del PDF

**Modulo**: `geometry_extractor.py`
**Entrada**: Archivo PDF
**Salida**: Lista de `PageGeometry` (una por pagina, con lineas y palabras)

Este es el paso fundacional. Usa PyMuPDF para extraer dos tipos de datos de cada pagina:

**Lineas vectoriales**: Cada trazo en el plano es un vector con coordenadas (x0, y0, x1, y1). El modulo extrae estos vectores usando `page.get_cdrawings()` (API de streaming de bajo nivel). Los rectangulos se descomponen en sus 4 aristas. Se filtran lineas menores a 5 pixeles.

**Palabras de texto**: Cada fragmento de texto con su posicion (bounding box) usando `page.get_text("words")`.

**Tecnica clave — Filtrado Progresivo**: Los planos estructurales pueden tener paginas enormemente complejas (450,000+ elementos vectoriales en una sola pagina). El modulo implementa un sistema de filtrado adaptativo:

1. Empieza aceptando lineas de 5+ pixeles
2. Si el buffer supera 100,000 lineas, multiplica el umbral minimo por 1.5x
3. Repite hasta que quepa, manteniendo siempre las lineas mas largas
4. Hard cap de 50,000 lineas por pagina

Esto permite procesar paginas extremadamente densas sin agotar la memoria, priorizando los elementos mas significativos (miembros estructurales largos) sobre el ruido (hatching, simbolos pequenos).

**Ejemplo de salida** (del log):
```
Page 5: 458853 raw elements → 22227 lines (min_length=5.0)
Page 5: 22227 lines, 1161 words (page size: 3456x2592)
```

---

### Paso 2: Clasificacion de Paginas

**Modulo**: `page_classifier.py`
**Entrada**: Geometrias de todas las paginas
**Salida**: Lista de `PageClassification` (tipo + confianza + sheet ID)

Cada pagina del PDF se clasifica en uno de 8 tipos:

| Tipo | Descripcion | Importancia para el takeoff |
|------|-------------|---------------------------|
| `GENERAL_NOTES` | Notas generales, criterios de diseno | Fuente de informacion contextual (pisos, grado de acero) |
| `FRAMING_PLAN` | Planta de framing (2nd Floor, Roof, etc.) | **Principal fuente de datos** — vigas y columnas con longitudes |
| `ELEVATION` | Elevaciones de marcos | Columnas con alturas, arriostramientos |
| `SCHEDULE` | Tablas de schedules | Datos tabulares autoritativos |
| `BRACE_ELEVATION` | Elevaciones de arriostramiento | Arriostramientos con longitudes |
| `CONNECTION_DETAIL` | Detalles de conexion | Placas, angulos, soldaduras |
| `SECTION_DETAIL` | Cortes y secciones | Detalles constructivos |
| `UNKNOWN` | No clasificable | Se ignora en el takeoff |

**Estrategia de clasificacion (cadena de prioridad)**:

1. **Sheet ID** (confianza 0.90): Busca codigos como `S201`, `S401` en el texto. Los prefijos mapean a tipos:
   - S10 → GENERAL_NOTES
   - S20 → FRAMING_PLAN
   - S30 → SCHEDULE
   - S40 → ELEVATION
   - S50 → CONNECTION_DETAIL
   - S60 → BRACE_ELEVATION

2. **Keywords ponderados** (confianza variable): Si no hay sheet ID, busca palabras clave con pesos:
   - "FRAMING PLAN" (peso 3.0), "FLOOR PLAN" (peso 3.0)
   - "GENERAL NOTES" (peso 2.5), "DESIGN CRITERIA" (peso 2.5)
   - "ELEVATION" (peso 2.5), "BRACE FRAME" (peso 2.5)

3. **AI Vision fallback**: Si la confianza queda por debajo de 0.4 y hay API key de Claude, renderiza la pagina como imagen y le pregunta a Claude que tipo es.

**Por que importa la clasificacion**: El pipeline usa el tipo de pagina para decidir que modulos aplicar. Solo busca perfiles en FRAMING_PLAN, ELEVATION, SCHEDULE y BRACE_ELEVATION. Solo busca tablas en SCHEDULE y CONNECTION_DETAIL. Solo aplica el multiplicador de pisos a FRAMING_PLAN y BRACE_ELEVATION.

---

### Auto-deteccion de Pisos (entre Paso 2 y 3)

**Ubicacion**: `pipeline.py` (funcion `_detect_floors_from_text`)
**Entrada**: Geometrias + clasificaciones
**Salida**: Numero entero de pisos

Despues de clasificar las paginas, el sistema intenta detectar automaticamente cuantos pisos tiene el edificio, para aplicar el multiplicador correcto a los elementos de framing.

**Estrategia en dos niveles**:

1. **Regex sobre texto extraido** (sin costo de API):
   - Busca patrones como `3-STORY`, `3 STORIES`, `2 LEVEL`, `3 FLOOR`, `2 PISOS`, `3 NIVELES`
   - Prioriza paginas de GENERAL_NOTES (donde tipicamente aparece esta info)
   - Si encuentra un numero entre 1 y 20, lo acepta
   - Patron: `(\d+)\s*[-\s]?\s*(?:STOR(?:Y|IES)|LEVEL|FLOOR|PISOS?|NIVELES?)`

2. **AI Vision** (solo si el regex no encuentra nada):
   - Renderiza paginas de GENERAL_NOTES y ELEVATION como imagenes
   - Le pregunta a Claude: "How many stories/floors does this building have?"
   - Claude analiza visualmente elevaciones, notas, etiquetas de piso

**Logica de override**: Si el usuario pasa `--floors N` con N > 1, ese valor toma prioridad sobre la auto-deteccion. Esto permite corregir manualmente si la deteccion falla.

**Ejemplo del log**:
```
Floor count detected from text: 2
Effective floor count: 2 (cli=1, detected=2)
```

---

### Paso 3: Extraccion de Tablas (Schedules)

**Modulo**: `table_extractor.py`
**Entrada**: Geometrias + clasificaciones
**Salida**: Lista de `ScheduleTable` (con headers y rows)

Los planos estructurales frecuentemente incluyen tablas con informacion autoritativa: schedules de columnas, vigas, conexiones, linteles, etc. Este modulo las extrae.

**Algoritmo de extraccion**:

1. **Clustering por coordenada Y**: Agrupa palabras en filas basandose en su posicion vertical (tolerancia de 5px)

2. **Deteccion de header**: Busca la fila que contiene patrones de encabezado:
   - `MARK` / `BEAM MARK` / `COL MARK`
   - `SIZE` / `SECTION` / `DESIGNATION`
   - `QTY` / `QUANTITY`
   - `LENGTH` / `SPAN`
   - `WEIGHT`
   - `REMARKS` / `NOTES`

   Requiere 2+ matches o 1 match fuerte (SIZE/MARK)

3. **Mapeo de columnas**: Establece la posicion X de cada columna y asigna cada palabra a la columna mas cercana (tolerancia 50px)

4. **Parsing de longitudes**: Convierte formatos como `12'-6"` → 12.5 ft

5. **Validacion de filas**: Rechaza filas donde el mark tiene >3 palabras o el size no contiene digitos

**Tipos de tabla detectados**: `column_schedule`, `connection_schedule`, `lintel_schedule`, `base_plate_schedule`, `beam_schedule`, `joist_schedule`, `member_schedule`

**AI fallback**: Si el parsing por regex falla y hay api key, renderiza la pagina y le pide a Claude que extraiga la tabla en formato `MARK|SIZE|QTY|LENGTH|WEIGHT|REMARKS`.

---

### Paso 4: Deteccion de Perfiles de Acero

**Modulo**: `profile_detector.py`
**Entrada**: Palabras de texto de cada pagina
**Salida**: Lista de `ProfileHit` por pagina

Este es el motor de reconocimiento que identifica designaciones de acero en el texto de los planos. Usa expresiones regulares optimizadas para cada familia de perfiles AISC.

**Patrones soportados**:

| Familia | Patron | Ejemplo |
|---------|--------|---------|
| W (wide flange) | `W(\d{1,2})[Xx](\d{1,3}\.?\d*)` | W14X22, W24X55, W36X135 |
| HSS rectangular | `HSS(\d{1,2})[Xx](\d{1,2})[Xx](\d/\d{1,2})` | HSS8X4X3/8, HSS4X4X1/4 |
| HSS redondo | `HSS(\d{1,2}\.\d+)[Xx](0\.\d+)` | HSS6.625X0.250 |
| L (angulo) | `L(\d{1,2})[Xx](\d{1,2})[Xx](\d/\d{1,2})` | L4X3X1/4, L6X4X3/8 |
| C (canal) | `C(\d{1,2})[Xx](\d{1,3}\.?\d*)` | C8X11.5, C10X15.3 |
| MC (canal misc) | `MC(\d{1,2})[Xx](\d{1,3}\.?\d*)` | MC10X22 |
| WT (T cortada) | `WT(\d{1,2}\.?\d*)[Xx](\d{1,3}\.?\d*)` | WT4X9, WT9X20 |
| PL (placa) | `PL(\d/\d{1,2}\|\d+\.?\d*)[Xx](\d+\.?\d*)` | PL1/2X12 |

**Tecnica clave — Merge de palabras adyacentes**: En los PDFs, una designacion como `W18X35` puede estar dividida en dos palabras separadas: `W18` y `X35`. El modulo las fusiona:

1. Ordena las palabras por posicion (izquierda a derecha)
2. Si dos palabras estan a menos de 30px de distancia horizontal y alineadas verticalmente (<10px)
3. Las concatena y prueba si el resultado es una designacion valida
4. Puede fusionar hasta 3 palabras (ej. `HSS` + `8X4` + `X1/4`)
5. Valida que el resultado sea plausible (peso < 400 plf)

**Deteccion de camber**: Para perfiles W, busca anotaciones de contra-flecha `[1.5]` cerca del perfil.

**Filtrado por tipo de pagina**: Solo busca perfiles en:
- **Primarias**: FRAMING_PLAN, BRACE_ELEVATION (fuente principal)
- **Secundarias**: ELEVATION, SCHEDULE (fuente complementaria)
- Ignora: GENERAL_NOTES, CONNECTION_DETAIL, SECTION_DETAIL

---

### Paso 5: Calibracion de Escala

**Modulo**: `scale_calibrator.py`
**Entrada**: Geometrias de todas las paginas
**Salida**: Lista de `ScaleInfo` (factor px/ft por pagina)

Para convertir longitudes en pixeles a pies reales, necesitamos saber la escala de cada pagina. Este modulo la determina automaticamente.

**Estrategia de calibracion (cadena de prioridad)**:

1. **Dimension text matching** (mayor confianza):
   - Busca textos de dimension como `25'-6"`, `12'-0"`, `8'` cerca de lineas
   - Calcula: `escala = longitud_linea_px / longitud_real_pulgadas × 12`
   - Requiere multiples muestras concordantes (minimo 2)
   - Aplica rechazo de outliers: descarta muestras >10% de la mediana
   - Confianza: 1.0 si hay suficientes muestras concordantes

2. **Notacion de escala** (confianza 0.80):
   - Busca textos como `SCALE: 1/4" = 1'-0"` o `3/16" = 1'-0"`
   - Mapea a escalas arquitectonicas estandar
   - A 72 DPI: `px_per_foot = escala_en_pulgadas × 72 / 12`

3. **Dimension unica** (confianza 0.40):
   - Si solo hay 1 match, lo usa pero con baja confianza

4. **Default** (ultimo recurso):
   - 12.0 px/ft si nada funciona

**Referencia cruzada**: Usa la mediana de las paginas de framing plan como referencia. Si una pagina se desvla >25% de esta referencia, la rechaza.

**Ejemplo del log**:
```
Page 3: scale from 34 dimension matches (median=9.01 px/ft, 16/34 samples)
Page 4: scale from 74 dimension matches (median=9.02 px/ft, 30/74 samples)
```

Las paginas de framing son muy consistentes (~9.01 px/ft), lo que indica una escala de 1/8" = 1'-0".

---

### Paso 6: Emparejamiento Espacial (Perfil ↔ Linea)

**Modulo**: `spatial_matcher.py`
**Entrada**: Perfiles detectados + geometrias + escalas
**Salida**: Lista de `MatchedElement` (perfil + linea + categoria + longitud)

Este es el paso mas sofisticado y computacionalmente intenso. Conecta cada etiqueta de perfil (texto) con la linea vectorial que representa ese miembro estructural.

**Tecnologia clave — Shapely STRtree**: Construye un indice espacial R-tree con todas las lineas de la pagina. Esto permite buscar la linea mas cercana a cada perfil en O(log n) en vez de O(n).

**Algoritmo de emparejamiento**:

1. Construir STRtree con todas las lineas >10px de la pagina
2. Para cada perfil detectado:
   a. Calcular el centro del bounding box del texto
   b. Buscar la linea mas cercana en el STRtree
   c. Aceptar si la distancia es ≤ 50px
   d. Si STRtree falla, intentar busqueda por fuerza bruta

3. **Categorizacion por angulo de la linea**:
   - Horizontal (angulo < 15°) → **BEAM** (viga)
   - Vertical (angulo > 75°) → **COLUMN** (columna)
   - Diagonal (15° - 75°) → **BRACE** (arriostramiento)

4. **Determinacion de longitud** (prioridad):
   a. Buscar texto de dimension anotado cerca de la linea (radio 200px)
   b. Si no hay dimension, calcular longitud del vector y convertir con la escala

5. **Ubicacion en grid**: Busca etiquetas de grilla cercanas (A, B, 1, 2, A.1, etc.)

**Performance**: Este paso es el mas lento (~50 segundos en 28 paginas). La mayoria del tiempo se gasta en las paginas de framing con muchos perfiles (paginas 4 y 5 con 247 y 259 perfiles respectivamente).

**Tasa de exito**: 1,021 de 1,026 perfiles emparejados (99.5%). Los 5 que no se emparejaron probablemente son etiquetas en tablas o notas sin linea cercana.

---

### Paso 7: Calculo de Cantidades y Pesos

**Modulo**: `quantity_engine.py`
**Entrada**: Elementos emparejados + tablas de schedules + base AISC
**Salida**: Lista de `SteelItem` (items finales con peso)

**Base de datos AISC v16**: Contiene 928 perfiles estandar con sus propiedades:
- Designacion, familia, peso por pie lineal (plf)
- Profundidad, ancho, area de seccion
- Momentos de inercia (Ix, Iy)

**Calculo de peso**:

Para perfiles estandar:
```
total_lbs = weight_plf × length_ft × count
total_tons = total_lbs / 2000
```

Para placas (PL):
```
peso = espesor × ancho × longitud × densidad_acero
densidad_acero = 0.283 lb/in³ (490 lb/ft³)
```

**Tres sub-procesos**:

1. **Procesar elementos geometricos**: Convierte cada `MatchedElement` en `SteelItem` usando lookup en AISC. Filtra items con peso cero.

2. **Procesar tablas de schedules**: Convierte filas de schedules en `SteelItem`. Determina la categoria por el tipo de tabla (column_schedule → COLUMN, etc.)

3. **Merge y deduplicacion**:
   - Los items de tablas son **autoritativos** — si un perfil aparece tanto en la geometria como en una tabla, prevalece la tabla
   - Items duplicados entre paginas: si una designacion aparece en FRAMING_PLAN (primaria) y en ELEVATION (secundaria), se descarta la version de ELEVATION

**Multiplicador de pisos**: Si `effective_floors > 1`, multiplica count, total_lbs y total_tons de todos los items en paginas FRAMING_PLAN y BRACE_ELEVATION.

**Agregacion**: Resume por (designacion, categoria) sumando conteos, longitudes y pesos. Ordena por tonelaje descendente.

---

### Paso 8: Validacion

**Modulo**: `validation_engine.py`
**Entrada**: Items finales + escalas
**Salida**: Lista de `ValidationIssue` (severidad + mensaje)

Aplica 6 verificaciones de cordura:

| Verificacion | Tipo | Criterio |
|-------------|------|----------|
| Longitud de vigas | WARNING | Fuera de 2.0 - 60.0 ft |
| Altura de columnas | WARNING | Fuera de 8.0 - 50.0 ft |
| Peso de W-shapes | ERROR | Fuera de 10 - 730 plf |
| Items con valor cero | WARNING | length_ft = 0 o weight_plf = 0 |
| Outliers estadisticos | WARNING | Z-score > 3.0 dentro de su familia (minimo 5 items) |
| Tonelaje total | INFO/WARNING | Rango esperado: 150 - 400 tons |
| Consistencia de escala | WARNING | Desviacion >10% de la mediana entre paginas |

**Deteccion de outliers por z-score**: Para cada familia de perfiles (W, HSS, L, etc.), calcula la media y desviacion estandar de las longitudes. Si un item tiene z-score > 3.0 (es decir, esta a mas de 3 desviaciones estandar de la media), lo marca como outlier.

---

### Paso 9: Generacion de Archivos de Salida

**Excel** (`steel_takeoff.xlsx`): 5 hojas formateadas:
- **Beams**: Todas las vigas
- **Columns**: Todas las columnas
- **ColdFormed**: HSS, Pipe, arriostramientos
- **Plates**: Placas
- **Summary**: Agregado por designacion con GRAND TOTAL

Incluye: encabezados con formato (fondo azul, texto blanco), filtros automaticos, freeze panes, formatos numericos, fila de subtotal por hoja.

**CSV detalle** (`steel_takeoff_detail.csv`): Un registro por item, 10 columnas. Ideal para importar en otros sistemas.

**CSV resumen** (`steel_takeoff_summary.csv`): Agregado por designacion con GRAND TOTAL. Ordenado por tonelaje descendente.

**JSON** (`steel_takeoff.json`): Exportacion completa con metadata, resumen, clasificaciones de pagina, informacion de escala, todos los items, y todos los issues de validacion.

**Reporte de validacion** (`validation_report.txt`): Texto plano con resumen y lista detallada de issues por severidad.

**Log** (`steel_takeoff.log`): Registro completo de ejecucion con timestamps, modulo de origen y nivel de severidad.

---

## Modelos de Datos

### Enums

```python
class PageType:       # GENERAL_NOTES, FRAMING_PLAN, ELEVATION, SECTION_DETAIL,
                      # CONNECTION_DETAIL, SCHEDULE, BRACE_ELEVATION, UNKNOWN

class ShapeFamily:    # W, HSS_RECT, HSS_ROUND, L, C, MC, WT, PL, PIPE

class ElementCategory:  # COLUMN, BEAM, BRACE, MISC
```

### Clases principales

| Clase | Campos clave | Proposito |
|-------|-------------|-----------|
| `BBox` | x0, y0, x1, y1 | Bounding box con propiedades (width, height, center) |
| `TextWord` | text, bbox, page_num | Palabra con posicion en el PDF |
| `LineSegment` | x0, y0, x1, y1, page_num | Linea vectorial con angulo y longitud |
| `PageGeometry` | lines, words, width, height | Toda la geometria de una pagina |
| `PageClassification` | page_type, confidence, sheet_id, title | Resultado de clasificacion |
| `ScaleInfo` | px_per_foot, source, confidence | Factor de conversion de escala |
| `ProfileHit` | designation, family, bbox, weight_plf | Perfil detectado por regex |
| `MatchedElement` | profile, line, category, length_ft | Perfil emparejado con geometria |
| `AISCShape` | designation, weight_plf, depth_in, etc. | Perfil de la base AISC |
| `SteelItem` | designation, family, category, length_ft, weight_plf, total_lbs, total_tons, count | Item final del takeoff |
| `TakeoffResult` | items, classifications, scales, validation_issues, totals | Resultado completo |

---

## Configuracion y Umbrales

Todos los parametros estan centralizados en `config.py`:

### Extraccion de geometria
| Parametro | Valor | Proposito |
|-----------|-------|-----------|
| `MIN_LINE_LENGTH_PX` | 5 | Longitud minima de linea a conservar |
| `LINE_BUFFER_LIMIT` | 100,000 | Umbral para activar filtrado progresivo |
| `MAX_LINES_PER_PAGE` | 50,000 | Hard cap por pagina |

### Calibracion de escala
| Parametro | Valor | Proposito |
|-----------|-------|-----------|
| `DIMENSION_SEARCH_RADIUS_PX` | 20 | Radio para buscar dimensiones cerca de lineas |
| `SCALE_OUTLIER_THRESHOLD` | 0.10 | 10% de desviacion para rechazar muestras |
| `MIN_SCALE_SAMPLES` | 2 | Minimo de muestras concordantes |
| `DEFAULT_PX_PER_FOOT` | 12.0 | Escala por defecto si nada funciona |

### Deteccion de perfiles
| Parametro | Valor | Proposito |
|-----------|-------|-----------|
| `ADJACENT_WORD_GAP_PX` | 30 | Distancia maxima para fusionar palabras |

### Emparejamiento espacial
| Parametro | Valor | Proposito |
|-----------|-------|-----------|
| `MATCH_DISTANCE_PX` | 50 | Distancia maxima perfil-linea |
| `DIMENSION_SEARCH_RADIUS` | 200 | Radio para buscar dimensiones anotadas |
| `HORIZONTAL_ANGLE_LIMIT` | 15° | Angulo maximo para clasificar como viga |
| `VERTICAL_ANGLE_LIMIT` | 75° | Angulo minimo para clasificar como columna |

### Validacion
| Parametro | Valor | Proposito |
|-----------|-------|-----------|
| `BEAM_LENGTH_RANGE_FT` | (2.0, 60.0) | Rango esperado para vigas |
| `COLUMN_HEIGHT_RANGE_FT` | (8.0, 50.0) | Rango esperado para columnas |
| `ZSCORE_OUTLIER_THRESHOLD` | 3.0 | Umbral de z-score para outliers |
| `EXPECTED_TONNAGE_RANGE` | (150.0, 400.0) | Rango esperado de tonelaje total |

### AI
| Parametro | Valor | Proposito |
|-----------|-------|-----------|
| `CLAUDE_MODEL` | claude-sonnet-4 | Modelo de Claude a usar |
| `AI_MAX_CALLS_PER_RUN` | 100 | Presupuesto maximo de llamadas API |
| `PAGE_RENDER_DPI_CLASSIFY` | 72 | DPI para clasificacion (rapido) |
| `PAGE_RENDER_DPI_VISION` | 150 | DPI para extraccion detallada |

---

## Patrones de Diseno y Decisiones Tecnicas

### 1. Pipeline secuencial con logging por etapa

Cada paso tiene un header, un timer, y un resumen al final. Esto permite diagnosticar exactamente donde hay problemas y cuanto tarda cada fase.

### 2. Fallback chain: Regex → AI

El sistema intenta resolver todo con metodos deterministicos (regex, heuristicas, indices espaciales) antes de recurrir a la API de Claude. Esto minimiza costos y latencia. La AI solo se activa cuando la confianza del metodo principal es baja.

### 3. Filtrado progresivo

En vez de cargar todos los elementos y filtrar despues (lo que podria agotar la memoria), el extractor de geometria filtra sobre la marcha, ajustando dinamicamente el umbral.

### 4. Indice espacial STRtree

El emparejamiento de perfiles con lineas seria O(n x m) por fuerza bruta. Con el R-tree de Shapely, cada busqueda es O(log n), haciendo factible procesar paginas con 20,000+ lineas.

### 5. Datos autoritativos de tablas

Cuando un perfil aparece tanto en la geometria del plano como en una tabla de schedule, el sistema prioriza la tabla porque los datos tabulares son mas precisos (tienen longitudes y cantidades explicitas).

### 6. Deduplicacion por pagina primaria/secundaria

Si un perfil W14X22 aparece en una planta de framing (FRAMING_PLAN) Y en una elevacion (ELEVATION), solo se cuenta la version del framing plan. Esto evita contar doble los mismos elementos que aparecen en multiples vistas.

### 7. Inicializacion lazy del cliente AI

El `AIHelper` no inicializa el cliente de Anthropic hasta que realmente se necesita. Si todo se resuelve por regex, no se importa ni se conecta nunca.

---

## Propuesta de Valor

### Para quien es esta solucion?

- **Estimadores de acero** que hacen takeoffs para licitaciones
- **Ingenieros de costos** que necesitan cantidades para presupuestos
- **Fabricantes de acero** que reciben planos y necesitan listas de materiales
- **Project managers** que necesitan verificar estimados existentes
- **Firmas de ingenieria** con volumenes altos de proyectos

### Que valor agrega?

#### 1. Velocidad radical

| Metrica | Manual | Automatizado | Mejora |
|---------|--------|-------------|--------|
| Tiempo por proyecto (edificio comercial 20-30 paginas) | 8-16 horas | 1-2 minutos | **~400x mas rapido** |
| Tiempo por proyecto (edificio industrial complejo) | 24-40 horas | 2-5 minutos | **~500x mas rapido** |
| Proyectos procesables por dia | 0.5 - 1 | 50+ | **50x mas throughput** |

#### 2. Consistencia

Un humano se cansa, se distrae, y omite elementos despues de horas de trabajo repetitivo. El sistema aplica exactamente los mismos criterios a cada perfil en cada pagina, sin fatiga.

#### 3. Trazabilidad completa

Cada item en el takeoff tiene asociado:
- La pagina del PDF de donde se extrajo
- La ubicacion en la grilla
- La fuente de la longitud (dimension text vs vector measurement)
- El nivel de confianza de la clasificacion
- Warnings si algo parece anomalo

Un estimador manual tipicamente no documenta a este nivel de detalle.

#### 4. Deteccion de anomalias

El sistema automaticamente identifica:
- Longitudes fuera de rango (vigas de >60ft, columnas de <8ft)
- Outliers estadisticos (z-score > 3.0)
- Designaciones no encontradas en la base AISC
- Inconsistencias de escala entre paginas
- Items con peso cero

Un estimador manual podria no notar que una viga de 90 pies no tiene sentido fisico.

#### 5. Multiples formatos de salida

Produce Excel, CSV, JSON, TXT y log en una sola ejecucion. Un estimador manual tipicamente solo produce un Excel.

#### 6. Auto-deteccion inteligente

Detecta automaticamente:
- Numero de pisos del edificio (sin que el usuario lo especifique)
- Tipo de cada pagina del PDF
- Escala de cada pagina
- Tablas de schedules y su estructura

---

## Estimacion de Ahorro de Tiempo

### Escenario: Edificio comercial tipico (20-30 paginas)

| Tarea | Tiempo Manual | Tiempo Automatizado | Ahorro |
|-------|--------------|--------------------|----|
| Clasificar paginas | 15-30 min | 0.1 s | ~30 min |
| Identificar perfiles (revisar cada pagina, anotar designaciones) | 2-4 horas | 0.2 s | ~3 horas |
| Medir longitudes (usar regla de escala, anotar cada una) | 2-4 horas | 50 s | ~3 horas |
| Buscar pesos AISC (consultar manual para cada designacion unica) | 30-60 min | 0.1 s | ~45 min |
| Calcular pesos (length x plf x qty, para cada item) | 30-60 min | 0.1 s | ~45 min |
| Extraer datos de schedules | 30-60 min | 0.1 s | ~45 min |
| Compilar en Excel (formatear, subtotales, categorias) | 1-2 horas | 0.3 s | ~1.5 horas |
| Verificacion basica | 30-60 min | 0.1 s | ~45 min |
| **TOTAL** | **8-16 horas** | **~1 min** | **8-16 horas** |

### Escenario: 10 proyectos por mes

| Metrica | Manual | Automatizado |
|---------|--------|-------------|
| Horas por mes en takeoffs | 80-160 horas | ~1 hora (incluyendo revision) |
| Costo estimado (a $50/hora de estimador) | $4,000 - $8,000/mes | ~$50/mes |
| Proyectos que se pueden cotizar | 10 | 100+ |

### Ahorro real esperado

El sistema **no elimina** la revision humana — un estimador senior deberia revisar los resultados, especialmente los warnings. Pero reduce el trabajo de "produccion" (contar, medir, calcular) de horas a segundos, dejando al humano solo el trabajo de "verificacion y juicio" (revisar anomalias, ajustar valores sospechosos).

**Estimacion conservadora**: El sistema ahorra **6-12 horas por proyecto** en un edificio comercial de 20-30 paginas. En una firma que procesa 10 proyectos por mes, eso es **60-120 horas mensuales** de trabajo de estimacion.

**Beneficio adicional no cuantificado**: La velocidad permite cotizar **mas proyectos en menos tiempo**, lo que incrementa la tasa de licitaciones ganadas. Un estimador que antes procesaba 1 proyecto por dia ahora puede procesar 10+ y dedicar su tiempo al analisis de valor, no a la extraccion de datos.

---

## Limitaciones Conocidas

### Precision de longitudes
- Las longitudes derivadas de vectores (vs. dimension text) dependen de la precision de la calibracion de escala. En paginas con escalas inusuales o multiples escalas, las longitudes pueden ser incorrectas.
- Algunas etiquetas de perfil se emparejan con lineas de construccion (gridlines, titleblock borders) en vez del miembro real, produciendo longitudes de 74.5 ft o 90.0 ft que corresponden al ancho de la pagina.

### Paginas de elevacion
- Las elevaciones usan escalas diferentes a las plantas de framing. El emparejamiento espacial puede producir longitudes incorrectas en estas paginas.

### Ruido en schedules
- La extraccion de tablas puede capturar texto que no es una designacion valida (ej. "2\"", "(3)", "1/4\"").

### Perfiles no estandar
- Designaciones que no estan en la base AISC v16 (928 perfiles) no tendran peso. El sistema las reporta como "unresolved designations".

### Scope
- Solo acero estructural. No cubre concreto, madera, cimentaciones, o acabados.
- No distingue entre acero existente y nuevo en proyectos de renovacion.

---

## Como ejecutar

### Requisitos
```bash
pip install -r requirements.txt
```

### Ejecucion basica
```bash
python -m steel_takeoff --pdf planos.pdf
```

### Con modo debug (genera JSONs intermedios)
```bash
python -m steel_takeoff --pdf planos.pdf --debug
```

### Con directorio de salida personalizado
```bash
python -m steel_takeoff --pdf planos.pdf --output-dir ./resultados
```

### Con override manual de pisos
```bash
python -m steel_takeoff --pdf planos.pdf --floors 5
```

### Con API key de Claude (para fallback AI)
```bash
export ANTHROPIC_API_KEY=sk-ant-...
python -m steel_takeoff --pdf planos.pdf --debug
```

O crear un archivo `.env` en el directorio del proyecto:
```
ANTHROPIC_API_KEY=sk-ant-...
```

---

## Tests

```bash
python -m pytest steel_takeoff/tests/ -v
```

Cobertura actual:
- `test_profile_detector.py`: Patrones regex para todas las familias de perfiles
- `test_quantity_engine.py`: Lookup AISC y calculo de pesos
- `test_scale_calibrator.py`: Parsing de dimensiones y calibracion
- `test_spatial_matcher.py`: Indice espacial y categorizacion por angulo
