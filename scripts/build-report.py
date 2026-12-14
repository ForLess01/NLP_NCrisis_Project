"""Render the Spanish final report from frozen evidence; never execute experiments.

The Markdown and PDF share one content definition. Screenshot crops preserve the
original artifacts and their manifest hashes. All charts use observed evidence.
"""
from pathlib import Path
import hashlib
import html
import json
import os
import re
import xml.etree.ElementTree as ET
from datetime import datetime
from PIL import Image, ImageDraw, ImageFont
from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, Image as PdfImage, PageBreak, KeepTogether

ROOT = Path(__file__).resolve().parents[1]
REPORTS = ROOT / 'reports'
ASSETS = REPORTS / 'assets'
EVIDENCE = json.loads((REPORTS / 'evidence/verification.json').read_text())
if EVIDENCE.get('schema_version') != 2 or EVIDENCE.get('status') != 'pass':
    raise SystemExit('A passing schema-2 evidence ledger is required.')
DATE = EVIDENCE['generated_at']
UTC_LABEL = datetime.fromisoformat(DATE.replace('Z', '+00:00')).strftime('%Y-%m-%d %H:%M UTC')
# Pin PDF metadata to the evidence cutoff for byte-reproducible builds.
os.environ['SOURCE_DATE_EPOCH'] = str(int(datetime.fromisoformat(DATE.replace('Z', '+00:00')).timestamp()))
INK = '#172e3b'
TEAL = '#166856'
PAPER = '#f5f3ec'
MUTED = '#556773'
LINE = '#d9ddd4'
FONT_ROOT = Path('/System/Library/Fonts/Supplemental')
FONT_REGULAR = Path(os.getenv('NCRISIS_REPORT_FONT_REGULAR', str(FONT_ROOT / 'Arial.ttf')))
FONT_BOLD = Path(os.getenv('NCRISIS_REPORT_FONT_BOLD', str(FONT_ROOT / 'Arial Bold.ttf')))
if not FONT_REGULAR.exists() or not FONT_BOLD.exists():
    raise SystemExit('Report requires Arial TTF fonts; configure this script explicitly on non-macOS hosts.')
pdfmetrics.registerFont(TTFont('ReportSans', str(FONT_REGULAR)))
pdfmetrics.registerFont(TTFont('ReportSansBold', str(FONT_BOLD)))
PIL_FONT = ImageFont.truetype(str(FONT_REGULAR), 25)
PIL_BOLD = ImageFont.truetype(str(FONT_BOLD), 29)


def screenshot_crop(filename, name, box):
    source = ROOT / filename
    image = Image.open(source).convert('RGB')
    x0, y0, x1, y1 = box
    if not (0 <= x0 < x1 <= image.width and 0 <= y0 < y1 <= image.height):
        raise ValueError(f'Invalid crop: {name}')
    target = ASSETS / f'report-{name}.png'
    image.crop(box).save(target)
    return 'assets/' + target.name


screens = EVIDENCE['app_screenshots']['screenshots'] + EVIDENCE['official_source_screenshots']
for shot in screens:
    actual = hashlib.sha256((ROOT / shot['file']).read_bytes()).hexdigest()
    if actual != shot['sha256']:
        raise SystemExit('Screenshot hash mismatch: ' + shot['file'])

# Crops show readable regions rather than shrinking multi-screen pages to fit.
crops = {
    'overview': screenshot_crop('reports/assets/app-overview-desktop.png', 'overview', (280, 280, 1220, 435)),
    'ingest': screenshot_crop('reports/assets/app-import-desktop.png', 'ingest', (280, 265, 837, 810)),
    'providers': screenshot_crop('reports/assets/app-providers-desktop.png', 'providers', (280, 260, 850, 830)),
    'review': screenshot_crop('reports/assets/app-review-desktop.png', 'review', (280, 280, 1220, 750)),
    'conflict': screenshot_crop('reports/assets/app-incident-conflict-desktop.png', 'conflict', (280, 1800, 1220, 2235)),
    'evidence': screenshot_crop('reports/assets/app-evidence-detail-desktop.png', 'evidence', (225, 95, 1055, 831)),
    'mobile': screenshot_crop('reports/assets/app-overview-mobile-375.png', 'mobile', (0, 190, 375, 1040)),
    'evaluation': screenshot_crop('reports/assets/app-evaluation-desktop.png', 'evaluation', (270, 760, 1240, 1050)),
    'humset': screenshot_crop('reports/assets/source-humset.png', 'source-humset', (80, 80, 1160, 620)),
    'ollama': screenshot_crop('reports/assets/source-ollama-qwen3.png', 'source-ollama', (300, 135, 1120, 730)),
    'jev': screenshot_crop('reports/assets/source-jev-primitives.png', 'source-jev', (300, 110, 1130, 650)),
}


