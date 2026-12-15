# NCrisis 2.0: extracción de información y vinculación de reportes de emergencia en el Perú

**Procesamiento de Lenguaje Natural** · Ing. Ubaldo Allca Mamani · Rendo Alfonte Tarqui · Diciembre de 2026
Informe final · [Versión completa con figuras](NCrisis-Final-Report.pdf) · [Evaluación del COEN-INDECI](evidence/indeci-evaluation.json)

## 1. Resumen

**¿Qué ocurrió, dónde y qué reporte anterior describe la misma emergencia?** NCrisis 2.0 aborda estas preguntas con los reportes complementarios del Centro de Operaciones de Emergencia Nacional (COEN) del Instituto Nacional de Defensa Civil (INDECI) del Perú. El estudio utiliza 240 reportes en español: los 120 más recientes para desarrollar las reglas y los 120 anteriores para probarlas. Las referencias proceden de los propios documentos, no de anotadores independientes.

| Resultado | Valor |
| --- | --- |
| Tipo esperado en la prueba, sin leer el título | **116 de 116** reportes evaluables; en 23 también apareció otro tipo. Es cobertura, no precisión. |
| Nombres de lugares recuperados | Distrito: 91,6 %; provincia: 93,8 %; departamento: solo 23,5 %. |
| Antecedente del mismo incidente en primer lugar, con título | **22 de 23** consultas según las citas del COEN. |
| Recomendaciones fuertes con hora de ocurrencia y umbral de 0,86 | **5 de 31** discreparon de las citas. No se pudo certificar un umbral para el Perú. |

Ordenar antecedentes ayuda a decidir qué leer primero. Ninguna recomendación fusiona reportes automáticamente. El umbral de 0,46 se verificó solo para sismos de USGS y GDACS con hora de origen (7 recomendaciones erróneas de 878); la evaluación de Jev en redes sociales mide relevancia, no extracción ni vinculación de reportes peruanos.

## 2. Problema, objetivos y alcance

Sumar un balance del COEN y su actualización puede duplicar el impacto. A la inversa, dos distritos de una misma provincia pueden sufrir emergencias distintas a la misma hora. El objetivo es extraer información verificable de reportes del Perú en español y ayudar a identificar antecedentes sin sustituir el juicio de quien revisa los documentos. La aplicación local admite inglés y español para un solo usuario; no despacha recursos, verifica desinformación, geocodifica ni infiere causalidad.

## 3. Arquitectura

Flujo: fuentes y reportes propios → registro SQLite (documentos, versiones, metadatos de fuente) → extracción léxica (menciones, afirmaciones, offsets) → vinculación (reglas de fuente, puntaje, abstención) → revisión humana. El asistente consulta las menciones analizadas. FastAPI, SQLite y una interfaz web estática en un único origen local.

El conector `indeci` de `sources.py` consulta la API pública de medios de WordPress del portal del INDECI y lee los PDF del mismo sitio con `pypdf`. Separa el relato de los campos administrativos antes de almacenarlos. `evaluation.py` permite contrastar las menciones y los vínculos propuestos con referencias documentales del COEN.

## 4. Datos: fuentes públicas y reportes propios

| Vía | Contenido | Estado |
| --- | --- | --- |
| COEN-INDECI | Hasta 30 reportes complementarios recientes en español por solicitud, sin clave | Activa |
| USGS | Sismos M4.5+ de 7 días (GeoJSON), sin clave | Activa |
| GDACS | Alertas actuales de sismo, ciclón, inundación, volcán, sequía e incendio forestal, sin clave | Activa |
| ReliefWeb | Últimos 25 reportes en texto completo; exige un appname aprobado desde el 1/11/2025 | Compatible, no activa |
| Reportes propios | Texto pegado o CSV/JSONL (hasta 32 MiB y 100 000 filas) | Activa |

**Texto y procedencia.** Del PDF se conservan el título, la descripción de los hechos y la información contextual en español. Se excluyen tablas, nombres del personal y elementos de página. El número, la secuencia («Reporte N.º k»), las citas, la hora de ocurrencia y la ubicación administrativa son metadatos de la fuente, no predicciones. Lo mismo ocurre con el país y las coordenadas cuando se suministran.

La base comienza vacía. Cada descarga se limita a sitios HTTPS fijos, 8 MiB y 20 s, sin redirecciones. Si falla el listado, no se importa nada; un PDF ilegible se cuenta como rechazado, sin repararlo. Cada registro conserva su URL. Repetir la descarga no duplica documentos; las actualizaciones generan versiones.

