#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Estrategia Forex Heikin-Ashi Multi-Temporalidad
Documento PDF Completo
"""

from reportlab.lib.pagesizes import A4
from reportlab.lib.units import cm, mm
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_JUSTIFY, TA_RIGHT
from reportlab.lib import colors
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, 
    PageBreak, Image, ListFlowable, ListItem
)
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfbase.pdfmetrics import registerFontFamily
from reportlab.graphics.shapes import Drawing, Line
from reportlab.platypus.flowables import HRFlowable
import os

# Registrar fuentes
pdfmetrics.registerFont(TTFont('Times New Roman', '/usr/share/fonts/truetype/english/Times-New-Roman.ttf'))
pdfmetrics.registerFont(TTFont('SimHei', '/usr/share/fonts/truetype/chinese/SimHei.ttf'))
pdfmetrics.registerFont(TTFont('DejaVuSans', '/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf'))

# Registrar familias de fuentes para habilitar <b>, <super>, <sub>
registerFontFamily('Times New Roman', normal='Times New Roman', bold='Times New Roman')
registerFontFamily('SimHei', normal='SimHei', bold='SimHei')

# Crear estilos personalizados
styles = getSampleStyleSheet()

# Estilo para portada - título principal
cover_title_style = ParagraphStyle(
    name='CoverTitle',
    fontName='Times New Roman',
    fontSize=36,
    leading=44,
    alignment=TA_CENTER,
    spaceAfter=20,
    textColor=colors.HexColor('#1a365d')
)

cover_subtitle_style = ParagraphStyle(
    name='CoverSubtitle',
    fontName='Times New Roman',
    fontSize=18,
    leading=24,
    alignment=TA_CENTER,
    spaceAfter=30,
    textColor=colors.HexColor('#2d3748')
)

cover_info_style = ParagraphStyle(
    name='CoverInfo',
    fontName='Times New Roman',
    fontSize=14,
    leading=20,
    alignment=TA_CENTER,
    textColor=colors.HexColor('#4a5568')
)

# Estilo para encabezados principales H1
h1_style = ParagraphStyle(
    name='Heading1Custom',
    fontName='Times New Roman',
    fontSize=22,
    leading=28,
    alignment=TA_LEFT,
    spaceBefore=20,
    spaceAfter=12,
    textColor=colors.HexColor('#1a365d'),
    borderColor=colors.HexColor('#1a365d'),
    borderWidth=0,
    borderPadding=0,
)

# Estilo para encabezados H2
h2_style = ParagraphStyle(
    name='Heading2Custom',
    fontName='Times New Roman',
    fontSize=16,
    leading=22,
    alignment=TA_LEFT,
    spaceBefore=16,
    spaceAfter=10,
    textColor=colors.HexColor('#2d3748')
)

# Estilo para encabezados H3
h3_style = ParagraphStyle(
    name='Heading3Custom',
    fontName='Times New Roman',
    fontSize=13,
    leading=18,
    alignment=TA_LEFT,
    spaceBefore=12,
    spaceAfter=8,
    textColor=colors.HexColor('#4a5568')
)

# Estilo para texto normal
body_style = ParagraphStyle(
    name='BodyCustom',
    fontName='Times New Roman',
    fontSize=11,
    leading=16,
    alignment=TA_JUSTIFY,
    spaceBefore=4,
    spaceAfter=8,
    textColor=colors.black
)

# Estilo para código
code_style = ParagraphStyle(
    name='CodeCustom',
    fontName='DejaVuSans',
    fontSize=9,
    leading=12,
    alignment=TA_LEFT,
    spaceBefore=6,
    spaceAfter=6,
    leftIndent=20,
    backColor=colors.HexColor('#f7fafc'),
    textColor=colors.HexColor('#2d3748')
)

# Estilo para notas importantes
note_style = ParagraphStyle(
    name='NoteCustom',
    fontName='Times New Roman',
    fontSize=10,
    leading=14,
    alignment=TA_LEFT,
    spaceBefore=8,
    spaceAfter=8,
    leftIndent=15,
    borderColor=colors.HexColor('#3182ce'),
    borderWidth=2,
    borderPadding=8,
    backColor=colors.HexColor('#ebf8ff'),
    textColor=colors.HexColor('#2c5282')
)

# Estilo para tabla header
table_header_style = ParagraphStyle(
    name='TableHeader',
    fontName='Times New Roman',
    fontSize=10,
    leading=14,
    alignment=TA_CENTER,
    textColor=colors.white
)

# Estilo para tabla celdas
table_cell_style = ParagraphStyle(
    name='TableCell',
    fontName='Times New Roman',
    fontSize=10,
    leading=14,
    alignment=TA_CENTER,
    textColor=colors.black
)

table_cell_left_style = ParagraphStyle(
    name='TableCellLeft',
    fontName='Times New Roman',
    fontSize=10,
    leading=14,
    alignment=TA_LEFT,
    textColor=colors.black
)

# Colores para tablas
TABLE_HEADER_COLOR = colors.HexColor('#1a365d')
TABLE_ROW_EVEN = colors.white
TABLE_ROW_ODD = colors.HexColor('#f7fafc')

def create_hr():
    """Crear línea horizontal"""
    return HRFlowable(width="100%", thickness=1, color=colors.HexColor('#e2e8f0'), spaceAfter=10, spaceBefore=10)

# Crear documento PDF
output_path = '/home/z/my-project/download/Estrategia_Forex_Heikin_Ashi_Multi_Temporalidad.pdf'
doc = SimpleDocTemplate(
    output_path,
    pagesize=A4,
    rightMargin=2*cm,
    leftMargin=2*cm,
    topMargin=2.5*cm,
    bottomMargin=2.5*cm,
    title='Estrategia_Forex_Heikin_Ashi_Multi_Temporalidad',
    author='Z.ai',
    creator='Z.ai',
    subject='Estrategia de trading Forex con velas Heikin-Ashi y múltiples temporalidades'
)

story = []

# ==================== PORTADA ====================
story.append(Spacer(1, 80))
story.append(Paragraph('<b>ESTRATEGIA FOREX</b>', cover_title_style))
story.append(Paragraph('<b>HEIKIN-ASHI MULTI-TEMPORALIDAD</b>', cover_title_style))
story.append(Spacer(1, 30))
story.append(Paragraph('Sistema Automatizado de Operaciones', cover_subtitle_style))
story.append(Paragraph('con Confirmación de Fuerza en Múltiples Temporalidades', cover_subtitle_style))
story.append(Spacer(1, 60))

# Info box
info_data = [
    [Paragraph('<b>Temporalidad Principal</b>', table_cell_style), Paragraph('15 minutos', table_cell_style)],
    [Paragraph('<b>Temporalidad Tendencia</b>', table_cell_style), Paragraph('4 horas', table_cell_style)],
    [Paragraph('<b>Temporalidad Confirmación</b>', table_cell_style), Paragraph('5 minutos', table_cell_style)],
    [Paragraph('<b>Indicadores</b>', table_cell_style), Paragraph('EMA 20/50/200, RSI 14, Heikin-Ashi', table_cell_style)],
    [Paragraph('<b>Pares Recomendados</b>', table_cell_style), Paragraph('Mayores (adaptable a todos)', table_cell_style)],
]

info_table = Table(info_data, colWidths=[200, 200])
info_table.setStyle(TableStyle([
    ('BACKGROUND', (0, 0), (-1, -1), colors.HexColor('#f7fafc')),
    ('BOX', (0, 0), (-1, -1), 1, colors.HexColor('#1a365d')),
    ('INNERGRID', (0, 0), (-1, -1), 0.5, colors.HexColor('#e2e8f0')),
    ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
    ('TOPPADDING', (0, 0), (-1, -1), 10),
    ('BOTTOMPADDING', (0, 0), (-1, -1), 10),
]))
story.append(info_table)

story.append(Spacer(1, 80))
story.append(Paragraph('Documento de Estrategia Completa', cover_info_style))
story.append(Paragraph('Version 1.0', cover_info_style))
story.append(PageBreak())

# ==================== ÍNDICE ====================
story.append(Paragraph('<b>ÍNDICE DE CONTENIDOS</b>', h1_style))
story.append(create_hr())

toc_items = [
    ('1. Resumen Ejecutivo de la Estrategia', '3'),
    ('2. Configuración de Temporalidades', '4'),
    ('3. Indicadores y Parámetros', '5'),
    ('4. Detección de Tendencia en 4 Horas', '6'),
    ('5. Reglas de Entrada - Operaciones Largas', '7'),
    ('6. Reglas de Entrada - Operaciones Cortas', '9'),
    ('7. Sistema de Confirmación en 5 Minutos', '10'),
    ('8. Gestión Dinámica de Stop Loss y Take Profit', '12'),
    ('9. Soportes, Resistencias y Niveles del Día', '14'),
    ('10. Integración del RSI y EMAs', '15'),
    ('11. Pseudocódigo para Implementación', '16'),
    ('12. Recomendaciones y Mejores Prácticas', '18'),
    ('13. Ejemplos Prácticos Detallados', '20'),
    ('14. Anexo: Checklist de Operación', '22'),
]

for item, page in toc_items:
    toc_text = f'{item} {"." * (60 - len(item))} {page}'
    story.append(Paragraph(item, body_style))

story.append(PageBreak())

# ==================== 1. RESUMEN EJECUTIVO ====================
story.append(Paragraph('<b>1. RESUMEN EJECUTIVO DE LA ESTRATEGIA</b>', h1_style))
story.append(create_hr())

story.append(Paragraph('''Esta estrategia de trading Forex está diseñada para identificar y ejecutar operaciones automáticas 
basadas en el cambio de color de las velas Heikin-Ashi, operando exclusivamente a favor de la tendencia principal detectada 
en la temporalidad de 4 horas. El sistema integra múltiples capas de confirmación para filtrar señales falsas y maximizar 
la probabilidad de éxito en cada operación.''', body_style))

story.append(Spacer(1, 12))
story.append(Paragraph('<b>Principios Fundamentales</b>', h2_style))

story.append(Paragraph('''La filosofía central de esta estrategia se basa en tres pilares fundamentales que guían cada decisión 
de trading. El primer pilar es el respeto a la tendencia principal, lo que significa que todas las operaciones deben estar 
alineadas con la dirección del mercado determinada en la temporalidad superior de 4 horas. Este enfoque reduce significativamente 
el riesgo de operar contra el flujo dominante del mercado y aumenta las probabilidades de que las operaciones se muevan 
en la dirección esperada desde el momento de la entrada.''', body_style))

story.append(Paragraph('''El segundo pilar fundamental es la confirmación múltiple, que requiere que varias condiciones técnicas 
se alineen simultáneamente antes de ejecutar una operación. Este filtrado multicapa incluye la verificación de la tendencia 
en 4 horas, el cambio de color de las velas Heikin-Ashi en 15 minutos, la posición favorable del precio respecto a los 
niveles clave del día, y la confirmación de momentum a través de las tres velas consecutivas en la temporalidad de 5 minutos. 
Esta convergencia de señales reduce drásticamente las operaciones de baja calidad.''', body_style))

story.append(Paragraph('''El tercer pilar es la gestión dinámica del riesgo, donde tanto los niveles de Stop Loss como los 
Take Profit se ajustan de forma adaptativa basándose en la estructura del mercado, los niveles de soporte y resistencia, 
y los máximos y mínimos recientes. Esta aproximación permite que el sistema responda a las condiciones cambiantes del 
mercado en lugar de utilizar niveles fijos que pueden ser inadecuados para la volatilidad actual.''', body_style))

story.append(Spacer(1, 12))
story.append(Paragraph('<b>Flujo de Decisión Simplificado</b>', h2_style))

# Diagrama de flujo simplificado
flow_data = [
    [Paragraph('<b>PASO 1</b>', table_header_style), Paragraph('<b>PASO 2</b>', table_header_style), Paragraph('<b>PASO 3</b>', table_header_style), Paragraph('<b>PASO 4</b>', table_header_style)],
    [Paragraph('Analizar tendencia en 4H (EMA 200 + HA)', table_cell_left_style), 
     Paragraph('Detectar cambio de color HA en 15m', table_cell_left_style),
     Paragraph('Verificar condiciones (RSI, EMAs, S/R)', table_cell_left_style),
     Paragraph('Confirmar fuerza con 3 velas en 5m', table_cell_left_style)],
    [Paragraph('Alcista: Precio > EMA 200', table_cell_left_style),
     Paragraph('Verde después de rojo = Señal Long', table_cell_left_style),
     Paragraph('Precio con espacio hasta Max/Min día', table_cell_left_style),
     Paragraph('Abrir operación si todas confirman', table_cell_left_style)],
]

flow_table = Table(flow_data, colWidths=[110, 110, 110, 110])
flow_table.setStyle(TableStyle([
    ('BACKGROUND', (0, 0), (-1, 0), TABLE_HEADER_COLOR),
    ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
    ('BACKGROUND', (0, 1), (-1, -1), colors.white),
    ('BOX', (0, 0), (-1, -1), 1, colors.HexColor('#1a365d')),
    ('INNERGRID', (0, 0), (-1, -1), 0.5, colors.HexColor('#e2e8f0')),
    ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
    ('TOPPADDING', (0, 0), (-1, -1), 8),
    ('BOTTOMPADDING', (0, 0), (-1, -1), 8),
    ('LEFTPADDING', (0, 0), (-1, -1), 6),
    ('RIGHTPADDING', (0, 0), (-1, -1), 6),
]))
story.append(flow_table)
story.append(Spacer(1, 6))
story.append(Paragraph('<i>Tabla 1: Flujo de decisión de la estrategia en cuatro pasos secuenciales</i>', 
    ParagraphStyle('Caption', fontName='Times New Roman', fontSize=9, alignment=TA_CENTER, textColor=colors.HexColor('#718096'))))

story.append(PageBreak())

# ==================== 2. CONFIGURACIÓN DE TEMPORALIDADES ====================
story.append(Paragraph('<b>2. CONFIGURACIÓN DE TEMPORALIDADES</b>', h1_style))
story.append(create_hr())

story.append(Paragraph('''La estrategia opera con un sistema de tres temporalidades interconectadas, donde cada una cumple 
una función específica y complementaria en el proceso de toma de decisiones. Esta estructura jerárquica permite filtrar 
el ruido del mercado mientras se identifican oportunidades de alta probabilidad alineadas con la tendencia principal.''', body_style))

story.append(Spacer(1, 12))
story.append(Paragraph('<b>2.1 Temporalidad de 4 Horas - Tendencia Principal</b>', h2_style))

story.append(Paragraph('''La temporalidad de 4 horas actúa como el filtro primario de dirección del mercado. En este marco 
temporal se determina si la tendencia general del día es alcista o bajista, y esta decisión condiciona todas las operaciones 
que se ejecutarán en las temporalidades inferiores. La elección de 4 horas como referencia de tendencia proporciona un 
equilibrio óptimo entre sensibilidad a los cambios de dirección y estabilidad para evitar señales falsas frecuentes en 
temporalidades más cortas.''', body_style))

story.append(Paragraph('''Para determinar la tendencia en 4 horas, se utiliza principalmente la posición del precio respecto 
a la EMA de 200 periodos, complementada con el análisis del color dominante de las velas Heikin-Ashi. Cuando el precio 
se mantiene por encima de la EMA 200 y las velas Heikin-Ashi muestran un patrón predominantemente verde, se considera 
que la tendencia es alcista. Por el contrario, cuando el precio está por debajo de la EMA 200 y las velas son mayormente 
rojas, la tendencia se clasifica como bajista. Esta doble confirmación reduce los casos de clasificación errónea de tendencia.''', body_style))

story.append(Spacer(1, 12))
story.append(Paragraph('<b>2.2 Temporalidad de 15 Minutos - Ejecución de Operaciones</b>', h2_style))

story.append(Paragraph('''El marco de 15 minutos es donde se generan las señales de entrada y se ejecutan las operaciones. 
Esta temporalidad ofrece un equilibrio entre la cantidad de señales disponibles y la calidad de las mismas. Las velas 
Heikin-Ashi en 15 minutos proporcionan señales más limpias y menos ruidosas que las temporalidades inferiores, mientras 
que todavía ofrecen suficientes oportunidades durante una sesión de trading activa. El cambio de color de las velas 
Heikin-Ashi en esta temporalidad es la señal primaria que dispara el proceso de evaluación de entrada.''', body_style))

story.append(Paragraph('''En esta temporalidad también se aplican los indicadores complementarios: las EMAs de 20, 50 y 200 
periodos proporcionan información sobre la tendencia a corto y medio plazo, el RSI de 14 periodos ayuda a identificar 
condiciones de sobrecompra o sobreventa, y los niveles de soporte y resistencia dinámicos establecen los límites dentro 
de los cuales se buscarán las entradas óptimas. La convergencia de todos estos elementos determina si una señal de cambio 
de color es válida para su ejecución.''', body_style))

story.append(Spacer(1, 12))
story.append(Paragraph('<b>2.3 Temporalidad de 5 Minutos - Confirmación de Fuerza</b>', h2_style))

story.append(Paragraph('''La temporalidad de 5 minutos cumple la función crítica de confirmar que el cambio de dirección 
detectado en 15 minutos tiene momentum suficiente para sostenerse. Este mecanismo de confirmación requiere que las tres 
velas consecutivas de 5 minutos posteriores al cambio de color en 15 minutos mantengan la misma dirección y muestren 
continuidad en sus cierres. Esta validación filtra los cambios de color falsos que a menudo ocurren en momentos de 
consolidación o indecisión del mercado, protegiendo al trader de entradas prematuras.''', body_style))

story.append(Paragraph('''La lógica detrás de esta confirmación es que si el cambio de tendencia en 15 minutos es genuino, 
las velas de 5 minutos que componen esa vela de 15 minutos deberían reflejar presión direccional consistente. Cuando las 
tres velas de 5 minutos son del mismo color y cada una cierra donde la siguiente abre, se confirma que existe fuerza 
direccional real y que los compradores o vendedores tienen el control del mercado en ese momento específico.''', body_style))

# Tabla resumen de temporalidades
story.append(Spacer(1, 15))
temp_data = [
    [Paragraph('<b>Temporalidad</b>', table_header_style), 
     Paragraph('<b>Función</b>', table_header_style), 
     Paragraph('<b>Indicadores</b>', table_header_style), 
     Paragraph('<b>Señal Clave</b>', table_header_style)],
    [Paragraph('4 Horas', table_cell_style), 
     Paragraph('Determinar tendencia del día', table_cell_left_style),
     Paragraph('EMA 200, Heikin-Ashi', table_cell_style),
     Paragraph('Precio vs EMA 200 + Color HA', table_cell_style)],
    [Paragraph('15 Minutos', table_cell_style), 
     Paragraph('Generar señales de entrada', table_cell_left_style),
     Paragraph('EMA 20/50/200, RSI 14, HA', table_cell_style),
     Paragraph('Cambio de color HA', table_cell_style)],
    [Paragraph('5 Minutos', table_cell_style), 
     Paragraph('Confirmar fuerza direccional', table_cell_left_style),
     Paragraph('Velas consecutivas', table_cell_style),
     Paragraph('3 velas mismo color', table_cell_style)],
]

temp_table = Table(temp_data, colWidths=[80, 140, 120, 100])
temp_table.setStyle(TableStyle([
    ('BACKGROUND', (0, 0), (-1, 0), TABLE_HEADER_COLOR),
    ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
    ('BACKGROUND', (0, 1), (-1, 1), TABLE_ROW_EVEN),
    ('BACKGROUND', (0, 2), (-1, 2), TABLE_ROW_ODD),
    ('BACKGROUND', (0, 3), (-1, 3), TABLE_ROW_EVEN),
    ('BOX', (0, 0), (-1, -1), 1, colors.HexColor('#1a365d')),
    ('INNERGRID', (0, 0), (-1, -1), 0.5, colors.HexColor('#e2e8f0')),
    ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
    ('TOPPADDING', (0, 0), (-1, -1), 8),
    ('BOTTOMPADDING', (0, 0), (-1, -1), 8),
]))
story.append(temp_table)
story.append(Spacer(1, 6))
story.append(Paragraph('<i>Tabla 2: Resumen de las tres temporalidades y sus funciones específicas</i>', 
    ParagraphStyle('Caption', fontName='Times New Roman', fontSize=9, alignment=TA_CENTER, textColor=colors.HexColor('#718096'))))

story.append(PageBreak())

# ==================== 3. INDICADORES Y PARÁMETROS ====================
story.append(Paragraph('<b>3. INDICADORES Y PARÁMETROS</b>', h1_style))
story.append(create_hr())

story.append(Paragraph('''La estrategia utiliza un conjunto selecto de indicadores técnicos que trabajan en conjunto para 
proporcionar señales de alta calidad. Cada indicador cumple una función específica dentro del sistema y su configuración 
ha sido optimizada para el marco temporal y el estilo de trading propuesto. A continuación se detallan los parámetros 
de cada indicador y su interpretación dentro de la estrategia.''', body_style))

story.append(Spacer(1, 12))
story.append(Paragraph('<b>3.1 Velas Heikin-Ashi</b>', h2_style))

story.append(Paragraph('''Las velas Heikin-Ashi son el componente central de esta estrategia, actuando como el generador 
primario de señales de entrada. A diferencia de las velas japonesas tradicionales, las Heikin-Ashi utilizan precios 
promediados para crear una representación más suavizada del movimiento del precio, lo que facilita la identificación 
de tendencias y reduce el ruido visual que a menudo oculta la verdadera dirección del mercado.''', body_style))

story.append(Paragraph('''Las fórmulas para calcular los valores de una vela Heikin-Ashi son las siguientes: El cierre 
HA se calcula como el promedio de los cuatro precios de la vela tradicional (apertura, máximo, mínimo y cierre), 
representado matemáticamente como HA-Close = (Open + High + Low + Close) / 4. La apertura HA se calcula como el promedio 
de la apertura y el cierre de la vela HA anterior, es decir, HA-Open = (HA-Open anterior + HA-Close anterior) / 2. 
El máximo HA toma el valor más alto entre el máximo tradicional, la apertura HA y el cierre HA, mientras que el mínimo 
HA toma el valor más bajo entre el mínimo tradicional, la apertura HA y el cierre HA.''', body_style))

story.append(Paragraph('''La interpretación de las velas Heikin-Ashi dentro de esta estrategia se basa principalmente en 
el cambio de color. Una vela verde (alcista) se produce cuando el cierre HA es mayor que la apertura HA, indicando 
presión compradora. Una vela roja (bajista) ocurre cuando el cierre HA es menor que la apertura HA, indicando presión 
vendedora. El cambio de rojo a verde señala una posible entrada larga, mientras que el cambio de verde a rojo señala 
una posible entrada corta, siempre y cuando las demás condiciones de la estrategia se cumplan.''', body_style))

story.append(Spacer(1, 12))
story.append(Paragraph('<b>3.2 Medias Móviles Exponenciales (EMAs)</b>', h2_style))

story.append(Paragraph('''Las EMAs se utilizan en dos temporalidades diferentes con propósitos distintos. La EMA de 200 
periodos en la temporalidad de 4 horas sirve como filtro de tendencia principal, mientras que las EMAs de 20, 50 y 200 
periodos en la temporalidad de 15 minutos proporcionan confirmación de tendencia a corto plazo y niveles de soporte y 
resistencia dinámicos. La elección de la media exponencial sobre la simple se debe a su mayor sensibilidad a los cambios 
recientes de precio, lo que permite una respuesta más rápida a los giros del mercado.''', body_style))

story.append(Paragraph('''En la temporalidad de 4 horas, la EMA 200 funciona como un filtro direccional: cuando el precio 
se encuentra por encima de esta media, se considera que la tendencia es alcista y solo se buscarán operaciones largas; 
cuando el precio está por debajo, la tendencia es bajista y solo se buscarán operaciones cortas. Esta regla simple pero 
efectiva asegura que todas las operaciones estén alineadas con la dirección general del mercado, reduciendo significativamente 
el riesgo de operar contra la tendencia principal.''', body_style))

story.append(Paragraph('''En la temporalidad de 15 minutos, las tres EMAs proporcionan información adicional sobre la 
estructura del mercado. La EMA 20 actúa como soporte o resistencia a muy corto plazo, la EMA 50 representa la tendencia 
intermedia, y la EMA 200 en 15 minutos funciona como un filtro secundario de tendencia. Los cruces entre estas EMAs, 
particularmente el cruce de la EMA 20 por encima de la EMA 50 (cruce alcista) o por debajo (cruce bajista), pueden 
proporcionar confirmación adicional para las señales de entrada generadas por el cambio de color de las velas Heikin-Ashi.''', body_style))

story.append(Spacer(1, 12))
story.append(Paragraph('<b>3.3 Índice de Fuerza Relativa (RSI)</b>', h2_style))

story.append(Paragraph('''El RSI de 14 periodos se utiliza como indicador complementario para filtrar entradas en zonas 
de extremo. Este oscilador de momentum mide la velocidad y magnitud de los cambios de precio recientes, proporcionando 
valores entre 0 y 100. Dentro de esta estrategia, el RSI cumple varias funciones importantes que mejoran la calidad 
de las señales de entrada y ayudan a identificar condiciones de mercado desfavorables.''', body_style))

story.append(Paragraph('''Los niveles de referencia para el RSI son 70 para sobrecompra y 30 para sobreventa. Cuando el 
RSI supera 70, indica que el mercado puede estar sobreextendido al alza y una corrección es probable, por lo que se 
evitarán entradas largas en esta zona. De manera similar, cuando el RSI cae por debajo de 30, el mercado puede estar 
oversold y se evitarán entradas cortas. Además, las divergencias entre el RSI y el precio pueden servir como advertencia 
de que una tendencia está perdiendo fuerza, lo que podría invalidar una señal de entrada potencial.''', body_style))

# Tabla de parámetros
story.append(Spacer(1, 15))
param_data = [
    [Paragraph('<b>Indicador</b>', table_header_style), 
     Paragraph('<b>Parámetro</b>', table_header_style), 
     Paragraph('<b>Temporalidad</b>', table_header_style), 
     Paragraph('<b>Función</b>', table_header_style)],
    [Paragraph('EMA', table_cell_style), Paragraph('200 periodos', table_cell_style), Paragraph('4 horas', table_cell_style), Paragraph('Filtro de tendencia principal', table_cell_left_style)],
    [Paragraph('EMA', table_cell_style), Paragraph('20, 50, 200 periodos', table_cell_style), Paragraph('15 minutos', table_cell_style), Paragraph('Tendencia y S/R dinámicos', table_cell_left_style)],
    [Paragraph('RSI', table_cell_style), Paragraph('14 periodos', table_cell_style), Paragraph('15 minutos', table_cell_style), Paragraph('Filtro de sobrecompra/sobreventa', table_cell_left_style)],
    [Paragraph('Heikin-Ashi', table_cell_style), Paragraph('Estándar', table_cell_style), Paragraph('4H, 15m, 5m', table_cell_style), Paragraph('Señales de entrada y tendencia', table_cell_left_style)],
]

param_table = Table(param_data, colWidths=[80, 100, 90, 170])
param_table.setStyle(TableStyle([
    ('BACKGROUND', (0, 0), (-1, 0), TABLE_HEADER_COLOR),
    ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
    ('BACKGROUND', (0, 1), (-1, 1), TABLE_ROW_EVEN),
    ('BACKGROUND', (0, 2), (-1, 2), TABLE_ROW_ODD),
    ('BACKGROUND', (0, 3), (-1, 3), TABLE_ROW_EVEN),
    ('BACKGROUND', (0, 4), (-1, 4), TABLE_ROW_ODD),
    ('BOX', (0, 0), (-1, -1), 1, colors.HexColor('#1a365d')),
    ('INNERGRID', (0, 0), (-1, -1), 0.5, colors.HexColor('#e2e8f0')),
    ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
    ('TOPPADDING', (0, 0), (-1, -1), 8),
    ('BOTTOMPADDING', (0, 0), (-1, -1), 8),
]))
story.append(param_table)
story.append(Spacer(1, 6))
story.append(Paragraph('<i>Tabla 3: Parámetros de los indicadores utilizados en la estrategia</i>', 
    ParagraphStyle('Caption', fontName='Times New Roman', fontSize=9, alignment=TA_CENTER, textColor=colors.HexColor('#718096'))))

story.append(PageBreak())

# ==================== 4. DETECCIÓN DE TENDENCIA EN 4H ====================
story.append(Paragraph('<b>4. DETECCIÓN DE TENDENCIA EN 4 HORAS</b>', h1_style))
story.append(create_hr())

story.append(Paragraph('''La correcta identificación de la tendencia en la temporalidad de 4 horas es el paso más crítico 
de toda la estrategia, ya que determina la dirección en la que se buscarán todas las operaciones durante la sesión. 
Un error en esta clasificación puede resultar en operaciones contra la tendencia principal, que estadísticamente tienen 
una menor probabilidad de éxito. Por esta razón, el sistema utiliza múltiples confirmaciones para asegurar una clasificación 
precisa del estado del mercado.''', body_style))

story.append(Spacer(1, 12))
story.append(Paragraph('<b>4.1 Criterios de Tendencia Alcista</b>', h2_style))

story.append(Paragraph('''Para que el mercado sea clasificado como alcista en la temporalidad de 4 horas, deben cumplirse 
simultáneamente los siguientes criterios técnicos. En primer lugar, el precio actual debe encontrarse por encima de la 
EMA de 200 periodos. Esta condición es obligatoria y no puede ser ignorada bajo ninguna circunstancia, ya que representa 
la definición técnica más fundamental de una tendencia alcista. La EMA 200 funciona como una línea divisoria entre el 
territorio alcista y bajista, y respetarla es esencial para la consistencia de la estrategia.''', body_style))

story.append(Paragraph('''En segundo lugar, las velas Heikin-Ashi recientes deben mostrar un patrón predominantemente verde, 
lo que indica que la presión compradora está dominando el mercado. Se recomienda observar al menos las últimas 3 a 5 velas 
HA en 4 horas para confirmar este patrón. No es necesario que todas las velas sean verdes, pero la mayoría deberían serlo, 
y no debería haber una secuencia de más de dos velas rojas consecutivas. Este criterio proporciona una confirmación visual 
de que el momentum alcista está presente y activo.''', body_style))

story.append(Paragraph('''En tercer lugar, la estructura de máximos y mínimos debe ser alcista, es decir, los máximos deben 
estar formando niveles cada vez más altos y los mínimos también deben estar ascendiendo. Esta estructura confirma que los 
compradores están dispuestos a pagar precios más altos en cada ciclo, lo que es característico de una tendencia alcista 
saludable. Si bien este criterio es más subjetivo que los anteriores, proporciona una capa adicional de validación que 
puede evitar entradas en tendencias que están perdiendo fuerza.''', body_style))

story.append(Spacer(1, 12))
story.append(Paragraph('<b>4.2 Criterios de Tendencia Bajista</b>', h2_style))

story.append(Paragraph('''Para clasificar el mercado como bajista, se aplican los criterios opuestos a los de la tendencia 
alcista. El precio debe encontrarse por debajo de la EMA 200 en la temporalidad de 4 horas, lo que establece el territorio 
bajista del mercado. Esta condición es igualmente obligatoria e inquebrantable, ya que operar contra ella significaría 
ignorar la definición técnica básica de la tendencia del mercado.''', body_style))

story.append(Paragraph('''Las velas Heikin-Ashi deben mostrar predominancia de color rojo en las últimas 3 a 5 velas, 
indicando que los vendedores tienen el control del mercado. La estructura de máximos y mínimos debe ser bajista, con 
máximos descendentes y mínimos cada vez más bajos, confirmando que los vendedores están empujando el precio hacia niveles 
progresivamente más bajos. Al igual que en el caso alcista, estos criterios trabajan en conjunto para proporcionar una 
clasificación robusta del estado del mercado.''', body_style))

story.append(Spacer(1, 12))
story.append(Paragraph('<b>4.3 Zona Neutral o Rango</b>', h2_style))

story.append(Paragraph('''Existe una tercera posibilidad que debe ser considerada: el mercado en rango o consolidación. 
Esta condición se identifica cuando el precio oscila alrededor de la EMA 200 sin establecerse claramente por encima o 
por debajo, o cuando las velas Heikin-Ashi alternan frecuentemente entre verde y rojo sin establecer una dirección clara. 
En estas condiciones, la estrategia recomienda abstenerse de operar hasta que el mercado defina una dirección clara, ya 
que las operaciones en rangos laterales tienden a generar múltiples señales falsas que pueden erosionar el capital del 
trader de manera significativa.''', body_style))

# Tabla de criterios de tendencia
story.append(Spacer(1, 15))
trend_data = [
    [Paragraph('<b>Tendencia</b>', table_header_style), 
     Paragraph('<b>Precio vs EMA 200</b>', table_header_style), 
     Paragraph('<b>Color HA Dominante</b>', table_header_style), 
     Paragraph('<b>Estructura</b>', table_header_style)],
    [Paragraph('Alcista', table_cell_style), 
     Paragraph('Por encima', table_cell_style), 
     Paragraph('Verde', table_cell_style), 
     Paragraph('HH + HL', table_cell_style)],
    [Paragraph('Bajista', table_cell_style), 
     Paragraph('Por debajo', table_cell_style), 
     Paragraph('Rojo', table_cell_style), 
     Paragraph('LH + LL', table_cell_style)],
    [Paragraph('Neutral', table_cell_style), 
     Paragraph('Oscilando alrededor', table_cell_style), 
     Paragraph('Mixto', table_cell_style), 
     Paragraph('Lateral', table_cell_style)],
]

trend_table = Table(trend_data, colWidths=[90, 120, 120, 110])
trend_table.setStyle(TableStyle([
    ('BACKGROUND', (0, 0), (-1, 0), TABLE_HEADER_COLOR),
    ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
    ('BACKGROUND', (0, 1), (-1, 1), colors.HexColor('#c6f6d5')),  # Verde claro para alcista
    ('BACKGROUND', (0, 2), (-1, 2), colors.HexColor('#fed7d7')),  # Rojo claro para bajista
    ('BACKGROUND', (0, 3), (-1, 3), colors.HexColor('#feebc8')),  # Amarillo claro para neutral
    ('BOX', (0, 0), (-1, -1), 1, colors.HexColor('#1a365d')),
    ('INNERGRID', (0, 0), (-1, -1), 0.5, colors.HexColor('#e2e8f0')),
    ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
    ('TOPPADDING', (0, 0), (-1, -1), 8),
    ('BOTTOMPADDING', (0, 0), (-1, -1), 8),
]))
story.append(trend_table)
story.append(Spacer(1, 6))
story.append(Paragraph('<i>Tabla 4: Criterios de clasificación de tendencia (HH=Higher High, HL=Higher Low, LH=Lower High, LL=Lower Low)</i>', 
    ParagraphStyle('Caption', fontName='Times New Roman', fontSize=9, alignment=TA_CENTER, textColor=colors.HexColor('#718096'))))

story.append(PageBreak())

# ==================== 5. REGLAS DE ENTRADA - OPERACIONES LARGAS ====================
story.append(Paragraph('<b>5. REGLAS DE ENTRADA - OPERACIONES LARGAS (LONG)</b>', h1_style))
story.append(create_hr())

story.append(Paragraph('''Las operaciones largas se ejecutan cuando todas las condiciones técnicas se alinean para indicar 
una oportunidad de compra con alta probabilidad de éxito. El proceso de entrada es sistemático y requiere que cada 
condición sea verificada en orden, sin excepciones. Este rigor disciplinado es lo que separa a los traders consistentes 
de aquellos que operan de manera impulsiva y obtienen resultados impredecibles.''', body_style))

story.append(Spacer(1, 12))
story.append(Paragraph('<b>5.1 Condiciones Obligatorias de Entrada Long</b>', h2_style))

story.append(Paragraph('''<b>Condición 1: Tendencia Alcista en 4 Horas.</b> El mercado debe estar clasificado como alcista 
según los criterios establecidos en la sección anterior. Esto significa que el precio debe estar por encima de la EMA 200 
en 4 horas y las velas Heikin-Ashi deben mostrar predominancia verde. Esta es la condición fundamental sobre la cual 
se construye toda la operación, y no puede ser ignorada ni comprometida bajo ninguna circunstancia.''', body_style))

story.append(Paragraph('''<b>Condición 2: Cambio de Color Heikin-Ashi en 15 Minutos.</b> Debe producirse un cambio de color 
de rojo a verde en las velas Heikin-Ashi de la temporalidad de 15 minutos. Este cambio indica que el momentum ha pasado 
de vendedor a comprador en este marco temporal. Es importante esperar a que la vela que produce el cambio de color cierre 
completamente antes de considerar la señal como válida, ya que una vela que aún no ha cerrado puede revertir su color 
antes de completarse.''', body_style))

story.append(Paragraph('''<b>Condición 3: Precio con Espacio Hasta el Máximo del Día.</b> El precio actual debe tener 
espacio suficiente hasta el máximo del día para que la operación tenga potencial de ganancia. Se recomienda un mínimo 
de 20-30 pips de espacio para pares mayores, aunque este valor puede ajustarse según la volatilidad típica del par 
operado. Si el precio ya está muy cerca del máximo del día, el potencial de ganancia es limitado y el riesgo de reversión 
es mayor, por lo que la señal debería ser ignorada.''', body_style))

story.append(Paragraph('''<b>Condición 4: RSI en Zona Favorable.</b> El RSI de 14 periodos en 15 minutos debe estar por 
debajo del nivel de sobrecompra (70). Idealmente, el RSI debería estar entre 40 y 60 al momento de la entrada, lo que 
indica que hay espacio para que el precio continúe subiendo sin estar sobreextendido. Un RSI superior a 70 sugiere que 
el mercado puede estar sobrecomprado y una corrección es probable, por lo que las entradas en esta zona deben evitarse.''', body_style))

story.append(Paragraph('''<b>Condición 5: Confirmación de EMAs.</b> El precio debe estar por encima de la EMA 20 en 15 
minutos, y preferiblemente la EMA 20 debería estar por encima de la EMA 50 (aunque esto no es obligatorio, proporciona 
confirmación adicional). La EMA 20 actúa como soporte dinámico a corto plazo, y si el precio está por encima de ella, 
indica que la tendencia inmediata es alcista. Un cruce alcista reciente de la EMA 20 sobre la EMA 50 añade fuerza a la señal.''', body_style))

story.append(Paragraph('''<b>Condición 6: Confirmación de 3 Velas en 5 Minutos.</b> Esta es la condición final y crítica 
que confirma la validez de la entrada. Después del cambio de color de la vela Heikin-Ashi en 15 minutos, se deben esperar 
tres velas consecutivas de 5 minutos que cumplan los siguientes requisitos: todas deben ser verdes (del mismo color que 
la señal en 15 minutos), cada vela debe abrir en el mismo nivel donde cerró la anterior (sin gaps), y preferiblemente 
deben mostrar cuerpos sólidos con mechas relativamente pequeñas. Solo cuando estas tres velas se completen satisfactoriamente, 
se procederá a abrir la operación en el cierre de la tercera vela de 5 minutos.''', body_style))

story.append(Spacer(1, 12))
story.append(Paragraph('<b>5.2 Secuencia de Ejecución Long</b>', h2_style))

# Tabla de secuencia
seq_data = [
    [Paragraph('<b>Paso</b>', table_header_style), 
     Paragraph('<b>Acción</b>', table_header_style), 
     Paragraph('<b>Criterio de Éxito</b>', table_header_style)],
    [Paragraph('1', table_cell_style), 
     Paragraph('Verificar tendencia 4H', table_cell_left_style),
     Paragraph('Precio > EMA 200 + HA verde dominante', table_cell_left_style)],
    [Paragraph('2', table_cell_style), 
     Paragraph('Identificar cambio de color HA en 15m', table_cell_left_style),
     Paragraph('Vela HA cambia de rojo a verde y cierra', table_cell_left_style)],
    [Paragraph('3', table_cell_style), 
     Paragraph('Verificar espacio al máximo del día', table_cell_left_style),
     Paragraph('Mínimo 20-30 pips hasta máximo diario', table_cell_left_style)],
    [Paragraph('4', table_cell_style), 
     Paragraph('Comprobar RSI', table_cell_left_style),
     Paragraph('RSI < 70 (ideal 40-60)', table_cell_left_style)],
    [Paragraph('5', table_cell_style), 
     Paragraph('Verificar posición respecto a EMAs', table_cell_left_style),
     Paragraph('Precio > EMA 20 en 15m', table_cell_left_style)],
    [Paragraph('6', table_cell_style), 
     Paragraph('Esperar confirmación 5m', table_cell_left_style),
     Paragraph('3 velas verdes consecutivas sin gaps', table_cell_left_style)],
    [Paragraph('7', table_cell_style), 
     Paragraph('Ejecutar orden de compra', table_cell_left_style),
     Paragraph('Abrir al cierre de la 3ra vela 5m', table_cell_left_style)],
]

seq_table = Table(seq_data, colWidths=[50, 180, 210])
seq_table.setStyle(TableStyle([
    ('BACKGROUND', (0, 0), (-1, 0), TABLE_HEADER_COLOR),
    ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
    ('BACKGROUND', (0, 1), (-1, 1), TABLE_ROW_EVEN),
    ('BACKGROUND', (0, 2), (-1, 2), TABLE_ROW_ODD),
    ('BACKGROUND', (0, 3), (-1, 3), TABLE_ROW_EVEN),
    ('BACKGROUND', (0, 4), (-1, 4), TABLE_ROW_ODD),
    ('BACKGROUND', (0, 5), (-1, 5), TABLE_ROW_EVEN),
    ('BACKGROUND', (0, 6), (-1, 6), TABLE_ROW_ODD),
    ('BACKGROUND', (0, 7), (-1, 7), colors.HexColor('#c6f6d5')),  # Verde para paso final
    ('BOX', (0, 0), (-1, -1), 1, colors.HexColor('#1a365d')),
    ('INNERGRID', (0, 0), (-1, -1), 0.5, colors.HexColor('#e2e8f0')),
    ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
    ('TOPPADDING', (0, 0), (-1, -1), 8),
    ('BOTTOMPADDING', (0, 0), (-1, -1), 8),
]))
story.append(seq_table)
story.append(Spacer(1, 6))
story.append(Paragraph('<i>Tabla 5: Secuencia de ejecución para operaciones largas</i>', 
    ParagraphStyle('Caption', fontName='Times New Roman', fontSize=9, alignment=TA_CENTER, textColor=colors.HexColor('#718096'))))

story.append(PageBreak())

# ==================== 6. REGLAS DE ENTRADA - OPERACIONES CORTAS ====================
story.append(Paragraph('<b>6. REGLAS DE ENTRADA - OPERACIONES CORTAS (SHORT)</b>', h1_style))
story.append(create_hr())

story.append(Paragraph('''Las operaciones cortas siguen una lógica simétrica a las operaciones largas, pero con los criterios 
invertidos para operar a favor de las tendencias bajistas. La disciplina en la ejecución es igualmente importante, y 
todas las condiciones deben verificarse sin excepción antes de abrir cualquier posición vendedora.''', body_style))

story.append(Spacer(1, 12))
story.append(Paragraph('<b>6.1 Condiciones Obligatorias de Entrada Short</b>', h2_style))

story.append(Paragraph('''<b>Condición 1: Tendencia Bajista en 4 Horas.</b> El mercado debe estar clasificado como bajista 
según los criterios establecidos anteriormente. El precio debe encontrarse por debajo de la EMA 200 en 4 horas y las velas 
Heikin-Ashi deben mostrar predominancia roja. Esta condición es inquebrantable y representa el filtro más importante 
para evitar operaciones contra la tendencia principal del mercado.''', body_style))

story.append(Paragraph('''<b>Condición 2: Cambio de Color Heikin-Ashi en 15 Minutos.</b> Debe producirse un cambio de color 
de verde a rojo en las velas Heikin-Ashi de la temporalidad de 15 minutos. Este cambio indica que el momentum ha pasado 
de comprador a vendedor en este marco temporal. Al igual que en las operaciones largas, es fundamental esperar a que 
la vela complete su formación antes de considerar la señal como válida, ya que las velas Heikin-Ashi pueden cambiar de 
color durante su desarrollo.''', body_style))

story.append(Paragraph('''<b>Condición 3: Precio con Espacio Hasta el Mínimo del Día.</b> El precio actual debe tener 
espacio suficiente hasta el mínimo del día para que la operación tenga potencial de ganancia. Se recomienda un mínimo 
de 20-30 pips de espacio para pares mayores. Si el precio ya está muy cerca del mínimo del día, el potencial de ganancia 
es limitado y el riesgo de rebote desde ese nivel de soporte es mayor, por lo que la señal debería ser descartada.''', body_style))

story.append(Paragraph('''<b>Condición 4: RSI en Zona Favorable.</b> El RSI de 14 periodos en 15 minutos debe estar por 
encima del nivel de sobreventa (30). Idealmente, el RSI debería estar entre 40 y 60 al momento de la entrada, indicando 
que hay espacio para que el precio continúe bajando sin estar sobrevendido. Un RSI inferior a 30 sugiere que el mercado 
puede estar oversold y un rebote es probable, por lo que las entradas cortas en esta zona deben evitarse.''', body_style))

story.append(Paragraph('''<b>Condición 5: Confirmación de EMAs.</b> El precio debe estar por debajo de la EMA 20 en 15 
minutos, y preferiblemente la EMA 20 debería estar por debajo de la EMA 50. La EMA 20 actúa como resistencia dinámica 
a corto plazo en tendencias bajistas, y si el precio está por debajo de ella, indica que la tendencia inmediata es bajista. 
Un cruce bajista reciente de la EMA 20 bajo la EMA 50 añade fuerza a la señal de entrada.''', body_style))

story.append(Paragraph('''<b>Condición 6: Confirmación de 3 Velas en 5 Minutos.</b> Después del cambio de color de la vela 
Heikin-Ashi en 15 minutos, se deben esperar tres velas consecutivas de 5 minutos que cumplan los siguientes requisitos: 
todas deben ser rojas (del mismo color que la señal en 15 minutos), cada vela debe abrir en el mismo nivel donde cerró 
la anterior (sin gaps), y preferiblemente deben mostrar cuerpos sólidos con mechas relativamente pequeñas. Solo cuando 
estas tres velas se completen satisfactoriamente, se procederá a abrir la operación corta.''', body_style))

story.append(Spacer(1, 12))
story.append(Paragraph('<b>6.2 Secuencia de Ejecución Short</b>', h2_style))

# Tabla de secuencia short
seq_short_data = [
    [Paragraph('<b>Paso</b>', table_header_style), 
     Paragraph('<b>Acción</b>', table_header_style), 
     Paragraph('<b>Criterio de Éxito</b>', table_header_style)],
    [Paragraph('1', table_cell_style), 
     Paragraph('Verificar tendencia 4H', table_cell_left_style),
     Paragraph('Precio < EMA 200 + HA rojo dominante', table_cell_left_style)],
    [Paragraph('2', table_cell_style), 
     Paragraph('Identificar cambio de color HA en 15m', table_cell_left_style),
     Paragraph('Vela HA cambia de verde a rojo y cierra', table_cell_left_style)],
    [Paragraph('3', table_cell_style), 
     Paragraph('Verificar espacio al mínimo del día', table_cell_left_style),
     Paragraph('Mínimo 20-30 pips hasta mínimo diario', table_cell_left_style)],
    [Paragraph('4', table_cell_style), 
     Paragraph('Comprobar RSI', table_cell_left_style),
     Paragraph('RSI > 30 (ideal 40-60)', table_cell_left_style)],
    [Paragraph('5', table_cell_style), 
     Paragraph('Verificar posición respecto a EMAs', table_cell_left_style),
     Paragraph('Precio < EMA 20 en 15m', table_cell_left_style)],
    [Paragraph('6', table_cell_style), 
     Paragraph('Esperar confirmación 5m', table_cell_left_style),
     Paragraph('3 velas rojas consecutivas sin gaps', table_cell_left_style)],
    [Paragraph('7', table_cell_style), 
     Paragraph('Ejecutar orden de venta', table_cell_left_style),
     Paragraph('Abrir al cierre de la 3ra vela 5m', table_cell_left_style)],
]

seq_short_table = Table(seq_short_data, colWidths=[50, 180, 210])
seq_short_table.setStyle(TableStyle([
    ('BACKGROUND', (0, 0), (-1, 0), TABLE_HEADER_COLOR),
    ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
    ('BACKGROUND', (0, 1), (-1, 1), TABLE_ROW_EVEN),
    ('BACKGROUND', (0, 2), (-1, 2), TABLE_ROW_ODD),
    ('BACKGROUND', (0, 3), (-1, 3), TABLE_ROW_EVEN),
    ('BACKGROUND', (0, 4), (-1, 4), TABLE_ROW_ODD),
    ('BACKGROUND', (0, 5), (-1, 5), TABLE_ROW_EVEN),
    ('BACKGROUND', (0, 6), (-1, 6), TABLE_ROW_ODD),
    ('BACKGROUND', (0, 7), (-1, 7), colors.HexColor('#fed7d7')),  # Rojo claro para paso final
    ('BOX', (0, 0), (-1, -1), 1, colors.HexColor('#1a365d')),
    ('INNERGRID', (0, 0), (-1, -1), 0.5, colors.HexColor('#e2e8f0')),
    ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
    ('TOPPADDING', (0, 0), (-1, -1), 8),
    ('BOTTOMPADDING', (0, 0), (-1, -1), 8),
]))
story.append(seq_short_table)
story.append(Spacer(1, 6))
story.append(Paragraph('<i>Tabla 6: Secuencia de ejecución para operaciones cortas</i>', 
    ParagraphStyle('Caption', fontName='Times New Roman', fontSize=9, alignment=TA_CENTER, textColor=colors.HexColor('#718096'))))

story.append(PageBreak())

# ==================== 7. SISTEMA DE CONFIRMACIÓN EN 5 MINUTOS ====================
story.append(Paragraph('<b>7. SISTEMA DE CONFIRMACIÓN EN 5 MINUTOS</b>', h1_style))
story.append(create_hr())

story.append(Paragraph('''El sistema de confirmación en 5 minutos es una de las características más distintivas y valiosas 
de esta estrategia. Actúa como un filtro final que valida que el cambio de dirección detectado en 15 minutos tiene 
momentum genuino y no es simplemente una fluctuación temporal del mercado. Esta validación puede parecer que retrasa 
la entrada, pero en realidad mejora significativamente la calidad de las operaciones al eliminar señales falsas.''', body_style))

story.append(Spacer(1, 12))
story.append(Paragraph('<b>7.1 Fundamento Lógico de la Confirmación</b>', h2_style))

story.append(Paragraph('''La lógica detrás de este sistema se basa en la estructura temporal del mercado. Una vela de 15 
minutos está compuesta por exactamente tres velas de 5 minutos. Si el cambio de color en la vela Heikin-Ashi de 15 minutos 
representa un cambio genuino de momentum, entonces las velas de 5 minutos que conforman la siguiente vela de 15 minutos 
deberían reflejar presión direccional consistente. Por el contrario, si el cambio de color fue producido por un movimiento 
aislado o momentáneo, las velas de 5 minutos mostrarán indecisión o reversión.''', body_style))

story.append(Paragraph('''El requisito de que las tres velas de 5 minutos sean del mismo color y mantengan continuidad en 
sus aperturas y cierres garantiza que existe una presión compradora o vendedora sostenida durante un período de 15 minutos 
completo. Esta es una señal mucho más confiable que un simple cambio de color en una vela de 15 minutos, que podría 
haberse producido en los últimos segundos de su formación por un movimiento aislado del mercado.''', body_style))

story.append(Spacer(1, 12))
story.append(Paragraph('<b>7.2 Criterios Detallados de la Confirmación</b>', h2_style))

story.append(Paragraph('''<b>Criterio 1: Mismo Color en las Tres Velas.</b> Las tres velas de 5 minutos deben ser del mismo 
color que la señal generada en 15 minutos. Para una entrada larga, las tres velas deben ser verdes (alcistas). Para una 
entrada corta, las tres velas deben ser rojas (bajistas). Si alguna de las velas es de color diferente, la confirmación 
falla y la señal debe ser ignorada. Este criterio asegura que la presión direccional se mantiene durante todo el período 
de confirmación.''', body_style))

story.append(Paragraph('''<b>Criterio 2: Continuidad en Cierres y Aperturas.</b> Cada vela de 5 minutos debe abrir en el 
mismo nivel donde cerró la vela anterior, o muy cerca de ese nivel. Esto significa que no debe haber gaps significativos 
entre las velas. La fórmula exacta es que el precio de apertura de una vela debe ser igual (o casi igual) al precio 
de cierre de la vela anterior. Esta continuidad indica que el momentum es sostenido y que no hay interrupciones en la 
presión direccional del mercado.''', body_style))

story.append(Paragraph('''<b>Criterio 3: Cuerpos Sólidos Preferiblemente.</b> Aunque no es un requisito estricto, es 
preferible que las velas de 5 minutos muestren cuerpos relativamente sólidos con mechas pequeñas. Esto indica que el 
precio se movió en una dirección predominante durante la formación de la vela. Velas con mechas muy largas en ambas 
direcciones indican indecisión, y aunque técnicamente pueden cumplir los criterios anteriores, debilitan la calidad 
de la señal y sugieren precaución adicional.''', body_style))

story.append(Spacer(1, 12))
story.append(Paragraph('<b>7.3 Momento de Entrada Tras Confirmación</b>', h2_style))

story.append(Paragraph('''La entrada se ejecuta inmediatamente después del cierre de la tercera vela de 5 minutos, siempre 
que todas las condiciones de confirmación se hayan cumplido. No se debe entrar antes de que la tercera vela cierre, ya 
que una vela que aún está formándose puede cambiar drásticamente antes de completarse. Una vez que la tercera vela cierra 
y valida la señal, se procede a abrir la operación al precio de mercado disponible en ese momento.''', body_style))

story.append(Paragraph('''Es importante notar que durante los 15 minutos que toma la confirmación, el precio puede haber 
avanzado ya una distancia considerable desde el punto óptimo de entrada original. Esto es aceptable y forma parte del 
compromiso de la estrategia: sacrificar algo de potencial de ganancia a cambio de una mayor probabilidad de éxito. Si 
el precio ha avanzado demasiado durante la confirmación (por ejemplo, más de 15-20 pips), reduciendo significativamente 
el potencial de ganancia restante, el trader puede optar por descartar la operación y esperar la siguiente señal.''', body_style))

# Diagrama visual de la confirmación
story.append(Spacer(1, 15))
story.append(Paragraph('<b>Ejemplo Visual: Confirmación para Entrada Long</b>', h3_style))

conf_data = [
    [Paragraph('<b>Tiempo</b>', table_header_style), 
     Paragraph('<b>Vela 5 Min</b>', table_header_style), 
     Paragraph('<b>Color</b>', table_header_style), 
     Paragraph('<b>Continuidad</b>', table_header_style), 
     Paragraph('<b>Estado</b>', table_header_style)],
    [Paragraph('T+0 min', table_cell_style), Paragraph('Vela 1', table_cell_style), 
     Paragraph('Verde', table_cell_style), Paragraph('Abre donde cerró vela HA 15m', table_cell_left_style), 
     Paragraph('OK', table_cell_style)],
    [Paragraph('T+5 min', table_cell_style), Paragraph('Vela 2', table_cell_style), 
     Paragraph('Verde', table_cell_style), Paragraph('Abre = Cierre Vela 1', table_cell_left_style), 
     Paragraph('OK', table_cell_style)],
    [Paragraph('T+10 min', table_cell_style), Paragraph('Vela 3', table_cell_style), 
     Paragraph('Verde', table_cell_style), Paragraph('Abre = Cierre Vela 2', table_cell_left_style), 
     Paragraph('OK - Entrar', table_cell_style)],
]

conf_table = Table(conf_data, colWidths=[70, 70, 60, 160, 80])
conf_table.setStyle(TableStyle([
    ('BACKGROUND', (0, 0), (-1, 0), TABLE_HEADER_COLOR),
    ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
    ('BACKGROUND', (0, 1), (-1, -1), colors.HexColor('#c6f6d5')),
    ('BOX', (0, 0), (-1, -1), 1, colors.HexColor('#1a365d')),
    ('INNERGRID', (0, 0), (-1, -1), 0.5, colors.HexColor('#e2e8f0')),
    ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
    ('TOPPADDING', (0, 0), (-1, -1), 8),
    ('BOTTOMPADDING', (0, 0), (-1, -1), 8),
]))
story.append(conf_table)
story.append(Spacer(1, 6))
story.append(Paragraph('<i>Tabla 7: Ejemplo de confirmación exitosa para entrada larga</i>', 
    ParagraphStyle('Caption', fontName='Times New Roman', fontSize=9, alignment=TA_CENTER, textColor=colors.HexColor('#718096'))))

story.append(PageBreak())

# ==================== 8. GESTIÓN DINÁMICA DE SL Y TP ====================
story.append(Paragraph('<b>8. GESTIÓN DINÁMICA DE STOP LOSS Y TAKE PROFIT</b>', h1_style))
story.append(create_hr())

story.append(Paragraph('''La gestión dinámica de Stop Loss y Take Profit es un componente esencial de esta estrategia, 
diseñada para adaptarse a las condiciones cambiantes del mercado y maximizar la relación riesgo-beneficio de cada 
operación. A diferencia de los niveles fijos, los niveles dinámicos responden a la estructura del mercado y permiten 
una gestión más inteligente del riesgo.''', body_style))

story.append(Spacer(1, 12))
story.append(Paragraph('<b>8.1 Stop Loss Dinámico</b>', h2_style))

story.append(Paragraph('''El Stop Loss se coloca basándose en la estructura reciente del mercado, específicamente en los 
niveles donde la tesis de la operación sería invalidada. Para operaciones largas, el Stop Loss se ubica por debajo del 
mínimo más reciente que sea relevante, considerando tanto el mínimo de la vela que generó la señal como los mínimos 
intradía significativos. Para operaciones cortas, el Stop Loss se coloca por encima del máximo relevante más cercano.''', body_style))

story.append(Paragraph('''<b>Método de Cálculo para Operaciones Largas:</b> El Stop Loss se calcula como el mínimo de las 
últimas 3-5 velas de 15 minutos (incluyendo la vela de señal) menos un buffer adicional de 5-10 pips para pares mayores. 
Este buffer protege contra stop hunts y permite pequeñas fluctuaciones del precio antes de ser detenido fuera. Si existe 
un nivel de soporte significativo cerca de este mínimo, el Stop Loss puede ajustarse a ese nivel para proporcionar 
protección adicional.''', body_style))

story.append(Paragraph('''<b>Método de Cálculo para Operaciones Cortas:</b> El Stop Loss se calcula como el máximo de las 
últimas 3-5 velas de 15 minutos (incluyendo la vela de señal) más un buffer adicional de 5-10 pips. Si existe un nivel 
de resistencia significativo cerca de este máximo, el Stop Loss puede ajustarse a ese nivel. Es importante que el Stop 
Loss nunca esté tan ajustado que una pequeña fluctuación normal del mercado provoque la salida anticipada de la operación.''', body_style))

story.append(Spacer(1, 12))
story.append(Paragraph('<b>8.2 Take Profit Dinámico</b>', h2_style))

story.append(Paragraph('''El Take Profit se determina basándose en los objetivos técnicos disponibles, priorizando los 
niveles donde el precio probablemente encontrará resistencia (para operaciones largas) o soporte (para operaciones cortas). 
La estrategia utiliza múltiples objetivos que permiten una salida parcial escalonada, asegurando ganancias mientras se 
deja correr una porción de la operación para capturar movimientos más grandes.''', body_style))

story.append(Paragraph('''<b>Objetivo 1 (TP1):</b> El primer objetivo se establece en el siguiente nivel de resistencia 
(largo) o soporte (corto) identificado, o en un ratio riesgo-beneficio mínimo de 1:1.5. En este nivel, se recomienda 
cerrar el 50% de la posición para asegurar ganancias y mover el Stop Loss al punto de entrada (breakeven), eliminando 
el riesgo de la porción restante de la operación. Este objetivo típicamente representa el mínimo que esperamos lograr 
en una operación exitosa.''', body_style))

story.append(Paragraph('''<b>Objetivo 2 (TP2):</b> El segundo objetivo se establece en el máximo del día (largo) o mínimo 
del día (corto), o en un ratio riesgo-beneficio de 1:2 a 1:3. En este nivel, se cierra un 30% adicional de la posición. 
Este objetivo captura movimientos de amplitud moderada y representa un resultado muy favorable para la operación. La 
porción restante (20%) se deja abierta para capturar movimientos excepcionales.''', body_style))

story.append(Paragraph('''<b>Objetivo 3 (TP3):</b> El tercer objetivo es de mayor alcance y se coloca en niveles de 
resistencia o soporte de mayor magnitud (niveles de días o semanas anteriores) o en un ratio de 1:4 o superior. Este 
objetivo captura movimientos de tendencia fuertes donde el momentum continúa mucho más allá de lo esperado. Aunque no 
todas las operaciones alcanzarán este nivel, las que lo hagan contribuirán significativamente a la rentabilidad general 
de la estrategia.''', body_style))

# Tabla de gestión de niveles
story.append(Spacer(1, 15))
sltp_data = [
    [Paragraph('<b>Nivel</b>', table_header_style), 
     Paragraph('<b>Método de Cálculo</b>', table_header_style), 
     Paragraph('<b>Acción</b>', table_header_style)],
    [Paragraph('Stop Loss (Long)', table_cell_style), 
     Paragraph('Mínimo 3-5 velas - 5-10 pips buffer', table_cell_left_style),
     Paragraph('Salir si el precio cae por debajo', table_cell_left_style)],
    [Paragraph('Stop Loss (Short)', table_cell_style), 
     Paragraph('Máximo 3-5 velas + 5-10 pips buffer', table_cell_left_style),
     Paragraph('Salir si el precio sube por encima', table_cell_left_style)],
    [Paragraph('TP1 (50% posición)', table_cell_style), 
     Paragraph('Siguiente S/R o ratio 1:1.5', table_cell_left_style),
     Paragraph('Cerrar 50%, mover SL a breakeven', table_cell_left_style)],
    [Paragraph('TP2 (30% posición)', table_cell_style), 
     Paragraph('Max/Min del día o ratio 1:2-3', table_cell_left_style),
     Paragraph('Cerrar 30% adicional', table_cell_left_style)],
    [Paragraph('TP3 (20% posición)', table_cell_style), 
     Paragraph('S/R mayor o ratio 1:4+', table_cell_left_style),
     Paragraph('Cerrar el resto, trailing stop', table_cell_left_style)],
]

sltp_table = Table(sltp_data, colWidths=[110, 180, 150])
sltp_table.setStyle(TableStyle([
    ('BACKGROUND', (0, 0), (-1, 0), TABLE_HEADER_COLOR),
    ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
    ('BACKGROUND', (0, 1), (-1, 1), colors.HexColor('#fed7d7')),  # Rojo claro para SL
    ('BACKGROUND', (0, 2), (-1, 2), colors.HexColor('#fed7d7')),
    ('BACKGROUND', (0, 3), (-1, 3), colors.HexColor('#c6f6d5')),  # Verde claro para TP
    ('BACKGROUND', (0, 4), (-1, 4), colors.HexColor('#c6f6d5')),
    ('BACKGROUND', (0, 5), (-1, 5), colors.HexColor('#c6f6d5')),
    ('BOX', (0, 0), (-1, -1), 1, colors.HexColor('#1a365d')),
    ('INNERGRID', (0, 0), (-1, -1), 0.5, colors.HexColor('#e2e8f0')),
    ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
    ('TOPPADDING', (0, 0), (-1, -1), 8),
    ('BOTTOMPADDING', (0, 0), (-1, -1), 8),
]))
story.append(sltp_table)
story.append(Spacer(1, 6))
story.append(Paragraph('<i>Tabla 8: Niveles dinámicos de Stop Loss y Take Profit</i>', 
    ParagraphStyle('Caption', fontName='Times New Roman', fontSize=9, alignment=TA_CENTER, textColor=colors.HexColor('#718096'))))

story.append(PageBreak())

# ==================== 9. SOPORTES, RESISTENCIAS Y NIVELES DEL DÍA ====================
story.append(Paragraph('<b>9. SOPORTES, RESISTENCIAS Y NIVELES DEL DÍA</b>', h1_style))
story.append(create_hr())

story.append(Paragraph('''Los soportes y resistencias, junto con los máximos y mínimos del día, juegan un papel crucial 
en la determinación de la calidad de las señales de entrada y en la ubicación de los niveles de salida. La estrategia 
utiliza estos niveles de manera dinámica, adaptándose a cómo el precio interactúa con ellos durante la sesión de trading.''', body_style))

story.append(Spacer(1, 12))
story.append(Paragraph('<b>9.1 Soportes y Resistencias Dinámicos</b>', h2_style))

story.append(Paragraph('''Los niveles de soporte y resistencia dinámicos se calculan basándose en la acción del precio 
reciente y se actualizan continuamente durante la sesión. Estos niveles incluyen las EMAs de 20, 50 y 200 en 15 minutos, 
que actúan como soporte o resistencia dinámico según la tendencia vigente. En una tendencia alcista, las EMAs funcionan 
como soportes dinámicos donde el precio tiende a rebotar; en una tendencia bajista, actúan como resistencias dinámicas 
donde el precio tiende a rechazar.''', body_style))

story.append(Paragraph('''Además de las EMAs, se identifican niveles de soporte y resistencia horizontales basados en 
los máximos y mínimos significativos de las últimas 24-48 horas. Estos niveles representan zonas donde el precio ha 
reaccionado previamente y es probable que reaccione nuevamente. La estrategia presta especial atención a cuando el precio 
rompe estos niveles (potencial oportunidad de entrada en la dirección de la ruptura) o cuando los respeta (posible 
entrada en la dirección opuesta después de un rebote).''', body_style))

story.append(Spacer(1, 12))
story.append(Paragraph('<b>9.2 Máximos y Mínimos del Día</b>', h2_style))

story.append(Paragraph('''Los máximos y mínimos del día representan los niveles extremos alcanzados por el precio durante 
la sesión actual. Estos niveles son particularmente importantes porque definen el rango de trading del día y actúan como 
objetivos naturales para las operaciones. La estrategia considera estos niveles tanto para filtrar entradas como para 
establecer objetivos de Take Profit.''', body_style))

story.append(Paragraph('''<b>Cambio de Color Cerca de Máximos/Mínimos:</b> Cuando se produce un cambio de color de las velas 
Heikin-Ashi cerca de un máximo o mínimo del día, este evento tiene un significado especial. Si el cambio de color ocurre 
después de que el precio ha roto un máximo o mínimo previo, puede indicar el inicio de una extensión del movimiento y 
representar una oportunidad de entrada de alta calidad. Por otro lado, si el cambio de color ocurre después de que el 
precio ha respetado un máximo o mínimo (rebotado), puede indicar una reversión y representar una oportunidad de entrada 
en la dirección opuesta.''', body_style))

story.append(Paragraph('''<b>Filtro de Espacio:</b> Antes de abrir cualquier operación, se debe verificar que existe 
espacio suficiente hasta el máximo o mínimo del día según la dirección de la operación. Para entradas largas, el precio 
debe estar a suficiente distancia del máximo del día; para entradas cortas, a suficiente distancia del mínimo del día. 
Se recomienda un mínimo de 20-30 pips para pares mayores, aunque este valor debe ajustarse según la volatilidad típica 
del par y el contexto del mercado.''', body_style))

story.append(Spacer(1, 12))
story.append(Paragraph('<b>9.3 Interpretación de Interacciones con Niveles</b>', h2_style))

# Tabla de interpretación
interp_data = [
    [Paragraph('<b>Escenario</b>', table_header_style), 
     Paragraph('<b>Interpretación</b>', table_header_style), 
     Paragraph('<b>Acción</b>', table_header_style)],
    [Paragraph('Rompe máximo + cambio verde', table_cell_style), 
     Paragraph('Momentum alcista fuerte, posible extensión', table_cell_left_style),
     Paragraph('Considerar entrada long', table_cell_left_style)],
    [Paragraph('Rompe mínimo + cambio rojo', table_cell_style), 
     Paragraph('Momentum bajista fuerte, posible extensión', table_cell_left_style),
     Paragraph('Considerar entrada short', table_cell_left_style)],
    [Paragraph('Respeta máximo + cambio rojo', table_cell_style), 
     Paragraph('Rechazo, posible reversión bajista', table_cell_left_style),
     Paragraph('Considerar entrada short si tendencia 4H permite', table_cell_left_style)],
    [Paragraph('Respeta mínimo + cambio verde', table_cell_style), 
     Paragraph('Rechazo, posible reversión alcista', table_cell_left_style),
     Paragraph('Considerar entrada long si tendencia 4H permite', table_cell_left_style)],
    [Paragraph('Cerca del máximo del día', table_cell_style), 
     Paragraph('Espacio limitado al alza', table_cell_left_style),
     Paragraph('Evitar entradas long', table_cell_left_style)],
    [Paragraph('Cerca del mínimo del día', table_cell_style), 
     Paragraph('Espacio limitado a la baja', table_cell_left_style),
     Paragraph('Evitar entradas short', table_cell_left_style)],
]

interp_table = Table(interp_data, colWidths=[140, 170, 130])
interp_table.setStyle(TableStyle([
    ('BACKGROUND', (0, 0), (-1, 0), TABLE_HEADER_COLOR),
    ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
    ('BACKGROUND', (0, 1), (-1, 1), TABLE_ROW_EVEN),
    ('BACKGROUND', (0, 2), (-1, 2), TABLE_ROW_ODD),
    ('BACKGROUND', (0, 3), (-1, 3), TABLE_ROW_EVEN),
    ('BACKGROUND', (0, 4), (-1, 4), TABLE_ROW_ODD),
    ('BACKGROUND', (0, 5), (-1, 5), colors.HexColor('#feebc8')),  # Amarillo para evitar
    ('BACKGROUND', (0, 6), (-1, 6), colors.HexColor('#feebc8')),
    ('BOX', (0, 0), (-1, -1), 1, colors.HexColor('#1a365d')),
    ('INNERGRID', (0, 0), (-1, -1), 0.5, colors.HexColor('#e2e8f0')),
    ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
    ('TOPPADDING', (0, 0), (-1, -1), 8),
    ('BOTTOMPADDING', (0, 0), (-1, -1), 8),
]))
story.append(interp_table)
story.append(Spacer(1, 6))
story.append(Paragraph('<i>Tabla 9: Interpretación de interacciones con niveles clave</i>', 
    ParagraphStyle('Caption', fontName='Times New Roman', fontSize=9, alignment=TA_CENTER, textColor=colors.HexColor('#718096'))))

story.append(PageBreak())

# ==================== 10. INTEGRACIÓN DEL RSI Y EMAs ====================
story.append(Paragraph('<b>10. INTEGRACIÓN DEL RSI Y EMAs</b>', h1_style))
story.append(create_hr())

story.append(Paragraph('''El RSI y las EMAs trabajan en conjunto para proporcionar múltiples capas de confirmación y 
filtrado de señales. Su integración correcta es fundamental para el éxito de la estrategia, ya que cada indicador 
aporta información complementaria que mejora la calidad de las decisiones de trading.''', body_style))

story.append(Spacer(1, 12))
story.append(Paragraph('<b>10.1 Integración del RSI</b>', h2_style))

story.append(Paragraph('''El RSI de 14 periodos en la temporalidad de 15 minutos actúa como filtro de condiciones extremas 
y como indicador de momentum complementario. Su función principal es evitar entradas cuando el mercado está sobreextendido, 
pero también puede proporcionar señales adicionales de fuerza o debilidad del movimiento actual.''', body_style))

story.append(Paragraph('''<b>Zonas de Entrada Óptima:</b> Las entradas más favorables se producen cuando el RSI se encuentra 
en la zona neutral (entre 40 y 60) al momento de la señal. Esta posición indica que el mercado tiene espacio para moverse 
en la dirección de la operación sin estar en condiciones extremas. Un RSI en esta zona también sugiere que cualquier 
movimiento previo en la dirección opuesta ha perdido momentum, lo que aumenta la probabilidad de que el nuevo movimiento 
sea sostenible.''', body_style))

story.append(Paragraph('''<b>Zonas de Precaución:</b> Entradas largas con RSI superior a 70 deben evitarse, ya que el 
mercado está sobrecomprado y una corrección es probable. De manera similar, entradas cortas con RSI inferior a 30 deben 
evitarse debido a condiciones de sobreventa. Si una señal de entrada se produce mientras el RSI está en estas zonas 
extremas, es preferible esperar a que el RSI retroceda a niveles más favorables antes de considerar la operación.''', body_style))

story.append(Paragraph('''<b>Divergencias:</b> Las divergencias entre el RSI y el precio pueden proporcionar advertencias 
tempranas de debilidad en la tendencia. Una divergencia bajista (precio haciendo máximos más altos mientras el RSI hace 
máximos más bajos) sugiere que el momentum alcista está disminuyendo. Una divergencia alcista (precio haciendo mínimos 
más bajos mientras el RSI hace mínimos más altos) sugiere que el momentum bajista está perdiendo fuerza. Aunque las 
divergencias no invalidan automáticamente las señales de entrada, deben considerarse como una señal de precaución que 
puede justificar reducir el tamaño de la posición o ser más conservador con los objetivos.''', body_style))

story.append(Spacer(1, 12))
story.append(Paragraph('<b>10.2 Integración de las EMAs</b>', h2_style))

story.append(Paragraph('''Las EMAs de 20, 50 y 200 periodos en 15 minutos proporcionan información sobre la estructura 
de la tendencia a corto y medio plazo, además de actuar como niveles dinámicos de soporte y resistencia. Su análisis 
en conjunto con las señales de Heikin-Ashi mejora significativamente la precisión de las entradas.''', body_style))

story.append(Paragraph('''<b>EMA 20 como Filtro de Corto Plazo:</b> Para entradas largas, el precio debe estar por encima 
de la EMA 20, que actúa como soporte dinámico inmediato. Para entradas cortas, el precio debe estar por debajo de la 
EMA 20, que actúa como resistencia dinámica inmediata. Esta condición asegura que la tendencia a muy corto plazo está 
alineada con la dirección de la operación. Una señal de entrada que viole esta condición indica que el cambio de color 
puede ser prematuro o que el momentum no es suficiente.''', body_style))

story.append(Paragraph('''<b>EMA 50 como Filtro de Medio Plazo:</b> La posición de la EMA 20 respecto a la EMA 50 proporciona 
información sobre la tendencia intermedia. Una EMA 20 por encima de la EMA 50 indica una tendencia alcista de medio 
plazo, mientras que una EMA 20 por debajo indica una tendencia bajista. Los cruces recientes entre estas EMAs pueden 
proporcionar confirmación adicional de un cambio de tendencia. Idealmente, las entradas largas se producen cuando la 
EMA 20 está por encima de la EMA 50, y las entradas cortas cuando está por debajo.''', body_style))

story.append(Paragraph('''<b>EMA 200 como Filtro de Tendencia Secundario:</b> La EMA 200 en 15 minutos proporciona un 
filtro de tendencia secundario que complementa el filtro principal de la EMA 200 en 4 horas. Aunque no es obligatorio, 
es preferible que el precio esté también por encima de la EMA 200 en 15 minutos para entradas largas, y por debajo para 
entradas cortas. Esta alineación de la tendencia en ambas temporalidades aumenta la probabilidad de éxito de la operación.''', body_style))

# Tabla de condiciones RSI y EMAs
story.append(Spacer(1, 15))
rsiema_data = [
    [Paragraph('<b>Indicador</b>', table_header_style), 
     Paragraph('<b>Condición Long</b>', table_header_style), 
     Paragraph('<b>Condición Short</b>', table_header_style)],
    [Paragraph('RSI', table_cell_style), 
     Paragraph('Preferiblemente 40-60, evitar > 70', table_cell_left_style),
     Paragraph('Preferiblemente 40-60, evitar < 30', table_cell_left_style)],
    [Paragraph('Precio vs EMA 20', table_cell_style), 
     Paragraph('Por encima (obligatorio)', table_cell_left_style),
     Paragraph('Por debajo (obligatorio)', table_cell_left_style)],
    [Paragraph('EMA 20 vs EMA 50', table_cell_style), 
     Paragraph('Por encima (preferible)', table_cell_left_style),
     Paragraph('Por debajo (preferible)', table_cell_left_style)],
    [Paragraph('Precio vs EMA 200 (15m)', table_cell_style), 
     Paragraph('Por encima (preferible)', table_cell_left_style),
     Paragraph('Por debajo (preferible)', table_cell_left_style)],
]

rsiema_table = Table(rsiema_data, colWidths=[120, 160, 160])
rsiema_table.setStyle(TableStyle([
    ('BACKGROUND', (0, 0), (-1, 0), TABLE_HEADER_COLOR),
    ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
    ('BACKGROUND', (0, 1), (-1, 1), TABLE_ROW_EVEN),
    ('BACKGROUND', (0, 2), (-1, 2), TABLE_ROW_ODD),
    ('BACKGROUND', (0, 3), (-1, 3), TABLE_ROW_EVEN),
    ('BACKGROUND', (0, 4), (-1, 4), TABLE_ROW_ODD),
    ('BOX', (0, 0), (-1, -1), 1, colors.HexColor('#1a365d')),
    ('INNERGRID', (0, 0), (-1, -1), 0.5, colors.HexColor('#e2e8f0')),
    ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
    ('TOPPADDING', (0, 0), (-1, -1), 8),
    ('BOTTOMPADDING', (0, 0), (-1, -1), 8),
]))
story.append(rsiema_table)
story.append(Spacer(1, 6))
story.append(Paragraph('<i>Tabla 10: Condiciones de RSI y EMAs para entradas</i>', 
    ParagraphStyle('Caption', fontName='Times New Roman', fontSize=9, alignment=TA_CENTER, textColor=colors.HexColor('#718096'))))

story.append(PageBreak())

# ==================== 11. PSEUDOCÓDIGO PARA IMPLEMENTACIÓN ====================
story.append(Paragraph('<b>11. PSEUDOCÓDIGO PARA IMPLEMENTACIÓN</b>', h1_style))
story.append(create_hr())

story.append(Paragraph('''A continuación se presenta el pseudocódigo para la implementación de la estrategia en un sistema 
automatizado. Este código puede adaptarse a diferentes plataformas de trading como MetaTrader, TradingView, o sistemas 
propietarios. El código está estructurado de manera modular para facilitar su comprensión y modificación.''', body_style))

story.append(Spacer(1, 12))
story.append(Paragraph('<b>11.1 Función Principal de Detección de Tendencia 4H</b>', h2_style))

code1 = '''
FUNCION detectar_tendencia_4h():
    precio_actual = obtener_precio_actual("4H")
    ema_200_4h = calcular_ema(200, "4H")
    velas_ha_4h = calcular_heikin_ashi("4H", 5)
    
    velas_verdes = contar_velas_verdes(velas_ha_4h)
    velas_rojas = contar_velas_rojas(velas_ha_4h)
    
    SI precio_actual > ema_200_4h Y velas_verdes >= 3:
        RETORNAR "ALCISTA"
    SI NO SI precio_actual < ema_200_4h Y velas_rojas >= 3:
        RETORNAR "BAJISTA"
    SI NO:
        RETORNAR "NEUTRAL"
FIN FUNCION
'''
story.append(Paragraph(code1, code_style))

story.append(Spacer(1, 12))
story.append(Paragraph('<b>11.2 Función de Detección de Cambio de Color HA en 15m</b>', h2_style))

code2 = '''
FUNCION detectar_cambio_color_15m():
    velas_ha_15m = calcular_heikin_ashi("15m", 2)
    vela_actual = velas_ha_15m[0]  # Vela más reciente (cerrada)
    vela_anterior = velas_ha_15m[1]
    
    color_actual = obtener_color_ha(vela_actual)
    color_anterior = obtener_color_ha(vela_anterior)
    
    SI color_actual == "VERDE" Y color_anterior == "ROJO":
        RETORNAR "CAMBIO_A_VERDE"
    SI NO SI color_actual == "ROJO" Y color_anterior == "VERDE":
        RETORNAR "CAMBIO_A_ROJO"
    SI NO:
        RETORNAR "SIN_CAMBIO"
FIN FUNCION
'''
story.append(Paragraph(code2, code_style))

story.append(Spacer(1, 12))
story.append(Paragraph('<b>11.3 Función de Confirmación en 5 Minutos</b>', h2_style))

code3 = '''
FUNCION confirmar_senal_5m(direccion):
    velas_5m = obtener_velas("5m", 3)
    
    color_esperado = "VERDE" SI direccion == "LONG" SI NO "ROJO"
    
    PARA i = 0 HASTA 2:
        // Verificar color
        SI obtener_color(velas_5m[i]) != color_esperado:
            RETORNAR FALSO
        
        // Verificar continuidad (excepto primera vela)
        SI i > 0:
            SI velas_5m[i].apertura != velas_5m[i-1].cierre:
                RETORNAR FALSO
    FIN PARA
    
    RETORNAR VERDADERO
FIN FUNCION
'''
story.append(Paragraph(code3, code_style))

story.append(Spacer(1, 12))
story.append(Paragraph('<b>11.4 Función Principal de Entrada</b>', h2_style))

code4 = '''
FUNCION evaluar_entrada():
    tendencia_4h = detectar_tendencia_4h()
    
    SI tendencia_4h == "NEUTRAL":
        RETORNAR "SIN_OPERACION"
    
    cambio_color = detectar_cambio_color_15m()
    
    SI cambio_color == "CAMBIO_A_VERDE" Y tendencia_4h == "ALCISTA":
        direccion = "LONG"
    SI NO SI cambio_color == "CAMBIO_A_ROJO" Y tendencia_4h == "BAJISTA":
        direccion = "SHORT"
    SI NO:
        RETORNAR "SIN_OPERACION"
    
    // Verificar espacio hasta max/min del día
    SI direccion == "LONG":
        espacio = maximo_dia - precio_actual
        SI espacio < 20_pips:
            RETORNAR "ESPACIO_INSUFICIENTE"
    SI NO:
        espacio = precio_actual - minimo_dia
        SI espacio < 20_pips:
            RETORNAR "ESPACIO_INSUFICIENTE"
    
    // Verificar RSI
    rsi = calcular_rsi(14, "15m")
    SI direccion == "LONG" Y rsi > 70:
        RETORNAR "RSI_DESFAVORABLE"
    SI direccion == "SHORT" Y rsi < 30:
        RETORNAR "RSI_DESFAVORABLE"
    
    // Verificar EMAs
    ema_20 = calcular_ema(20, "15m")
    SI direccion == "LONG" Y precio_actual < ema_20:
        RETORNAR "EMA_DESFAVORABLE"
    SI direccion == "SHORT" Y precio_actual > ema_20:
        RETORNAR "EMA_DESFAVORABLE"
    
    // Esperar confirmación 5m
    confirmacion = confirmar_senal_5m(direccion)
    SI NO confirmacion:
        RETORNAR "SIN_CONFIRMACION_5M"
    
    // Calcular SL y TP dinámicos
    sl = calcular_stop_loss_dinamico(direccion)
    tp1, tp2, tp3 = calcular_take_profits_dinamicos(direccion)
    
    RETORNAR {
        "direccion": direccion,
        "stop_loss": sl,
        "take_profit_1": tp1,
        "take_profit_2": tp2,
        "take_profit_3": tp3
    }
FIN FUNCION
'''
story.append(Paragraph(code4, code_style))

story.append(PageBreak())

# ==================== 12. RECOMENDACIONES Y MEJORES PRÁCTICAS ====================
story.append(Paragraph('<b>12. RECOMENDACIONES Y MEJORES PRÁCTICAS</b>', h1_style))
story.append(create_hr())

story.append(Paragraph('''La implementación exitosa de esta estrategia requiere no solo comprender las reglas técnicas, 
sino también adoptar las mejores prácticas de trading profesional. A continuación se presentan recomendaciones que 
ayudarán a maximizar los resultados y minimizar los riesgos asociados con la operación de esta estrategia.''', body_style))

story.append(Spacer(1, 12))
story.append(Paragraph('<b>12.1 Gestión del Tamaño de Posición</b>', h2_style))

story.append(Paragraph('''El tamaño de posición es quizás el factor más importante para la supervivencia a largo plazo 
como trader. Se recomienda nunca arriesgar más del 1-2% del capital de la cuenta en una sola operación. Esto significa 
que si el Stop Loss es activado, la pérdida no debe exceder ese porcentaje del capital total. Para calcular el tamaño 
de posición correcto, se debe dividir el monto de riesgo máximo (1-2% del capital) por la distancia al Stop Loss en pips, 
y luego multiplicar por el valor del pip para el par de divisas operado.''', body_style))

story.append(Paragraph('''Es particularmente importante mantener la consistencia en el tamaño de posición. Muchos traders 
cometen el error de aumentar el tamaño después de una racha ganadora (euforia) o después de una racha perdedora (intentando 
recuperar pérdidas). Ambos comportamientos son perjudiciales y pueden llevar a pérdidas significativas. Se recomienda 
utilizar un tamaño de posición fijo basado en el porcentaje de riesgo hasta que el capital de la cuenta haya crecido o 
disminuido significativamente, momento en el cual se puede recalcular el tamaño apropiado.''', body_style))

story.append(Spacer(1, 12))
story.append(Paragraph('<b>12.2 Horarios Óptimos de Operación</b>', h2_style))

story.append(Paragraph('''Los mejores horarios para operar esta estrategia coinciden con las sesiones de mayor liquidez 
y volatilidad del mercado Forex. El período más favorable es durante el cruce de las sesiones de Londres y Nueva York, 
aproximadamente entre las 13:00 y 17:00 UTC. Durante este horario, los spreads son más ajustados, la liquidez es máxima, 
y los movimientos direccionales son más probables y sostenibles.''', body_style))

story.append(Paragraph('''Se debe evitar operar durante los primeros 15-30 minutos después de la apertura de una sesión 
importante (Londres, Nueva York), ya que el mercado a menudo experimenta movimientos erráticos mientras establece su 
dirección. También se debe evitar operar durante las noticias económicas de alto impacto (NFP, decisiones de tasas de 
interés, discursos de presidentes de bancos centrales), ya que la volatilidad extrema puede invalidar los análisis 
técnicos y generar slippage significativo en las ejecuciones.''', body_style))

story.append(Spacer(1, 12))
story.append(Paragraph('<b>12.3 Manejo Psicológico</b>', h2_style))

story.append(Paragraph('''El aspecto psicológico del trading es frecuentemente subestimado pero es determinante para el 
éxito a largo plazo. Es fundamental mantener la disciplina en la ejecución de la estrategia sin desviarse por emociones 
momentáneas. Esto significa no tomar operaciones que no cumplan todos los criterios establecidos, no mover el Stop Loss 
en contra de la posición con la esperanza de que el mercado revierta, y no cerrar prematuramente operaciones ganadoras 
por miedo a perder las ganancias acumuladas.''', body_style))

story.append(Paragraph('''Se recomienda llevar un diario de trading donde se registre cada operación con sus condiciones 
de entrada, salida, y las emociones experimentadas durante el proceso. Este registro permite identificar patrones de 
comportamiento perjudiciales y trabajar en su corrección. También es útil revisar periódicamente las operaciones pasadas 
para identificar qué aspectos de la estrategia funcionan bien y cuáles necesitan ajuste.''', body_style))

story.append(Spacer(1, 12))
story.append(Paragraph('<b>12.4 Adaptación a Diferentes Pares de Divisas</b>', h2_style))

story.append(Paragraph('''Aunque la estrategia está diseñada para los pares mayores (EUR/USD, GBP/USD, USD/JPY, etc.), 
puede adaptarse a otros pares con ajustes apropiados. Los pares con mayor volatilidad requieren Stops Loss más amplios 
y espacios mínimos mayores hasta los máximos y mínimos del día. Los pares con spreads más amplios (como algunos cruces 
exóticos) pueden no ser adecuados para esta estrategia en temporalidades de 15 minutos, ya que el costo del spread puede 
representar un porcentaje significativo del movimiento capturado.''', body_style))

story.append(Paragraph('''Se recomienda probar la estrategia en demo durante al menos 100 operaciones en cada par antes 
de operar con dinero real. Esto permite familiarizarse con las características específicas de cada par y ajustar los 
parámetros según sea necesario. También es importante considerar las correlaciones entre pares para evitar operar múltiples 
pares que se mueven en la misma dirección simultáneamente, lo que aumentaría el riesgo de la cartera de manera desproporcionada.''', body_style))

story.append(Spacer(1, 12))
story.append(Paragraph('<b>12.5 Backtesting y Optimización</b>', h2_style))

story.append(Paragraph('''Antes de implementar la estrategia con dinero real, es esencial realizar un backtesting 
exhaustivo sobre datos históricos. El backtesting permite evaluar el rendimiento de la estrategia en diferentes 
condiciones de mercado y estimar métricas clave como el ratio de ganancia, el factor de beneficio, el drawdown máximo, 
y la curva de equidad resultante. Se recomienda backtesting sobre al menos 2-3 años de datos para capturar diferentes 
ciclos de mercado.''', body_style))

story.append(Paragraph('''Sin embargo, es importante tener en cuenta las limitaciones del backtesting. Los resultados 
pasados no garantizan resultados futuros, y el backtesting puede estar sujeto a sesgos como el sesgo de supervivencia 
(solo considerar pares que existen actualmente), el sesgo de look-ahead (utilizar información que no estaba disponible 
en el momento de la operación), y el sesgo de overfitting (optimizar excesivamente los parámetros para que funcionen 
perfectamente en los datos históricos pero fallen en datos nuevos). Para mitigar estos sesgos, se recomienda realizar 
walk-forward optimization y pruebas out-of-sample.''', body_style))

story.append(PageBreak())

# ==================== 13. EJEMPLOS PRÁCTICOS DETALLADOS ====================
story.append(Paragraph('<b>13. EJEMPLOS PRÁCTICOS DETALLADOS</b>', h1_style))
story.append(create_hr())

story.append(Paragraph('''Para ilustrar la aplicación práctica de la estrategia, a continuación se presentan dos ejemplos 
detallados: uno de una operación larga exitosa y otro de una operación corta. Estos ejemplos muestran el proceso completo 
de análisis y ejecución paso a paso.''', body_style))

story.append(Spacer(1, 12))
story.append(Paragraph('<b>13.1 Ejemplo de Operación Larga (EUR/USD)</b>', h2_style))

story.append(Paragraph('''<b>Contexto del Mercado:</b> Son las 14:30 UTC del martes, durante la sesión de Londres. El par 
EUR/USD muestra las siguientes condiciones en las diferentes temporalidades de análisis.''', body_style))

story.append(Paragraph('''<b>Paso 1 - Análisis de Tendencia en 4 Horas:</b> El precio actual es 1.0850, y la EMA 200 en 
4 horas se encuentra en 1.0820. Por lo tanto, el precio está 30 pips por encima de la EMA 200, lo que cumple el primer 
criterio para una tendencia alcista. Las últimas 5 velas Heikin-Ashi en 4 horas muestran 4 velas verdes y 1 vela roja, 
indicando predominancia alcista. La estructura del mercado muestra máximos ascendentes (1.0830, 1.0845, 1.0860) y mínimos 
ascendentes (1.0810, 1.0825, 1.0840), confirmando la tendencia alcista. Conclusión: Tendencia ALCISTA confirmada.''', body_style))

story.append(Paragraph('''<b>Paso 2 - Señal en 15 Minutos:</b> A las 14:30, la vela Heikin-Ashi de 15 minutos cierra 
con cambio de color de rojo a verde. La vela anterior (14:15) era roja, y la vela actual (14:30) es verde. Esta señal 
indica un posible cambio de momentum hacia el lado comprador, alineado con la tendencia alcista de 4 horas. El precio 
de cierre de esta vela es 1.0852.''', body_style))

story.append(Paragraph('''<b>Paso 3 - Verificación de Espacio:</b> El máximo del día actual es 1.0895, establecido durante 
la sesión asiática. La distancia desde el precio actual (1.0852) hasta el máximo del día es de 43 pips, lo que supera 
ampliamente el mínimo recomendado de 20-30 pips. Conclusión: Espacio suficiente para la operación.''', body_style))

story.append(Paragraph('''<b>Paso 4 - Verificación de RSI:</b> El RSI de 14 periodos en 15 minutos se encuentra en 52, 
dentro de la zona neutral preferida (40-60). Esto indica que el mercado no está sobrecomprado y hay espacio para un 
movimiento alcista adicional. Conclusión: RSI favorable para entrada larga.''', body_style))

story.append(Paragraph('''<b>Paso 5 - Verificación de EMAs:</b> La EMA 20 en 15 minutos está en 1.0848, y el precio actual 
(1.0852) está por encima de ella. La EMA 20 está por encima de la EMA 50 (1.0840), confirmando la tendencia alcista de 
medio plazo. Conclusión: EMAs confirman la entrada larga.''', body_style))

story.append(Paragraph('''<b>Paso 6 - Confirmación en 5 Minutos:</b> Se esperan las tres velas de 5 minutos posteriores 
a la señal de 15 minutos. La primera vela (14:30-14:35) es verde, abre en 1.0852 y cierra en 1.0855. La segunda vela 
(14:35-14:40) es verde, abre en 1.0855 (igual al cierre anterior) y cierra en 1.0858. La tercera vela (14:40-14:45) es 
verde, abre en 1.0858 (igual al cierre anterior) y cierra en 1.0862. Las tres velas son verdes, del mismo color que la 
señal, y mantienen continuidad en sus aperturas y cierres. Conclusión: Confirmación exitosa.''', body_style))

story.append(Paragraph('''<b>Paso 7 - Ejecución:</b> Se abre operación larga en 1.0862 al cierre de la tercera vela de 5 
minutos (14:45). El Stop Loss se coloca en 1.0840 (mínimo de las últimas 3 velas de 15m menos 5 pips buffer), distancia 
de 22 pips. Los Take Profit se establecen en: TP1 en 1.0895 (máximo del día) para 50% de la posición, TP2 en 1.0920 
(resistencia previa) para 30%, y TP3 en 1.0950 para el 20% restante.''', body_style))

story.append(Spacer(1, 12))
story.append(Paragraph('<b>13.2 Ejemplo de Operación Corta (GBP/USD)</b>', h2_style))

story.append(Paragraph('''<b>Contexto del Mercado:</b> Son las 15:00 UTC del miércoles, durante la sesión de Nueva York. 
El par GBP/USD muestra condiciones para una posible entrada corta.''', body_style))

story.append(Paragraph('''<b>Paso 1 - Análisis de Tendencia en 4 Horas:</b> El precio actual es 1.2650, y la EMA 200 en 
4 horas se encuentra en 1.2680. El precio está 30 pips por debajo de la EMA 200, lo que cumple el criterio para tendencia 
bajista. Las últimas 5 velas Heikin-Ashi muestran 4 velas rojas y 1 verde, indicando predominancia bajista. La estructura 
muestra máximos descendentes y mínimos descendentes. Conclusión: Tendencia BAJISTA confirmada.''', body_style))

story.append(Paragraph('''<b>Paso 2 - Señal en 15 Minutos:</b> A las 15:00, la vela Heikin-Ashi de 15 minutos cierra 
con cambio de color de verde a rojo. Esta señal indica un posible cambio de momentum hacia el lado vendedor, alineado 
con la tendencia bajista de 4 horas. El precio de cierre es 1.2648.''', body_style))

story.append(Paragraph('''<b>Paso 3 a 5:</b> El mínimo del día es 1.2610 (espacio de 38 pips), el RSI está en 55 (zona 
neutral), y el precio está por debajo de la EMA 20 (1.2655). Todas las condiciones son favorables para una entrada corta.''', body_style))

story.append(Paragraph('''<b>Paso 6 - Confirmación en 5 Minutos:</b> Las tres velas posteriores de 5 minutos son todas 
rojas con continuidad en aperturas y cierres: 15:00-15:05 cierra en 1.2645, 15:05-15:10 cierra en 1.2642, y 15:10-15:15 
cierra en 1.2638. Confirmación exitosa.''', body_style))

story.append(Paragraph('''<b>Paso 7 - Ejecución:</b> Se abre operación corta en 1.2638. Stop Loss en 1.2660 (máximo de 
últimas 3 velas más 5 pips), distancia de 22 pips. Take Profits en TP1: 1.2610 (mínimo del día), TP2: 1.2580 (soporte 
previo), TP3: 1.2550.''', body_style))

story.append(PageBreak())

# ==================== 14. ANEXO: CHECKLIST DE OPERACIÓN ====================
story.append(Paragraph('<b>14. ANEXO: CHECKLIST DE OPERACIÓN</b>', h1_style))
story.append(create_hr())

story.append(Paragraph('''Este checklist resume todos los criterios que deben verificarse antes de abrir cualquier operación. 
Se recomienda imprimirlo y tenerlo a mano durante las sesiones de trading para asegurar que ningún paso sea omitido.''', body_style))

story.append(Spacer(1, 15))
story.append(Paragraph('<b>CHECKLIST PARA OPERACIONES LARGAS</b>', h2_style))

check_long_data = [
    [Paragraph('<b>#</b>', table_header_style), Paragraph('<b>Criterio</b>', table_header_style), Paragraph('<b>Verificación</b>', table_header_style)],
    [Paragraph('1', table_cell_style), Paragraph('Precio > EMA 200 en 4 horas', table_cell_left_style), Paragraph('[ ]', table_cell_style)],
    [Paragraph('2', table_cell_style), Paragraph('Velas HA en 4H predominantemente verdes', table_cell_left_style), Paragraph('[ ]', table_cell_style)],
    [Paragraph('3', table_cell_style), Paragraph('Cambio de color HA en 15m: rojo a verde', table_cell_left_style), Paragraph('[ ]', table_cell_style)],
    [Paragraph('4', table_cell_style), Paragraph('Espacio mínimo 20-30 pips hasta máximo del día', table_cell_left_style), Paragraph('[ ]', table_cell_style)],
    [Paragraph('5', table_cell_style), Paragraph('RSI < 70 (ideal 40-60)', table_cell_left_style), Paragraph('[ ]', table_cell_style)],
    [Paragraph('6', table_cell_style), Paragraph('Precio > EMA 20 en 15m', table_cell_left_style), Paragraph('[ ]', table_cell_style)],
    [Paragraph('7', table_cell_style), Paragraph('3 velas 5m verdes consecutivas sin gaps', table_cell_left_style), Paragraph('[ ]', table_cell_style)],
    [Paragraph('8', table_cell_style), Paragraph('Stop Loss calculado correctamente', table_cell_left_style), Paragraph('[ ]', table_cell_style)],
    [Paragraph('9', table_cell_style), Paragraph('Take Profits establecidos', table_cell_left_style), Paragraph('[ ]', table_cell_style)],
    [Paragraph('10', table_cell_style), Paragraph('Tamaño de posición según gestión de riesgo', table_cell_left_style), Paragraph('[ ]', table_cell_style)],
]

check_long_table = Table(check_long_data, colWidths=[30, 280, 80])
check_long_table.setStyle(TableStyle([
    ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#2f855a')),
    ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
    ('BACKGROUND', (0, 1), (-1, -1), TABLE_ROW_EVEN),
    ('BOX', (0, 0), (-1, -1), 1, colors.HexColor('#2f855a')),
    ('INNERGRID', (0, 0), (-1, -1), 0.5, colors.HexColor('#e2e8f0')),
    ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
    ('TOPPADDING', (0, 0), (-1, -1), 6),
    ('BOTTOMPADDING', (0, 0), (-1, -1), 6),
]))
story.append(check_long_table)

story.append(Spacer(1, 20))
story.append(Paragraph('<b>CHECKLIST PARA OPERACIONES CORTAS</b>', h2_style))

check_short_data = [
    [Paragraph('<b>#</b>', table_header_style), Paragraph('<b>Criterio</b>', table_header_style), Paragraph('<b>Verificación</b>', table_header_style)],
    [Paragraph('1', table_cell_style), Paragraph('Precio < EMA 200 en 4 horas', table_cell_left_style), Paragraph('[ ]', table_cell_style)],
    [Paragraph('2', table_cell_style), Paragraph('Velas HA en 4H predominantemente rojas', table_cell_left_style), Paragraph('[ ]', table_cell_style)],
    [Paragraph('3', table_cell_style), Paragraph('Cambio de color HA en 15m: verde a rojo', table_cell_left_style), Paragraph('[ ]', table_cell_style)],
    [Paragraph('4', table_cell_style), Paragraph('Espacio mínimo 20-30 pips hasta mínimo del día', table_cell_left_style), Paragraph('[ ]', table_cell_style)],
    [Paragraph('5', table_cell_style), Paragraph('RSI > 30 (ideal 40-60)', table_cell_left_style), Paragraph('[ ]', table_cell_style)],
    [Paragraph('6', table_cell_style), Paragraph('Precio < EMA 20 en 15m', table_cell_left_style), Paragraph('[ ]', table_cell_style)],
    [Paragraph('7', table_cell_style), Paragraph('3 velas 5m rojas consecutivas sin gaps', table_cell_left_style), Paragraph('[ ]', table_cell_style)],
    [Paragraph('8', table_cell_style), Paragraph('Stop Loss calculado correctamente', table_cell_left_style), Paragraph('[ ]', table_cell_style)],
    [Paragraph('9', table_cell_style), Paragraph('Take Profits establecidos', table_cell_left_style), Paragraph('[ ]', table_cell_style)],
    [Paragraph('10', table_cell_style), Paragraph('Tamaño de posición según gestión de riesgo', table_cell_left_style), Paragraph('[ ]', table_cell_style)],
]

check_short_table = Table(check_short_data, colWidths=[30, 280, 80])
check_short_table.setStyle(TableStyle([
    ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#c53030')),
    ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
    ('BACKGROUND', (0, 1), (-1, -1), TABLE_ROW_EVEN),
    ('BOX', (0, 0), (-1, -1), 1, colors.HexColor('#c53030')),
    ('INNERGRID', (0, 0), (-1, -1), 0.5, colors.HexColor('#e2e8f0')),
    ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
    ('TOPPADDING', (0, 0), (-1, -1), 6),
    ('BOTTOMPADDING', (0, 0), (-1, -1), 6),
]))
story.append(check_short_table)

story.append(Spacer(1, 30))

# Nota final
story.append(Paragraph('''<b>Nota Final:</b> Esta estrategia ha sido diseñada con un enfoque conservador que prioriza 
la preservación del capital sobre la frecuencia de operaciones. No todas las señales de cambio de color resultarán 
en operaciones, ya que el sistema de filtrado múltiple está diseñado para seleccionar solo las oportunidades de 
mayor calidad. La paciencia y la disciplina en la aplicación de todas las reglas son fundamentales para el éxito 
a largo plazo de esta estrategia.''', body_style))

# Construir PDF
doc.build(story)
print(f"PDF generado exitosamente en: {output_path}")
