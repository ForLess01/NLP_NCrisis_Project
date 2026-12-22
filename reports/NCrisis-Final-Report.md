# NCrisis 2.0: asistente con citas para la extracción y vinculación de reportes de emergencia en el Perú

Rendo Alfonte Tarqui (228526) · Universidad Nacional del Altiplano · SIS321 · Unidad II, EV4 · Ing. Ubaldo Allca Mamani · Diciembre de 2026

[Cuaderno de diagramas: 13 flujos, de la arquitectura a la respuesta](NCrisis-Diagramas.pdf)

[Informe con figuras y paginación](NCrisis-Final-Report.pdf) · [Presentación](NCrisis-Presentacion.pdf) · [Notas](NCrisis-Notas-Orador.pdf) · [Evaluación peruana](evidence/indeci-evaluation.json) · [Auditoría geográfica](evidence/indeci-departments.json) · [Ensayo de Puno](evidence/assistant-puno.json)

## Resumen

Los reportes sucesivos de una emergencia pueden actualizar un balance sin indicar si la nueva cifra reemplaza a la anterior. Se desarrolló NCrisis 2.0, un asistente que recupera fragmentos citables, conserva las cifras por fuente y propone antecedentes para revisión humana. Se analizaron 240 reportes complementarios del Centro de Operaciones de Emergencia Nacional (COEN) del Instituto Nacional de Defensa Civil (INDECI). Se emplearon 120 para desarrollar las reglas y 120 para evaluarlas. Sin leer el título, el extractor recuperó el tipo esperado en 116 de 116 casos evaluables y el departamento en 28 de 119. Al incluir el título, el primer antecedente coincidió con las citas institucionales en 22 de 23 consultas. Al añadir la hora, 5 de 31 recomendaciones fuertes discreparon de esas citas. En un ensayo sintético, el asistente advirtió que dos cifras diferían cuando ambas tenían fecha, pero no cuando se omitió ese dato. Los resultados respaldan el uso del sistema para elegir qué reporte revisar primero. La identificación del incidente y la consolidación de daños aún requieren contrastar los originales.

*Palabras clave:* procesamiento del lenguaje natural, recuperación de información, emergencias, asistente conversacional, Perú

