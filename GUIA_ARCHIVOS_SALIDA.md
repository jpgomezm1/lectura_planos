# Guia de Archivos de Salida - Steel Takeoff

Esta guia explica como interpretar y utilizar cada archivo generado por el pipeline de Steel Takeoff.

---

## Resumen de Archivos

| Archivo | Formato | Uso Principal |
|---------|---------|---------------|
| `steel_takeoff.xlsx` | Excel | Revision y presentacion final del takeoff |
| `steel_takeoff_detail.csv` | CSV | Analisis item por item, importacion a otros sistemas |
| `steel_takeoff_summary.csv` | CSV | Resumen agregado por designacion |
| `steel_takeoff.json` | JSON | Datos completos para integracion programatica |
| `validation_report.txt` | Texto | Control de calidad y revision de anomalias |
| `steel_takeoff.log` | Log | Diagnostico y trazabilidad del proceso |

---

## 1. `steel_takeoff.xlsx` - Libro Excel

El archivo principal para revision humana. Contiene **5 hojas**:

### Hojas de Detalle (Beams, Columns, ColdFormed, Plates)

Cada hoja filtra los items por categoria y contiene las columnas:

| Columna | Descripcion |
|---------|-------------|
| **Designation** | Perfil de acero (ej. `W14X22`, `HSS4X4X3/8`) |
| **Family** | Familia AISC: `W`, `HSS_RECT`, `L`, `C`, `WT`, `PL` |
| **Category** | Clasificacion: `BEAM`, `COLUMN`, `BRACE`, `MISC` |
| **Length (ft)** | Longitud estimada en pies |
| **Weight (plf)** | Peso por pie lineal (lbs/ft) de la base AISC |
| **Total (lbs)** | Peso total = `length_ft x weight_plf x count` |
| **Total (tons)** | Peso en toneladas cortas (`total_lbs / 2000`) |
| **Page** | Pagina del PDF de donde se extrajo |
| **Grid Location** | Ubicacion en la cuadricula (si fue detectada) |

Cada hoja incluye una fila **SUBTOTAL** al final con la suma de `Total (lbs)` y `Total (tons)`.

### Hoja Summary

Agrega todos los items por designacion. Muestra conteo total, longitud acumulada y peso total. Incluye una fila **GRAND TOTAL** al final.

### Como usarlo

- Usa los **filtros automaticos** (fila 1 tiene auto-filter) para buscar designaciones especificas.
- Ordena por `Total (tons)` descendente para ver que perfiles dominan el peso.
- Revisa items con `Length (ft)` sospechosamente cortos (<2 ft) o largos (>60 ft) — probablemente son errores de emparejamiento espacial.

---

## 2. `steel_takeoff_detail.csv` - Detalle CSV

Mismo contenido que las hojas de detalle del Excel, pero en un solo archivo CSV plano con **todos** los items.

### Columnas

```
designation, family, category, length_ft, weight_plf, total_lbs, total_tons, page_num, grid_location, count
```

### Como usarlo

- **Importar a Excel/Google Sheets** para analisis personalizado con tablas dinamicas.
- **Filtrar ruido**: eliminar filas donde `total_lbs = 0.0` — son items que no se pudieron resolver en la base AISC.
- **Analisis por pagina**: agrupar por `page_num` para ver que aporta cada plano.
- **Verificar multiplicador de pisos**: los items de paginas FRAMING_PLAN y BRACE_ELEVATION tendran `count` multiplicado por el numero de pisos detectados (ej. `count=2` si se detectaron 2 pisos).

### Items con ruido

Las primeras filas pueden contener items invalidos extraidos de tablas de schedules (ej. `2"`, `(3)`, `1/4"`, `5/16"`). Estos tienen `total_lbs = 0.0` y se pueden filtrar de forma segura:

```
# En Python/Pandas:
df = pd.read_csv("steel_takeoff_detail.csv")
df_clean = df[df["total_lbs"] > 0]
```

---

## 3. `steel_takeoff_summary.csv` - Resumen CSV

Agrega los items por designacion unica. Es el archivo mas compacto para una vista general.

### Columnas

```
designation, family, category, count, total_length_ft, weight_plf, total_lbs, total_tons
```

### Como usarlo

