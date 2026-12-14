# NCrisis international emergency NLP evidence workbench

**Informe final | Evidencia: 2026-10-15 02:09 UTC**

## 01. Resumen ejecutivo y alcance

NCrisis international emergency NLP evidence workbench

Informe final de implementación local. NCrisis organiza reportes de emergencia, extrae evidencia verificable y permite revisar vínculos entre incidentes sin borrar procedencia ni sumar daños incompatibles. La prioridad es la trazabilidad, no una apariencia de certeza.

### Resultado entregado

Aplicación web local con ocho vistas, importación CSV/JSONL, SQLite, extracción léxica bilingüe, clasificación opcional con Ollama/Jev, revisión humana, exportación y evaluación reproducible. Verificación independiente final: 65 pruebas backend/API y 4 recorridos de navegador aprobados.

![Figura 1. Conteos observados en la evidencia final; no son porcentajes de cobertura.](assets/verification-chart.png)

Figura 1. Conteos observados en la evidencia final; no son porcentajes de cobertura.

| Objetivo | Resultado y frontera |
| --- | --- |
| Preservar evidencia | Texto, versión, origen, SHA-256 y offsets conservados. |
| Relacionar observaciones | Puntaje léxico acotado y decisión humana; no causalidad automática. |
| Integrar proveedores | Ollama real verificado; Jev implementado, sin clave ni inferencia real. |
| Medir resultados | Diagnóstico sintético separado de la muestra real importada. |

Corte de evidencia: 2026-10-15 02:09 UTC. El alcance es monousuario y local. No se declara instalación limpia reproducida, exactitud de corpus, calibración científica, despliegue público ni aprobación nativa RDD; esta última sigue pendiente del proceso correspondiente.


<!-- pagebreak -->

## 02. Arquitectura y flujo real

FastAPI sirve API y recursos estáticos desde un único origen. Los módulos separan dominio, ingestión, persistencia, clasificación, trabajos y evaluación. No hay React, base remota, embeddings ni cola distribuida.

![Figura 2. Módulos implementados y conexiones funcionales. Las líneas representan intercambio de datos, no una arquitectura distribuida.](assets/architecture.png)

Figura 2. Módulos implementados y conexiones funcionales. Las líneas representan intercambio de datos, no una arquitectura distribuida.

| Componente | Comportamiento implementado |
| --- | --- |
| ingestion.py | Valida tipos y límites; mapea fuentes; spool antes de insertar. |
| nlp.py / providers.py | Candidatos léxicos y decisiones de proveedores sobre IDs fijos. |
| store.py | SQLite WAL, claves de fuente, relaciones y decisiones versionadas. |
| jobs.py | Dos ejecutores; cuatro trabajos activos/en espera; contadores persistidos. |
| api.py / static/ | API validada, interfaz de evidencia y seguridad del origen local. |
| evaluation.py | Gold explícito, métricas reproducibles y distinción sintética. |

Flujo: fuente → validación completa → inserción atómica → análisis → menciones/claims → candidatos acotados → revisión → agrupación/exportación. Un reinicio marca trabajos incompletos como interrupted; no los presenta como una cola durable que se reanuda sola.


<!-- pagebreak -->

## 03. Datos: fuente real y esquema canónico

La muestra real procede de HumSet, configuración 1.0.0, split train: se recuperaron 10 filas (índices 0-9) el 14-10-2026 a las 23:58:23 UTC. La API informó 117 435 filas en ese split; no se recorrió ni validó el conjunto completo. No existe prueba de integración de un millón de registros.

| Capa | Campos y significado |
| --- | --- |
| HumSet: cadenas | entry_id, lead_id, project_id, excerpt, document, lang, project_title, created_at. |
| HumSet: entero / listas | n_tokens; sectors, pillars_1d, pillars_2d, subpillars_1d, subpillars_2d. |
| Canónico NCrisis | text, source_namespace, source_id, version, language, metadata; published_at / ingested_at / event_time separados. |
| Opcionales genéricos | country, lat y lon suministrados por la fuente; no geocodificación automática. |

Mapeo: excerpt → text; entry_id → source_id; lang → language. Las categorías originales quedan en metadata. created_at NO se convierte en tiempo del evento; document permanece como URL de procedencia y nunca se descarga automáticamente.

![Figura 3. Recorte de la ficha oficial de HumSet [R1], HTTP 200, 15-10-2026, 02:07 UTC. Contexto documental, no evidencia de evaluación científica.](assets/report-source-humset.png)