## Contenido
- [Resumen](#resumen)
- [Glosario de términos y siglas](#glosario-de-términos-y-siglas)
- [Guía de los diagramas de funcionamiento](#guía-de-los-diagramas-de-funcionamiento)
- [NCrisis 2.0: asistente con citas para la extracción y vinculación de reportes de emergencia en el Perú](#ncrisis-20-asistente-con-citas-para-la-extracción-y-vinculación-de-reportes-de-emergencia-en-el-perú-1)
  - [Problema y alcance del proyecto](#problema-y-alcance-del-proyecto)
  - [Objetivos y recursos](#objetivos-y-recursos)
  - [Fundamentos del procesamiento del lenguaje](#fundamentos-del-procesamiento-del-lenguaje)
- [Método](#método)
  - [Diseño del sistema](#diseño-del-sistema)
  - [Del flujo ideal al trabajo con reportes reales](#del-flujo-ideal-al-trabajo-con-reportes-reales)
  - [Implementación modular del modelo de PLN](#implementación-modular-del-modelo-de-pln)
  - [Vinculación de reportes: el caso de Puno](#vinculación-de-reportes-el-caso-de-puno)
  - [Modelos locales y funciones del asistente](#modelos-locales-y-funciones-del-asistente)
  - [Consulta con citas y control de la respuesta](#consulta-con-citas-y-control-de-la-respuesta)
  - [Verificación opcional con Jev](#verificación-opcional-con-jev)
  - [Corpus y procedimiento de evaluación](#corpus-y-procedimiento-de-evaluación)
- [Resultados](#resultados)
  - [Validación con reportes del COEN](#validación-con-reportes-del-coen)
  - [¿Por qué se recuperaron tan pocos departamentos?](#por-qué-se-recuperaron-tan-pocos-departamentos)
  - [Ordenar antecedentes y recomendar pares](#ordenar-antecedentes-y-recomendar-pares)
  - [Validación funcional del asistente](#validación-funcional-del-asistente)
  - [Contraste con los catálogos de sismos](#contraste-con-los-catálogos-de-sismos)
  - [Contraste con mensajes de redes sociales](#contraste-con-mensajes-de-redes-sociales)
- [Discusión](#discusión)
  - [Análisis crítico de los desacuerdos](#análisis-crítico-de-los-desacuerdos)
  - [Aplicación práctica e innovación](#aplicación-práctica-e-innovación)
- [Conclusiones y mejoras prioritarias](#conclusiones-y-mejoras-prioritarias)
  - [Extracción y procedencia](#extracción-y-procedencia)
  - [Identidad y revisión](#identidad-y-revisión)
  - [Consulta conversacional](#consulta-conversacional)
  - [Transferencia entre fuentes](#transferencia-entre-fuentes)
- [Referencias](#referencias)
- [Anexo A. Protocolo para comprobar los resultados](#anexo-a-protocolo-para-comprobar-los-resultados)
- [Anexo B. Recorrido por la aplicación](#anexo-b-recorrido-por-la-aplicación)
- [Anexo C. Correspondencia con la rúbrica del proyecto final](#anexo-c-correspondencia-con-la-rúbrica-del-proyecto-final)

## Glosario de términos y siglas

La Tabla 1 agrupa los términos por tema y explica su uso en el proyecto.

**Tabla 1. Términos y siglas empleados en el informe: instituciones, documentos y fuentes de datos**

| **Término o sigla** | **Significado** | **Uso en NCrisis** |
| --- | --- | --- |
| **UNAP** | Universidad Nacional del Altiplano. | Institución donde se desarrolló el proyecto, en Puno. |
| **SIS321 y EV4** | Código del curso y cuarta evidencia de evaluación. | Identifican la asignatura y el proyecto integrador. |
| **PLN** | Procesamiento del lenguaje natural. | Permite localizar en una oración el peligro, el lugar y los daños. |
| **INDECI** | Instituto Nacional de Defensa Civil del Perú. | Publica los documentos que forman el conjunto peruano de evaluación. |
| **COEN** | Centro de Operaciones de Emergencia Nacional. | Emite reportes sucesivos que permiten seguir una emergencia. |
| **USGS** | United States Geological Survey, servicio geológico estadounidense. | Aporta registros de sismos con hora, magnitud y coordenadas. |
| **GDACS** | Global Disaster Alert and Coordination System, sistema mundial de alerta y coordinación ante desastres. | Sus alertas se contrastan con las del USGS para estudiar si dos fuentes describen el mismo sismo. |
| **ReliefWeb** | Portal de información humanitaria. | El conector no aportó documentos al estudio. |
| **CrisisLexT26** | Colección de mensajes sobre 26 crisis. | Permite preguntar si un mensaje se refiere a una crisis específica. |
| **DSM** | Disasters on Social Media, mensajes sobre desastres. | Su etiqueta mide la relación general con los desastres. |
| **CrisisBench** | Conjunto de datos de crisis con etiquetas armonizadas. | Documenta el origen de DSM y las diferencias entre tareas. |
| **Corpus** | Colección de textos elegida para un estudio. | El corpus peruano reúne 240 reportes; no incluye los mensajes de redes sociales. |
| **Dato sintético** | Ejemplo creado para una prueba. | Los balances ficticios se excluyen del corpus del COEN. |
| **AAAI y ACM** | Association for the Advancement of Artificial Intelligence y Association for Computing Machinery. | Asociaciones que publicaron los estudios citados sobre CrisisBench y CrisisLexT26, respectivamente. |

**Tabla 1 (continuación). Extracción y procedencia de la información**

| **Término o sigla** | **Significado** | **Uso en NCrisis** |
| --- | --- | --- |
| **Ingesta** | Lectura, validación y registro de los datos de entrada. | El conector separa el relato de los campos declarados por la fuente. |
| **Metadato** | Dato que describe el documento o su procedencia. | El número y la hora pueden constar fuera del relato. |
| **Versión y duplicado** | Una versión identifica un estado del documento; un duplicado repite el mismo registro. | Una actualización puede guardarse sin reemplazar el texto que sustentó una decisión. |
| **Segmentación** | División de un texto en unidades de análisis. | Se separan oraciones sin cortar un decimal como 4.5. |
| **Léxico y patrón** | El léxico reúne palabras conocidas; el patrón define cómo reconocerlas en contexto. | «Inundación» indica un peligro y «distrito de» ayuda a localizar el nombre que sigue. |
| **Disparador** | Palabra o expresión que activa una categoría. | «Lluvias intensas» activa la categoría de tormenta. |
| **Extracción** | Identificación de información explícita en un texto. | De «12 viviendas» se obtienen una cantidad, una unidad y su posición. |
| **Mención** | Registro que asocia un evento con una oración y sus datos. | Una oración puede originar varias menciones sin que se deban sumar sus cifras. |
| **Intervalo y posición** | El intervalo (span) se define mediante dos posiciones (offsets) de caracteres. | En [14,18) se toman los caracteres del 14 al 17 y se recupera «Puno». |
| **Normalización** | Transformación que facilita comparar variantes de escritura. | La auditoría compara nombres sin distinguir tildes ni mayúsculas y conserva el original. |
| **Topónimo** | Nombre propio de un lugar. | «Moquegua» puede identificar a la institución informante en vez de ubicar el incidente. |
| **Clasificación** | Asignación de una o más categorías a un texto. | El extractor reconoce seis clases de peligro. |
| **Regla determinista** | Operación que da la misma salida ante la misma entrada. | El extractor léxico aplica patrones fijos sin elegir al azar. |
| **Inferencia** | Aplicación de un modelo entrenado a un caso nuevo. | El sistema puede proponer una clase aunque falte el disparador. |
| **Ambigüedad** | Presencia de más de una interpretación posible. | Una cifra común a dos peligros en la misma frase requiere revisión. |
| **Trazabilidad** | Posibilidad de reconstruir el origen de un resultado. | La cita, la versión y las posiciones permiten comprobar la respuesta. |
| **Vinculación** | Comparación de menciones para decidir si describen el mismo incidente. | La persona revisora puede confirmar o descartar el vínculo sugerido. |

**Tabla 1 (continuación). Modelos y consulta conversacional**

| **Término o sigla** | **Significado** | **Uso en NCrisis** |
| --- | --- | --- |
| **Asistente o chatbot** | Programa que atiende preguntas mediante diálogo. | Recupera citas y admite preguntas de seguimiento. |
| **Recuperación** | Selección de fragmentos ya existentes. | La búsqueda léxica usa palabras comunes; la semántica compara significados. |
| **Filtro y ventana** | El filtro restringe qué se admite; la ventana limita cuánto se examina. | Se busca el lugar solicitado entre las 500 menciones activas más recientes. |
| **Codificador** | Modelo que convierte texto en números. | Procesa la consulta y los pasajes para poder compararlos. |
| **BERT** | Bidirectional Encoder Representations from Transformers. | Codificador que usa el contexto de ambos lados. Es la base de Sentence-BERT, antecedente del método de comparación. |
| **Vector o embedding** | Lista ordenada de números que representa un texto. | Cada frase se representa con 384 valores en el modelo empleado. |
| **Coseno y norma L2** | El coseno compara direcciones; L2 mide la longitud euclídea de un vector. | Con vectores de longitud uno, el producto escalar da la similitud de coseno. |
| **MiniLM** | Modelo compacto de lenguaje. LM significa language model. | La variante L12 tiene doce capas y compara oraciones entre idiomas. |
| **Prototipo** | Frase de referencia que representa una clase. | Se compara una oración con 15 ejemplos sin volver a entrenar el modelo. |
| **Extracción híbrida** | Combinación de reglas y semejanza semántica. | Se prioriza un disparador explícito y, si falta, se puede inferir una clase. |
| **Generación y token** | Generar es producir una secuencia de unidades de texto llamadas tokens. | Una unidad puede ser parte de una palabra. El borrador admite hasta 80. |
| **Qwen2.5** | Familia de modelos generativos. En 0.5B, B indica miles de millones de parámetros. | La variante Instruct sigue instrucciones para reformular o traducir la primera cita. |
| **Ollama** | Servicio para ejecutar modelos en el equipo local. | La opción desactivada solo selecciona identificadores ya propuestos. |
| **Jev y noul** | Jev es un proveedor remoto; noul identifica su respuesta numérica. | Devuelve un valor entre cero y uno para cada pregunta binaria. |
| **Abstención** | Decisión de no emitir un resultado cuando falta respaldo. | Jev detiene la selección si algún candidato queda en la zona incierta. |
| **Conflicto de cifras** | Diferencia entre cantidades consideradas comparables. | Sin fecha o lugar, dos cifras distintas pueden aparecer sin aviso. |

**Tabla 1 (continuación). Evaluación y lectura de resultados**

| **Término o sigla** | **Significado** | **Uso en NCrisis** |
| --- | --- | --- |
| **Conjuntos de desarrollo y prueba** | Particiones para ajustar reglas y para medirlas después, respectivamente. | Se usaron 120 reportes para cada función sin reajustar el umbral en la prueba. |
| **Supervisión distante** | Uso de información indirecta como etiqueta de referencia. | El título indica el peligro esperado, pero no se entrega al extractor en la prueba. |
| **Predicción y referencia** | La predicción es la salida del sistema; la referencia es el dato usado para contrastarla. | Una discrepancia puede deberse a la predicción o a la propia referencia. |
| **Positivo de referencia** | Caso que debería recuperarse según el criterio elegido. | En la vinculación peruana, 42 pares estaban conectados por citas. |
| **Cobertura por campo** | Fracción de registros con etiqueta disponible en los que esta se recupera. | El tipo esperado aparece en 116 de 116 casos, incluso si hay clases adicionales. |
| **Precisión** | Proporción de propuestas que coinciden con la referencia. | De 31 pares recomendados, 26 coincidieron con las citas. |
| **Sensibilidad o recall** | Proporción de positivos de referencia recuperados. | De 42 pares conectados, se recomendaron 26. |
| **F1** | Media armónica de precisión y sensibilidad, con igual peso para ambas. | Se calcula como dos veces su producto dividido por su suma, si la suma es positiva. |
| **Hits@1** | Proporción de consultas con un acierto en el primer puesto. | El primer antecedente coincidió en 22 de 23 consultas evaluables. |
| **MRR** | Mean reciprocal rank, media del inverso de la primera posición correcta. | Un primer puesto aporta 1; un segundo, 0,5. Se promedian los aportes. |
| **Puntaje y umbral** | El puntaje resume señales; el umbral es el corte para proponer una acción. | El valor 0,86 define una recomendación fuerte, no una probabilidad. |
| **Calibración** | Elección del umbral en desarrollo según una meta previa. | El corte sísmico se verifica en otro período antes de valorar su utilidad. |
| **Cota binomial unilateral** | Límite superior del error estimado a un nivel de confianza bajo el supuesto de ensayos independientes. | Con cinco discrepancias entre 31 pares, la cota al 95 por ciento es 31,0 por ciento. Varios pares comparten documentos. |
| **Línea base** | Método sencillo que sirve de comparación. | La búsqueda léxica permite evaluar qué cambia al usar modelos adicionales. |

**Tabla 1 (continuación). Formatos, herramientas y publicaciones técnicas**

| **Término o sigla** | **Significado** | **Uso en NCrisis** |
| --- | --- | --- |
| **CPU** | Central processing unit, unidad central de procesamiento. | Permite ejecutar el análisis local sin tarjeta gráfica dedicada. |
| **PDF** | Portable document format, formato de documento portátil. | Contiene el reporte original del COEN que se convierte en texto. |
| **CSV** | Comma-separated values, valores separados por comas. | Cada fila representa un registro con campos delimitados. |
| **JSON y JSONL** | JavaScript Object Notation y JSON Lines, notación de objetos y su variante por líneas. | JSON conserva resultados estructurados; JSONL guarda un registro por línea. |
| **GeoJSON** | Formato JSON para datos geográficos. | Las fuentes sísmicas pueden enviar la ubicación y los atributos de un evento juntos. |
| **API** | Application programming interface, interfaz de programación de aplicaciones. | Define cómo la interfaz solicita registros al servicio y recibe resultados. |
| **HTTP y HTTPS** | Hypertext Transfer Protocol y su variante segura (Secure). | La consulta a Jev viaja cifrada mediante HTTPS. |
| **POST** | Método de HTTP para enviar datos a un servicio. | Se usa para remitir una solicitud estructurada al modelo. |
| **Python y JavaScript** | Lenguajes de programación del servicio y de la interfaz web, respectivamente. | Los archivos .py procesan los datos y los .js presentan las vistas. |
| **FastAPI** | Herramienta de Python para definir servicios web. | Comunica las solicitudes de la interfaz con la lógica de NCrisis. |
| **SQL y SQLite** | Structured Query Language y SQLite, motor de datos local que usa este lenguaje de consulta. | Las consultas cuentan documentos y recuperan versiones y decisiones. |
| **ID** | Identificador de un elemento. | Distingue candidatos o documentos con un nombre de lugar en común. |
| **Ruta relativa** | Ubicación de un archivo desde un directorio de partida. | En cada figura, la ruta parte de la raíz del proyecto e indica las líneas citadas. |
| **ES y EN** | Códigos de español e inglés. | Identifican los idiomas admitidos. |
| **EMNLP e IJCNLP** | Empirical Methods in Natural Language Processing e International Joint Conference on Natural Language Processing. | Congresos de PLN. Sus actas recogen los trabajos de Reimers y Gurevych sobre comparación de oraciones. |

**Tabla 1 (continuación). Interpretación de los registros y las respuestas**

| **Término o sigla** | **Significado** | **Uso en NCrisis** |
| --- | --- | --- |
| **Reporte e incidente** | Un reporte es un documento; un incidente es el hecho que describe. | Dos partes sucesivos pueden referirse a una sola inundación. |
| **Antecedente** | Reporte anterior que podría describir el mismo hecho. | Se ordena por semejanza y se contrasta con las citas documentales. |
| **Par candidato** | Dos menciones que el sistema propone comparar. | El puntaje orienta la revisión; la persona decide si se vinculan. |
| **Cadena de citas** | Secuencia de reportes que remiten a partes anteriores. | Una cita errónea puede afectar a varios pares de referencia. |
| **Granularidad** | Nivel de detalle de un dato. | Dos distritos pueden compartir provincia sin compartir el lugar exacto del hecho. |
| **Coordenadas** | Par de valores que indica latitud y longitud. | El mapa agrupa los documentos que tienen la misma ubicación declarada. |
| **WNW y km** | West-northwest, oeste-noroeste, y kilómetro. | «36 km WNW» indica distancia y dirección respecto de una localidad. |
| **UTC y Z** | Tiempo universal coordinado y marca de hora con desplazamiento cero respecto de UTC. | En el ensayo, 09:00:00Z expresa una hora universal, no la hora local peruana. |
| **S, T, L y H** | Símbolos de la fórmula de vinculación. | S es el puntaje; T compara texto, L indica lugar común y H señala hora compatible. |
| **Indicador binario** | Variable que solo toma dos valores: cero o uno. | Si falta la hora, H vale cero y no aporta puntos a la recomendación. |
| **supported** | Estado de respuesta respaldada por citas. | Se recuperó evidencia. La etiqueta no certifica que las cifras concuerden. |
| **no_evidence** | Estado de búsqueda sin respaldo suficiente. | No se encontró una cita adecuada. No demuestra que el hecho no ocurriera. |
| **different_counts** | Estado de discrepancia entre cantidades. | Se muestran ambos balances sin generar un total. |
| **NON_EVENT** | Patrón de exclusión de hechos negados o simulados. | Ayuda a descartar frases como «no hubo inundación». |
| **Prueba funcional** | Verificación de la conducta ante una entrada conocida. | El programa pytest comprueba, entre otros casos, que el generador no se invoque ante un conflicto. |

**Tabla 1 (continuación). Aprendizaje automático y lectura de los diagramas**

| **Término o sigla** | **Significado** | **Uso en NCrisis** |
| --- | --- | --- |
| **Arquitectura** | Distribución de responsabilidades y conexiones entre componentes. | Separa la interfaz, el servicio de análisis y el almacenamiento. |
| **Carril de responsabilidad** | Franja que agrupa las acciones de un actor. | Distingue al emisor, al programa y a la persona que decide. |
| **Conector** | Componente que adapta una fuente al formato de la aplicación. | Convierte secciones de un PDF o alertas en registros comparables. |
| **Entrenamiento** | Proceso iterativo que ajusta los parámetros de un modelo con ejemplos. | Se describe como antecedente de los modelos descargados. |
| **Pesos** | Valores numéricos que el modelo aprende durante el entrenamiento. | Permanecen fijos al consultar los reportes. |
| **Modelo preentrenado** | Red que ya aprendió parámetros antes de su incorporación al proyecto. | MiniLM y Qwen se cargan desde archivos locales. |
| **Destilación** | Método que entrena un modelo estudiante para imitar a otro, llamado maestro. | Explica cómo se pueden acercar las representaciones de dos traducciones. |
| **Función de pérdida** | Medida del error que se intenta reducir al entrenar. | En el ejemplo, compara los vectores del estudiante con el objetivo del maestro. |
| **Tokenización** | Conversión del texto en unidades reconocibles por un modelo. | Prepara la consulta o la instrucción de generación. |
| **Capa neuronal** | Etapa de una red que transforma una representación en otra. | MiniLM utiliza el contexto para representar cada token. |
| **Promedio de vectores** | Combinación de los valores de los tokens válidos, dimensión por dimensión. | Produce una representación de la frase completa. |
| **Producto escalar** | Suma de los productos de los componentes correspondientes de dos vectores. | Mide el coseno cuando ambas longitudes valen uno. |
| **Modelo causal** | Generador que predice el siguiente token a partir de los anteriores. | Qwen repite la predicción hasta terminar o llegar al límite. |
| **Decodificación** | Conversión de los identificadores generados en texto legible. | El programa comprueba el borrador antes de mostrarlo. |

## Guía de los diagramas de funcionamiento

Para seguir un reporte de principio a fin, empiece por la entrada de datos y continúe con la extracción. Para examinar los modelos, distinga el entrenamiento externo de la calibración realizada en el proyecto. Los números de página llevan a la explicación y al código de cada figura.

### Diseño

- [Figura 2. Arquitectura de NCrisis 2.0](NCrisis-Final-Report.pdf#page=16)

- [Figura 3. Quién propone y quién decide](NCrisis-Final-Report.pdf#page=17)

- [Figura 4. De la fuente al documento registrado](NCrisis-Final-Report.pdf#page=17)

### Aprendizaje y evaluación

- [Figura 6. Cómo aprende un codificador multilingüe](NCrisis-Final-Report.pdf#page=19)

- [Figura 7. Cómo aprende un generador causal](NCrisis-Final-Report.pdf#page=20)

- [Figura 8. Qué se ajustó con los 240 reportes](NCrisis-Final-Report.pdf#page=21)

### Procesamiento del lenguaje

- [Figura 9. Cómo se extrae una mención de Puno](NCrisis-Final-Report.pdf#page=23)

- [Figura 10. Cómo se comparan dos reportes](NCrisis-Final-Report.pdf#page=25)

- [Figura 12. MiniLM: de la oración al vector](NCrisis-Final-Report.pdf#page=27)

- [Figura 13. Cómo responde el asistente](NCrisis-Final-Report.pdf#page=28)

- [Figura 14. Qwen2.5: generación y control del texto](NCrisis-Final-Report.pdf#page=29)

### Proveedores alternativos

- [Figura 15. Ollama: selección de candidatos locales](NCrisis-Final-Report.pdf#page=30)

- [Figura 17. Jev: aceptación, rechazo y abstención](NCrisis-Final-Report.pdf#page=32)

### Cómo leer los recorridos

Las flechas indican el sentido de la operación. Los rombos plantean una decisión y los rótulos de cada rama indican la respuesta. Los recuadros verdes señalan resultados; los de color rojo, excepciones o avisos. Cada diagrama explica sus rutas opcionales.

### Material de consulta

El glosario de la [página 4](NCrisis-Final-Report.pdf#page=4) define los términos. Las figuras incluyen fragmentos de código con rutas relativas a la raíz del proyecto. Los anexos reúnen el protocolo, las capturas y la matriz de evaluación. El código y los resultados se organizan en el repositorio del proyecto: <https://github.com/ForLess01/NLP_NCrisis_Project>.

## NCrisis 2.0: asistente con citas para la extracción y vinculación de reportes de emergencia en el Perú

Un analista recibe dos partes sobre una inundación en Puno. El primero registra 12 viviendas afectadas y el segundo, 15. Si el segundo actualiza el primero, informar 27 duplicaría daños. Si corresponden a sectores diferentes, conservar solo la cifra mayor también podría ocultar daños. Este ejemplo ficticio ilustra por qué el analista necesita la frase original, su fecha y la historia de cada reporte antes de consolidar un balance.

### Problema y alcance del proyecto

Los reportes complementarios del Instituto Nacional de Defensa Civil (INDECI, s. f.) distribuyen la información entre títulos, narraciones, tablas y referencias a partes previos. La palabra «inundación» identifica la clase de peligro, pero dos inundaciones pueden afectar distritos distintos el mismo día. La unidad que se clasifica es el texto; la unidad que se intenta reconstruir es el incidente.

#### Pregunta de investigación

¿En qué medida puede un asistente recuperar el tipo y los lugares descritos en reportes del COEN, ordenar antecedentes del mismo incidente y mostrar cifras discrepantes sin presentarlas como un total confirmado?

#### Alcance del estudio

El asistente responde consultas en español e inglés a partir de fragmentos de los reportes. El análisis principal corresponde al Perú. Los catálogos sísmicos y los mensajes de redes sociales sirven como contrastes separados.

### Objetivos y recursos

#### Objetivo general

Diseñar, implementar y evaluar un asistente local de procesamiento del lenguaje natural (PLN) que permita a un analista consultar reportes de emergencia, verificar las citas y decidir si dos documentos describen el mismo incidente.

#### Objetivos específicos y criterios de comprobación

La Tabla 2 relaciona cada objetivo con el resultado que permite comprobarlo.

**Tabla 2. Resultados observables para cada objetivo**

| **Objetivo** | **Cómo se comprueba** |
| --- | --- |
| 1. Separar narración y datos administrativos de cada fuente. | Distinguir en el registro el lugar declarado de la cadena encontrada en el texto. |
| 2. Extraer eventos, lugares, cifras, necesidades y tiempos. | Reconstruir el fragmento por posición y medir la cobertura por campo disponible. |
| 3. Ordenar antecedentes y proponer vínculos para revisión. | Comparar el primer resultado y los pares recomendados con las citas del COEN. |
| 4. Responder preguntas con citas y advertir discrepancias. | Contrastar una respuesta respaldada, un conflicto, una búsqueda vacía y un dato ausente. |
| 5. Evaluar los límites de las reglas entre fuentes. | Comparar cobertura y error por tarea antes de adoptar un umbral. |

#### Equipo, alcance y condiciones de ejecución

Rendo Alfonte Tarqui realizó el diseño, la implementación y la evaluación de forma individual. La aplicación atiende a un usuario en una computadora personal con procesador central (CPU), sin requerir una tarjeta gráfica dedicada. El análisis léxico funciona sin conexión. Los modelos locales necesitan sus archivos instalados previamente; las descargas y el proveedor remoto Jev sí requieren red.

El prototipo no asigna recursos de emergencia ni determina la veracidad de las fuentes. La evaluación no incluyó un despliegue en una central de operaciones ni una medición del tiempo ahorrado por analistas.

### Fundamentos del procesamiento del lenguaje

#### De la oración al dato verificable

El PLN permite convertir texto libre en información que un programa puede consultar. En NCrisis, la *segmentación* delimita oraciones sin dividir decimales como «4.5». La *extracción* identifica fragmentos que cumplen una función: en «Inundación en Puno», la primera palabra activa una categoría y «Puno» señala un lugar. Una *mención* reúne esos datos con la oración que los respalda.

La *normalización* permite comparar «PERÚ» y «Perú» sin alterar el original. Esta distinción importa porque la interfaz usa posiciones de caracteres para resaltar la evidencia. Un campo puede proceder de los metadatos del documento aunque no exista un fragmento que lo exprese.

#### De las palabras al significado

La búsqueda léxica compara términos. La búsqueda semántica representa una oración como una lista de números o *vector*. El coseno compara la dirección de dos vectores: cuanto más próximos a uno sean los valores, más semejantes resultan las representaciones. Reimers y Gurevych (2019) proponen comparar oraciones mediante sus vectores. Su trabajo posterior (Reimers y Gurevych, 2020) explica cómo extender esa comparación a varios idiomas.

Por ejemplo, «el río salió de su cauce» puede parecerse a una descripción de inundación aunque no comparta esa palabra. La semejanza ayuda a recuperar el pasaje, pero no prueba que el hecho haya ocurrido en Puno. Por ello, una ubicación solicitada restringe la búsqueda antes de ordenar los resultados.

#### Recuperar, generar y abstenerse

Recuperar consiste en seleccionar texto existente. Generar consiste en producir una nueva secuencia de unidades de texto. Si la búsqueda no reúne evidencia suficiente, el asistente se abstiene: explica la falta de respaldo en vez de convertirla en una negación del suceso.

## Método

### Diseño del sistema

La Figura 1 muestra cómo un mismo registro alimenta dos tareas. La consulta puede devolver una cita aunque todavía se desconozca si el reporte actualiza otro documento.

**[Figura 1. Recorrido de los datos desde la fuente hasta el analista](NCrisis-Final-Report.pdf#page=15)**

*Nota.* El recorrido superior muestra la preparación del documento. Abajo, una vía devuelve citas y la otra solicita una decisión sobre el vínculo.

**Código** · [`src/ncrisis/store.py`, líneas 168–169](../src/ncrisis/store.py#L168-L169)

```python
document = self.document(document_id)
events = extract(document['text']) if provider_events is None else provider_events
```

El análisis parte del documento guardado y usa el extractor local si no recibe eventos del proveedor.

#### Decisiones de diseño

Un único servicio local en Python recibe las solicitudes de la interfaz mediante FastAPI. La base SQLite conserva documentos, versiones y decisiones en el mismo equipo. Así se puede volver a la versión que sustentó una respuesta, a costa de limitar el alcance a un solo usuario.

Para evaluar la extracción se oculta el título: copiar el distrito de la propia referencia inflaría la cobertura. La búsqueda de antecedentes sí utiliza ese dato.

La interfaz limita la consulta a las 500 menciones activas más recientes y la vinculación operativa a 100 candidatos recientes del mismo tipo. Estas ventanas reducen el trabajo por consulta, pero pueden excluir un antecedente antiguo. La evaluación por pares se realizó por separado, sin esa última restricción.

#### Arquitectura de NCrisis 2.0

La consulta y el análisis comparten una base local. La Figura 2 ubica cada componente dentro o fuera del equipo del analista.

**[Figura 2. Interfaz, servicio de análisis, almacenamiento y proveedores externos](NCrisis-Final-Report.pdf#page=16)**

![Interfaz, servicio de análisis, almacenamiento y proveedores externos](assets/diagramas/ncrisis-01.png)

*Nota.* El navegador envía solicitudes a la API. El análisis escribe las menciones en SQLite y el asistente las lee. Las rutas discontinuas cruzan el límite del equipo.

**Código** · [`src/ncrisis/api.py`, líneas 72–74](../src/ncrisis/api.py#L72-L74)

```python
store = Store(db_path or os.getenv('NCRISIS_DB', 'runtime/ncrisis.sqlite'))
providers = providers or Providers()
jobs = Jobs(store, providers)
```

La aplicación crea un almacén y un conjunto de proveedores. El gestor de tareas recibe ambos para ejecutar los análisis.

#### Qué ocurre al abrir el chat

Al abrir el chat, la aplicación consulta la base ya procesada. No necesita descargar otra vez el PDF ni enviar la pregunta a Jev. La consulta puede usar MiniLM para ordenar pasajes y Qwen para redactar un borrador. Ambos se ejecutan en el equipo si sus archivos están instalados. El servicio remoto solo interviene si se selecciona ese proveedor de análisis.

#### Quién propone y quién decide

La fuente informa, NCrisis compara y el analista decide. La Figura 3 sigue el paso de una propuesta a una decisión registrada.

**[Figura 3. Responsabilidades durante la revisión de un posible vínculo](NCrisis-Final-Report.pdf#page=17)**

![Responsabilidades durante la revisión de un posible vínculo](assets/diagramas/ncrisis-02.png)

*Nota.* Cada carril representa una responsabilidad. La línea discontinua muestra que el analista puede volver al original antes de resolver el par.

**Código** · [`src/ncrisis/api.py`, línea 238](../src/ncrisis/api.py#L238)

```python
return store.review(identifier, body.decision, body.version, body.note)
```

La API entrega al almacén el identificador del par, la decisión, la versión consultada y la justificación.

#### Responsabilidad de la decisión

Una misma persona puede cargar documentos, consultar y revisar. Los carriles describen funciones, no cuentas con diferentes permisos. Para vincular los partes de Puno, el analista comprueba el lugar y la fecha, elige una decisión y escribe el motivo. Si la versión cambió mientras revisaba, debe actualizar la vista. Rechazar una mención no equivale a borrar el documento original.

#### De la fuente al documento registrado

Tres tipos de entrada convergen en una verificación común. La Figura 4 muestra dónde se detecta una repetición antes de extraer menciones.

**[Figura 4. Normalización de las entradas y control de versiones](NCrisis-Final-Report.pdf#page=17)**

![Normalización de las entradas y control de versiones](assets/diagramas/ncrisis-03.png)

*Nota.* El PDF procede del conector del COEN. Los archivos que el usuario importa directamente son CSV o JSONL. Las tres rutas producen registros con texto, identidad y versión.

**Código** · [`src/ncrisis/sources.py`, línea 335](../src/ncrisis/sources.py#L335)

```python
identifier, status = self.store.add_document(normalize(to_row(item)))
```

En la sincronización, el conector adapta el elemento recibido, normaliza sus campos y solicita el registro en la base.

#### Qué ocurre al recibir una versión repetida

El sistema valida el texto y los campos recibidos. Para reconocer una versión usa la combinación de fuente, identificador y versión. Si ya existe y el contenido coincide, devuelve el identificador anterior. Si se reutiliza la versión con datos diferentes, se solicita otra versión en lugar de sobrescribir la evidencia. El registro nuevo queda disponible para el análisis.

### Del flujo ideal al trabajo con reportes reales

Un clasificador perfecto todavía necesitaría resolver qué cifras son revisiones. La Figura 5 contrapone un supuesto simplificado de la Unidad I con las decisiones que exige el material observado.

**[Figura 5. Supuestos de entrada y decisiones ante información incompleta](NCrisis-Final-Report.pdf#page=18)**

*Nota.* A supone un registro completo por incidente. En B se conservan los balances discrepantes. Los porcentajes corresponden a pruebas distintas: COEN y DSM.

**Código** · [`src/ncrisis/assistant.py`, líneas 149–150](../src/ncrisis/assistant.py#L149-L150)

```python
if not s['locations'] or not s['event_time']:
    continue
```

Si falta el lugar o la fecha, la cita queda fuera de la comparación de cantidades.

#### Qué se conserva al importar

El conector del COEN lee hasta 30 reportes por solicitud. Separa título, relato y campos administrativos. Excluye tablas y elementos de página, registra los archivos ilegibles y conserva cada actualización como una versión distinta.

#### Cómo aprende un codificador multilingüe

El ejemplo de entrenamiento y la ejecución local son procesos distintos. La Figura 6 distingue el ciclo de aprendizaje del uso de un codificador ya entrenado.

**[Figura 6. Destilación multilingüe y uso de parámetros fijos durante la inferencia](NCrisis-Final-Report.pdf#page=19)**

![Destilación multilingüe y uso de parámetros fijos durante la inferencia](assets/diagramas/ncrisis-04.png)

*Nota.* Las dos primeras filas ilustran la destilación multilingüe descrita por Reimers y Gurevych (2020). La fila inferior muestra lo que ejecuta NCrisis con un modelo ya entrenado.

**Código** · [`src/ncrisis/neural.py`, líneas 30–31](../src/ncrisis/neural.py#L30-L31)

```python
return SentenceTransformer(str(MODEL_DIR / 'minilm'), device='cpu', local_files_only=True,
                           trust_remote_code=False, model_kwargs={'use_safetensors': True})
```

El codificador se carga desde la carpeta local de MiniLM y se ejecuta en la CPU. La llamada prepara el modelo para usarlo.

#### Qué cambia durante el aprendizaje

El maestro convierte la frase original en un vector de referencia. El estudiante procesa la frase y su traducción. Se mide cuánto se alejan ambos vectores del objetivo y se modifican los pesos del estudiante para reducir el error. El proceso se repite con otros pares de frases. Es una explicación del método publicado, no una reconstrucción del entrenamiento exacto del modelo descargado. NCrisis no actualiza pesos con los reportes del COEN.

#### Cómo aprende un generador causal

Al entrenar se conoce el token siguiente. Al responder hay que predecirlo. La Figura 7 compara ambos usos de la predicción.

**[Figura 7. Predicción del siguiente token durante el aprendizaje y la generación](NCrisis-Final-Report.pdf#page=20)**

![Predicción del siguiente token durante el aprendizaje y la generación](assets/diagramas/ncrisis-05.png)

*Nota.* Las dos primeras filas explican el objetivo del preentrenamiento causal con una frase inventada. La última representa la inferencia local. La separación en palabras simplifica la tokenización real.

**Código** · [`src/ncrisis/neural.py`, líneas 38–39](../src/ncrisis/neural.py#L38-L39)

```python
return (AutoTokenizer.from_pretrained(path, local_files_only=True),
        AutoModelForCausalLM.from_pretrained(path, local_files_only=True, use_safetensors=True))
```

El programa carga el tokenizador y el modelo causal desde archivos ya instalados. Estas llamadas no ejecutan entrenamiento.

#### Por qué la respuesta no modifica la red

En «El río se desbordó», el modelo recibe el comienzo «El río» y asigna probabilidades a las continuaciones posibles. Si asigna poca probabilidad a «se», la pérdida es mayor. Durante el aprendizaje se ajustan los pesos para reducirla y se repite el proceso con otros contextos. La ficha de Qwen distingue el preentrenamiento del ajuste posterior (Qwen Team, 2024). NCrisis carga la variante preparada para seguir instrucciones. No ejecuta esas etapas ni aprende de las conversaciones.

#### Qué se ajustó con los 240 reportes

La calibración busca un umbral. Los pesos de la red permanecen fijos. La Figura 8 separa la elección del corte de la medición final.

**[Figura 8. Selección de umbrales y prueba con reportes reservados del COEN](NCrisis-Final-Report.pdf#page=21)**

![Selección de umbrales y prueba con reportes reservados del COEN](assets/diagramas/ncrisis-06.png)

*Nota.* Las ramas separan desarrollo y prueba por número de reporte. La línea discontinua señala la alternativa que no se alcanzó en el COEN. La medición final corresponde a la variante con hora.

**Código** · [`scripts/indeci-evaluation.py`, líneas 92–93](../scripts/indeci-evaluation.py#L92-L93)

```python
chosen = choose_link_threshold(pairs['development'])
result['chosen_on_development'] = chosen
```

La búsqueda del corte solo recibe los pares de desarrollo. La prueba queda reservada para medir el resultado.

#### Por qué se mantuvo el umbral de revisión

Los 120 reportes más recientes permitieron revisar patrones y comparar 81 umbrales. Para calificar, el corte debía producir recomendaciones y mantener la cota superior del error al 95 por ciento en un máximo del 5 por ciento (Clopper y Pearson, 1934). Con 18 pares positivos, ninguno cumplió la condición. Se evaluó aparte la política previa de 0,86 en los 120 reportes reservados. Cinco discrepancias entre 31 propuestas impiden justificar una unión automática.

### Implementación modular del modelo de PLN

La Tabla 3 permite seguir cada transformación desde el archivo hasta la respuesta. Las rutas corresponden a módulos de *src/ncrisis/*.

**Tabla 3. Entradas, operaciones y salidas por módulo**

| **Módulo** | **Entrada y operación** | **Salida verificable** |
| --- | --- | --- |
| sources.py | Lee archivos y alertas de los portales admitidos. | Relato, enlace y campos declarados por la fuente. |
| ingestion.py | Valida identidad, idioma y versión del registro. | Documento aceptado o motivo del rechazo. |
| nlp.py | Segmenta el texto, aplica patrones y compara menciones. | Evidencia con posiciones y puntaje por par. |
| store.py | Registra versiones y revisiones en SQLite. | Historial consultable y decisión con motivo. |
| neural.py | Compara oraciones o genera un borrador bajo restricciones. | Semejanza, inferencia o texto filtrado. |
| providers.py | Valida las respuestas de proveedores opcionales. | Selección de candidatos o abstención. |
| assistant.py | Filtra las menciones por pregunta y contexto. | Citas, aviso de conflicto o falta de evidencia. |
| evaluation.py | Contrasta predicciones con referencias documentales. | Conteos y métricas por tarea. |

#### Extracción léxica y ambigüedad

El léxico bilingüe reconoce seis clases: inundación, sismo, incendio, tormenta, deslizamiento y sequía. Agrupa los huaicos con los deslizamientos y las lluvias intensas con las tormentas. Los patrones administrativos recuperan nombres tras expresiones como «distrito de»; otros identifican lugares en títulos de distancia y dirección.

En el ejemplo sintético «Lluvias intensas causaron deslizamiento en el distrito de Totos, afectando 12 viviendas.», se activan dos clases. Las menciones comparten «Totos» $[58,63)$ y «12 viviendas» $[75,87)$. Esta ambigüedad impide recomendar automáticamente el par como fuerte.

#### Cómo se extrae una mención de Puno

La vía léxica reconoce palabras y conserva posiciones del original. La Figura 9 sigue el primer parte sintético de Puno, desde la oración hasta la mención.

**[Figura 9. Segmentación, detección de patrones y posiciones del primer balance](NCrisis-Final-Report.pdf#page=23)**

![Segmentación, detección de patrones y posiciones del primer balance](assets/diagramas/ncrisis-07.png)

*Nota.* La lectura avanza por la fila superior y vuelve de derecha a izquierda. El intervalo comienza en cero e incluye el inicio, pero deja fuera el extremo final.

**Código** · [`src/ncrisis/nlp.py`, líneas 98–99](../src/ncrisis/nlp.py#L98-L99)

```python
for kind, match in found:
    start, end = sentence.start(), sentence.end()
```

Por cada coincidencia, el extractor obtiene las posiciones inicial y final de la oración que sirve como evidencia.

#### Qué representa cada coincidencia

La palabra «Inundación» activa el patrón de peligro. Las reglas de lugar y cantidad recuperan «Puno» y «12 viviendas». Cada mención conserva la oración original y sus límites. Si la frase menciona lluvias intensas y un deslizamiento, las dos categorías pueden compartir la cifra. La marca de ambigüedad evita recomendar el vínculo como fuerte. En el modo estrictamente léxico, una oración sin disparador no produce una mención.

### Vinculación de reportes: el caso de Puno

Se introdujeron dos textos sintéticos en una base temporal. El primero fue «Inundación en Puno: 12 viviendas afectadas.» y el segundo solo cambió 12 por 15. La Tabla 4 descompone la primera oración. Los intervalos empiezan en cero, incluyen el inicio y excluyen el final. Así, $[14,18)$ recupera cuatro caracteres.

**Tabla 4. Evidencia conservada por el extractor léxico**

| **Campo** | **Texto literal** | **Intervalo** |
| --- | --- | --- |
| Disparador del evento | Inundación | $[0,10)$ |
| Lugar | Puno | $[14,18)$ |
| Cantidad y unidad | 12 viviendas | $[20,32)$ |
| Oración completa | Desde «Inundación» hasta el punto | $[0,43)$ |

#### Cómo se obtiene la recomendación

Si los tipos coinciden, se calcula un puntaje $S$ a partir de la semejanza de caracteres $T$ y dos indicadores binarios, lugar compartido $L$ y hora compatible $H$:

$S=0{,}20+0{,}30T+0{,}30L+0{,}20H$

La comparación textual busca secuencias comunes sin distinguir mayúsculas. En el ejemplo coinciden 42 de 43 caracteres, por lo que $T=42/43$. Ambos textos nombran Puno ($L=1$). Sin hora, $H=0$ y $S=0{,}793$. Con la misma hora, $H=1$ y $S=0{,}993$. La tolerancia es de 60 segundos. El puntaje no representa una probabilidad.

El segundo valor supera el umbral de 0,86. Si hay incompatibilidad de lugares, conflicto temporal o ambigüedad, el par requiere revisión aun con puntaje alto. En ningún caso el cálculo determina si 15 reemplaza a 12. La persona revisora puede vincular, separar o rechazar una mención; debe indicar el motivo y la versión vigente.

#### Cómo se comparan dos reportes

Una recomendación fuerte y un par incierto llegan a revisión humana. La Figura 10 explica por qué el puntaje no basta para unir incidentes.

**[Figura 10. Filtros y condiciones para proponer un vínculo entre menciones](NCrisis-Final-Report.pdf#page=25)**

![Filtros y condiciones para proponer un vínculo entre menciones](assets/diagramas/ncrisis-08.png)

*Nota.* Se representan los filtros de la aplicación durante el uso normal. El límite de 100 candidatos no se aplicó a la evaluación exhaustiva de pares del COEN.

**Código** · [`src/ncrisis/store.py`, líneas 191–193](../src/ncrisis/store.py#L191-L193)

```python
if source_difference(document, dict(candidate)):
    continue
score = score_candidate(event, json.loads(candidate['data']), link_threshold(document, dict(candidate)))
```

Primero se descartan las incompatibilidades de la fuente. Solo después se calcula el puntaje con el umbral aplicable al par.

#### De la comparación a la revisión

Para una mención nueva se buscan antecedentes activos de otros documentos y del mismo tipo. Los metadatos pueden descartar un par, por ejemplo, si los dos registros de un catálogo sísmico tienen identificadores distintos. El puntaje combina texto, lugar y hora. Para una propuesta fuerte también se exige que no haya conflicto temporal, incompatibilidad geográfica ni ambigüedad. El sistema conserva los pares comparables para revisión, sin sumar balances.

### Modelos locales y funciones del asistente

La Figura 11 distingue el extractor predeterminado de los componentes opcionales. Cada fila representa una alternativa o función, no una etapa obligatoria de entrenamiento.

**[Figura 11. Funciones, controles y resultados de los motores locales](NCrisis-Final-Report.pdf#page=26)**

*Nota.* Cada fila muestra entrada, control y salida. El léxico extrae, MiniLM compara y Qwen redacta. Ollama, desactivado, solo selecciona candidatos existentes.

**Código** · [`src/ncrisis/neural.py`, líneas 94–95](../src/ncrisis/neural.py#L94-L95)

```python
kind, score = REFERENCES[best][0], scores[best]
inferred = kind if kind != 'other' and score >= 0.44 else None
```

MiniLM solo propone una clase distinta de «otro» si la similitud alcanza 0,44.

#### Qué aporta MiniLM

El codificador multilingüe transforma una oración en 384 valores (Sentence Transformers, s. f.). En extracción híbrida se excluyen expresiones como «no hubo» o «simulacro». Se conserva un disparador explícito; en su ausencia, se comparan 15 frases de referencia escritas para el proyecto. Si la más próxima no pertenece a «otro» y alcanza un coseno de 0,44, se propone su clase sin inventar una palabra disparadora.

En una consulta, el objetivo cambia: se ordenan los pasajes que superaron los filtros. Se suman al coseno 0,15 puntos por término coincidente. En modo léxico solo cuenta esa coincidencia. Esta regla ordena pasajes y no estima la probabilidad de que un evento sea real.

#### MiniLM: de la oración al vector

Un mismo codificador permite sugerir una clase u ordenar citas. La Figura 12 separa los dos usos de la semejanza entre oraciones.

**[Figura 12. Representación de oraciones, clasificación y recuperación de pasajes](NCrisis-Final-Report.pdf#page=27)**

![Representación de oraciones, clasificación y recuperación de pasajes](assets/diagramas/ncrisis-09.png)

*Nota.* La fila superior muestra el cálculo del vector. La rama izquierda corresponde a la clasificación sin disparador explícito. La rama inferior derecha ordena los pasajes de una consulta.

**Código** · [`src/ncrisis/neural.py`, línea 55](../src/ncrisis/neural.py#L55)

```python
scores = [float(vectors[0] @ _vectors[p]) for p in passages]
```

El operador @ calcula el producto escalar de la pregunta normalizada con cada pasaje. El resultado es una semejanza, no una probabilidad.

#### Qué cambia entre clasificar y recuperar

La configuración de MiniLM usa doce capas y promedia las representaciones de los tokens válidos para obtener 384 valores (Sentence Transformers, s. f.). Al normalizar los vectores, el producto escalar equivale al coseno. En extracción se excluyen negaciones y simulacros y se respeta el disparador explícito. Si falta, el prototipo más próximo debe superar o igualar 0,44 y no pertenecer a «otro». Para ordenar citas se suman 0,15 puntos por término coincidente.

### Consulta con citas y control de la respuesta

#### Entrada y recuperación

La pregunta «¿Cuántas viviendas se reportan en Puno?» pide una cantidad, una unidad y una ubicación. El asistente compara esos requisitos con las menciones activas. También admite filtros por evento, fecha y necesidad. Para una continuación como «¿Y qué necesitan?», recupera los identificadores aún válidos de la consulta anterior.

El sistema elimina repeticiones con la misma versión documental y el mismo intervalo. Devuelve hasta seis extractos con su procedencia. El estado *supported* identifica una respuesta con respaldo recuperado; *no_evidence* indica que no se encontró una cita adecuada en la ventana consultada.

#### Conflictos y borrador opcional

Si dos citas del mismo tipo, lugares, día, unidad y condición real o sintética contienen cantidades diferentes, el sistema señala *different_counts*. En ese caso muestra las cifras por separado y omite la generación. La falta de fecha o lugar puede impedir la comparación, como muestra la Tabla 7.

Cuando se solicita un borrador y no hay conflicto detectado, Qwen2.5-0.5B-Instruct (Qwen Team, 2024) recibe el primer pasaje si no supera 400 caracteres. Reformula el texto o lo traduce si cambia el idioma. Produce hasta 80 unidades de texto, llamadas *tokens*, que pueden corresponder a palabras o partes de ellas.

Se comprueba que el borrador conserve los números y lugares, mencione el tipo de evento y no active patrones de negación o simulacro. Si falla una comprobación se mantienen las citas sin borrador. Estos controles no comprueban todas las relaciones entre palabras: una frase podría conservar dos números e intercambiar sus referentes.

#### Cómo responde el asistente

La evidencia disponible determina si hay una respuesta, un aviso o una abstención. La Figura 13 muestra cómo la pregunta se convierte en una respuesta con citas.

**[Figura 13. Selección de evidencia y manejo de cifras incompatibles](NCrisis-Final-Report.pdf#page=28)**

![Selección de evidencia y manejo de cifras incompatibles](assets/diagramas/ncrisis-10.png)

*Nota.* La búsqueda parte de las 500 menciones activas más recientes, ordena los pasajes y elimina repeticiones. La salida conserva hasta seis citas distintas.

**Código** · [`src/ncrisis/assistant.py`, líneas 182–183](../src/ncrisis/assistant.py#L182-L183)

```python
rows = store.active_evidence(WINDOW + 1)
sources = retrieve(rows[:WINDOW], question, context, engine)
```

Se obtiene una fila adicional para saber si se truncó la búsqueda. Solo las primeras 500 menciones entran en la recuperación.

#### El límite de la comparación sin fecha

El asistente compara cantidades del mismo tipo de evento, lugares, día, unidad y condición real o sintética. Las citas sin fecha o sin lugar quedan fuera de esa comparación. En Puno, con ambas fechas, aparecen 12 y 15 con aviso; sin fechas siguen las dos citas, pero se pierde la advertencia. Por tanto, la rama sin conflicto significa que el programa no detectó una discrepancia, no que haya demostrado concordancia.

#### Qwen2.5: generación y control del texto

El borrador es opcional. Las citas se conservan aunque falle la generación. La Figura 14 sigue el recorrido de un borrador desde la primera cita hasta su publicación.

**[Figura 14. Predicción sucesiva de tokens y verificación del borrador](NCrisis-Final-Report.pdf#page=29)**

![Predicción sucesiva de tokens y verificación del borrador](assets/diagramas/ncrisis-11.png)

*Nota.* El bucle representa la predicción de un token por vez. La respuesta se detiene al finalizar la secuencia o al generar 80 tokens nuevos. El límite de entrada se refiere a caracteres, no a tokens.

**Código** · [`src/ncrisis/neural.py`, líneas 126–127](../src/ncrisis/neural.py#L126-L127)

```python
output = model.generate(**tokens, max_new_tokens=80, do_sample=False,
                        temperature=None, top_p=None, top_k=None)
```

La generación desactiva el muestreo aleatorio y limita la respuesta a 80 tokens nuevos. El modelo no modifica sus pesos al responder.

#### Qué se verifica antes de mostrar el texto

Qwen2.5-0.5B-Instruct es un modelo causal de 24 capas (Qwen Team, 2024). Usa el texto previo para predecir el token siguiente. En NCrisis reformula el primer extracto o lo traduce si cambia el idioma. El programa compara números, lugares y tipo de evento y busca negaciones o simulacros. Si una verificación falla, oculta el borrador. Una oración que conserva los números pero intercambia sus referentes aún podría pasar los controles.

#### Ollama: selección de candidatos locales

La ruta está desactivada de forma predeterminada. La Figura 15 muestra las comprobaciones que se aplicarían al habilitar el conector.

**[Figura 15. Selección restringida de identificadores mediante un servicio local](NCrisis-Final-Report.pdf#page=30)**

![Selección restringida de identificadores mediante un servicio local](assets/diagramas/ncrisis-12.png)

*Nota.* La rama roja inicial representa la configuración actual. La rama derecha describe la implementación prevista al habilitar el servicio, no el resultado de una ejecución experimental.

**Código** · [`src/ncrisis/providers.py`, líneas 214–216](../src/ncrisis/providers.py#L214-L216)

```python
for index, event in enumerate(events):
    candidate_id = f'event_{index}'
    if candidate_id in selected:
```

Cada identificador devuelto se coteja con la posición del candidato en la lista original. Solo se conservan elementos de esa lista.

#### Diferencia entre seleccionar y generar

Ollama ejecuta un modelo local configurable. La opción predeterminada de este conector es Qwen3 de cuatro mil millones de parámetros, distinta de Qwen2.5 para borradores. El léxico propone los identificadores y el modelo selecciona los que describen emergencias reales. La lista debe contener solo identificadores admitidos y sin repeticiones. Si la respuesta es válida, se recuperan las menciones originales; el modelo no escribe posiciones nuevas.

### Verificación opcional con Jev

Jev responde preguntas binarias sobre candidatos que ya identificó el léxico. El valor *noul* representa la probabilidad devuelta por el proveedor para cada pregunta. La Figura 16 presenta el paso desde esa respuesta hasta una decisión sobre el documento.

**[Figura 16. Validación de candidatos y zonas de decisión de Jev](NCrisis-Final-Report.pdf#page=31)**

*Nota.* En la escala inferior, 0,61 se acepta y cero se rechaza. Un candidato intermedio detiene la selección completa. No hubo rechazos en la prueba con la regla actual.

**Código** · [`src/ncrisis/providers.py`, líneas 23–24](../src/ncrisis/providers.py#L23-L24)

```python
JEV_ACCEPT_THRESHOLD = 0.61
JEV_REJECT_THRESHOLD = 0.0
```

Estos límites predeterminados separan aceptación, incertidumbre y rechazo.

#### Por qué la abstención afecta al documento completo

Supóngase que un texto contiene dos candidatos, uno con 0,92 y otro con 0,42. Aceptar solo el primero haría desaparecer la incertidumbre del segundo. NCrisis detiene la selección y deja constancia de la duda. Si el léxico no identificó ninguno, la pregunta pasa a ser si el reporte es relevante. Una respuesta afirmativa se marca como caso fuera del léxico: no se inventan posiciones.

Este servicio remoto es opcional. El estudio de mensajes de redes sociales mide la decisión de relevancia y no la calidad de la conversación en español.

#### Jev: aceptación, rechazo y abstención

Una sola respuesta incierta detiene la selección de todo el documento. La Figura 17 muestra el tratamiento de las respuestas que entrega el proveedor.

**[Figura 17. Control de respuestas y aplicación de los umbrales por candidato](NCrisis-Final-Report.pdf#page=32)**

![Control de respuestas y aplicación de los umbrales por candidato](assets/diagramas/ncrisis-13.png)

*Nota.* El diagrama sigue la ruta con candidatos léxicos. El servicio remoto devuelve un valor por pregunta. NCrisis valida las claves, el tipo de respuesta y el intervalo numérico antes de decidir.

**Código** · [`src/ncrisis/providers.py`, línea 204](../src/ncrisis/providers.py#L204)

```python
if any(answer['decision'] == 'uncertain' for answer in decisions.values()):
```

El control comprueba todas las decisiones antes de conservar candidatos. Una respuesta incierta basta para interrumpir la selección.

#### Efecto de una respuesta incierta

Si una probabilidad está estrictamente entre cero y 0,61, NCrisis se abstiene sobre el documento completo. Si no hay incertidumbre, acepta cada candidato con valor igual o mayor que 0,61 y rechaza los de valor cero. Sin candidatos, formula una pregunta de relevancia general. Una respuesta positiva indica un evento fuera del léxico y no crea una mención. El proyecto evalúa las respuestas del servicio, sin acceso al entrenamiento interno del proveedor.

### Corpus y procedimiento de evaluación

Los 240 reportes se ordenaron por número. Los 120 más recientes (17321–17589) se usaron para desarrollar los patrones y los 120 anteriores (13001–17320), para probarlos. Los extremos indican los números mínimo y máximo de la muestra, no una serie continua. La prueba retrospectiva no demuestra rendimiento sobre reportes futuros.

Las etiquetas proceden del documento, una estrategia llamada *supervisión distante*. El título aporta el peligro, el distrito y el departamento. La tabla de ubicación o, en su defecto, la de daños con una sola provincia aporta la provincia. El extractor solo recibió descripción y contexto. Se comparó la versión previa a los patrones en español con la versión actual sobre los mismos textos.

## Resultados

### Validación con reportes del COEN

La Tabla 5 muestra 69 aciertos adicionales de tipo. Sin embargo, en 23 de los 116 casos también apareció otra clase. Un relato puede describir lluvia e inundación, por lo que la etiqueta adicional no constituye por sí sola un error. La cobertura cuenta si se encontró lo esperado y no penaliza el resto. Para calcular precisión de extracción haría falta revisar todas las predicciones.

**Tabla 5. Cobertura por campo en los 120 reportes de prueba sin título**

| **Campo** | **Antes** | **Con patrones** | **Cobertura final** |
| --- | --- | --- | --- |
| Tipo esperado | 47/116 | 116/116 | 100,0 % |
| Distrito | 0/119 | 109/119 | 91,6 % |
| Provincia | 0/113 | 106/113 | 93,8 % |
| Departamento | 0/119 | 28/119 | 23,5 % |

*Nota.* El denominador solo incluye registros con referencia para el campo. Cuatro peligros quedaron fuera de la clasificación de seis tipos. Datos de indeci-evaluation.json.

### ¿Por qué se recuperaron tan pocos departamentos?

Se revisaron los 119 casos con departamento de referencia. Para cada uno se buscó el nombre completo como una secuencia delimitada por bordes de palabra, sin distinguir mayúsculas ni tildes. Se contrastó esa presencia literal con la lista de lugares que el extractor asoció a menciones de evento. La Figura 18 separa las dos causas observables del resultado.

**[Figura 18. Presencia del nombre y recuperación del departamento sin leer el título](NCrisis-Final-Report.pdf#page=34)**

*Nota.* Elaboración propia a partir de indeci-departments.json. Cada barra cuenta reportes sobre los mismos 119 casos. Los dos primeros grupos suman los 103 textos que contenían el nombre. Los 16 restantes no presentaron coincidencia literal con este método.

**Código** · [`src/ncrisis/evaluation.py`, líneas 306–307](../src/ncrisis/evaluation.py#L306-L307)

```python
counter['labeled'] += 1
counter['found'] += _place_key(gold[level]) in found
```

El contador suma aciertos solo si el nombre esperado figura entre los lugares extraídos.

#### Lectura de un caso real

En el reporte 17203, el incendio ocurrió en Omate. El nombre Moquegua aparece en el contexto como parte del nombre del centro regional que informó sobre el hecho (INDECI, 2026). El extractor no lo devolvió como lugar del evento. Reconocer una institución y ubicar un incendio son tareas distintas.

De los 91 nombres no recuperados, 75 sí estaban escritos. La primera mejora debería distinguir el lugar afectado de la institución informante y de otros topónimos homónimos. Repetir la búsqueda con un diccionario sin evaluar el papel de cada nombre podría aumentar la cobertura y reducir la precisión.

### Ordenar antecedentes y recomendar pares

En esta prueba se incluyó el título. Cada reporte se comparó con los de número menor de su partición. Dos documentos se consideraron relacionados si estaban conectados por citas directas o encadenadas. Las citas sirvieron como referencia, no como entrada del puntaje. Se obtuvieron $120\times119/2=7 140$ pares, de los que 42 estaban conectados.

#### ¿Qué documento conviene leer primero?

Solo 23 consultas tenían algún antecedente conectado. *Hits@1* mide la proporción con uno de ellos en primer lugar. El rango recíproco medio (MRR) promedia el inverso de la primera posición correcta: el primer lugar aporta 1 y el segundo, 0,5. Un empate con un candidato no conectado cuenta en contra del acierto.

**Tabla 6. Efecto de añadir la hora de ocurrencia al texto con título**

| **Entrada** | **Hits@1** | **MRR** | **Pares fuertes** | **Discrepancias** |
| --- | --- | --- | --- | --- |
| Texto | 22/23 | 0,957 | 0 | No aplica |
| Texto y hora | 22/23 | 0,957 | 31 | 5 |

*Nota.* El ordenamiento considera consultas. La recomendación aplica el umbral de 0,86 a cada par elegible. Fuente: indeci-evaluation.json.

#### ¿Cuántos pares superan el umbral?

Sin hora, el máximo posible de la fórmula es 0,80, incluso si el texto y el lugar coinciden por completo. Por ello, en la primera fila de la Tabla 6 no hay pares fuertes. Añadir la hora mantuvo el acierto en primera posición y permitió recomendar 31 pares. De estos, 26 coincidieron con las citas (83,9 %) y 5 discreparon (16,1 %). Se recuperaron 26 de los 42 vínculos de referencia (61,9 %); quedaron 16 sin recomendación fuerte.

### Validación funcional del asistente

Se ejecutaron cuatro consultas controladas en bases temporales. Se utilizó el extractor léxico, sin historial, generación ni llamadas externas. La Tabla 7 resume las respuestas observadas el 17 de diciembre de 2026. El Anexo A permite repetir el ensayo.

**Tabla 7. Efecto de la ubicación, la fecha y el número de reportes**

| **Entrada** | **Citas** | **Salida observada** |
| --- | --- | --- |
| Puno, un parte fechado | 1 | Respuesta respaldada: 12 viviendas. |
| Puno, dos partes con la misma hora | 2 | Aviso de cifras diferentes: 15 y 12 viviendas. No se informa un total. |
| Cusco, mismos partes de Puno | 0 | Mensaje de evidencia insuficiente. No se trasladan las cifras a Cusco. |
| Puno, ambos sin fecha | 2 | Ambas cifras por separado, sin aviso de conflicto. |

*Nota.* Casos sintéticos de assistant-puno.json. La última fila se ejecutó con una base nueva y sin hora de ocurrencia en ninguno de los registros.

#### Qué demuestra la prueba

La última respuesta conserva las citas, pero no advierte que falta un dato necesario para comparar los balances. Una mejora concreta es mostrar «fecha insuficiente para comparar» cuando coincidan el tipo, la unidad y el lugar, y las cantidades difieran. El caso sin fecha debería conservar ambas citas y activar ese aviso sin afirmar que se trata del mismo incidente.

También se ejecutaron 15 pruebas del asistente y de la interfaz de programación (API); todas pasaron. Una prueba sustituye al generador por una función que falla si se invoca ante cifras conflictivas. Otras simulan semejanzas para comprobar los filtros. Estos controles verifican comportamiento, no la calidad lingüística de MiniLM o Qwen en condiciones reales.

### Contraste con los catálogos de sismos

Los archivos *linking-evaluation.json* y *link-calibration.json* documentan las comparaciones entre USGS y GDACS. En un catálogo sísmico, dos identificadores de la misma fuente distinguen eventos. En el COEN pueden ser actualizaciones de un mismo hecho.

En la comparación USGS–GDACS se descartaron también pares separados por más de 300 km o por más de una hora de origen. Para construir la referencia se usó una regla más estricta: distancia máxima de 50 km y diferencia temporal máxima de 120 segundos. La hora participa tanto en la referencia como en una variante del puntaje. Esta dependencia limita la interpretación.

En una primera muestra de 130 documentos, reconocer títulos de distancia como «36 km WNW of Ollagüe, Chile» y corregir la comparación horaria elevó la proporción de primeras posiciones correctas de 0,333 a 0,958 en 24 consultas con hora. Los textos con lugar recuperado pasaron de 24 a 108. La calibración posterior utilizó otros períodos de evaluación.

**Tabla 8. Umbral de 0,46 en dos períodos de 2026 con hora de origen**

| **Medida** | **Julio a septiembre** | **Octubre y noviembre** |
| --- | --- | --- |
| Registros de ambas fuentes | 3 818 | 2 587 |
| Pares tras los filtros | 2 731 | 2 461 |
| Positivos de referencia | 1 536 | 1 093 |
| Recomendaciones (errores) | 1 304 (14) | 878 (7) |
| Sensibilidad | 84,0 % | 79,7 % |
| Cota superior del error | 1,7 % | 1,5 % |

*Nota.* Se eligió el umbral en el primer período y se verificó en el segundo. Con 0,86 no se recomendó ningún par. Datos de link-calibration.json.

La Tabla 8 muestra que 871 de 878 recomendaciones coincidieron con la referencia. El umbral de 0,46 alcanzó el objetivo del 5 % solo en esta combinación de fuentes con hora. No hay base para transferirlo al Perú.

### Contraste con mensajes de redes sociales

En CrisisLexT26, los mensajes se relacionan con una crisis concreta (Olteanu et al., 2015). En Disasters on Social Media, integrado en CrisisBench (Alam et al., 2021), se evalúa la relación general con desastres. Una noticia sobre otro sismo puede ser pertinente para un monitor general y ajena a la crisis específica.

**Tabla 9. Decisiones de Jev en los mismos 1 710 mensajes de prueba**

| **Resultado** | **Regla anterior** | **Regla actual** |
| --- | --- | --- |
| Umbrales de aceptación y rechazo | 0,90 y 0,10 | 0,61 y 0,00 |
| Aceptaciones correctas | 28 de 28 | 78 de 79 |
| Rechazos erróneos | 114 de 646 | Sin rechazos |
| Mensajes sin decisión | 1 036 | 1 631 |
| Cobertura de decisiones | 39,4 % | 4,6 % |
| Cota superior del error al aceptar | 10,2 % | 5,9 % |

*Nota.* En la regla actual no hubo rechazos, por lo que no se puede estimar una tasa de error de rechazo. Fuente: jev-calibration-dsm.json.

En desarrollo hubo 59 aceptaciones correctas de 59. En prueba, la Tabla 9 muestra el costo de reducir los falsos rechazos: quedaron 595 mensajes más sin decisión. De las 1 631 abstenciones, 1 409 reflejan incertidumbre y 222 corresponden a mensajes que el proveedor consideró relevantes sin un candidato léxico. La cota de 5,9 % excedió la meta del 5 %. No se reajustó el umbral con la prueba.

En CrisisLexT26 se observaron 42 discrepancias en 450 aceptaciones; 40 correspondían a otros sismos. La línea base léxica obtuvo F1 de 0,612 en CrisisLexT26 y 0,311 en DSM. Estas cifras se refieren a la relevancia de mensajes y no permiten calificar la extracción de lugares peruanos.

## Discusión

### Análisis crítico de los desacuerdos

La Figura 19 muestra por qué cuatro de las cinco discrepancias de la Tabla 6 no necesariamente representan cuatro fallas independientes. El reporte 17270 de Sapillica cita al 17251 de Chongoyape; los siguientes heredan esa conexión.

**[Figura 19. Cadena de citas y antecedente propuesto en Sapillica](NCrisis-Final-Report.pdf#page=38)**

*Nota.* Cada flecha continua apunta al reporte citado. La discontinua indica el antecedente que el sistema propuso para los cuatro partes de Sapillica, sin corregir la fuente.

**Código** · [`src/ncrisis/evaluation.py`, líneas 335–336](../src/ncrisis/evaluation.py#L335-L336)

```python
for cited in report.get('previous', []):
    parent[root(report['number'])] = root(cited)
```

Cada cita une dos reportes en un grupo; una referencia dudosa puede afectar a toda la cadena.

La posible errata requiere cotejar los originales. El quinto par, 17304 y 017292, comparte provincia y hora, pero menciona distritos distintos de Pasco: Chaupimarca y Simón Bolívar. Conviene verificar si el episodio afectó a ambos.

#### Incertidumbre de la política de revisión

El criterio exigía una cota superior unilateral del 95 % para el error no mayor del 5 %, según el método binomial de Clopper y Pearson (1934). Con 18 pares positivos en desarrollo no se seleccionó un umbral. En prueba, la regla fija de 0,86 tuvo una cota del 31,0 % (5/31 discrepancias). Como varios pares comparten reportes, la independencia binomial es discutible. El siguiente estudio debería separar y analizar incidentes completos.

### Aplicación práctica e innovación

#### Una decisión durante el cambio de turno

Una analista de defensa civil necesita reconstruir el último balance antes de informar a su relevo. Importa los partes, consulta por lugar y unidad, abre los dos fragmentos y comprueba la hora de ocurrencia, la hora de publicación y el número de actualización. Una fecha de publicación posterior, por sí sola, no acredita que se esté corrigiendo el balance anterior.

Si ambos documentos se refieren al mismo incidente, la analista registra el vínculo y su justificación. Si describen zonas distintas, los mantiene separados. Si falta la fecha, deja constancia de la incertidumbre y solicita el original. En los tres casos las cantidades permanecen asociadas a sus fuentes. El Anexo B ilustra este recorrido con capturas de la aplicación.

#### Aporte y posibilidad de adaptación

El aporte de NCrisis consiste en combinar los patrones administrativos peruanos, la separación de datos declarados y extraídos, y la consulta conversacional con revisión documentada. Esta combinación permite detectar un desacuerdo desde la pregunta del usuario y seguirlo hasta el fragmento que lo originó.

Para integrar un boletín regional se adaptaría primero el conector para separar el encabezado del relato. Después se incorporarían las expresiones geográficas locales y se compararían los resultados con una muestra anotada por dos personas. Se conservaría el registro de versiones y se volvería a evaluar el umbral con incidentes del nuevo organismo.

#### Límites de uso

La aplicación se sirve en la propia computadora y verifica el origen de las operaciones que cambian datos. No dispone de autenticación para varios usuarios ni de anonimización automática. Antes de compartir reportes sensibles se requiere un procedimiento de revisión de datos personales. Tampoco se evaluaron la priorización de emergencias ni la extracción de relaciones causales.

## Conclusiones y mejoras prioritarias

### Extracción y procedencia

Separar el relato de los campos del título permitió medir qué recupera realmente el extractor. Los patrones elevaron la cobertura de tipo de 47 a 116 aciertos sobre 116 casos evaluables. La dificultad principal se observó en el departamento: hubo 75 nombres escritos que no se recuperaron como lugares. Antes de ampliar las reglas se debe anotar si cada nombre identifica la zona afectada, una institución u otro referente.

### Identidad y revisión

El primer antecedente coincidió con la referencia en 22 de 23 búsquedas. Al recomendar pares se observaron cinco discrepancias entre 31 propuestas y quedaron 16 vínculos de referencia sin recomendación fuerte. La utilidad mejor sustentada es orientar la lectura. Una validación futura deberá reservar incidentes completos para prueba, resolver los desacuerdos entre dos anotadores y medir precisión y sensibilidad por región.

### Consulta conversacional

En Puno, la fecha cambió tanto el puntaje de vinculación como la advertencia del asistente. Cuando se omitió, el sistema todavía mostró las dos cifras sin indicar que no podía compararlas. La prioridad es incorporar ese aviso y comprobarlo con preguntas que incluyan datos faltantes, negaciones y cambios de unidad. Después debe medirse qué proporción de respuestas queda íntegramente respaldada por las citas, con evaluación humana independiente.

### Transferencia entre fuentes

El criterio de error se alcanzó en el contraste sísmico, pero no en las aceptaciones de Jev ni en la vinculación peruana. Los tres estudios responden preguntas distintas. Cada nueva fuente necesita su propia validación antes de modificar la política de revisión.

## Referencias

Alam, F., Sajjad, H., Imran, M., & Ofli, F. (2021). CrisisBench: Benchmarking crisis-related social media datasets for humanitarian information processing. *Proceedings of the International AAAI Conference on Web and Social Media, 15*(1), 923–932. <https://doi.org/10.1609/icwsm.v15i1.18115>

Clopper, C. J., & Pearson, E. S. (1934). The use of confidence or fiducial limits illustrated in the case of the binomial. *Biometrika, 26*(4), 404–413. <https://doi.org/10.1093/biomet/26.4.404>

Instituto Nacional de Defensa Civil. (s. f.). *Catálogo de medios del portal institucional* [Base de datos]. Recuperado el 15 de diciembre de 2026, de <https://portal.indeci.gob.pe/wp-json/wp/v2/media>

Instituto Nacional de Defensa Civil. (2026, 10 de diciembre). *Incendio forestal en el distrito de Omate, Moquegua* (Reporte complementario n.º 17203). <https://portal.indeci.gob.pe/wp-content/uploads/2026/12/REPORTE-COMPLEMENTARIO-N.o-17203-10DIC2026-INCENDIO-FORESTAL-EN-EL-DISTRITO-DE-OMATE-MOQUEGUA-2.pdf>

Olteanu, A., Vieweg, S., & Castillo, C. (2015). What to expect when the unexpected happens: Social media communications across crises. En *Proceedings of the 18th ACM Conference on Computer Supported Cooperative Work & Social Computing* (pp. 994–1009). Association for Computing Machinery. <https://doi.org/10.1145/2675133.2675242>

Qwen Team. (2024). *Qwen2.5-0.5B-Instruct* [Modelo de lenguaje]. Hugging Face. <https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct>

Reimers, N., & Gurevych, I. (2019). Sentence-BERT: Sentence embeddings using Siamese BERT-networks. En K. Inui, J. Jiang, V. Ng, & X. Wan (Eds.), *Proceedings of the 2019 Conference on Empirical Methods in Natural Language Processing and the 9th International Joint Conference on Natural Language Processing (EMNLP-IJCNLP)* (pp. 3982–3992). Association for Computational Linguistics. <https://doi.org/10.18653/v1/D19-1410>

Reimers, N., & Gurevych, I. (2020). Making monolingual sentence embeddings multilingual using knowledge distillation. En B. Webber, T. Cohn, Y. He, & Y. Liu (Eds.), *Proceedings of the 2020 Conference on Empirical Methods in Natural Language Processing (EMNLP)* (pp. 4512–4525). Association for Computational Linguistics. <https://doi.org/10.18653/v1/2020.emnlp-main.365>

Sentence Transformers. (s. f.). *Paraphrase-multilingual-MiniLM-L12-v2* [Modelo de representación de oraciones]. Hugging Face. <https://huggingface.co/sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2>

## Anexo A. Protocolo para comprobar los resultados

### Ensayo de Puno

1. Usar una base vacía. Seleccionar análisis y consulta léxicos, sin historial ni generación. Registrar como sintético «Inundación en Puno: 12 viviendas afectadas.» con hora de ocurrencia 2026-12-14T09:00:00Z.

1. Analizar el texto y preguntar «¿Cuántas viviendas se reportan en Puno?». Incorporar otro registro con identidad distinta, la misma hora y 15 en vez de 12. Repetir la pregunta y luego sustituir Puno por Cusco.

1. En una segunda base, cargar y analizar los dos textos sin hora de ocurrencia. Repetir la consulta de Puno. Contrastar el estado, las citas y las cantidades con la Tabla 7 y el archivo assistant-puno.json.

### Auditoría del corpus peruano

En la copia local de 240 reportes, ordenar por número entero y tomar los primeros 120. Excluir el título al extraer; comparar cada campo con su referencia disponible. Para el departamento, normalizar el nombre y el relato por igual, sin tildes ni distinción de mayúsculas. Buscar el nombre completo con límites de palabra y contrastarlo con los lugares extraídos. El archivo indeci-departments.json conserva el número de reporte y los dos indicadores por caso.

Para vincular, incluir el título, formar los pares por número dentro de cada mitad y repetir con y sin hora. Contrastar los resultados con indeci-evaluation.json. Una descarga posterior puede cambiar la muestra. Los archivos de evidencia permiten auditar los conteos; no sustituyen los PDF originales.

### Comprobaciones técnicas

Se ejecutó *python -m pytest tests/test_assistant.py tests/test_api.py -q*. Las 15 pruebas son una verificación focalizada. Los estudios complementarios se documentan en linking-evaluation.json, link-calibration.json y los archivos de calibración de Jev dentro de *reports/evidence/*.

## Anexo B. Recorrido por la aplicación

Las Figuras B1 a B8 son capturas propias del 14 de diciembre de 2026, anteriores al conector peruano. Ilustran la interfaz con 204 registros internacionales y dos partes ficticios de Lima. Los fragmentos explican las operaciones de la versión actual; las capturas documentan una ejecución anterior.

**[Figura B1. Inicio con el registro vacío](NCrisis-Final-Report.pdf#page=44)**

![Inicio con el registro vacío](assets/v2-first-run-desktop-crop.png)

*Nota.* Al no haber documentos, el sistema ofrece descargar fuentes o agregar textos propios. La ausencia de resultados describe el contenido local, no la situación de emergencia.

**Código** · [`src/ncrisis/static/app.js`, líneas 181–183](../src/ncrisis/static/app.js#L181-L183)

```javascript
const hasDocs = counts.documents > 0;
const hasPending = counts.pending > 0;
const hasMentions = counts.mentions > 0;
```

La interfaz distingue los documentos guardados, los pendientes de análisis y las menciones ya obtenidas.

### Cómo leer el estado inicial

Con cero documentos, la primera tarea es cargar material. Si ya hay documentos pendientes, corresponde analizarlos antes de buscar menciones. Esta distinción evita interpretar una pantalla vacía como una respuesta sobre el territorio.

**[Figura B2. Resultado de la consulta a fuentes externas](NCrisis-Final-Report.pdf#page=45)**

![Resultado de la consulta a fuentes externas](assets/v2-sources-desktop.png)

*Nota.* Tras solicitar datos de USGS y GDACS, la aplicación separa los registros importados de duplicados y rechazos. ReliefWeb aparece inactivo y no contribuye al total.

**Código** · [`src/ncrisis/sources.py`, líneas 340–343](../src/ncrisis/sources.py#L340-L343)

```python
if status == 'inserted':
    ids.append(identifier)
else:
    duplicates += 1
```

Los registros nuevos se añaden a la lista de identificadores. Los duplicados se cuentan por separado.

### Qué verificar tras la descarga

Comparar los registros recibidos, insertados, duplicados y rechazados permite explicar por qué el total local puede crecer menos que el número de resultados devueltos por un portal. Si se repite la consulta, un documento sin cambios no debería contarse como nuevo.

**[Figura B3. Composición del conjunto de demostración](NCrisis-Final-Report.pdf#page=45)**

![Composición del conjunto de demostración](assets/v2-datasets-desktop-crop.png)

*Nota.* La aplicación agrupa documentos por procedencia: 104 de USGS, 100 de GDACS y 2 de demostración. El total de 206 corresponde a documentos, no a incidentes únicos.

**Código** · [`src/ncrisis/store.py`, líneas 110–111](../src/ncrisis/store.py#L110-L111)

```sql
SELECT source_namespace AS source, count(*) AS documents,
count(DISTINCT source_id) AS records, sum(lat IS NOT NULL) AS mapped,
```

La consulta cuenta documentos, identificadores distintos y registros con latitud por fuente.

### Cómo comprobar el total

La suma de 104, 100 y 2 da 206. El primer conteo corresponde a filas de la base; el segundo distingue identificadores dentro de cada fuente. Ninguno determina por sí mismo cuántas emergencias ocurrieron: dos fuentes pueden describir el mismo hecho.

**[Figura B4. Resumen de la misma base en computadora y teléfono](NCrisis-Final-Report.pdf#page=46)**

![Vista de escritorio](assets/v2-overview-desktop.png)

![Vista móvil](assets/v2-overview-mobile-375.png)

*Nota.* Al procesar los 206 documentos, el mapa muestra los 204 con coordenadas de fuente. El panel registra 31 revisiones pendientes: 30 pares internacionales y un par ficticio. La ausencia de un punto no equivale a ausencia de un reporte.

**Código** · [`src/ncrisis/static/field.js`, líneas 9–11](../src/ncrisis/static/field.js#L9-L11)

```javascript
const key = `${p.lat},${p.lon}`;
if (!groups.has(key)) groups.set(key,[]);
groups.get(key).push(p);
```

La clave combina latitud y longitud. Varios documentos pueden compartir un mismo punto.

El mapa sirve para localizar registros que ya tienen coordenadas. Para comprobar qué afirma cada parte, se abre el detalle del documento (Figura B5) y se contrasta con el candidato de la Figura B6.

**[Figura B5. Procedencia de un registro del catálogo sísmico](NCrisis-Final-Report.pdf#page=47)**

![Procedencia de un registro del catálogo sísmico](assets/v2-document-detail-desktop.png)

*Nota.* Al seleccionar el registro, el panel muestra las coordenadas recibidas y el enlace al original. La ubicación declarada por el catálogo no se contabiliza como un hallazgo del extractor.

**Código** · [`src/ncrisis/static/app.js`, línea 493](../src/ncrisis/static/app.js#L493)

```javascript
const original=externalLink(d.metadata?.source_url,t('detail.openOriginal'));
```

El enlace al original se construye con la dirección conservada en los metadatos.

### Qué debe contrastar el analista

Primero se abre el enlace y se comprueban la hora, las coordenadas y el identificador. Después se revisa si el texto describe el mismo lugar. Si el enlace falta, la ficha local permite leer el registro, pero no sustituye la consulta del original.

**[Figura B6. Comparación de dos alertas sobre Chile](NCrisis-Final-Report.pdf#page=47)**

![Comparación de dos alertas sobre Chile](assets/v2-review-pair-desktop.png)

*Nota.* El panel enfrenta una alerta de GDACS y un registro de USGS. El valor 0,291 corresponde al puntaje de esa ejecución histórica. El analista contrasta hora y lugar antes de justificar su decisión.

**Código** · [`src/ncrisis/nlp.py`, línea 155](../src/ncrisis/nlp.py#L155)

```python
score = round(0.2 + 0.3*similarity + 0.3*place + 0.2*time_match, 3)
```

La puntuación combina semejanza textual, coincidencia de lugar y compatibilidad horaria.

### Por qué se conserva la decisión humana

La semejanza entre dos textos aporta solo una parte del puntaje. La vista permite contrastar los dos originales antes de aceptar o descartar el vínculo. La captura conserva el valor histórico; para recalcularlo habría que usar los mismos textos, horas y versión del sistema.

**[Figura B7. Recuperación de citas para una consulta sobre Chile](NCrisis-Final-Report.pdf#page=48)**

![Recuperación de citas para una consulta sobre Chile](assets/v2-assistant-desktop-crop.png)

*Nota.* La pregunta recupera cuatro citas de dos fuentes. El borrador no supera la verificación y se omite. Los extractos se conservan para que el lector pueda revisar lo informado.

**Código** · [`src/ncrisis/assistant.py`, líneas 196–197](../src/ncrisis/assistant.py#L196-L197)

```python
for i, source in enumerate(sources, 1):
    summary.append(f'[{i}] ' + observation(source, es))
```

El asistente numera las observaciones antes de intentar generar un borrador.

### Cómo interpretar una respuesta sin borrador

La numeración permite relacionar cada afirmación con su fuente. Si la reformulación no supera los controles, los fragmentos originales siguen disponibles. Esa salida es distinta de una búsqueda sin evidencia, en la que no hay pasajes que citar.

**[Figura B8. Dos balances ficticios sobre una inundación en Lima](NCrisis-Final-Report.pdf#page=49)**

![Dos balances ficticios sobre una inundación en Lima](assets/v2-assistant-conflict-desktop-crop.png)

*Nota.* Ante la pregunta por viviendas, las citas del mismo día indican 12 y 15. El aviso explica por qué se mantienen separados ambos balances. El usuario puede abrir cada documento antes de decidir si uno actualiza al otro.

**Código** · [`src/ncrisis/assistant.py`, líneas 154–155](../src/ncrisis/assistant.py#L154-L155)

```python
        counts[key].add(value['quantity'])
return any(len(values) > 1 for values in counts.values())
```

Dos cantidades distintas dentro del mismo grupo activan el aviso, aunque todavía no se conozca el total.

### Qué falta para consolidar el balance

Se debe comprobar si el segundo parte actualiza el primero o cubre otro sector. En el ensayo de Puno se retiraron las fechas para aislar su efecto: las dos citas siguieron visibles, pero el aviso desapareció. La ausencia del aviso no demuestra que las cifras concuerden.

## Anexo C. Correspondencia con la rúbrica del proyecto final

La Tabla C1 vincula cada criterio con una evidencia observable. La referencia es la rúbrica de evaluación del proyecto final de Procesamiento de Lenguaje Natural proporcionada en clase. Cada criterio pesa 2,5 puntos, para un total de 20.

**Tabla C1. Localización de la evidencia en el informe**

| **Criterio** | **Evidencia para la evaluación** | **Página** |
| --- | --- | --- |
| Informe y redacción | Resumen, conceptos definidos, referencias y glosario de términos y siglas. | 4, 13, 41 |
| Problema | Riesgo de duplicar daños, usuario, pregunta y delimitación del estudio. | 12 |
| Objetivos | Objetivo general, cinco objetivos verificables, responsable y recursos. | 12 |
| Diseño | Arquitectura, roles, entradas y gestión de versiones. | 14–16 |
| Implementación del modelo de PLN | Aprendizaje, calibración, extracción, vinculación y diagramas de cada motor. | 19–31 |
| Validación y análisis crítico | Comparación de patrones, auditoría de errores, pruebas del asistente y contrastes por fuente. | 32–38 |
| Aplicación práctica e innovación | Decisión de turno, revisión con evidencia, adaptación regional y capturas. | 39, 44 |
| Conclusiones | Resultados por objetivo, límites y propuestas con criterios de comprobación. | 40 |

La matriz permite localizar la evidencia; la calificación corresponde al evaluador.