**Capturas del 14 de diciembre de 2026.** La demostración es anterior a la incorporación del COEN-INDECI. Se importaron 104 registros de USGS y 100 de GDACS, sin rechazos, más 2 reportes ficticios escritos por el autor (`walkthrough`). Estos 206 documentos no forman parte de la evaluación peruana.

## 5. Núcleo de PLN

- **Extracción.** Léxico bilingüe con patrones explícitos (no NER general): seis tipos de evento, lugares tras *in/near/en/cerca de* y en frases como *36 km WNW of Ollagüe, Chile* (lugar y región por separado), cantidades con unidad, necesidades y expresiones temporales, con offsets semiabiertos. La división en oraciones respeta los decimales.
- **Adaptación al español del Perú.** Los patrones reconocen nombres tras términos administrativos, como en *distrito de Totos*, *distrito y provincia de Piura* o *los sectores de Coapata y Barrerías*. El léxico agrupa los huaicos con los deslizamientos y las lluvias intensas con las tormentas. Una descripción puede activar más de un tipo.
- **Ejemplos observados.** `Green M 4.5 Earthquake in Chile at: 13 Dec 2026 00:32:25.` (GDACS real): earthquake `[0,57)`, lugar `Chile` `[26,31)`. `M 4.5 - 36 km WNW of Ollagüe, Chile (earthquake)` (USGS real): earthquake `[0,48)`, lugares `Ollagüe` `[21,28)` y `Chile` `[30,35)` (antes no se extraía ninguno).
- **Vinculación.** `S = 0,20 + 0,30·S_texto + 0,30·I_lugar + 0,20·I_tiempo`. Se ignoran mayúsculas y acentos en los lugares y se toleran 60 segundos de diferencia entre horas. Lugares distintos van a revisión sin la bonificación por lugar. Sin conflicto temporal ni ambigüedad, la recomendación es fuerte a partir de 0,86 para el COEN-INDECI y los reportes propios. Solo para USGS y GDACS con hora de origen se aplica 0,46 (sección 9). El puntaje no es una probabilidad. La aplicación compara hasta 100 candidatos recientes del mismo tipo.
- **Consolidación.** Cifras distintas del mismo evento, lugar, día y unidad (12 y 15 viviendas) se conservan y **no se suman**. La decisión humana exige justificación y versión.

## 6. Evaluación de reportes del COEN-INDECI

**Supervisión distante.** Los propios documentos proporcionan las etiquetas. De 240 reportes ordenados por número, los 120 más recientes (17321–17589) sirvieron para desarrollar los patrones y los 120 anteriores (13001–17320) se reservaron para la prueba.

### 6.1. Extracción: ¿aparece el dato esperado entre las menciones?

El extractor recibió **solo la descripción y el contexto, sin el título**. La referencia de tipo proviene de una tabla fija de peligros del título (`INDECI_HAZARDS`). El distrito y el departamento se leen del título; la provincia, de la tabla de ubicación o, en su defecto, de la de daños si identifica una sola provincia. Cuando falta una etiqueta, el reporte no entra en el denominador de ese campo.

| Campo en prueba | Antes | Con patrones en español | Cobertura |
| --- | ---: | ---: | ---: |
| Tipo esperado | 47/116 | 116/116 | 100 % |
| Distrito | 0/119 | 109/119 | 91,6 % |
| Provincia | 0/113 | 106/113 | 93,8 % |
| Departamento | 0/119 | 28/119 | **23,5 %** |

Cuatro reportes quedaron fuera de las seis categorías de evento. En 23 de los 116 evaluables apareció además otro tipo, por ejemplo lluvia e inundación. La medición no penaliza tipos ni lugares adicionales: mide recuperación de etiquetas por reporte, **no precisión ni F1**. La brecha del departamento refleja que la narración rara vez lo nombra, aunque figure en el título.

### 6.2. Vinculación: ordenar antecedentes y recomendar pares

Las citas de la sección «Fuentes» conectan reportes de un mismo incidente, incluso por cadenas de citas. Estas conexiones sirven como referencia, no como entrada al puntaje. Se comparó cada reporte con todos los de número menor de su mitad, tomando el mejor par de menciones compatibles. Aquí el texto **sí incluye el título**, además de la descripción y el contexto.