Figura 3. Recorte de la ficha oficial de HumSet [R1], HTTP 200, 15-10-2026, 02:07 UTC. Contexto documental, no evidencia de evaluación científica.

Prueba real de aplicación: 10 insertadas, 0 duplicadas, etiquetas preservadas y 10 tiempos de evento desconocidos. Idiomas observados: en, es, fr. El francés produjo posteriormente unsupported_language bajo baseline. La licencia requiere revisión antes de redistribuir; el texto crudo no está versionado en el repositorio.

Límites de ingeniería: UTF-8/BOM, 32 MiB por carga, 100 000 filas, 30 000 caracteres por reporte. Errores de tipo/línea o cambio de una versión existente rechazan toda la importación. Estos límites no son un benchmark de escala.


<!-- pagebreak -->

## 04. Extracción y vinculación: algoritmo implementado

La extracción usa expresiones regulares en inglés/español, no un modelo NER general. Segmenta por punto, interrogación, exclamación o salto de línea. Por cada disparador crea una mención con offsets de oración y offsets del disparador; varias clases en una oración se marcan ambiguas.

| Evidencia | Regla real / limitación |
| --- | --- |
| Tipo de evento | Inundación, incendio, sismo, tormenta, deslizamiento y sequía; vocabulario restringido. |
| Lugar | Patrones in / near / en / cerca de + nombres capitalizados; evidencia literal, sin coordenadas inferidas. |
| Tiempo | ISO, today/yesterday/hoy/ayer como expresiones textuales. No se inventa una fecha absoluta. |
| Cantidad / unidad | Número junto a homes, people, families, viviendas, heridos, etc. Conserva unidad; no convierte familias en personas. |
| Necesidades | Patrones need / require / necesita / requiere + agua, alimentos, refugio o medicinas. |

### Puntaje de candidato, no similitud semántica aprendida

```text
S = 0.20 + 0.30 * texto + 0.30 * lugar + 0.20 * tiempo
```

texto es SequenceMatcher.ratio sobre evidencia en minúsculas; lugar vale 1 cuando coinciden nombres observados; tiempo vale 1 solo si ambos event_time conocidos son iguales. Tipos distintos producen different con 0; lugares conocidos incompatibles producen different con 0.2 × texto.

same_candidate requiere S ≥ 0.86, ausencia de conflicto temporal y ausencia de ambigüedad. El resto abstiene como uncertain. Aunque se recomiende coincidencia, el ledger conserva la relación como incierta hasta revisión humana; nunca fusiona automáticamente por este puntaje.

Bloqueo: como máximo los 100 últimos candidatos del mismo tipo y de otros documentos. Esto limita el trabajo por nueva mención, pero puede omitir coincidencias antiguas. No hay embeddings ni evidencia de causalidad. Los claims compartidos por una oración multievento no tienen atribución causal resuelta.

### Lenguas y desconocidos

baseline admite idiomas declarados en/es y variantes regionales. Un fr declarado falla explícitamente y queda retryable; unknown no activa detección automática. Cero coincidencias léxicas con lengua desconocida no equivale a irrelevancia demostrada. Los campos no establecidos permanecen desconocidos.


<!-- pagebreak -->

## 05. Proveedores: capacidad, contrato y evidencia

| Proveedor | Rol real | Evidencia / estado |
| --- | --- | --- |
| Baseline | Léxico + offsets; sin servicio externo | Determinista, inglés/español. |
| Ollama | Clasifica IDs de candidatos léxicos; no genera nuevos spans | qwen3:4b-instruct-2507-q4_K_M; dos textos reales del flujo aprobados. |
| TypeSafe Jev | SystemOne / noul sobre candidatos fijos | Sin clave; ninguna llamada pagada o resultado vivo. |

Jev usa POST https://api.typesafe.ai/v1/systemone con state, model y questions. Cada respuesta exige el ID exacto, type=noul y probabilidad numérica finita [0,1], excluyendo booleanos. Política configurable: aceptar ≥0.9, rechazar ≤0.1; valores intermedios abstienen atómicamente sobre el documento y preservan probabilidades/umbrales en trazas. No se afirma calibración.

![Figura 4. Modelo exacto en el sitio oficial [R2], HTTP 200, 15-10-2026, 02:07 UTC. Recorte de identificación y detalles.](assets/report-source-ollama.png)

Figura 4. Modelo exacto en el sitio oficial [R2], HTTP 200, 15-10-2026, 02:07 UTC. Recorte de identificación y detalles.

