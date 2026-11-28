"""Generador de informe urbanístico preliminar en PDF A4 (Gaener2011 / Galicia)."""

from __future__ import annotations

import io
import logging
from datetime import datetime
from pathlib import Path
from typing import Any

from fpdf import FPDF

logging.getLogger("fontTools").setLevel(logging.WARNING)
logging.getLogger("fpdf").setLevel(logging.WARNING)

# Paleta corporativa Gaener2011, S.L.U.
COLOR_AZUL = (18, 77, 94)      # #124D5E
COLOR_VERDE = (116, 150, 80)   # #749650
COLOR_GRIS = (166, 150, 135)   # #A69687
COLOR_TEXTO = (34, 34, 34)
COLOR_FONDO = (244, 247, 248)
COLOR_BORDE = (210, 218, 220)
COLOR_AVISO_BG = (252, 248, 238)

WINDOWS_FONTS = {
    "": Path(r"C:\Windows\Fonts\verdana.ttf"),
    "B": Path(r"C:\Windows\Fonts\verdanab.ttf"),
    "I": Path(r"C:\Windows\Fonts\verdanai.ttf"),
    "BI": Path(r"C:\Windows\Fonts\verdanaz.ttf"),
}


class _UrbanismoPDF(FPDF):
    def __init__(self, font_family: str, titulo_corto: str, fecha_str: str) -> None:
        super().__init__(orientation="P", unit="mm", format="A4")
        self._font_family = font_family
        self._titulo_corto = titulo_corto
        self._fecha_str = fecha_str
        self.alias_nb_pages()
        self.set_margins(15, 22, 15)
        self.set_auto_page_break(auto=True, margin=18)

    def header(self) -> None:
        if self.page_no() == 1:
            return
        self.set_y(9)
        self.set_font(self._font_family, "B", 8)
        self.set_text_color(*COLOR_AZUL)
        self.cell(0, 5, f"INFORME URBANÍSTICO PRELIMINAR  |  {self._titulo_corto}", align="L")
        self.set_draw_color(*COLOR_VERDE)
        self.set_line_width(0.4)
        self.line(15, 15.5, 195, 15.5)
        self.set_y(19)

    def footer(self) -> None:
        self.set_y(-13)
        self.set_draw_color(*COLOR_GRIS)
        self.set_line_width(0.3)
        self.line(15, -15, 195, -15)
        self.set_font(self._font_family, "", 7.5)
        self.set_text_color(*COLOR_GRIS)
        self.cell(120, 5, f"Emitido: {self._fecha_str}  ·  Fuentes: Catastro OVC / IDEG PBA / SIOTUGA", align="L")
        self.cell(0, 5, f"Página {self.page_no()} de {{nb}}", align="R")

    def section_title(self, text: str) -> None:
        self.ln(3)
        if self.get_y() > 260:
            self.add_page()
        self.set_fill_color(*COLOR_AZUL)
        self.set_text_color(255, 255, 255)
        self.set_font(self._font_family, "B", 10)
        self.cell(0, 7.5, f"  {text}", fill=True, new_x="LMARGIN", new_y="NEXT")
        self.set_draw_color(*COLOR_VERDE)
        self.set_line_width(0.6)
        y = self.get_y()
        self.line(15, y, 195, y)
        self.ln(2.5)
        self.set_text_color(*COLOR_TEXTO)

    def kv_row(self, label: str, value: str, shade: bool = False) -> None:
        val_clean = (value or "—").strip()
        if shade:
            self.set_fill_color(*COLOR_FONDO)
        else:
            self.set_fill_color(255, 255, 255)
        self.set_draw_color(*COLOR_BORDE)
        self.set_line_width(0.2)

        y_start = self.get_y()
        self.set_font(self._font_family, "B", 8.5)
        self.set_text_color(*COLOR_AZUL)
        self.set_xy(15, y_start)
        self.multi_cell(50, 5.5, label, border=0, align="L")
        y_left = self.get_y()

        self.set_font(self._font_family, "", 8.5)
        self.set_text_color(*COLOR_TEXTO)
        self.set_xy(65, y_start)
        self.multi_cell(130, 5.5, val_clean, border=0, align="L")
        y_right = self.get_y()

        row_h = max(y_left - y_start, y_right - y_start, 5.5)
        if shade:
            self.set_fill_color(*COLOR_FONDO)
            self.rect(15, y_start, 180, row_h, style="F")
            # Re-render text over fill
            self.set_font(self._font_family, "B", 8.5)
            self.set_text_color(*COLOR_AZUL)
            self.set_xy(15, y_start)
            self.multi_cell(50, 5.5, label, border=0, align="L")
            self.set_font(self._font_family, "", 8.5)
            self.set_text_color(*COLOR_TEXTO)
            self.set_xy(65, y_start)
            self.multi_cell(130, 5.5, val_clean, border=0, align="L")

        self.set_draw_color(*COLOR_BORDE)
        self.line(15, y_start + row_h, 195, y_start + row_h)
        self.set_xy(15, y_start + row_h)


