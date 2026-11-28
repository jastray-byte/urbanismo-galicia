# Urbanismo Galicia MCP (Plugin para Antigravity)

Servidor MCP y *skill* de Antigravity para consulta urbanística y territorial oficial en Galicia en tiempo real:

* **Catastro (OVC):** localización por Referencia Catastral o coordenadas (`EPSG:25829` / `EPSG:4326`), conversión inversa y listado de inmuebles de finca matriz (`Consulta_CPMRC`, `Consulta_RCCOOR`, `Consulta_DNPRC`).
* **Plan Básico Autonómico (PBA / IDEG):** consulta paralela de asentamientos, ordenación territorial (`POL`, `PEOSE`, `PIA_PRS`, `PLS`, `PTI_PTE`) y afecciones sectoriales (`PatrimonioCultural`, `Augas`, `Costas`, `Transporte`, `Forestal`, `MedioAmbiente_CN`, `Riscos`, etc.) vía `ideg.xunta.gal`.
* **SIOTUGA (Planeamiento Municipal):** listado de instrumentos y consulta puntual (`WMS 1.3.0 GetFeatureInfo` en GML) sobre las capas vectoriales municipales vía `siotuga.xunta.gal`.

## Herramientas expuestas
* `localizar_parcela_catastro`
* `consultar_pba_afecciones`
* `listar_capas_siotuga_concello`
* `consultar_siotuga_planeamiento`
* `ficha_urbanistica_completa`

## Instalación en un nuevo equipo
1. Clona este repositorio dentro de `~/.gemini/config/plugins/urbanismo-galicia`.
2. Crea el entorno virtual e instala las dependencias:
   ```powershell
   python -m venv .venv
   .\.venv\Scripts\pip install -r requirements.txt
   ```
3. Ajusta en `mcp_config.json` las rutas absolutas hacia `.venv\Scripts\python.exe` y `server\urbanismo_galicia_mcp.py` si el usuario de Windows cambia.
4. Recarga Antigravity para cargar el plugin.
