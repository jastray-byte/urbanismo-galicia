---
name: urbanismo-galicia
description: Consulta urbanística y territorial oficial en Galicia mediante el servidor MCP urbanismo-galicia (Catastro OVC urbana y rústica, INSPIRE WFS DXF/GML, CartoCiudad IGN, Plan Básico Autonómico PBA en IDEG, SIOTUGA y generación de informes PDF). Úsalo siempre que el usuario pregunte por la clasificación urbanística, PXOM, PBA, afecciones, descarga de parcela DXF/GML o informe PDF en Galicia.
---

# Urbanismo y Territorio en Galicia (`urbanismo-galicia`)

## Cuándo usar
* Cuando el usuario aporte una **dirección postal**, **Referencia Catastral**, **municipio + polígono + parcela (rústica)** o **coordenadas** en Galicia y necesite saber:
  * Clasificación y categorización urbanística del suelo (PXOM / Modificaciones Puntuales / Normas Subsidiarias en **SIOTUGA**).
  * Asentamientos, ordenación territorial (POL, PEOSE, PIA, PLS, PTI) y afecciones sectoriales (Patrimonio Cultural, Costas, Augas, Estradas, Forestal, Riscos, Paisaxe, etc.) en el **Plan Básico Autonómico (PBA / IDEG)**.
  * Datos catastrales urbanos o rústicos (subparcelas de cultivo, coordenadas `EPSG:25829`).
* Cuando el usuario pida descargar el contorno de parcela en **`.dxf` (AutoCAD `EPSG:25829`)** y/o **`.gml` INSPIRE**, o generar un **informe urbanístico en `.pdf`**.

## Flujo recomendado
1. **Para consultas en chat:** invoca `ficha_urbanistica_completa` pasando `referencia_catastral`, `direccion`, `(municipio, poligono, parcela, provincia)` o `(x, y, srs)`. Para consultas rústicas rápidas usa `consultar_catastro_rustica`.
2. **Para generar un informe `.pdf` o descargar `.dxf` / `.gml`:**
   * **REGLA OBLIGATORIA:** si el usuario no ha indicado todavía en qué carpeta guardar los archivos, **pregúntale siempre la carpeta de destino** antes de llamar a `generar_informe_urbanistico_pdf` o `descargar_parcela_dxf_gml`.
   * Una vez confirmada la carpeta, pasa `carpeta_salida` junto con la identificación de la parcela.
3. Si solo necesitas explorar capas municipales o afecciones autonómicas, usa `listar_capas_siotuga_concello`, `consultar_siotuga_planeamiento` o `consultar_pba_afecciones`.

## Reglas de rigor técnico
* **No inventes normativa ni calificaciones:** presenta únicamente las capas, códigos (`cla_ley`, `cat_ley`, `cat_plan`, `ASENTDOT`, afecciones) y fechas devueltas por las herramientas MCP.
* **Búsqueda por dirección o rústica:** verifica y muestra siempre la Referencia Catastral resultante para que el técnico confirme la parcela exacta.
* **Alcance puntual vs. parcela completa:** las consultas SIOTUGA/PBA se evalúan sobre el centroide catastral o coordenada aportada; advierte siempre si la parcela puede verse afectada parcialmente en bordes de servidumbres y facilita los enlaces oficiales.
* **Altimetría y curvas de nivel (`MDT02` IDEG):** en parcelas de Galicia, `descargar_parcela_dxf_gml` genera curvas de nivel 3D adaptadas automáticamente al desnivel real de la parcela (`equidistancia_m=0`), y `generar_informe_urbanistico_pdf` incluye cotas extremas y pendiente orientativa. Advierte siempre que el MDT 2m es orientativo y no sustituye a un levantamiento topográfico.
* **Jerarquía gallega:** contrasta las ordenanzas del PXOM/PBM (SIOTUGA) con la Lei 2/2016 do Solo de Galicia (LSG), el Decreto 143/2016 (RLSG) y las afecciones sectoriales prevalentes del PBA.
