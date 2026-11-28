---
name: urbanismo-galicia
description: Consulta urbanística y territorial oficial en Galicia mediante el servidor MCP urbanismo-galicia (Catastro OVC, CartoCiudad IGN, Plan Básico Autonómico PBA en IDEG, planeamiento municipal en SIOTUGA y generación de informes en PDF). Úsalo siempre que el usuario pregunte por la clasificación urbanística, PXOM, PBA, afecciones sectoriales o quiera un informe urbanístico PDF a partir de una dirección, referencia catastral o coordenada en Galicia.
---

# Urbanismo y Territorio en Galicia (`urbanismo-galicia`)

## Cuándo usar
* Cuando el usuario aporte una **dirección postal**, **Referencia Catastral** o **coordenadas** en Galicia y necesite saber:
  * Clasificación y categorización urbanística del suelo (PXOM / Modificaciones Puntuales / Normas Subsidiarias en **SIOTUGA**).
  * Asentamientos, ordenación territorial (POL, PEOSE, PIA, PLS, PTI) y afecciones sectoriales (Patrimonio Cultural, Costas, Augas, Estradas, Forestal, Riscos, Paisaxe, etc.) en el **Plan Básico Autonómico (PBA / IDEG)**.
  * Datos catastrales básicos y coordenadas oficiales `EPSG:25829` (ETRS89 UTM huso 29N).
* Cuando el usuario pida emitir o guardar un **informe urbanístico en `.pdf`**.

## Flujo recomendado
1. **Para consultas en chat:** invoca `ficha_urbanistica_completa` pasando `referencia_catastral`, `direccion` o `(x, y, srs)`.
2. **Para generar el informe en `.pdf`:**
   * **REGLA OBLIGATORIA:** antes de invocar `generar_informe_urbanistico_pdf`, si el usuario no ha indicado todavía la ruta exacta donde quiere guardar el archivo, **pregúntale siempre en qué carpeta desea guardar el PDF**.
   * Una vez confirmada la carpeta, llama a `generar_informe_urbanistico_pdf` pasando `carpeta_salida` junto con `referencia_catastral`, `direccion` o `(x, y, srs)`.
3. Si solo necesitas afecciones autonómicas o explorar las capas de un municipio, usa `consultar_pba_afecciones`, `listar_capas_siotuga_concello` o `consultar_siotuga_planeamiento`.

## Reglas de rigor técnico
* **No inventes normativa ni calificaciones:** presenta únicamente las capas, códigos (`cla_ley`, `cat_ley`, `cat_plan`, `ASENTDOT`, afecciones) y fechas devueltas por las herramientas MCP.
* **Búsqueda por dirección:** la geocodificación vía CartoCiudad (IGN) sitúa el portal aproximado; verifica y muestra siempre la Referencia Catastral resultante para que el técnico confirme que corresponde exactamente a la parcela deseada.
* **Alcance puntual vs. parcela completa:** la consulta se realiza sobre el centroide catastral o coordenada aportada; advierte siempre al técnico si la parcela puede verse afectada parcialmente en bordes de servidumbres (costas, policía de márgenes, estradas, patrimonio) y facilita los enlaces oficiales incluidos en la respuesta.
* **Jerarquía gallega:** recuerda contrastar las ordenanzas del PXOM/PBM (SIOTUGA) con la Lei 2/2016 do Solo de Galicia (LSG), el Decreto 143/2016 (RLSG) y las afecciones sectoriales prevalentes del PBA.
