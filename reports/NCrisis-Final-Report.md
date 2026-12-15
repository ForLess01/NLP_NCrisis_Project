# NCrisis 2.0: informe final

**Procesamiento de Lenguaje Natural** · Ing. Ubaldo Allca Mamani · Rendo Alfonte Tarqui · Diciembre de 2026
Versión completa con figuras: `NCrisis-Final-Report.pdf`. Evidencia: `reports/evidence/v2-evidence.json` y `reports/evidence/linking-evaluation.json`.

## 1. Resumen

NCrisis 2.0 convierte reportes reales de emergencia en observaciones citadas y revisables, sin inventar datos. Obtiene reportes públicos a demanda (USGS y GDACS) o recibe los del usuario (texto pegado, CSV o JSONL), extrae evidencia en inglés y español con posiciones exactas, propone vínculos con abstención explícita y deja la decisión a una persona. Un asistente responde con hasta seis frases citadas.

| Resultado | Valor |
| --- | --- |
| Cola de revisión, solo 104 sismos de USGS, sin reglas de fuente | 5 350 pares inciertos |
| Cola con USGS y GDACS y reglas de fuente (14/12/2026) | 30 pares, todos el mismo sismo en ambas fuentes (más 1 par de los reportes de demostración) |
| Vinculación USGS↔GDACS con etiquetas de metadatos (24 sismos, 15/12/2026) | Hits@1 **0,958** (antes 0,333) |
| Pruebas de backend (`uv run pytest -q`, 15/12/2026) | 146 aprobadas |
| Recorridos de navegador (Playwright, registro de la tarea) | 14 aprobados; no se re-ejecutaron para este informe |
| Exactitud o F1 de extracción sobre datos reales | **No se informa**: no hay anotación independiente |

## 2. Problema, objetivos y alcance

Distintas fuentes repiten información o publican balances que cambian; la similitud textual no prueba que dos mensajes describan la misma ocurrencia. Objetivo: un sistema de PLN que preserve el reporte original, extraiga información observable con evidencia, proponga vínculos con incertidumbre explícita y entregue evidencia citada a una persona que decide. Alcance: aplicación local de un solo usuario; inglés y español; sin despacho de recursos, verificación de desinformación, geocodificación ni causalidad.

## 3. Arquitectura

Flujo: fuentes y reportes propios → registro SQLite (documentos, versiones, metadatos de fuente) → extracción léxica (menciones, afirmaciones, offsets) → vinculación (reglas de fuente, puntaje, abstención) → revisión humana. El asistente consulta las menciones analizadas. FastAPI, SQLite y una interfaz web estática en un único origen local.

## 4. Datos: dos vías reales y ninguna simulada

| Vía | Contenido | Estado |
| --- | --- | --- |
| USGS | Sismos M4.5+ de 7 días (GeoJSON), sin clave | Activa |
| GDACS | Alertas actuales de sismo, ciclón, inundación, volcán, sequía e incendio forestal, sin clave | Activa |
| ReliefWeb | Últimos 25 reportes en texto completo; exige un appname aprobado desde el 1/11/2025 | Compatible, no activa |
| Reportes propios | Texto pegado o CSV/JSONL (hasta 32 MiB y 100 000 filas) | Activa |

No se distribuye ningún dato de demostración y la base inicia vacía; los datos sintéticos existen solo como fixtures de prueba. El texto es literal de la fuente; coordenadas, hora y país de la fuente se guardan como **metadatos de fuente**, no como extracción de PLN. Cada descarga se limita a hosts HTTPS fijos, 8 MiB y 20 s; si falla, no se importa nada y no hay respaldo de datos.

Descargas observadas (14/12/2026, base nueva): USGS 104 y GDACS 100 registros, todos nuevos y ninguno rechazado. Base final: 206 documentos (104 USGS, 100 GDACS y 2 reportes ficticios escritos para la demostración, espacio `walkthrough`).

## 5. Núcleo de PLN

- **Extracción.** Léxico bilingüe con patrones explícitos (no NER general): seis tipos de evento, lugares tras *in/near/en/cerca de* y en frases como *36 km WNW of Ollagüe, Chile* (lugar y región por separado), cantidades con unidad, necesidades y expresiones temporales, con offsets semiabiertos. La división en oraciones respeta los decimales.
- **Ejemplos observados.** `Green M 4.5 Earthquake in Chile at: 13 Dec 2026 00:32:25.` (GDACS real): earthquake `[0,57)`, lugar `Chile` `[26,31)`. `M 4.5 - 36 km WNW of Ollagüe, Chile (earthquake)` (USGS real): earthquake `[0,48)`, lugares `Ollagüe` `[21,28)` y `Chile` `[30,35)` (antes no se extraía ninguno).
- **Vinculación.** `S = 0,20 + 0,30·S_texto + 0,30·I_lugar + 0,20·I_tiempo`; lugares comparados sin mayúsculas ni acentos y horas como instantes (60 s de tolerancia); lugares distintos van a revisión sin el término de lugar, y solo un tipo de evento distinto descarta; ≥ 0,86 sin conflicto es recomendación fuerte; el resto queda *incierto*. No es una probabilidad. Ventana de 100 candidatos recientes del mismo tipo.
- **Consolidación.** Cifras distintas del mismo evento, lugar, día y unidad (12 y 15 viviendas) se conservan y **no se suman**. La decisión humana exige justificación y versión.

## 6. Vinculación consciente de la fuente