- **Lista de compras**: usar como base para solicitar cotizaciones a proveedores.
- **Top contribuyentes**: esta ordenado por `total_tons` descendente — los primeros perfiles son los que mas pesan.
- **Ultima fila** = `GRAND TOTAL` con el tonelaje total del proyecto.

### Ejemplo de las primeras filas

```
W14X22   | 232 pzas | 39.45 tons   (perfil mas usado)
W24X55   |  36 pzas | 20.34 tons
W16X26   | 100 pzas | 15.93 tons   (como columna)
W8X67    |  14 pzas | 15.91 tons
W12X19   |  96 pzas | 14.10 tons
```

---

## 4. `steel_takeoff.json` - Datos Completos JSON

Archivo maestro con **toda** la informacion del pipeline. Ideal para integracion programatica o post-procesamiento.

### Estructura

```json
{
  "meta": {
    "total_items": 987,
    "total_tons": 383.03,
    "total_lbs": 766064.73,
    "unique_designations": 76,
    "api_calls_used": 0,
    "api_tokens_used": 0
  },
  "summary": {
    "by_designation": [ ... ]    // Resumen agregado
  },
  "page_classifications": [ ... ], // Tipo de cada pagina del PDF
  "scale_info": [ ... ],           // Calibracion de escala por pagina
  "items": [ ... ],                // Todos los items individuales
  "validation_issues": [ ... ]     // Todos los warnings/errores
}
```

### Secciones clave

| Seccion | Que contiene |
|---------|--------------|
| `meta` | Totales globales y uso de API |
| `summary.by_designation` | Array de perfiles agregados, ordenados por tonelaje descendente |
| `page_classifications` | Tipo asignado a cada pagina (`FRAMING_PLAN`, `ELEVATION`, `GENERAL_NOTES`, etc.) con nivel de confianza |
| `scale_info` | Factor `px_per_foot` por pagina — util para entender si las longitudes son confiables |
| `items` | Cada item individual con su designacion, longitud, peso, pagina y ubicacion |
| `validation_issues` | Lista de warnings con severidad, mensaje, pagina y elemento afectado |

### Como usarlo

```python
import json

with open("steel_takeoff.json") as f:
    data = json.load(f)

# Tonelaje total
print(data["meta"]["total_tons"])  # 383.03

# Top 5 perfiles por peso
for entry in data["summary"]["by_designation"][:5]:
    print(f"{entry['designation']}: {entry['total_tons']:.1f} tons ({entry['count']} pzas)")

# Paginas clasificadas como framing
framing = [p for p in data["page_classifications"] if p["type"] == "FRAMING_PLAN"]

# Items con warnings
warnings = [v for v in data["validation_issues"] if v["severity"] == "WARNING"]
```

---

## 5. `validation_report.txt` - Reporte de Validacion

Archivo de texto plano con todos los problemas detectados durante la validacion.

### Estructura

```
======================================================================
STEEL TAKEOFF VALIDATION REPORT
======================================================================

Total Items: 987
Unique Designations: 76
Total Tonnage: 383.03 tons

Errors: 0  |  Warnings: 345  |  Info: 1
----------------------------------------------------------------------

[WARNING]
  - Beam W8X58 length 74.5 ft outside expected range (2.0-60.0 ft) (page 24)
  - Column W8X58 height 3.3 ft outside expected range (8.0-50.0 ft) (page 27)
  ...

[INFO]
  - Total tonnage 383.0 tons is within expected range (150.0-400.0 tons).

======================================================================
END OF REPORT
```

### Tipos de issues

| Severidad | Significado |
|-----------|-------------|
| **ERROR** | Problema critico que probablemente invalida el resultado (ej. designacion no encontrada en AISC) |
| **WARNING** | Anomalia que requiere revision manual (ej. longitudes fuera de rango) |
| **INFO** | Observacion informativa (ej. tonelaje dentro del rango esperado) |

### Patrones comunes de warnings