![Figura 5. Primitivas oficiales TypeSafe [R3], HTTP 200, 15-10-2026, 02:07 UTC. Documentación del contrato, no una ejecución de Jev.](assets/report-source-jev.png)

Figura 5. Primitivas oficiales TypeSafe [R3], HTTP 200, 15-10-2026, 02:07 UTC. Documentación del contrato, no una ejecución de Jev.

Evidencia histórica de aplicación, 15-10-2026 01:43-01:44 UTC: dos documentos inglés/español terminaron success, sin fallback; trazas de 19.45 s y 8.31 s. Son dos latencias observadas, no un benchmark. Una prueba directa separada de generación libre confundió 12 familias con 12 personas; ese resultado no acredita exactitud y no describe el extractor implementado.


<!-- pagebreak -->

## 06. Persistencia, revisión y consolidación

SQLite conserva documentos/versiones, menciones, claims, incidentes, relaciones, revisiones, trazas, trabajos y evaluaciones. La identidad es namespace + source_id + version, nunca el índice de una fila. SHA-256 conserva la identidad del texto; orígenes independientes no se eliminan por compartir contenido.

La validación precede a una inserción atómica. Cada análisis guarda menciones y claims en una transacción. Una revisión exige rationale y versión actual: same reasigna grupos, new conserva separación, reject retira la mención de la evidencia activa sin borrar fuente/historial. Un intento obsoleto devuelve HTTP 409.