De los 7 140 pares de prueba, 42 estaban conectados. En las 23 consultas con algún antecedente conectado, Hits@1 mide cuántas veces uno de ellos aparece primero y MRR promedia el inverso de su primera posición. En cambio, el umbral de 0,86 se aplica a cada par elegible, no solo al primer resultado.

| Entrada de prueba | Hits@1 | MRR | Pares fuertes | Discrepancias |
| --- | ---: | ---: | ---: | ---: |
| Texto | 0,957 | 0,957 | 0 | — |
| Texto y hora de ocurrencia | 0,957 | 0,957 | 31 | 5 |

**Interpretación.** El primer puesto coincidió en 22 de 23 consultas con ambas entradas. La hora aportada por el COEN permitió recomendar 26 de los 42 pares positivos. Cuatro discrepancias corresponden a Sapillica: un reporte cita otro de Chongoyape, posiblemente por un error de copia. La quinta une dos distritos de Pasco que comparten provincia y hora. Para determinar el origen de cada discrepancia es necesario revisar los reportes.

**Sin umbral certificado.** Con solo 18 pares positivos en desarrollo, ningún umbral cumplió la cota superior unilateral de Clopper-Pearson del 95 % para un error máximo del 5 %. No hubo umbral elegido que verificar en prueba. El valor 0,86 sigue siendo una regla de revisión, no una autorización para fusionar.

Evidencia: [reports/evidence/indeci-evaluation.json](evidence/indeci-evaluation.json). La evaluación se reprodujo con los 240 reportes guardados, sin volver a consultar el portal del COEN.

### 6.3. Contraste histórico: revisión de sismos de USGS y GDACS

Dos reportes distintos del COEN pueden actualizar el balance de la misma emergencia. En cambio, dentro de un catálogo de sismos como USGS, los identificadores distinguen eventos. Aplicar la regla del catálogo al COEN descartaría precisamente los antecedentes buscados.

Problema medido: 104 sismos de USGS produjeron 5 350 pares inciertos (texto corto y formulaico). Tres reglas de descarte, evaluadas como prefiltro en SQL, usan metadatos de fuente: (1) IDs distintos de USGS o de GDACS son eventos distintos; (2) coordenadas a más de 300 km; (3) horas de origen USGS/GDACS a más de 1 h. Con USGS y GDACS quedaron **30 pares**, todos enlazan un registro de USGS con uno de GDACS (el mismo sismo). Las reglas solo descartan; nunca fusionan. Control: extracción idéntica en 40 textos de prueba antes y después.

## 7. Asistente con citas

Busca entre las 500 menciones activas y analizadas más recientes y devuelve hasta 6 frases distintas con cita; filtra por tipo, lugar literal, fecha, unidad y necesidades. Motor: MiniLM multilingüe local o palabras clave. Borrador opcional de Qwen2.5-0.5B-Instruct a partir del primer extracto (hasta 400 caracteres), descartado si no conserva números, lugares y tipo de evento. Con cifras en conflicto declara el conflicto y no genera borrador. Los seguimientos envían solo identificadores de citas previas. En la captura del 14/12/2026 (sismo en Chile, 4 citas reales) el borrador se activó y fue retenido por no poder verificarse.

## 8. Interfaz y seguridad local

Las capturas del 14/12/2026 muestran la guía de primer uso, *Sources* con resultados por fuente, *Datasets* calculado desde la base, el mapa de hasta 250 registros con coordenadas de fuente, la revisión humana y el detalle con «Open original». Solo loopback, validación de Host/Origin, token de sesión por proceso y CSP sin scripts en línea. Protege un entorno de usuario único; no es autenticación multiusuario ni hay anonimización automática.

## 9. Evaluaciones internacionales y verificación del sistema

**Verificación del sistema.** El 15/12/2026 se aprobaron 208 pruebas locales de backend y API, con los cambios de la interfaz y el asistente presentes en el entorno de trabajo. Incluyen el COEN-INDECI y el origen de las etiquetas. Los 14 recorridos de navegador aprobados corresponden al registro histórico y no se repitieron para este informe.

**Vinculación con supervisión distante** (`python -m ncrisis evaluate-linking`). Coordenadas y hora de origen etiquetan qué pares USGS/GDACS son el mismo sismo (≤ 50 km y ≤ 120 s: 24 de 2 544 pares; positivos a 0 km y < 1 s, negativo más cercano a 21 km o 241 s). Las predicciones salen del texto, solo o con la hora de la fuente.