Problema medido: 104 sismos de USGS produjeron 5 350 pares inciertos (texto corto y formulaico). Tres reglas de descarte, evaluadas como prefiltro en SQL, usan metadatos de fuente: (1) IDs distintos de USGS o de GDACS son eventos distintos; (2) coordenadas a más de 300 km; (3) horas de origen USGS/GDACS a más de 1 h. Con USGS y GDACS quedaron **30 pares**, todos enlazan un registro de USGS con uno de GDACS (el mismo sismo). Las reglas solo descartan; nunca fusionan. Control: extracción idéntica en 40 textos de prueba antes y después.

## 7. Asistente con citas

Recupera entre las hasta 500 menciones activas y analizadas más recientes y devuelve hasta 6 frases distintas con cita; filtra por tipo, lugar literal, fecha, unidad y necesidades. Motor: MiniLM multilingüe local o palabras clave. Borrador opcional de Qwen2.5-0.5B-Instruct a partir del primer extracto (hasta 400 caracteres), descartado si no conserva números, lugares y tipo de evento. Con cifras en conflicto declara el conflicto y no genera borrador. Los seguimientos envían solo identificadores de citas previas. En la captura de esta entrega (sismo en Chile, 4 citas reales) el borrador se activó y fue retenido por no poder verificarse.

## 8. Interfaz y seguridad local

Guía de primer uso, vista *Sources* con resultado por fuente, *Datasets* calculado desde la base, mapa de hasta 250 registros con coordenadas de fuente, revisión humana y detalle con «Open original». Solo loopback, validación de Host/Origin, token de sesión por proceso y CSP sin scripts en línea. Protege un entorno de usuario único; no es autenticación multiusuario ni hay anonimización automática.

## 9. Evaluación y verificación

146 pruebas de backend aprobadas (4,3 s, 15/12/2026); 14 recorridos de navegador aprobados según el diario de la tarea (no re-ejecutados aquí). **Vinculación con supervisión distante** (`python -m ncrisis evaluate-linking`). Coordenadas y hora de origen etiquetan qué pares USGS/GDACS son el mismo sismo (≤ 50 km y ≤ 120 s: 24 de 2 544 pares; positivos a 0 km y < 1 s, negativo más cercano a 21 km o 241 s). Las predicciones salen del texto, solo o con la hora de la fuente.

| Métrica | Antes | Después |
| --- | --- | --- |
| Documentos con lugar extraído | 24 / 130 | 108 / 130 |
| Hits@1, texto | 0,333 | 0,708 |
| Hits@1, texto + hora | 0,333 | **0,958** |
| MRR, texto + hora | 0,435 | 0,962 |
| Positivos descartados antes de revisión | 0 | 0 |
| Recall con el umbral 0,86 | 0 | 0 |

La medición expuso tres defectos: el patrón no reconocía los títulos de USGS; la hora se comparaba como texto (`00:32:25.551+00:00` frente a `00:32:25` era conflicto); y con más lugares, 4 pares verdaderos de distinta granularidad (`Alaska`/`United States`) se habrían descartado, por lo que un conflicto de lugar ahora va a revisión. El mejor F1 del barrido, 0,769 (umbral 0,65), es en la muestra, no de validación. Las etiquetas vienen de metadatos que el texto reproduce en parte: mide si el texto recupera la identidad de la fuente, no la vinculación general. Sobre la base real, la extracción solo cambió lugares y la cola siguió en 30 pares.

**No se informa exactitud ni F1 de extracción sobre datos reales**: el sistema no incluye datos anotados (los anteriores eran circulares). Las métricas sintéticas de la versión anterior no se reutilizan.

## 10. Limitaciones y siguientes pasos

| Limitación | Siguiente paso |
| --- | --- |
| Léxico, no NER general | Evaluar un modelo de NER sobre corpus anotado |
| Texto corto y formulaico en USGS/GDACS | Identidad apoyada en metadatos de fuente |
| ReliefWeb sin appname aprobado | Tramitar el appname |
| Sin gold independiente | Corpus con doble anotación (la vinculación solo tiene etiquetas de metadatos) |
| Umbral 0,86 inalcanzable entre fuentes (similitud ≈ 0,53 máx.) | Ajustarlo con datos distintos de los de medición |
| Ventana de 100 candidatos | Búsqueda sobre todo el corpus |
| Borrador generativo pequeño | Mantener opcional y citado |

## 11. Trabajo previo (Unidad I)

La primera versión integró Jev (Vercel AI Gateway; una llamada real devolvió 0,87, bajo el umbral 0,90, y se conservó como abstención) y Ollama (`qwen3:4b-instruct-2507-q4_K_M`). Registro: `reports/evidence/verification.json`. Ollama permanece deshabilitado por decisión del usuario; la versión anterior de este informe está en el commit `bd7d7e7`.

## 12. Conclusiones

NCrisis 2.0 trabaja con datos reales, conserva la procedencia y separa lo observado de lo inferido. Su aporte medido es la vinculación consciente de la fuente (5 350 → 30 candidatos genuinos, sin fusión automática) y una evaluación sin anotación manual que expuso y corrigió tres defectos (Hits@1 0,333 → 0,958). Falta evidencia científica de calidad de la extracción: un corpus anotado de forma independiente.

## Referencias

1. USGS, GeoJSON summary feeds: <https://earthquake.usgs.gov/earthquakes/feed/>
2. GDACS: <https://www.gdacs.org/>
3. ReliefWeb API: <https://apidoc.reliefweb.int/>
4. paraphrase-multilingual-MiniLM-L12-v2: <https://huggingface.co/sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2>
5. Qwen2.5-0.5B-Instruct: <https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct>
6. Natural Earth: <https://www.naturalearthdata.com/>

Capturas reales (14/12/2026): `reports/assets/v2-*.png`. Los dos reportes `walkthrough` fueron escritos por el autor y no describen eventos reales.