![Figura 6. Recorte de revisión humana en /#review, 15-10-2026, 02:09 UTC. Observaciones de la demostración sintética; la puntuación no es una probabilidad calibrada.](assets/report-review.png)

Figura 6. Recorte de revisión humana en /#review, 15-10-2026, 02:09 UTC. Observaciones de la demostración sintética; la puntuación no es una probabilidad calibrada.

![Figura 7. Recorte del conflicto conservado en /#incidents, 15-10-2026, 02:09 UTC. 12 y 15 homes permanecen separados como conflicto o posible actualización; no se suman.](assets/report-conflict.png)

Figura 7. Recorte del conflicto conservado en /#incidents, 15-10-2026, 02:09 UTC. 12 y 15 homes permanecen separados como conflicto o posible actualización; no se suman.

La prueba independiente registró una revisión HTTP 200, repetición obsoleta 409 y un grupo de inundación con las cantidades 12/15 preservadas. La paginación cuenta solo grupos con menciones activas; el rechazo elimina candidatos activos, no su procedencia en exportación.

WAL y conexiones independientes favorecen lecturas concurrentes. Una importación grande puede mantener un bloqueo de escritura durante su transacción; no se promete concurrencia multiusuario ni durabilidad distribuida.


<!-- pagebreak -->

## 07. Interfaz operativa: ingreso y proveedores

Ocho vistas funcionales: Overview, Ingest, Documents, Incidents, Human review, Evaluation, Providers y Dataset audit. La navegación, filtros, paginación, panel de fuente, exportación y trabajos tienen estados vacíos/cargando/error. No hay mapa con precisión geográfica inventada.

![Figura 8. Recorte del formulario /#ingest, 15-10-2026, 02:09 UTC. Fuente e identificador están separados; ayuda accesible mediante aria-describedby.](assets/report-ingest.png)

Figura 8. Recorte del formulario /#ingest, 15-10-2026, 02:09 UTC. Fuente e identificador están separados; ayuda accesible mediante aria-describedby.

![Figura 9. Recorte del inventario /#providers, 15-10-2026, 02:09 UTC. Baseline y Ollama disponibles; Jev unconfigured. La vista no solicita ni expone una clave.](assets/report-providers.png)

Figura 9. Recorte del inventario /#providers, 15-10-2026, 02:09 UTC. Baseline y Ollama disponibles; Jev unconfigured. La vista no solicita ni expone una clave.

Los estados son observados, no persistentes para siempre: la captura corresponde al corte de verificación. No se hace una consulta facturada para comprobar Jev. Un proveedor ausente falla de forma visible; no cambia silenciosamente a baseline.


<!-- pagebreak -->

## 08. Evidencia legible y procedencia

![Figura 10. Recorte de contadores de /#overview, escritorio 1280, 15-10-2026, 02:09 UTC. El workspace mezcla demostración sintética, muestra real y pruebas operativas; sus conteos NO son un corpus de evaluación.](assets/report-overview.png)

Figura 10. Recorte de contadores de /#overview, escritorio 1280, 15-10-2026, 02:09 UTC. El workspace mezcla demostración sintética, muestra real y pruebas operativas; sus conteos NO son un corpus de evaluación.

![Figura 11. Detalle de fuente y traza Ollama en /#incidents, 15-10-2026, 02:09 UTC. Texto operativo de prueba en español; no constituye una etiqueta gold.](assets/report-evidence.png)

Figura 11. Detalle de fuente y traza Ollama en /#incidents, 15-10-2026, 02:09 UTC. Texto operativo de prueba en español; no constituye una etiqueta gold.

El detalle conserva texto literal, resaltado por offsets, claims, intentos del proveedor y metadatos. El ejemplo muestra un event_time desconocido, la fuente de prueba y la traza del modelo exacto. Los offsets apuntan a la evidencia, no a una paráfrasis generada.

Los originales completos permanecen en reports/assets/. Los recortes no convierten fuentes reales, fixtures ni reportes operativos de prueba en gold independiente.


<!-- pagebreak -->

## 09. Adaptación móvil y estados de interacción

![Figura 12. Recorte de /#overview, móvil 375, 15-10-2026, 02:09 UTC. Contenido del tramo inicial con contadores y distribución de evidencia. El original completo conserva la navegación y el resto del workspace.](assets/report-mobile.png)

Figura 12. Recorte de /#overview, móvil 375, 15-10-2026, 02:09 UTC. Contenido del tramo inicial con contadores y distribución de evidencia. El original completo conserva la navegación y el resto del workspace.

En móvil se omiten las etiquetas SVG duplicadas que resultaban demasiado pequeñas; la tabla categoría/conteo mantiene la información accesible. La navegación principal desplaza horizontalmente de forma intencional, sin desbordar el documento.

La prueba visual final inspeccionó ocho capturas de aplicación y tres fuentes oficiales: sin errores de consola/página ni overflow a 1280 y 375. Los recorridos también ejercitaron 768. El formulario conserva nombres accesibles exactos y asocia la ayuda mediante aria-describedby.


<!-- pagebreak -->

## 10. Evaluación: diagnóstico, no exactitud de corpus

synthetic-bilingual-v1 contiene 8 textos inventados en inglés/español. Los spans vienen del propio extractor: diagnóstico optimista alineado, no anotación independiente. Gold importado y demostración se distinguen.

![Figura 13. Resultados medidos del baseline sintético: F1=1.0 no valida NER general ni comparación LLM/Jev.](assets/synthetic-diagnostics.png)

Figura 13. Resultados medidos del baseline sintético: F1=1.0 no valida NER general ni comparación LLM/Jev.

| Métrica | Resultado observado | Interpretación |
| --- | --- | --- |
| Relevancia / span / pares F1 | 1.0 / 1.0 / 1.0 | Solo fixture sintético alineado. |
| Cobertura de pares | 13/15 = 86.7% | Abstención explícita sobre 2 pares. |
| Falsas recomendaciones de fusión | 0 en 15 pares | No garantiza seguridad de fusión real. |

Relevancia: booleanos anotados. Span: inicio/fin/tipo exactos. Pares: registros con incident gold, primera mención. Denominadores vacíos → null. La fusión operativa requiere revisión humana.

![Figura 14. Recorte del resultado /#evaluation, 15-10-2026, 02:09 UTC. La etiqueta synthetic y las métricas reproducibles se muestran sin atribuirlas a HumSet.](assets/report-evaluation.png)

Figura 14. Recorte del resultado /#evaluation, 15-10-2026, 02:09 UTC. La etiqueta synthetic y las métricas reproducibles se muestran sin atribuirlas a HumSet.

No se calculó precisión sobre las 10 filas reales, ni comparación numérica baseline/Ollama/Jev. Tampoco se validó el umbral probabilístico de Jev ni el puntaje léxico sobre incidentes reales independientes.


<!-- pagebreak -->

## 11. Verificación y reproducción local

| Comprobación | Resultado final | Alcance |
| --- | --- | --- |
| python3 -m pytest -q | 65 passed in 2.25s | Dominio, importación, SQLite, proveedores falsos, ASGI y HTTP real temporal. |
| sh scripts/check-source.sh | PASS | Compilación, sintaxis JS y espacios; no normaliza fuentes. |
| Playwright, DB limpia | 4 passed in 3.6s | Flujo integral, HTML hostil, etiquetas, responsive y paginación. |
| Capturas aplicación / fuentes | 8 + 3; PASS | Cero errores/overflow; fuentes oficiales HTTP 200. |
| Jev vivo | N/A | Clave ausente; ninguna llamada pagada. |
| Revisión arquitectónica independiente | PASS con límites | Seguridad local/procedencia verificadas; no equivale a aprobación RDD nativa. |

Correcciones corroboradas: noul interpretado como probabilidad (no bool), selección determinista del par 12/15, etiquetas accesibles sin ayuda en el nombre, has_next para página exacta, texto SVG móvil y rechazo explícito de idioma no soportado. Las regresiones están incluidas; no se omitieron pruebas para obtener PASS.

### Entorno observado y comandos

Python 3.11.7; Node 24.14.1; Playwright 1.62.1; Chromium 151.0.7922.34. uv sync falló por DNS incluso con escalamiento autorizado: no hay uv.lock ni instalación limpia demostrada. El entorno Python existente con FastAPI/Pydantic 2/Uvicorn ejecutó las pruebas reales.

```text
PYTHONPATH=src python3 -m ncrisis serve --port 8000
python3 -m pytest -q
sh scripts/check-source.sh
PYTHONPATH=src python3 -m ncrisis evaluate
sh scripts/build-report.sh
```

Dependencias declaradas: FastAPI, Pydantic 2 y Uvicorn; pytest para desarrollo. El navegador usa Node Playwright externo, no el paquete Python. La previsualización observada fue http://127.0.0.1:8076; su vida depende de la sesión y no garantiza despliegue. El README documenta instalación, herramienta Node y reproducción del informe.

### Límite de confianza

Bind loopback, Host local, Origin exacto y token por proceso para mutaciones; CSP, destinos fijos de proveedor y DOM literal. Las claves quedan en entorno del servidor. Esto no es autenticación multiusuario ni protege de un proceso local hostil. No exponer a LAN/Internet.


<!-- pagebreak -->

## 12. Trazabilidad, límites y próximos pasos

Fuente principal de resultados: reports/evidence/verification.json, schema 2, corte 2026-10-15 02:09 UTC. Las trazas de HumSet/Ollama previas se conservan como históricas y no se presentan como repetidas en la última ronda. El manifiesto incluye SHA-256, ruta, viewport, fecha e inspección de cada captura.

| Capturas originales utilizadas | Contexto / captura UTC |
| --- | --- |
| app-overview-desktop / app-overview-mobile-375 | Overview; 02:09:10, 15-10-2026. |
| app-import-desktop / app-providers-desktop | Ingreso / configuración; mismo corte. |
| app-review-desktop / app-incident-conflict-desktop | Demo sintética y revisión; mismo corte. |
| app-evaluation-desktop | Diagnóstico sintético; mismo corte. |
| app-evidence-detail-desktop | Fuente Ollama real en/es; misma captura final. |
| source-humset / source-ollama-qwen3 / source-jev-primitives | Sitios oficiales; 02:07:20 / 25 / 29. |

El panel original app-evidence-detail-desktop.png y su recorte report-evidence.png documentan texto y traza Ollama en ambos formatos. Las figuras seleccionadas priorizan legibilidad en papel. No se modifica ninguna captura original.

### Lo que sigue pendiente

Jev requiere clave y autorización explícita para una prueba real; la instalación limpia requiere acceso al registro; la validez científica requiere corpus con gold independiente, revisión de licencia, particiones sin fuga, calibración/abstención y estudio de errores por idioma. Ampliar NER, embeddings y bloqueo geotemporal sería trabajo futuro, no capacidad ya entregada.

### Referencias primarias

[R1] HumSet: https://huggingface.co/datasets/nlp-thedeep/humset ; API de filas: https://datasets-server.huggingface.co/rows . Muestra 10, config 1.0.0/train; SHA-256 de respuesta: 7314f524f95f7baca3d4b6a44081a39f3e2ca9bed7bcfbd3c108a7c5346778c1.

[R2] Ollama, modelo exacto: https://ollama.com/library/qwen3%3A4b-instruct-2507-q4_K_M .

[R3] TypeSafe: https://docs.typesafe.ai/primitives ; https://docs.typesafe.ai/api ; https://docs.typesafe.ai/models . NoulAnswer oficial: https://github.com/typesafe-ai/typesafe-sdk-python/blob/main/src/typesafe_sdk/_schemas/models.py .

[R4] Código local verificable: src/ncrisis/nlp.py, providers.py, store.py, evaluation.py; pruebas en tests/ y tests/browser/. Fechas/estados de esta edición se fijan por el ledger; no se ejecuta inferencia al construir el PDF.
