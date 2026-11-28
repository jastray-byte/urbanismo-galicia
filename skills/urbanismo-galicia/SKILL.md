---
name: urbanismo-galicia
description: Consulta urbanística y territorial oficial en Galicia mediante el servidor MCP urbanismo-galicia (Catastro OVC, Plan Básico Autonómico PBA en IDEG y planeamiento municipal en SIOTUGA). Úsalo siempre que el usuario pregunte por la clasificación urbanística, PXOM, PBA o afecciones sectoriales de una parcela o coordenada en Galicia.
---

# Urbanismo y Territorio en Galicia (`urbanismo-galicia`)

## Cuándo usar
* Cuando el usuario aporte una **Referencia Catastral** o **coordenadas** en Galicia y necesite saber:
  * Clasificación y categorización urbanística del suelo (PXOM / Modificaciones Puntuales / Normas Subsidiarias en **SIOTUGA**).
  * Asentamientos, ordenación territorial (POL, PEOSE, PIA, PLS, PTI) y afecciones sectoriales (Patrimonio Cultural, Costas, Augas, Estradas, Forestal, Riscos, Paisaxe, etc.) en el **Plan Básico Autonómico (PBA / IDEG)**.
  * Datos catastrales básicos y coordenadas oficiales `EPSG:25829` (ETRS89 UTM huso 29N).

## Flujo recomendado
1. Para un análisis completo en un solo paso, invoca `ficha_urbanistica_completa` pasando `referencia_catastral` o `(x, y, srs)`.
2. Si solo necesitas afecciones autonómicas o probar un subconjunto rápido, usa `consultar_pba_afecciones` (`grupo="basico"` o `"todas"`).
3. Si necesitas explorar qué instrumentos de planeamiento tiene un municipio, usa `listar_capas_siotuga_concello` y después `consultar_siotuga_planeamiento`.

## Reglas de rigor técnico
* **No inventes normativa ni calificaciones:** presenta únicamente las capas, códigos (`cla_ley`, `cat_ley`, `cat_plan`, `ASENTDOT`, afecciones) y fechas devueltas por las herramientas MCP.
* **Alcance puntual vs. parcela completa:** la consulta se realiza sobre el centroide catastral o coordenada aportada; advierte siempre al técnico si la parcela puede verse afectada parcialmente en bordes de servidumbres (costas, policía de márgenes, estradas, patrimonio) y facilita los enlaces oficiales incluidos en la respuesta.
* **Jerarquía gallega:** recuerda contrastar las ordenanzas del PXOM/PBM (SIOTUGA) con la Lei 2/2016 do Solo de Galicia (LSG), el Decreto 143/2016 (RLSG) y las afecciones sectoriales prevalentes del PBA.