def _setup_fonts(pdf: FPDF) -> str:
    if WINDOWS_FONTS[""].exists() and WINDOWS_FONTS["B"].exists():
        pdf.add_font("Verdana", "", str(WINDOWS_FONTS[""]))
        pdf.add_font("Verdana", "B", str(WINDOWS_FONTS["B"]))
        if WINDOWS_FONTS["I"].exists():
            pdf.add_font("Verdana", "I", str(WINDOWS_FONTS["I"]))
        if WINDOWS_FONTS["BI"].exists():
            pdf.add_font("Verdana", "BI", str(WINDOWS_FONTS["BI"]))
        return "Verdana"
    return "Helvetica"


def build_urbanismo_pdf(
    output_path: Path,
    ficha: dict[str, Any],
    plano_catastral_png: bytes | None = None,
    criterio_entrada: str = "",
) -> Path:
    """Genera un informe urbanístico A4 en PDF a partir de la ficha estructurada."""
    now_str = datetime.now().strftime("%d/%m/%Y %H:%M")
    loc = ficha.get("resumen_localizacion") or {}
    cat = loc.get("catastro") or {}
    conc = loc.get("concello_galicia") or {}
    rc_parcela = str(cat.get("rc_parcela") or "Parcela").strip()

    # Inicialización temporal para detectar fuente
    probe = FPDF()
    font_family = _setup_fonts(probe)

    pdf = _UrbanismoPDF(
        font_family=font_family,
        titulo_corto=f"RC {rc_parcela}" if rc_parcela else "Consulta Territorial Galicia",
        fecha_str=now_str,
    )
    if font_family == "Verdana":
        _setup_fonts(pdf)

    pdf.add_page()

    # Banner portada / cabecera principal
    pdf.set_y(14)
    pdf.set_fill_color(*COLOR_AZUL)
    pdf.rect(15, 14, 180, 22, style="F")
    pdf.set_fill_color(*COLOR_VERDE)
    pdf.rect(15, 34, 180, 2, style="F")

    pdf.set_xy(19, 17)
    pdf.set_font(font_family, "B", 14)
    pdf.set_text_color(255, 255, 255)
    pdf.cell(0, 7, "INFORME URBANÍSTICO Y DE AFECCIONES (GALICIA)", new_x="LMARGIN", new_y="NEXT")

    pdf.set_x(19)
    pdf.set_font(font_family, "", 8.5)
    pdf.set_text_color(225, 238, 240)
    conc_txt = conc.get("concello") or cat.get("datos_inmuebles", {}).get("municipio") or ""
    sub = f"Catastro OVC · SIOTUGA · Plan Básico Autonómico (IDEG)   |   {now_str}"
    if conc_txt:
        sub = f"Concello: {conc_txt}   |   {now_str}"
    pdf.cell(0, 6, sub, new_x="LMARGIN", new_y="NEXT")
    pdf.set_y(40)

    # 1. Localización y Catastro
    pdf.section_title("1. LOCALIZACIÓN Y DATOS CATASTRALES")
    if criterio_entrada:
        pdf.kv_row("Criterio de búsqueda", criterio_entrada, shade=True)
    if loc.get("geocodificacion"):
        geo = loc["geocodificacion"]
        pdf.kv_row(
            "Geocodificación IGN",
            f"{geo.get('direccion_encontrada', '')} (portal/punto CartoCiudad)",
            shade=False,
        )
    pdf.kv_row("Referencia Catastral", rc_parcela, shade=True)
    pdf.kv_row("Emplazamiento oficial", str(cat.get("direccion_catastral") or "No disponible"), shade=False)
    conc_full = " — ".join(
        p for p in [
            conc.get("concello") or "",
            f"INE {conc.get('codine')}" if conc.get("codine") else "",
            conc.get("provincia") or "",
        ] if p
    )
    pdf.kv_row("Concello / Provincia", conc_full or "No determinado", shade=True)
    pdf.kv_row(
        "Coordenadas ETRS89",
        f"X = {loc.get('x_25829')} m  ·  Y = {loc.get('y_25829')} m  (EPSG:25829 UTM Huso 29N)",
        shade=False,
    )
    if loc.get("lat_4326") is not None and loc.get("lon_4326") is not None:
        pdf.kv_row(
            "Coordenadas WGS84",
            f"Lat = {loc.get('lat_4326')}  ·  Lon = {loc.get('lon_4326')}  (EPSG:4326)",
            shade=True,
        )
    if conc.get("asentamiento_pba"):
        pdf.kv_row("Asentamiento PBA", str(conc["asentamiento_pba"]), shade=False)

    dnprc = cat.get("datos_inmuebles") if isinstance(cat.get("datos_inmuebles"), dict) else {}
    bienes = dnprc.get("bienes") or []
    if bienes:
        pdf.ln(3)
        pdf.set_font(font_family, "B", 8.5)
        pdf.set_text_color(*COLOR_AZUL)
        total_b = dnprc.get("total_bienes", len(bienes))
        pdf.cell(0, 6, f"Bienes inmuebles registrados en Catastro ({total_b}):", new_x="LMARGIN", new_y="NEXT")

        # Cabecera tabla inmuebles
        pdf.set_fill_color(*COLOR_AZUL)
        pdf.set_text_color(255, 255, 255)
        pdf.set_font(font_family, "B", 7.8)
        pdf.cell(48, 6, "RC completa", border=1, fill=True)
        pdf.cell(62, 6, "Uso / Planta-Puerta", border=1, fill=True)
        pdf.cell(22, 6, "Sup. (m2)", border=1, fill=True, align="R")
        pdf.cell(18, 6, "Año", border=1, fill=True, align="C")
        pdf.cell(30, 6, "CP / Localiz.", border=1, fill=True, new_x="LMARGIN", new_y="NEXT")

        pdf.set_font(font_family, "", 7.5)
        pdf.set_text_color(*COLOR_TEXTO)
        for idx, b in enumerate(bienes[:15]):
            pdf.set_fill_color(*(COLOR_FONDO if idx % 2 else (255, 255, 255)))
            uso_pt = b.get("uso") or b.get("planta_puerta") or "—"
            cp_loc = b.get("codigo_postal") or ""
            if not cp_loc and b.get("localizacion"):
                import re as _re
                m_cp = _re.search(r"\b(\d{5})\b", str(b["localizacion"]))
                cp_loc = m_cp.group(1) if m_cp else str(b["localizacion"])[:16]
            pdf.cell(48, 5.5, str(b.get("rc") or "—")[:22], border=1, fill=True)
            pdf.cell(62, 5.5, str(uso_pt)[:38], border=1, fill=True)
            pdf.cell(22, 5.5, str(b.get("superficie_m2") or "—"), border=1, fill=True, align="R")
            pdf.cell(18, 5.5, str(b.get("ano_construccion") or "—"), border=1, fill=True, align="C")
            pdf.cell(30, 5.5, str(cp_loc)[:16], border=1, fill=True, new_x="LMARGIN", new_y="NEXT")
        if dnprc.get("truncado"):
            pdf.set_font(font_family, "I" if font_family == "Verdana" else "", 7.5)
            pdf.set_text_color(*COLOR_GRIS)
            pdf.cell(0, 5, f"... relación truncada a los primeros {len(bienes)} inmuebles de {total_b}.", new_x="LMARGIN", new_y="NEXT")

    mdt = ficha.get("altimetria_mdt") if isinstance(ficha.get("altimetria_mdt"), dict) else {}
    if mdt.get("disponible"):
        pdf.ln(2.5)
        pdf.set_font(font_family, "B", 8.5)
        pdf.set_text_color(*COLOR_AZUL)
        pdf.cell(0, 6, "Altimetría y relieve orientativo en parcela (MDT 2m PNOA - IDEG):", new_x="LMARGIN", new_y="NEXT")
        pdf.kv_row(
            "Cotas extremas (Z)",
            f"Mínima: {mdt.get('z_min_m')} m  ·  Máxima: {mdt.get('z_max_m')} m  ·  Desnivel: {mdt.get('desnivel_m')} m",
            shade=True,
        )
        pend_txt = (
            f"Media: {mdt.get('pendiente_media_pct')}%  ·  Máxima local: {mdt.get('pendiente_max_pct')}%"
            if mdt.get("pendiente_media_pct") is not None
            else "No calculable por tamaño de parcela"
        )
        pdf.kv_row("Pendiente estimada", pend_txt, shade=False)
        pdf.kv_row("Criterio curvas nivel", str(mdt.get("criterio_curvas") or "—"), shade=True)
        pdf.kv_row("Aviso topográfico", str(mdt.get("aviso_topografico") or ""), shade=False)

    # 2. Plano de situación catastral
    if plano_catastral_png:
        if pdf.get_y() > 175:
            pdf.add_page()
        pdf.section_title("2. PLANO DE SITUACIÓN CATASTRAL (WMS SEDE DEL CATASTRO)")
        img_x = 20
        img_w = 170
        img_h = 92
        y_img = pdf.get_y() + 1
        pdf.set_draw_color(*COLOR_GRIS)
        pdf.set_line_width(0.4)
        pdf.rect(img_x - 0.5, y_img - 0.5, img_w + 1, img_h + 1)
        pdf.image(io.BytesIO(plano_catastral_png), x=img_x, y=y_img, w=img_w, h=img_h)
        # Cruz roja centrada en la coordenada consultada
        cx = img_x + img_w / 2
        cy = y_img + img_h / 2
        pdf.set_draw_color(200, 30, 30)
        pdf.set_line_width(0.6)
        pdf.line(cx - 4, cy, cx + 4, cy)
        pdf.line(cx, cy - 4, cx, cy + 4)
        pdf.circle(cx - 2.5, cy - 2.5, 5, style="D")
        pdf.set_y(y_img + img_h + 3)
        pdf.set_font(font_family, "I" if font_family == "Verdana" else "", 7.5)
        pdf.set_text_color(*COLOR_GRIS)
        pdf.cell(
            0,
            4.5,
            f"Encuadre aprox. 180 m x 98 m en EPSG:25829 centrado en ({loc.get('x_25829')}, {loc.get('y_25829')}). Fuente: Dirección General del Catastro.",
            align="C",
            new_x="LMARGIN",
            new_y="NEXT",
        )

    # 3. Planeamiento Municipal (SIOTUGA)
    pdf.section_title("3. PLANEAMIENTO MUNICIPAL (SIOTUGA)")
    sio = ficha.get("siotuga_planeamiento_municipal") or {}
    if sio.get("error"):
        pdf.kv_row("Estado SIOTUGA", str(sio["error"]), shade=True)
    else:
        pdf.kv_row("Código INE / Capas", f"{sio.get('codine', '—')}  ({sio.get('capas_consultadas', 0)} capas vectoriales consultadas)", shade=True)
        planes = sio.get("planeamiento_detectado") or []
        if not planes:
            msg = sio.get("mensaje") or "No se detectaron recintos vectoriales coincidentes en SIOTUGA en el punto consultado (revisar PBA o planeamiento no digitalizado)."
            pdf.kv_row("Resultado", msg, shade=False)
        else:
            for p in planes:
                meta = p.get("meta") or {}
                inst = f"{meta.get('instrumento', '')} · Aprob. {meta.get('fecha_aprobacion', '')} · Fase {meta.get('fase', '')} ({meta.get('tipo_capa', '')})"
                for feat in p.get("features") or []:
                    pdf.ln(1.5)
                    pdf.kv_row("Capa / Instrumento", f"{p.get('layer')}\n{inst}".strip(), shade=True)
                    clasif = " | ".join(
                        f"{k}: {feat[k]}"
                        for k in ("cat_plan", "cla_ley", "cat_ley", "cla_homo", "cat_homo", "ley")
                        if feat.get(k)
                    )
                    pdf.kv_row("Clasificación / Cat.", clasif or "Ver atributos", shade=False)
                    extras = " | ".join(
                        f"{k}: {feat[k]}"
                        for k in ("id_recinto", "denom", "uso", "estado", "obsv", "sup_ficha")
                        if feat.get(k)
                    )
                    if extras:
                        pdf.kv_row("Detalle recinto", extras, shade=True)

            # Nota LSG 2/2016 si existe planeamiento pre-2016
            leyes = [str(f.get("ley", "")) for p in planes for f in (p.get("features") or [])]
            if any(l.isdigit() and int(l) < 2016 for l in leyes):
                if pdf.get_y() > 256:
                    pdf.add_page()
                pdf.ln(2)
                pdf.set_fill_color(*COLOR_AVISO_BG)
                pdf.set_draw_color(*COLOR_GRIS)
                pdf.set_font(font_family, "I" if font_family == "Verdana" else "", 8)
                pdf.set_text_color(*COLOR_TEXTO)
                pdf.multi_cell(
                    0,
                    5,
                    "Nota normativa Galicia: el instrumento detectado es anterior a la Lei 2/2016 do Solo de Galicia (LSG). "
                    "Debe comprobarse su régimen transitorio (Disposición Transitoria 1ª LSG) y las ordenanzas específicas del documento.",
                    border=1,
                    fill=True,
                )

    # 4. Plan Básico Autonómico (PBA / IDEG)
    pdf.section_title("4. PLAN BÁSICO AUTONÓMICO (PBA / IDEG) Y AFECCIONES SECTORIALES")
    pba = ficha.get("pba_afecciones") or {}
    afectadas = pba.get("afecciones_detectadas") or []
    errores_pba = pba.get("errores") or []
    total_svcs = int(pba.get("servicios_consultados") or 0)
    sin_afec = max(0, total_svcs - len(afectadas) - len(errores_pba))

    pdf.kv_row(
        "Resumen de cobertura",
        f"{total_svcs} servicios consultados (grupo '{pba.get('grupo', 'todas')}') · "
        f"{len(afectadas)} con coincidencia · {sin_afec} sin afección · {len(errores_pba)} con incidencia técnica.",
        shade=True,
    )

    if afectadas:
        for af in afectadas:
            svc = af.get("service", "")
            svc_legible = svc.replace("PBA/", "").replace("_", " ")
            for hit in af.get("hits") or []:
                attrs = hit.get("attributes") or {}
                attrs_txt = "\n".join(f"• {k}: {v}" for k, v in attrs.items() if str(v).strip())
                pdf.ln(1.5)
                if pdf.get_y() > 245:
                    pdf.add_page()
                pdf.kv_row(
                    f"{hit.get('layer_name') or svc_legible}\n[{svc_legible}]",
                    f"Valor: {hit.get('value')}\n{attrs_txt}".strip(),
                    shade=False,
                )
    else:
        pdf.kv_row("Afecciones detectadas", "Ninguna afección intersectada en el centroide consultado.", shade=False)

    if errores_pba:
        err_txt = "; ".join(f"{e.get('service')} ({e.get('error')})" for e in errores_pba)
        pdf.kv_row("Servicios con incidencia", err_txt, shade=True)

    # 5. Enlaces oficiales y alcance técnico
    pdf.section_title("5. ENLACES OFICIALES Y ALCANCE TÉCNICO")
    enlaces = ficha.get("enlaces_oficiales") or {}
    for label, key in [
        ("Visor Plan Básico Autonómico", "visor_pba"),
        ("Visor SIOTUGA", "visor_siotuga"),
        ("Sede Electrónica del Catastro", "sede_catastro"),
    ]:
        if enlaces.get(key):
            pdf.kv_row(label, str(enlaces[key]), shade=(key == "visor_siotuga"))

    if pdf.get_y() > 255:
        pdf.add_page()
    pdf.ln(3)
    pdf.set_fill_color(*COLOR_AVISO_BG)
    pdf.set_draw_color(*COLOR_AZUL)
    pdf.set_font(font_family, "", 8)
    pdf.set_text_color(*COLOR_TEXTO)
    pdf.multi_cell(
        0,
        4.8,
        f"AVISO TÉCNICO: {ficha.get('aviso_tecnico', '')}",
        border=1,
        fill=True,
    )

    output_path.parent.mkdir(parents=True, exist_ok=True)
    pdf.output(str(output_path))
    return output_path