def draw_chart(filename, title, rows, maximum, note, suffix=''):
    image = Image.new('RGB', (1200, 165+len(rows)*95), PAPER)
    draw = ImageDraw.Draw(image)
    draw.text((40, 25), title, font=PIL_BOLD, fill=INK)
    for index, (name, value) in enumerate(rows):
        y = 95 + index*95
        draw.text((40, y), name, font=PIL_FONT, fill=INK)
        draw.rounded_rectangle((400, y, 1090, y+30), radius=5, fill='#e0e6dc')
        draw.rounded_rectangle((400, y, 400+690*value/maximum, y+30), radius=5, fill=TEAL)
        value_text = f'{round(value, 1):g}{suffix}'
        draw.text((1100, y), value_text, font=PIL_FONT, fill=INK)
    draw.text((40, image.height-48), note, font=ImageFont.truetype(str(FONT_REGULAR), 21), fill=MUTED)
    image.save(ASSETS / filename)


backend_count = int(re.search(r'(\d+) passed', EVIDENCE['final_checks'][0]['result']).group(1))
browser_count = int(re.search(r'(\d+) passed', EVIDENCE['final_checks'][2]['result']).group(1))
metric = EVIDENCE['synthetic_evaluation']
if backend_count != 65 or browser_count != 4 or metric['records'] != 8:
    raise SystemExit('Evidence counts changed; update the report narrative before rebuilding.')
draw_chart('verification-chart.png', 'Comprobaciones funcionales observadas', [('Pruebas backend / API', backend_count), ('Recorridos de navegador', browser_count)], max(backend_count,browser_count), 'Unidades diferentes; el número de pruebas no mide cobertura ni calidad científica.')
draw_chart('synthetic-diagnostics.png', 'Diagnóstico sintético: 8 textos, 15 pares anotados', [('F1 relevancia',100*metric['relevance_f1']),('F1 span exacto',100*metric['exact_span_f1']),('F1 pares',100*metric['pair_f1']),('Cobertura de decisión',100*metric['pair_coverage'])],100,'Fixture alineado con el léxico; no representa precisión sobre un corpus real.','%')

# One shared node geometry produces both the vector and raster architecture figures.
nodes = [
    (35,35,335,115,'Interfaz HTML / CSS / JS','static/ · mismo origen'),
    (465,35,765,115,'FastAPI · api.py','Host / Origin / token / límites'),
    (35,185,335,265,'Ingestión · ingestion.py','validación + spool temporal'),
    (465,185,765,265,'Trabajos · jobs.py','2 ejecutores / 4 puestos'),
    (35,335,335,415,'SQLite · store.py','documentos / menciones / revisiones'),
    (465,335,765,415,'NLP / proveedores','nlp.py + providers.py'),
    (250,490,550,570,'Evaluación / exportación','evaluation.py · gold o sintético'),
]
edges=[(335,75,465,75),(610,115,610,185),(465,225,335,225),(185,265,185,335),(610,265,610,335),(465,375,335,375),(185,415,325,490),(610,415,475,490)]
image=Image.new('RGB',(800,610),PAPER)
draw=ImageDraw.Draw(image)
svg=ET.Element('svg',xmlns='http://www.w3.org/2000/svg',viewBox='0 0 800 610')
ET.SubElement(svg,'rect',x='0',y='0',width='800',height='610',fill=PAPER)
for x1,y1,x2,y2 in edges:
    draw.line((x1,y1,x2,y2),fill=MUTED,width=3)
    ET.SubElement(svg,'line',x1=str(x1),y1=str(y1),x2=str(x2),y2=str(y2),stroke=MUTED,**{'stroke-width':'3'})
for x0,y0,x1,y1,title,detail in nodes:
    draw.rounded_rectangle((x0,y0,x1,y1),radius=9,fill='white',outline=TEAL,width=2)
    draw.text((x0+15,y0+16),title,font=ImageFont.truetype(str(FONT_BOLD),17),fill=INK)
    draw.text((x0+15,y0+45),detail,font=ImageFont.truetype(str(FONT_REGULAR),14),fill=MUTED)
    ET.SubElement(svg,'rect',x=str(x0),y=str(y0),width=str(x1-x0),height=str(y1-y0),rx='9',fill='white',stroke=TEAL,**{'stroke-width':'2'})
    for y,text,size in [(y0+30,title,'17'),(y0+60,detail,'14')]:
        ET.SubElement(svg,'text',x=str(x0+15),y=str(y),fill=INK,**{'font-family':'sans-serif','font-size':size}).text=text
