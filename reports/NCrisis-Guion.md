# Guion de la presentación: NCrisis 2.0

Duración objetivo: entre 8 y 10 minutos. Los tiempos se calculan con el conteo real de palabras de cada texto hablado a 130 palabras por minuto (segundos = palabras / 130 x 60, redondeado). Los títulos coinciden con los de `reports/NCrisis-Presentacion.tex`; las cifras provienen de las diapositivas, del informe y de `reports/evidence/v2-evidence.json`.

| Diapositiva | Título | Palabras | Segundos | Acumulado |
|---:|---|---:|---:|---:|
| 1 | NCrisis 2.0 | 67 | 31 | 0:31 |
| 2 | Dos fuentes, un mismo sismo | 76 | 35 | 1:06 |
| 3 | Datos reales por dos vías; ninguna simulada | 116 | 54 | 2:00 |
| 4 | Una arquitectura centrada en evidencia | 86 | 40 | 2:40 |
| 5 | El núcleo es PLN: extracción con evidencia | 100 | 46 | 3:26 |
| 6 | Vincular sin borrar la incertidumbre | 97 | 45 | 4:11 |
| 7 | Vinculación consciente de la fuente | 108 | 50 | 5:01 |
| 8 | La revisión humana decide | 76 | 35 | 5:36 |
| 9 | Asistente con citas, no solo un chat | 93 | 43 | 6:19 |
| 10 | Interfaz usable y local | 99 | 46 | 7:05 |
| 11 | Qué está demostrado y qué no | 90 | 42 | 7:47 |
| 12 | Límites y siguientes pasos | 89 | 41 | 8:28 |
| 13 | No convertir incertidumbre en hechos | 56 | 26 | 8:54 |
| | **Total** | **1153** | **534** | **8:54** |

## Diapositiva 1: NCrisis 2.0

Duración objetivo: 31 s (67 palabras a 130 ppm).

Hola a todos. Soy Rendo Alfonte Tarqui y presento NCrisis 2.0, el proyecto final de Procesamiento de Lenguaje Natural, con el docente Ingeniero Ubaldo Allca Mamani. NCrisis convierte reportes reales de emergencia en evidencia citada y revisable. Lo importante desde el inicio es esto: el sistema no usa datos inventados. Todo lo que van a ver proviene de fuentes públicas o de reportes que aporta el usuario.

## Diapositiva 2: Dos fuentes, un mismo sismo

Duración objetivo: 35 s (76 palabras a 130 ppm).

Empecemos con un caso concreto. Aquí hay dos textos de la cola de revisión del catorce de diciembre de dos mil veintiséis. GDACS dice: Green M 4.5 Earthquake in Chile. USGS dice: M 4.5, treinta y seis kilómetros al oeste noroeste de Ollagüe, Chile. Son textos distintos, pero describen el mismo sismo. Coincidir en tipo y lugar genera un candidato, pero no prueba identidad. Por eso el sistema propone el vínculo y una persona lo decide.

## Diapositiva 3: Datos reales por dos vías; ninguna simulada

Duración objetivo: 54 s (116 palabras a 130 ppm).

Los datos entran por dos vías reales. La primera son fuentes públicas, consultadas a demanda: USGS, con sismos de magnitud cuatro punto cinco o mayor de los últimos siete días, y GDACS, con alertas de varias amenazas. ReliefWeb también es compatible, pero exige un appname aprobado y todavía no está activa. La segunda vía son los reportes propios: texto pegado, CSV o JSONL. En la demostración descargamos ciento cuatro registros de USGS y cien de GDACS. No hay datos de demostración: los sintéticos existen solo en las pruebas. Las coordenadas y la hora de la fuente se guardan como metadatos de fuente, no como extracción de PLN, y si una descarga falla, no se importa nada.

## Diapositiva 4: Una arquitectura centrada en evidencia

Duración objetivo: 40 s (86 palabras a 130 ppm).

La arquitectura es un flujo único. Las fuentes y los reportes propios llegan a un registro SQLite, que conserva documentos, versiones y metadatos. De ahí pasa a la extracción léxica, que produce menciones con posiciones exactas. La extracción alimenta dos caminos: la vinculación, que termina en la revisión humana con decisión versionada, y el asistente, que consulta hasta quinientas menciones. Todo corre en una aplicación local, con FastAPI, SQLite y una interfaz web en un único origen. Las flechas son flujo de datos, no servicios distribuidos.

## Diapositiva 5: El núcleo es PLN: extracción con evidencia

Duración objetivo: 46 s (100 palabras a 130 ppm).

El núcleo de PLN es una extracción con evidencia. Tomemos el texto real de GDACS. El sistema reconoce el tipo de evento, earthquake, y el lugar, Chile, con su intervalo exacto dentro del texto. No encuentra cantidades ni necesidades, y lo dice. Funciona en inglés y en español, con un léxico y patrones explícitos. Debo ser claro con el límite: es un léxico de seis eventos, no un reconocedor de entidades general. En el texto de USGS, el patrón no extrae el lugar. Es un límite conocido. Además, los decimales no cortan las oraciones, así que M 4.5 permanece íntegro.

## Diapositiva 6: Vincular sin borrar la incertidumbre

Duración objetivo: 45 s (97 palabras a 130 ppm).

Para vincular, primero se acotan los candidatos: mismo tipo de evento y hasta cien menciones recientes. Segundo, se calcula un puntaje de compatibilidad con texto, lugar y tiempo. No es una probabilidad. Tercero, hay abstención explícita: lo ambiguo queda marcado como incierto. Y cuarto, las cifras distintas se conservan y no se suman. Por ejemplo, dos reportes escritos para la demostración: uno dice doce viviendas dañadas en Lima y el otro dice quince. El sistema muestra ambas cifras por separado. Aclaro que esos dos reportes no son eventos reales. Y la decisión humana exige justificación y versión.

