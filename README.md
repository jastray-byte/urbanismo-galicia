# Urbanismo Galicia MCP (Plugin para Antigravity)

Servidor MCP y *skill* de Antigravity para consulta urbanística y territorial oficial en Galicia en tiempo real, exportación CAD/GIS y emisión de informes en `.pdf`:

* **Catastro (OVC + INSPIRE WFS) + CartoCiudad (IGN):** localización por **dirección postal**, **Referencia Catastral**, **polígono y parcela rústica**, o **coordenadas** (`EPSG:25829` / `EPSG:4326`), conversión inversa, subparcelas rústicas y descarga oficial de geometría en **`.gml` INSPIRE** y **`.dxf` (`EPSG:25829`) para AutoCAD** con **curvas de nivel adaptativas (`MDT 2m` PNOA - IDEG)**.
* **Plan Básico Autonómico (PBA / IDEG):** consulta paralela de asentamientos, ordenación territorial (`POL`, `PEOSE`, `PIA_PRS`, `PLS`, `PTI_PTE`) y afecciones sectoriales (`PatrimonioCultural`, `Augas`, `Costas`, `Transporte`, `Forestal`, `MedioAmbiente_CN`, `Riscos`, etc.) vía `ideg.xunta.gal`.
* **SIOTUGA (Planeamiento Municipal):** listado de instrumentos y consulta puntual (`WMS 1.3.0 GetFeatureInfo` en GML) sobre las capas vectoriales municipales vía `siotuga.xunta.gal`.
* **Informe Urbanístico en PDF:** generación automática de informe A4 corporativo con datos catastrales, plano de situación WMS de Catastro, planeamiento SIOTUGA y afecciones del PBA en la carpeta elegida por el usuario.

## Herramientas expuestas
* `localizar_parcela_catastro`
* `consultar_catastro_rustica`
* `descargar_parcela_dxf_gml`
* `consultar_pba_afecciones`
* `listar_capas_siotuga_concello`
* `consultar_siotuga_planeamiento`
* `ficha_urbanistica_completa`
* `generar_informe_urbanistico_pdf`

## Instalación en un nuevo equipo
1. Clona este repositorio dentro de `~/.gemini/config/plugins/urbanismo-galicia`:
   ```powershell
   git clone https://github.com/jastray-byte/Urbanismo-Galicia-MCP.git "$HOME\.gemini\config\plugins\urbanismo-galicia"
   ```
2. Crea el entorno virtual e instala las dependencias:
   ```powershell
   python -m venv .venv
   .\.venv\Scripts\pip install -r requirements.txt
   ```
3. Copia `mcp_config.example.json` como `mcp_config.json` y sustituye `<TU_USUARIO>` por tu usuario de Windows (en macOS/Linux apunta a `.venv/bin/python`).
4. Recarga Antigravity para cargar el plugin.