image.save(ASSETS/'architecture.png')
ET.ElementTree(svg).write(ASSETS/'architecture.svg',encoding='utf-8',xml_declaration=True)


def p(text): return ('p',text)
def h(text): return ('h',text)
def table(headers,rows,widths=None): return ('table',headers,rows,widths)
def figure(path,caption,width=490,height=None): return ('figure',path,caption,width,height)
def code(text): return ('code',text)

CAPTURE = '15-10-2026, 02:09 UTC'
SOURCE_CAPTURE = '15-10-2026, 02:07 UTC'
pages = [
('01', 'Resumen ejecutivo y alcance', [
    p('NCrisis international emergency NLP evidence workbench'),
    p('Informe final de implementación local. NCrisis organiza reportes de emergencia, extrae evidencia verificable y permite revisar vínculos entre incidentes sin borrar procedencia ni sumar daños incompatibles. La prioridad es la trazabilidad, no una apariencia de certeza.'),
    h('Resultado entregado'),
    p('Aplicación web local con ocho vistas, importación CSV/JSONL, SQLite, extracción léxica bilingüe, clasificación opcional con Ollama/Jev, revisión humana, exportación y evaluación reproducible. Verificación independiente final: 65 pruebas backend/API y 4 recorridos de navegador aprobados.'),
    figure('assets/verification-chart.png','Figura 1. Conteos observados en la evidencia final; no son porcentajes de cobertura.',490),
    table(['Objetivo','Resultado y frontera'],[
        ['Preservar evidencia','Texto, versión, origen, SHA-256 y offsets conservados.'],
        ['Relacionar observaciones','Puntaje léxico acotado y decisión humana; no causalidad automática.'],
        ['Integrar proveedores','Ollama real verificado; Jev implementado, sin clave ni inferencia real.'],
        ['Medir resultados','Diagnóstico sintético separado de la muestra real importada.'],
    ]),
    p('Corte de evidencia: '+UTC_LABEL+'. El alcance es monousuario y local. No se declara instalación limpia reproducida, exactitud de corpus, calibración científica, despliegue público ni aprobación nativa RDD; esta última sigue pendiente del proceso correspondiente.'),
]),
('02', 'Arquitectura y flujo real', [
    p('FastAPI sirve API y recursos estáticos desde un único origen. Los módulos separan dominio, ingestión, persistencia, clasificación, trabajos y evaluación. No hay React, base remota, embeddings ni cola distribuida.'),
    figure('assets/architecture.png','Figura 2. Módulos implementados y conexiones funcionales. Las líneas representan intercambio de datos, no una arquitectura distribuida.',455),
    table(['Componente','Comportamiento implementado'],[
        ['ingestion.py','Valida tipos y límites; mapea fuentes; spool antes de insertar.'],
        ['nlp.py / providers.py','Candidatos léxicos y decisiones de proveedores sobre IDs fijos.'],
        ['store.py','SQLite WAL, claves de fuente, relaciones y decisiones versionadas.'],
        ['jobs.py','Dos ejecutores; cuatro trabajos activos/en espera; contadores persistidos.'],
        ['api.py / static/','API validada, interfaz de evidencia y seguridad del origen local.'],
        ['evaluation.py','Gold explícito, métricas reproducibles y distinción sintética.'],
    ],[145,345]),
    p('Flujo: fuente → validación completa → inserción atómica → análisis → menciones/claims → candidatos acotados → revisión → agrupación/exportación. Un reinicio marca trabajos incompletos como interrupted; no los presenta como una cola durable que se reanuda sola.'),
]),
('03', 'Datos: fuente real y esquema canónico', [
    p('La muestra real procede de HumSet, configuración 1.0.0, split train: se recuperaron 10 filas (índices 0-9) el 14-10-2026 a las 23:58:23 UTC. La API informó 117 435 filas en ese split; no se recorrió ni validó el conjunto completo. No existe prueba de integración de un millón de registros.'),
    table(['Capa','Campos y significado'],[
        ['HumSet: cadenas','entry_id, lead_id, project_id, excerpt, document, lang, project_title, created_at.'],
        ['HumSet: entero / listas','n_tokens; sectors, pillars_1d, pillars_2d, subpillars_1d, subpillars_2d.'],
        ['Canónico NCrisis','text, source_namespace, source_id, version, language, metadata; published_at / ingested_at / event_time separados.'],
        ['Opcionales genéricos','country, lat y lon suministrados por la fuente; no geocodificación automática.'],
    ],[130,360]),
    p('Mapeo: excerpt → text; entry_id → source_id; lang → language. Las categorías originales quedan en metadata. created_at NO se convierte en tiempo del evento; document permanece como URL de procedencia y nunca se descarga automáticamente.'),
    figure(crops['humset'],'Figura 3. Recorte de la ficha oficial de HumSet [R1], HTTP 200, '+SOURCE_CAPTURE+'. Contexto documental, no evidencia de evaluación científica.',490),
    p('Prueba real de aplicación: 10 insertadas, 0 duplicadas, etiquetas preservadas y 10 tiempos de evento desconocidos. Idiomas observados: en, es, fr. El francés produjo posteriormente unsupported_language bajo baseline. La licencia requiere revisión antes de redistribuir; el texto crudo no está versionado en el repositorio.'),
    p('Límites de ingeniería: UTF-8/BOM, 32 MiB por carga, 100 000 filas, 30 000 caracteres por reporte. Errores de tipo/línea o cambio de una versión existente rechazan toda la importación. Estos límites no son un benchmark de escala.'),
]),
('04', 'Extracción y vinculación: algoritmo implementado', [
    p('La extracción usa expresiones regulares en inglés/español, no un modelo NER general. Segmenta por punto, interrogación, exclamación o salto de línea. Por cada disparador crea una mención con offsets de oración y offsets del disparador; varias clases en una oración se marcan ambiguas.'),
    table(['Evidencia','Regla real / limitación'],[
        ['Tipo de evento','Inundación, incendio, sismo, tormenta, deslizamiento y sequía; vocabulario restringido.'],
        ['Lugar','Patrones in / near / en / cerca de + nombres capitalizados; evidencia literal, sin coordenadas inferidas.'],
        ['Tiempo','ISO, today/yesterday/hoy/ayer como expresiones textuales. No se inventa una fecha absoluta.'],
        ['Cantidad / unidad','Número junto a homes, people, families, viviendas, heridos, etc. Conserva unidad; no convierte familias en personas.'],
        ['Necesidades','Patrones need / require / necesita / requiere + agua, alimentos, refugio o medicinas.'],
    ],[110,380]),
    h('Puntaje de candidato, no similitud semántica aprendida'),
    code('S = 0.20 + 0.30 * texto + 0.30 * lugar + 0.20 * tiempo'),
    p('texto es SequenceMatcher.ratio sobre evidencia en minúsculas; lugar vale 1 cuando coinciden nombres observados; tiempo vale 1 solo si ambos event_time conocidos son iguales. Tipos distintos producen different con 0; lugares conocidos incompatibles producen different con 0.2 × texto.'),
    p('same_candidate requiere S ≥ 0.86, ausencia de conflicto temporal y ausencia de ambigüedad. El resto abstiene como uncertain. Aunque se recomiende coincidencia, el ledger conserva la relación como incierta hasta revisión humana; nunca fusiona automáticamente por este puntaje.'),
    p('Bloqueo: como máximo los 100 últimos candidatos del mismo tipo y de otros documentos. Esto limita el trabajo por nueva mención, pero puede omitir coincidencias antiguas. No hay embeddings ni evidencia de causalidad. Los claims compartidos por una oración multievento no tienen atribución causal resuelta.'),
    h('Lenguas y desconocidos'),
    p('baseline admite idiomas declarados en/es y variantes regionales. Un fr declarado falla explícitamente y queda retryable; unknown no activa detección automática. Cero coincidencias léxicas con lengua desconocida no equivale a irrelevancia demostrada. Los campos no establecidos permanecen desconocidos.'),
]),
('05', 'Proveedores: capacidad, contrato y evidencia', [
    table(['Proveedor','Rol real','Evidencia / estado'],[
        ['Baseline','Léxico + offsets; sin servicio externo','Determinista, inglés/español.'],
        ['Ollama','Clasifica IDs de candidatos léxicos; no genera nuevos spans','qwen3:4b-instruct-2507-q4_K_M; dos textos reales del flujo aprobados.'],
        ['TypeSafe Jev','SystemOne / noul sobre candidatos fijos','Sin clave; ninguna llamada pagada o resultado vivo.'],
    ],[85,235,170]),
    p('Jev usa POST https://api.typesafe.ai/v1/systemone con state, model y questions. Cada respuesta exige el ID exacto, type=noul y probabilidad numérica finita [0,1], excluyendo booleanos. Política configurable: aceptar ≥0.9, rechazar ≤0.1; valores intermedios abstienen atómicamente sobre el documento y preservan probabilidades/umbrales en trazas. No se afirma calibración.'),
    figure(crops['ollama'],'Figura 4. Modelo exacto en el sitio oficial [R2], HTTP 200, '+SOURCE_CAPTURE+'. Recorte de identificación y detalles.',420,170),
    figure(crops['jev'],'Figura 5. Primitivas oficiales TypeSafe [R3], HTTP 200, '+SOURCE_CAPTURE+'. Documentación del contrato, no una ejecución de Jev.',420,165),
    p('Evidencia histórica de aplicación, 15-10-2026 01:43-01:44 UTC: dos documentos inglés/español terminaron success, sin fallback; trazas de 19.45 s y 8.31 s. Son dos latencias observadas, no un benchmark. Una prueba directa separada de generación libre confundió 12 familias con 12 personas; ese resultado no acredita exactitud y no describe el extractor implementado.'),
]),
('06', 'Persistencia, revisión y consolidación', [
    p('SQLite conserva documentos/versiones, menciones, claims, incidentes, relaciones, revisiones, trazas, trabajos y evaluaciones. La identidad es namespace + source_id + version, nunca el índice de una fila. SHA-256 conserva la identidad del texto; orígenes independientes no se eliminan por compartir contenido.'),
    p('La validación precede a una inserción atómica. Cada análisis guarda menciones y claims en una transacción. Una revisión exige rationale y versión actual: same reasigna grupos, new conserva separación, reject retira la mención de la evidencia activa sin borrar fuente/historial. Un intento obsoleto devuelve HTTP 409.'),
    figure(crops['review'],'Figura 6. Recorte de revisión humana en /#review, '+CAPTURE+'. Observaciones de la demostración sintética; la puntuación no es una probabilidad calibrada.',490,170),
    figure(crops['conflict'],'Figura 7. Recorte del conflicto conservado en /#incidents, '+CAPTURE+'. 12 y 15 homes permanecen separados como conflicto o posible actualización; no se suman.',490,150),
    p('La prueba independiente registró una revisión HTTP 200, repetición obsoleta 409 y un grupo de inundación con las cantidades 12/15 preservadas. La paginación cuenta solo grupos con menciones activas; el rechazo elimina candidatos activos, no su procedencia en exportación.'),
    p('WAL y conexiones independientes favorecen lecturas concurrentes. Una importación grande puede mantener un bloqueo de escritura durante su transacción; no se promete concurrencia multiusuario ni durabilidad distribuida.'),
]),
('07', 'Interfaz operativa: ingreso y proveedores', [
    p('Ocho vistas funcionales: Overview, Ingest, Documents, Incidents, Human review, Evaluation, Providers y Dataset audit. La navegación, filtros, paginación, panel de fuente, exportación y trabajos tienen estados vacíos/cargando/error. No hay mapa con precisión geográfica inventada.'),
    figure(crops['ingest'],'Figura 8. Recorte del formulario /#ingest, '+CAPTURE+'. Fuente e identificador están separados; ayuda accesible mediante aria-describedby.',300,245),
    figure(crops['providers'],'Figura 9. Recorte del inventario /#providers, '+CAPTURE+'. Baseline y Ollama disponibles; Jev unconfigured. La vista no solicita ni expone una clave.',300,250),
    p('Los estados son observados, no persistentes para siempre: la captura corresponde al corte de verificación. No se hace una consulta facturada para comprobar Jev. Un proveedor ausente falla de forma visible; no cambia silenciosamente a baseline.'),
]),
('08', 'Evidencia legible y procedencia', [
    figure(crops['overview'],'Figura 10. Recorte de contadores de /#overview, escritorio 1280, '+CAPTURE+'. El workspace mezcla demostración sintética, muestra real y pruebas operativas; sus conteos NO son un corpus de evaluación.',490,85),
    figure(crops['evidence'],'Figura 11. Detalle de fuente y traza Ollama en /#incidents, '+CAPTURE+'. Texto operativo de prueba en español; no constituye una etiqueta gold.',490,445),
    p('El detalle conserva texto literal, resaltado por offsets, claims, intentos del proveedor y metadatos. El ejemplo muestra un event_time desconocido, la fuente de prueba y la traza del modelo exacto. Los offsets apuntan a la evidencia, no a una paráfrasis generada.'),
    p('Los originales completos permanecen en reports/assets/. Los recortes no convierten fuentes reales, fixtures ni reportes operativos de prueba en gold independiente.'),
]),
('09', 'Adaptación móvil y estados de interacción', [
    figure(crops['mobile'],'Figura 12. Recorte de /#overview, móvil 375, '+CAPTURE+'. Contenido del tramo inicial con contadores y distribución de evidencia. El original completo conserva la navegación y el resto del workspace.',225,510),
    p('En móvil se omiten las etiquetas SVG duplicadas que resultaban demasiado pequeñas; la tabla categoría/conteo mantiene la información accesible. La navegación principal desplaza horizontalmente de forma intencional, sin desbordar el documento.'),
    p('La prueba visual final inspeccionó ocho capturas de aplicación y tres fuentes oficiales: sin errores de consola/página ni overflow a 1280 y 375. Los recorridos también ejercitaron 768. El formulario conserva nombres accesibles exactos y asocia la ayuda mediante aria-describedby.'),
]),
('10', 'Evaluación: diagnóstico, no exactitud de corpus', [
    p('synthetic-bilingual-v1 contiene 8 textos inventados en inglés/español. Los spans vienen del propio extractor: diagnóstico optimista alineado, no anotación independiente. Gold importado y demostración se distinguen.'),
    figure('assets/synthetic-diagnostics.png','Figura 13. Resultados medidos del baseline sintético: F1=1.0 no valida NER general ni comparación LLM/Jev.',490),
    table(['Métrica','Resultado observado','Interpretación'],[
        ['Relevancia / span / pares F1','1.0 / 1.0 / 1.0','Solo fixture sintético alineado.'],
        ['Cobertura de pares','13/15 = 86.7%','Abstención explícita sobre 2 pares.'],
        ['Falsas recomendaciones de fusión','0 en 15 pares','No garantiza seguridad de fusión real.'],
    ],[165,125,200]),
    p('Relevancia: booleanos anotados. Span: inicio/fin/tipo exactos. Pares: registros con incident gold, primera mención. Denominadores vacíos → null. La fusión operativa requiere revisión humana.'),
    figure(crops['evaluation'],'Figura 14. Recorte del resultado /#evaluation, '+CAPTURE+'. La etiqueta synthetic y las métricas reproducibles se muestran sin atribuirlas a HumSet.',490,180),
    p('No se calculó precisión sobre las 10 filas reales, ni comparación numérica baseline/Ollama/Jev. Tampoco se validó el umbral probabilístico de Jev ni el puntaje léxico sobre incidentes reales independientes.'),
]),
('11', 'Verificación y reproducción local', [
    table(['Comprobación','Resultado final','Alcance'],[
        ['python3 -m pytest -q','65 passed in 2.25s','Dominio, importación, SQLite, proveedores falsos, ASGI y HTTP real temporal.'],
        ['sh scripts/check-source.sh','PASS','Compilación, sintaxis JS y espacios; no normaliza fuentes.'],
        ['Playwright, DB limpia','4 passed in 3.6s','Flujo integral, HTML hostil, etiquetas, responsive y paginación.'],
        ['Capturas aplicación / fuentes','8 + 3; PASS','Cero errores/overflow; fuentes oficiales HTTP 200.'],
        ['Jev vivo','N/A','Clave ausente; ninguna llamada pagada.'],
        ['Revisión arquitectónica independiente','PASS con límites','Seguridad local/procedencia verificadas; no equivale a aprobación RDD nativa.'],
    ],[155,115,220]),
    p('Correcciones corroboradas: noul interpretado como probabilidad (no bool), selección determinista del par 12/15, etiquetas accesibles sin ayuda en el nombre, has_next para página exacta, texto SVG móvil y rechazo explícito de idioma no soportado. Las regresiones están incluidas; no se omitieron pruebas para obtener PASS.'),
    h('Entorno observado y comandos'),
    p('Python 3.11.7; Node 24.14.1; Playwright 1.62.1; Chromium 151.0.7922.34. uv sync falló por DNS incluso con escalamiento autorizado: no hay uv.lock ni instalación limpia demostrada. El entorno Python existente con FastAPI/Pydantic 2/Uvicorn ejecutó las pruebas reales.'),
    code('PYTHONPATH=src python3 -m ncrisis serve --port 8000\npython3 -m pytest -q\nsh scripts/check-source.sh\nPYTHONPATH=src python3 -m ncrisis evaluate\nsh scripts/build-report.sh'),
    p('Dependencias declaradas: FastAPI, Pydantic 2 y Uvicorn; pytest para desarrollo. El navegador usa Node Playwright externo, no el paquete Python. La previsualización observada fue http://127.0.0.1:8076; su vida depende de la sesión y no garantiza despliegue. El README documenta instalación, herramienta Node y reproducción del informe.'),
    h('Límite de confianza'),
    p('Bind loopback, Host local, Origin exacto y token por proceso para mutaciones; CSP, destinos fijos de proveedor y DOM literal. Las claves quedan en entorno del servidor. Esto no es autenticación multiusuario ni protege de un proceso local hostil. No exponer a LAN/Internet.'),
]),
('12', 'Trazabilidad, límites y próximos pasos', [
    p('Fuente principal de resultados: reports/evidence/verification.json, schema 2, corte '+UTC_LABEL+'. Las trazas de HumSet/Ollama previas se conservan como históricas y no se presentan como repetidas en la última ronda. El manifiesto incluye SHA-256, ruta, viewport, fecha e inspección de cada captura.'),
    table(['Capturas originales utilizadas','Contexto / captura UTC'],[
        ['app-overview-desktop / app-overview-mobile-375','Overview; 02:09:10, 15-10-2026.'],
        ['app-import-desktop / app-providers-desktop','Ingreso / configuración; mismo corte.'],
        ['app-review-desktop / app-incident-conflict-desktop','Demo sintética y revisión; mismo corte.'],
        ['app-evaluation-desktop','Diagnóstico sintético; mismo corte.'],
        ['app-evidence-detail-desktop','Fuente Ollama real en/es; misma captura final.'],
        ['source-humset / source-ollama-qwen3 / source-jev-primitives','Sitios oficiales; 02:07:20 / 25 / 29.'],
    ],[310,180]),
    p('El panel original app-evidence-detail-desktop.png y su recorte report-evidence.png documentan texto y traza Ollama en ambos formatos. Las figuras seleccionadas priorizan legibilidad en papel. No se modifica ninguna captura original.'),
    h('Lo que sigue pendiente'),
    p('Jev requiere clave y autorización explícita para una prueba real; la instalación limpia requiere acceso al registro; la validez científica requiere corpus con gold independiente, revisión de licencia, particiones sin fuga, calibración/abstención y estudio de errores por idioma. Ampliar NER, embeddings y bloqueo geotemporal sería trabajo futuro, no capacidad ya entregada.'),
    h('Referencias primarias'),
    p('[R1] HumSet: https://huggingface.co/datasets/nlp-thedeep/humset ; API de filas: https://datasets-server.huggingface.co/rows . Muestra 10, config 1.0.0/train; SHA-256 de respuesta: 7314f524f95f7baca3d4b6a44081a39f3e2ca9bed7bcfbd3c108a7c5346778c1.'),
    p('[R2] Ollama, modelo exacto: https://ollama.com/library/qwen3%3A4b-instruct-2507-q4_K_M .'),
    p('[R3] TypeSafe: https://docs.typesafe.ai/primitives ; https://docs.typesafe.ai/api ; https://docs.typesafe.ai/models . NoulAnswer oficial: https://github.com/typesafe-ai/typesafe-sdk-python/blob/main/src/typesafe_sdk/_schemas/models.py .'),
    p('[R4] Código local verificable: src/ncrisis/nlp.py, providers.py, store.py, evaluation.py; pruebas en tests/ y tests/browser/. Fechas/estados de esta edición se fijan por el ledger; no se ejecuta inferencia al construir el PDF.'),
]),
]