## Diapositiva 7: Vinculación consciente de la fuente

Duración objetivo: 50 s (108 palabras a 130 ppm).

Aquí está el resultado medido más importante. Al descargar solo los ciento cuatro sismos de USGS, el sistema generó cinco mil trescientos cincuenta pares inciertos. Era una cola inutilizable, porque el texto de USGS es corto y formulaico. Lo corregimos con tres reglas basadas en metadatos de la fuente: identificadores distintos de USGS o de GDACS son eventos distintos; coordenadas separadas por más de trescientos kilómetros, también; y horas de origen separadas por más de una hora entre USGS y GDACS, también. Con ambas fuentes, la cola quedó en treinta pares, y todos son el mismo sismo publicado en las dos fuentes. Estas reglas solo descartan. Nunca fusionan.

## Diapositiva 8: La revisión humana decide

Duración objetivo: 35 s (76 palabras a 130 ppm).

Esta es una captura real de la revisión. A la izquierda, una alerta de GDACS. A la derecha, el registro de USGS del mismo sismo en Chile. Fíjense en el puntaje: cero punto doscientos noventa y uno. Es bajo porque los textos son distintos, y eso es esperable. La identidad la sugieren el tipo, el lugar y los metadatos, pero la decide una persona. La persona registra mismo incidente o incidentes separados, siempre con su justificación.

## Diapositiva 9: Asistente con citas, no solo un chat

Duración objetivo: 43 s (93 palabras a 130 ppm).

El asistente responde con citas, no solo conversa. Busca entre hasta quinientas menciones recientes y devuelve hasta seis frases citadas. Puede usar MiniLM multilingüe o palabras clave. Opcionalmente redacta un borrador con Qwen dos punto cinco, de quinientos millones de parámetros, pero solo lo conserva si verifica cifras, lugares y tipo de evento. En esta captura, la pregunta sobre un sismo en Chile trae cuatro citas reales, y el borrador se activó, pero fue retenido porque no se pudo verificar contra la fuente. Si hay cifras en conflicto, el asistente no genera borrador.

## Diapositiva 10: Interfaz usable y local

Duración objetivo: 46 s (99 palabras a 130 ppm).

La interfaz está pensada para una persona nueva. Una guía de primer uso lleva desde la base vacía hasta datos reales. Cada fuente muestra su resultado: obtenidos, nuevos y duplicados. El mapa ubica hasta doscientos cincuenta registros con coordenadas de la fuente. Y cada cita abre el documento y el enlace al original. Esta captura es posterior a la demostración: doscientos seis reportes, doscientas cuatro menciones y treinta y uno pendientes de revisión. Dos reportes los escribió el autor; el resto viene de USGS y GDACS. En seguridad, el servicio escucha solo en loopback y exige token de sesión.

## Diapositiva 11: Qué está demostrado y qué no

Duración objetivo: 42 s (90 palabras a 130 ppm).

Ahora, qué está demostrado y qué no. Ciento veinticinco pruebas de backend aprobaron en la ejecución de esta entrega. Catorce recorridos de navegador aprobaron según el registro de la tarea. Está demostrado: la descarga real, la trazabilidad, las reglas de fuente, la revisión y el asistente citado. No está demostrado: la exactitud o el F1 sobre datos reales, porque no hay anotación independiente. La evaluación exige anotaciones que aporte el usuario, y no reutilizamos métricas sintéticas de la versión anterior. La evidencia está en el archivo v2 evidence punto json.

## Diapositiva 12: Límites y siguientes pasos

Duración objetivo: 41 s (89 palabras a 130 ppm).

Los límites son claros. Es un léxico y no un reconocedor general. El texto de USGS y GDACS es corto y formulaico. La ventana de comparación es de cien candidatos. ReliefWeb espera un appname aprobado. Y es un uso local de un solo usuario. Los siguientes pasos son construir un corpus con doble anotación, comparar con un modelo de reconocimiento de entidades y activar ReliefWeb para obtener texto largo. Como trabajo previo, la Unidad I integró los proveedores Jev y Ollama, y Ollama sigue deshabilitado por decisión del usuario.

## Diapositiva 13: No convertir incertidumbre en hechos

Duración objetivo: 26 s (56 palabras a 130 ppm).

Para cerrar: no convertir incertidumbre en hechos. NCrisis 2.0 trabaja con datos reales, evidencia citada y decisión humana. Su aporte medido es la vinculación consciente de la fuente, que redujo una cola inutilizable a treinta candidatos genuinos. Lo que falta, y lo decimos con honestidad, es evidencia científica de calidad. Gracias. Quedo atento a sus preguntas.

## Opción: demostración en vivo de 1 minuto (60 s)

Solo si se dispone de la aplicación en ejecución. Sumada al guion, la presentación dura 594 s (9:54), todavía dentro de los 10 minutos. Se inserta después de la diapositiva 9, sin cambiar el texto de ninguna diapositiva: abrir la vista Assistant, hacer una pregunta sobre un país que aparezca en el mapa o en Datasets en ese momento (la ventana de USGS es de 7 días, así que el sismo de Chile de la captura puede ya no estar; no prometer ese caso), esperar las citas y hacer clic en una cita para abrir el documento y el enlace "Open original". Si hay cualquier demora o falla de red, omitir la demostración y continuar con la diapositiva 10.