| Métrica | Antes | Después |
| --- | --- | --- |
| Documentos con lugar extraído | 24 / 130 | 108 / 130 |
| Hits@1, texto | 0,333 | 0,708 |
| Hits@1, texto + hora | 0,333 | **0,958** |
| MRR, texto + hora | 0,435 | 0,962 |
| Positivos descartados antes de revisión | 0 | 0 |
| Recall con el umbral 0,86 | 0 | 0 |

La medición expuso tres defectos: el patrón no reconocía los títulos de USGS; la hora se comparaba como texto (`00:32:25.551+00:00` frente a `00:32:25` era conflicto); y con más lugares, 4 pares verdaderos de distinta granularidad (`Alaska`/`United States`) se habrían descartado, por lo que un conflicto de lugar ahora va a revisión. El mejor F1 del barrido, 0,769 (umbral 0,65), es en la muestra, no de validación. Las etiquetas vienen de metadatos que el texto reproduce en parte: mide si el texto recupera la identidad de la fuente, no la vinculación general. Sobre la base real, la extracción solo cambió lugares y la cola siguió en 30 pares.

**Umbral de vinculación calibrado** (`python scripts/link-calibration.py`). Historial público de sismos M4.5+ (FDSN de USGS y búsqueda de GDACS, sin clave) en dos períodos disjuntos; mismas etiquetas de metadatos; criterio fijado antes de mirar la prueba: más recomendaciones verdaderas con cota superior unilateral de Clopper-Pearson al 95 % ≤ 5 %.

| Umbral 0,46 | Calibración (jul.–sep.) | Prueba (oct.–nov.) |
| --- | --- | --- |
| Registros USGS + GDACS | 2 227 + 1 591 | 1 468 + 1 119 |
| Pares tras las reglas de la fuente (positivos) | 2 731 (1 536) | 2 461 (1 093) |
| Recomendaciones fuertes (erróneas) | 1 304 (14) | 878 (7) |
| Recall | 0,84 | 0,80 |
| Cota superior del error (95 %) | 1,7 % | **1,5 %** |
| Recomendaciones con el umbral anterior 0,86 | 0 | 0 |

La grilla inicial (0,50–0,99) dejó el óptimo en su borde y se amplió a todos los valores posibles del puntaje (0,20–1,00) antes de verificar. El umbral se aplica **solo** a pares USGS–GDACS con hora de origen, donde hay etiqueta; los reportes de usuarios siguen con 0,86.

**Relevancia con datos etiquetados por personas** (`python scripts/relevance-calibration.py`). CrisisLexT26 (26 crisis, mayoría de al menos tres anotadores, partición por crisis) y Disasters on Social Media en CrisisBench (relacionado o no con desastres; dev para elegir, test para verificar). Jev (`typesafe-ai/jev-1.14.0`, versión fijada) respondió 5 045 consultas reales por unos USD 0,08.

| Disasters on Social Media, test (1 710) | Antes: 0,9 / 0,1 | Ahora: 0,61 / nunca |
| --- | --- | --- |
| Aceptaciones correctas | 28 de 28 | 78 de 79 |
| Rechazos de tweets relevantes | **114 de 646** | 0 (no rechaza) |
| Tweets decididos | 39,4 % | 4,6 % |
| Cota superior del error al aceptar (95 %) | 10,2 % | 5,9 % |

Ningún umbral de rechazo cumplió el 5 % en ninguno de los dos conjuntos, así que Jev se abstiene en lugar de rechazar. 0,61 se eligió en dev (59 de 59) y en prueba quedó sobre el objetivo: **no certificado**, sin reajustar mirando la prueba. En CrisisLexT26 los umbrales no se sostuvieron (42 de 450 aceptaciones erróneas, 40 de ellas tweets «Not related» sobre *otros* sismos reales): esa etiqueta es propia de cada crisis y el conjunto no sirve para calibrar Jev. Línea base léxica en prueba: precisión 0,884, recall 0,467, F1 0,612 (CrisisLexT26) y 0,763, 0,195, 0,311 (Disasters on Social Media); miden relevancia, no posiciones de entidades.

No se reutiliza el F1 de extracción de la versión anterior: sus etiquetas sintéticas procedían del propio extractor.