styles=getSampleStyleSheet()
styles.add(ParagraphStyle(name='ReportBody',fontName='ReportSans',fontSize=9,leading=12.5,textColor=colors.HexColor(INK),spaceAfter=9))
styles.add(ParagraphStyle(name='ReportHeading',fontName='ReportSansBold',fontSize=22,leading=26,textColor=colors.HexColor(INK),spaceAfter=17))
styles.add(ParagraphStyle(name='ReportSection',fontName='ReportSansBold',fontSize=11,leading=15,textColor=colors.HexColor(TEAL),spaceBefore=8,spaceAfter=7))
styles.add(ParagraphStyle(name='ReportCaption',fontName='ReportSans',fontSize=7.5,leading=10,textColor=colors.HexColor(MUTED),spaceAfter=12))
styles.add(ParagraphStyle(name='ReportCell',fontName='ReportSans',fontSize=8,leading=11,textColor=colors.HexColor(INK)))
styles.add(ParagraphStyle(name='ReportCellHead',fontName='ReportSansBold',fontSize=8,leading=11,textColor=colors.white))
styles.add(ParagraphStyle(name='ReportCode',fontName='ReportSans',fontSize=8,leading=12,textColor=colors.HexColor(INK),backColor=colors.HexColor('#e9eee4'),borderPadding=9,spaceBefore=5,spaceAfter=12))