| Patron | Causa probable | Accion |
|--------|---------------|--------|
| `length X ft outside expected range (2.0-60.0 ft)` con valores **muy cortos** (<2 ft) | El perfil se emparejo con una linea cercana corta en vez de la linea real del miembro | Revisar visualmente esa pagina del PDF |
| `length 74.5 ft` o `90.0 ft` repetidamente | El perfil se emparejo con una linea de construccion que cruza toda la pagina | Falso positivo — descartar |
| `height X ft outside expected range (8.0-50.0 ft)` para columnas | Columna emparejada con linea en pagina de elevacion con escala diferente | Revisar si la escala de esa pagina es correcta |
| `Outlier: W8X58 length 74.5 ft (z-score=4.5)` | Item con longitud estadisticamente anomala respecto a su familia | Probablemente error de emparejamiento |
| `Scale inconsistency on pages ...` | Las escalas calibradas varian mucho entre paginas | Normal si hay mezcla de escalas en planos (1/4"=1', 3/4"=1', etc.) |
| `X items have zero or unknown weight per foot` | La designacion no se encontro en la base de datos AISC | Verificar si la designacion es correcta |

### Como usarlo

1. **Primero revisar la linea de resumen**: `Errors: 0 | Warnings: 345 | Info: 1`
2. **Si hay ERRORs**: son prioritarios, indican datos faltantes o inconsistencias graves.
3. **Filtrar warnings repetitivos**: muchos warnings son el mismo patron (ej. columnas con alturas de 3.3 ft en page 27). Agrupar mentalmente por pagina y designacion.
4. **Outliers al final**: la seccion de outliers estadisticos muestra items con z-score alto — estos son los mas sospechosos.

---

## 6. `steel_takeoff.log` - Log del Pipeline

Registro completo de ejecucion con timestamps, paso a paso.

### Formato

```
2026-03-03 21:15:03 | INFO     | steel_takeoff.pipeline         | PASO 1/9 : Extraccion de geometria del PDF
2026-03-03 21:15:03 | DEBUG    | steel_takeoff.modules.geometry_extractor | Page 0: 1984 raw elements -> 5647 lines
```

Cada linea contiene:
- **Timestamp**: fecha y hora exacta
- **Nivel**: `DEBUG`, `INFO`, `WARNING`, `ERROR`
- **Modulo**: que parte del codigo genero el mensaje
- **Mensaje**: detalle de la operacion

### Secciones del log (9 pasos)

| Paso | Que buscar |
|------|-----------|
| **PASO 1** - Geometria | Cuantas lineas y palabras por pagina. Paginas con muchos elementos (>100K raw) son complejas |
| **PASO 2** - Clasificacion | Tipo asignado a cada pagina y nivel de confianza. Buscar paginas marcadas como `UNKNOWN` |
| **Floor detection** | `Floor count detected from text: N` o `Floor count detected by AI`. Verifica que el numero sea correcto |
| **PASO 3** - Tablas | Que schedules se encontraron y cuantas filas. Buscar `insufficient columns` |
| **PASO 4** - Perfiles | Cantidad de perfiles por pagina y familias detectadas |
| **PASO 5** - Escala | Factor px/ft por pagina. Las paginas de framing deben tener valores consistentes (~9 px/ft en este caso) |
| **PASO 6** - Emparejamiento | Porcentaje de perfiles emparejados con linea. Buscar paginas con bajo match rate |
| **PASO 7** - Cantidades | `unresolved designations` = perfiles no encontrados en AISC. `Applied floor multiplier` confirma el multiplicador |
| **PASO 8** - Validacion | Conteo de errores y warnings |
| **PASO 9** - Salida | Archivos generados |

### Como usarlo

- **Diagnostico rapido**: buscar `WARNING` y `ERROR` en el archivo.
- **Performance**: cada paso muestra `Completado en X.Xs` — el paso 6 (emparejamiento) suele ser el mas lento.
- **Verificar pisos**: buscar la linea `Effective floor count` para confirmar que el multiplicador es correcto.
- **API usage**: al final del log se muestra `API calls: N (tokens: X)` — si es 0, significa que todo se resolvio sin llamar a Claude.

---

## Flujo de Revision Recomendado

1. **Empezar por `validation_report.txt`** — cuantos errores hay? Los warnings son manejables?
2. **Abrir `steel_takeoff.xlsx`** en Excel:
   - Revisar la hoja **Summary** para el panorama general
   - En cada hoja de detalle, ordenar por longitud y verificar valores extremos
3. **Si algo no cuadra**, consultar `steel_takeoff.log` para entender que paso en esa pagina especifica
4. **Para post-procesamiento automatizado**, usar `steel_takeoff.json` o `steel_takeoff_detail.csv`
5. **Para cotizaciones**, usar `steel_takeoff_summary.csv` como lista de materiales base