## 10. Limitaciones y siguientes pasos

| Limitación | Siguiente paso |
| --- | --- |
| Referencias del COEN | Validar las cadenas de citas y distinguir nombres ausentes de menciones no detectadas |
| Pocos pares positivos en el Perú | Ampliar el conjunto de incidentes antes de calibrar un umbral propio |
| Léxico, no NER general | Evaluar un modelo de NER sobre corpus anotado |
| Texto corto y formulaico en USGS/GDACS | Identidad apoyada en metadatos de fuente |
| ReliefWeb sin appname aprobado | Tramitar el appname |
| Sin anotación independiente de entidades | La relevancia ya se mide con tweets etiquetados; falta un corpus en español con doble anotación de eventos, lugares y cifras |
| Umbral de reportes de usuarios sin calibrar | 0,86 es una política; calibrarlo exige pares de reportes etiquetados |
| Jev decide poco | Decide el 4,6 % de los tweets y su aceptación no alcanzó la cota del 5 % en prueba |
| Ventana de 100 candidatos | Búsqueda sobre todo el corpus |
| Borrador generativo pequeño | Mantener opcional y citado |

**Alcance pendiente de la propuesta.** Faltan la priorización de emergencias (P5), la extracción de relaciones (P8) y la comparación de modelos sobre un mismo corpus. Ordenar antecedentes de un reporte no equivale a priorizar emergencias, y vincular documentos no identifica por sí solo relaciones entre entidades.

## 11. Trabajo previo (Unidad I)

La primera versión integró Jev (Vercel AI Gateway; una llamada real devolvió 0,87, bajo el umbral 0,90, y se conservó como abstención; aquellos umbrales se fijaron a mano y esta versión los midió) y Ollama (`qwen3:4b-instruct-2507-q4_K_M`). Registro: `reports/evidence/verification.json`. Ollama permanece deshabilitado por decisión del usuario; la versión anterior de este informe está en el commit `bd7d7e7`.

## 12. Conclusiones

En los reportes del COEN-INDECI, los patrones en español elevaron de 47 a 116 los casos en que se recuperó el tipo esperado. La mejora no es uniforme: el departamento apareció entre las menciones de solo 28 de 119 reportes con etiqueta. Conviene mostrar la ubicación declarada por el COEN por separado de la que pudo recuperarse del relato.

El orden de los antecedentes ayuda a decidir qué leer primero: acertó en 22 de 23 consultas. Sin embargo, las cinco discrepancias entre 31 recomendaciones fuertes exigen revisar tanto los pares como las citas. El umbral internacional no resuelve esa incertidumbre. La siguiente evaluación requiere más incidentes peruanos y anotación independiente antes de comparar modelos o certificar decisiones.

## Referencias

1. COEN-INDECI. Reportes complementarios de emergencias y desastres del Perú: [portal](https://portal.indeci.gob.pe/) y [catálogo público de medios](https://portal.indeci.gob.pe/wp-json/wp/v2/media).
2. NCrisis. Evaluación de 240 reportes: [resultados archivados](evidence/indeci-evaluation.json), [procedimiento y discrepancias](../README.md) y [procedencia de etiquetas geográficas](../src/ncrisis/sources.py#L200-L222).
3. USGS, GeoJSON summary feeds: <https://earthquake.usgs.gov/earthquakes/feed/>
4. GDACS: <https://www.gdacs.org/>
5. ReliefWeb API: <https://apidoc.reliefweb.int/>
6. paraphrase-multilingual-MiniLM-L12-v2: <https://huggingface.co/sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2>
7. Qwen2.5-0.5B-Instruct: <https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct>
8. Natural Earth: <https://www.naturalearthdata.com/>
9. Olteanu, Vieweg y Castillo, CrisisLexT26 (CSCW 2015): <https://github.com/sajao/CrisisLex>
10. Alam et al., CrisisBench (ICWSM 2021), incluye Disasters on Social Media (CC BY-NC-SA 4.0): <https://huggingface.co/datasets/QCRI/CrisisBench-all-lang>

Evidencia histórica: [conteos y descargas](evidence/v2-evidence.json), [vinculación](evidence/linking-evaluation.json), [calibración USGS–GDACS](evidence/link-calibration.json) y capturas del 14/12/2026 (`reports/assets/v2-*.png`). Los dos reportes `walkthrough` fueron escritos por el autor y no describen eventos reales.