def paragraph(text, style='ReportBody'):
    return Paragraph(html.escape(text).replace('\n','<br/>'),styles[style])


def footer(c,doc):
    c.saveState()
    c.setStrokeColor(colors.HexColor(LINE))
    c.line(45,42,A4[0]-45,42)
    c.setFillColor(colors.HexColor(MUTED))
    c.setFont('ReportSans',7)
    c.drawString(45,28,'NCrisis · Informe final · '+UTC_LABEL)
    c.drawRightString(A4[0]-45,28,str(doc.page))
    c.restoreState()


story=[]
markdown=['# NCrisis international emergency NLP evidence workbench','',f'**Informe final | Evidencia: {UTC_LABEL}**','']
for index,(number,title,content) in enumerate(pages):
    if index:
        story.append(PageBreak())
        markdown.extend(['','<!-- pagebreak -->',''])
    story.append(paragraph(number+' / '+title,'ReportHeading'))
    markdown.extend(['## '+number+'. '+title,''])
    for item in content:
        kind=item[0]
        if kind in ('p','h','code'):
            text=item[1]
            story.append(paragraph(text, {'p':'ReportBody','h':'ReportSection','code':'ReportCode'}[kind]))
            markdown.extend([('### '+text) if kind=='h' else ('```text\n'+text+'\n```') if kind=='code' else text,''])
        elif kind=='table':
            _,headers,rows,widths=item
            widths=widths or [490/len(headers)]*len(headers)
            cells=[[paragraph(value,'ReportCellHead') for value in headers]]+[[paragraph(str(value),'ReportCell') for value in row] for row in rows]
            t=Table(cells,colWidths=widths,repeatRows=1,hAlign='LEFT')
            t.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),colors.HexColor(TEAL)),('BACKGROUND',(0,1),(-1,-1),colors.HexColor('#fafbf6')),('VALIGN',(0,0),(-1,-1),'TOP'),('LEFTPADDING',(0,0),(-1,-1),8),('RIGHTPADDING',(0,0),(-1,-1),8),('TOPPADDING',(0,0),(-1,-1),6),('BOTTOMPADDING',(0,0),(-1,-1),6),('LINEBELOW',(0,1),(-1,-1),.4,colors.HexColor(LINE))]))
            story.extend([t,Spacer(1,12)])
            markdown.extend(['| '+' | '.join(headers)+' |','| '+' | '.join(['---']*len(headers))+' |']+['| '+' | '.join(str(v).replace('|','/') for v in row)+' |' for row in rows]+[''])
        elif kind=='figure':
            _,path,caption,width,maxheight=item
            im=Image.open(REPORTS/path)
            scale=min(width/im.width,(maxheight/im.height) if maxheight else width/im.width)
            pic=PdfImage(str(REPORTS/path),width=im.width*scale,height=im.height*scale)
            pic.hAlign='LEFT'
            story.append(KeepTogether([pic,Spacer(1,6),paragraph(caption,'ReportCaption')]))
            markdown.extend([f'![{caption}]({path})','',caption,''])

(REPORTS/'NCrisis-Final-Report.md').write_text('\n'.join(markdown),encoding='utf8')
output=REPORTS/'NCrisis-Final-Report.pdf'
doc=SimpleDocTemplate(str(output),pagesize=A4,rightMargin=45,leftMargin=45,topMargin=47,bottomMargin=58,title='NCrisis · Informe final de implementación y verificación',author='Proyecto NCrisis',pageCompression=1)
def reproducible_canvas(*args, **kwargs):
    kwargs['invariant'] = True
    return canvas.Canvas(*args, **kwargs)

doc.build(story,onFirstPage=footer,onLaterPages=footer,canvasmaker=reproducible_canvas)
print(json.dumps({'pdf':str(output.relative_to(ROOT)),'markdown':'reports/NCrisis-Final-Report.md','evidence_schema':EVIDENCE['schema_version'],'cutoff':DATE,'app_screenshots':8,'official_screenshots':3,'original_screenshot_hashes_verified':len(screens),'bytes':output.stat().st_size},ensure_ascii=False))
