# Informe de despliegue · Intermedia 3

**Antoni Bertran Velasco · Unit 17 · 3 de diciembre de 2026**

## 0. Resumen

La responsable de mantenimiento consulta la actividad prevista antes de confirmar la jornada.
Un lote diario prepara las previsiones; API y aplicación permiten revisarlas a demanda.
La emisión se simula a las 08:00 de Seúl, con observaciones hasta ayer.
El cómputo estimado en Google es 1,63 USD/mes antes de franquicias y servicios auxiliares.
La reducción histórica de exposición, 0,59 %, exige mantener el horario fijo y validar con datos recientes.

## 1. Quién lo usa, cuándo y por qué vía

La responsable decide entre ocho ventanas de dos horas, de 09:00 a 18:00. Se propone ejecutar el lote a las 07:45, tras verificar la carga anterior, y revisar resultados a las 08:00, siempre en `Asia/Seoul`. Estos horarios son supuestos del proyecto. Ninguna tarea urgente queda subordinada al modelo.

El lote deja un archivo auditable y evita un servicio permanentemente activo. La aplicación muestra alternativas para una persona; la API ofrece el mismo cálculo a otros sistemas. Se implementan ambas porque permiten demostrar continuidad entre análisis y uso, aunque para este volumen bastarían lote y aplicación. La ejecución comprobada es local; no se ha contratado nube ni programado una operación real.

## 2. Contrato de predicción

El usuario aporta fecha, hora y condición festiva confirmada. No debe calcular retardos ni enviar recuentos del propio día. La tabla histórica los recupera por clave; el pipeline calcula calendario y codificación. Cada consulta exige antecedentes completos y fecha de cierre de carga igual a ayer. La tabla disponible cubre octubre–noviembre de 2018: es una reproducción histórica, no una fuente actualizada.

| Entrada del modelo | Procedencia a las 08:00 | Control |
|---|---|---|
| `Date` | `fecha` del usuario, convertida a día/mes/año | Fecha existente y clave en tabla |
| `Hour` | `hora` del usuario | Entero de 9 a 17 |
| `Holiday` | `festivo` booleano del calendario confirmado | Solo `true` o `false` |
| `lag_168` | Misma hora siete días antes | Finito, no negativo |
| `lag_336` | Misma hora catorce días antes | Finito, no negativo |
| `previous_day_total` | Ayer, con 24 horas operativas | Completo y conocido antes de emisión |

Solicitud de ejemplo:

```json
{"fecha":"2018-10-06","hora":9,"festivo":false}
```

La respuesta contiene `alquileres_previstos`, fecha, hora, versión, fecha máxima del histórico y una banda orientativa. El valor se conserva sin redondear para asegurar igualdad entre rutas; la pantalla redondea únicamente su presentación. La banda usa el percentil 90 externo, 627,89 alquileres/hora: no garantiza cobertura futura. `/schedule` calcula nueve horas y ordena ocho ventanas. Muestra también el horario fijo, 10:00–12:00, y mantiene revisión humana.

## 3. Archivos y ejecución

Se utiliza Python 3.13.15, utilizado en la verificación; no se ha ejecutado Python 3.12. Las dependencias principales respetan los rangos del curso. `requirements.txt` fija las versiones probadas e incluye las herramientas de ejecución del notebook. La tarjeta avisa de diferencias de versión; si cambia scikit-learn, conviene reconstruir el modelo con el notebook.

Todos los comandos siguientes se ejecutan **desde `project/`**, dentro del entorno activado:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r deploy/requirements.txt
python -m deploy.serving --input deploy/sample_requests.csv --output deploy/evidence/batch_output.csv
```

Generar una clave nueva, sin incluirla en archivos compartidos:

```bash
export API_KEY="$(python -c 'import secrets; print(secrets.token_urlsafe(32))')"
python -m uvicorn deploy.api:app --host 127.0.0.1 --port 8000 --no-access-log
```

En otra terminal, activar el mismo entorno y volver a establecer la **misma** clave si se consulta la API. Para abrir solo la aplicación basta generar su propia clave y usarla en el panel lateral:

```bash
export API_KEY="$(python -c 'import secrets; print(secrets.token_urlsafe(32))')"
python -m streamlit run deploy/app.py --server.address 127.0.0.1 --server.headless true --browser.gatherUsageStats false
```

Abrir [la aplicación local](http://127.0.0.1:8501). Para reproducir las comprobaciones:

```bash
python -m deploy.verify
```

Con la API encendida y la misma clave exportada, una consulta manual sería:

```bash
curl -sS http://127.0.0.1:8000/predict \
  -H "Content-Type: application/json" -H "X-API-Key: $API_KEY" \
  -d '{"fecha":"2018-10-06","hora":9,"festivo":false}'
```

| Archivo | Función |
|---|---|
| `serving.py` | Contrato, consulta de antecedentes, `predict()`, ventanas y lote |
| `api.py` / `app.py` | API autenticada / interfaz de operaciones |
| `lookup.parquet` | Antecedentes, sin objetivo de la hora consultada |
| `model_card.json` | Versiones, huellas, métricas y restricciones |
| `sample_requests.csv` | 18 consultas de dos jornadas completas |
| `verify.py` | Igualdad numérica, controles de API y pruebas de interfaz |
| `../model.joblib` | Único modelo; nunca se copia dentro de `deploy/` |
| `../evaluation_support.py` | Carga y antecedentes idénticos a los del notebook |

## 4. Prueba de funcionamiento

La evidencia guardada compara las 18 respuestas con las predicciones congeladas del notebook. La diferencia máxima lote–notebook es 2,28 × 10⁻¹³ por serialización decimal; API–lote es cero. Se probó además el servidor Uvicorn real por HTTP. La aplicación se verificó con sus controles reales y su tabla: las sumas por ventana coinciden exactamente con `schedule()` y, por esa vía, con `predict()`.

| Petición incorrecta | Respuesta comprobada |
|---|---|
| Sin clave o clave errónea | 401, acceso rechazado |
| Hora 23 o fraccionaria | 422, hora inválida |
| Fecha 30 de febrero | 422, fecha inválida |
| Festivo como texto desconocido | 422, contrato inválido |
| Fecha actual sin histórico | 422, falta de antecedentes |
| Objetivo añadido a la petición | 422, campo adicional prohibido |
| Antecedentes incompletos | 422, mantener horario fijo |

Los detalles están en [verificacion.json](evidence/verificacion.json), [verificacion_HTTP.json](evidence/verificacion_HTTP.json), [solicitudes_rechazadas.csv](evidence/solicitudes_rechazadas.csv) y [batch_output.csv](evidence/batch_output.csv). Un cuerpo superior a 8 KiB devuelve 413; faltar configuración de clave devuelve 503. El lote valida todo antes de reemplazar atómicamente el archivo de salida, evitando resultados parciales.

![Aplicación ejecutada localmente](app.png)

[Vista de ventanas, advertencias y descarga](evidence/app_ventanas.jpg).

## 5. Seguridad y protección de datos

Solo personal autorizado debe usar la solución. La clave procede de `API_KEY`, exige al menos 24 caracteres y se compara sin revelar su contenido. No aparece en ejemplos, evidencias ni repositorio. La API local desactiva documentación pública y registros de acceso; los mensajes de validación no devuelven el cuerpo recibido. La aplicación también exige clave y desactiva telemetría de uso.

| Riesgo concreto | Control implementado | Control pendiente en nube |
|---|---|---|
| Robo de clave | Variable de entorno, sin secretos persistidos | Gestor de secretos, rotación y acceso individual |
| Interceptación | Escucha solo en el equipo local | TLS e identidad corporativa delante de las rutas |
| Saturación y facturación | Cuerpo limitado a 8 KiB; lotes ≤1.000 filas | Cuota, límite de instancias y limitación de frecuencia |
| Manipulación del modelo | Huellas verificadas de modelo y tabla | Publicación firmada y permisos de solo lectura |
| Ejecución mediante joblib ajeno | Solo artefactos revisados del proyecto | Cadena de suministro revisada; nunca cargas de usuarios |
| Predicción sin antecedentes | Fecha de cierre, valores finitos y rechazo | Validación diaria y alerta de carga |
| Error de programación operativa | Aviso, horario fijo y aprobación humana | Seguimiento por grupo y registro de excepciones |

El CSV agregado no contiene personas identificables. Si se registran IP, cuentas o identificadores, habría que justificar finalidad, acceso y conservación conforme al RGPD; anonimizar no equivale simplemente a quitar nombres. La residencia europea sería una decisión de diseño para este piloto académico, no una obligación universal del RGPD. Se proponen Bélgica o Europa Occidental y retención de 30 días para metadatos mínimos, sin claves ni cuerpos, con revisión antes de incorporar datos personales. Un uso real en Corea requeriría revisar también su marco local. [Comisión Europea](https://commission.europa.eu/law/law-topic/data-protection/information-business-and-organisations/application-gdpr_en).

## 6. Nube y coste

Se propone Google Cloud Run Jobs para el lote y Cloud Run Services para API y aplicación, en `europe-west1`, sin instancias mínimas. Azure Container Apps Jobs y Container Apps, en Europa Occidental, son la alternativa. La aplicación mantendría conexiones WebSocket: su duración cuenta y debe medirse, no estimarse únicamente por inferencias. El escalado a cero implica arranque inicial y no garantiza respuesta inmediata.

La [calculadora oficial configurada](https://cloud.google.com/products/calculator/estimate-preview/CiQ1YzU3MzNkYi1lOTA1LTQ3ZGQtYThjYi04Yjk4NmU0OGU1NDMQAQ%3D%3D) devuelve **1,59 USD/mes** para el presupuesto conjunto a demanda. Se conserva [captura del cálculo](evidence/calculadora_google.jpg). Supone 1.000 interacciones/mes, unas 33/día, promedio presupuestado de un minuto facturable, concurrencia uno, 1 vCPU y 1 GiB. La estimación agrega dos servicios con el mismo tamaño; no duplica el tráfico. Es una envolvente de uso, no una medición de sesiones. Si las sesiones duran más, habrá que recalcular.

| Concepto | Uso mensual | Antes de franquicias |
|---|---|---|
| API y aplicación, Google | 60.000 vCPU-s y 60.000 GiB-s | 1,5904 USD; calculadora redondea 1,59 |
| Lote, Google | 30 × 60 s; 1 vCPU, 1 GiB | 0,036 USD, derivado de tarifa Jobs |
| Total de cómputo Google | 61.800 s por recurso | 1,6264 USD ≈ **1,63 USD** |
| Azure, mismo uso agregado | <180.000 vCPU-s, <360.000 GiB-s y <2 millones de peticiones | **0 USD de cómputo**, si la franquicia compartida está disponible |

Las tarifas Google consultadas son 0,000024 USD/vCPU-s y 0,0000025 USD/GiB-s para peticiones; Jobs, 0,000018 y 0,000002. Las franquicias podrían reducir también su cómputo a cero. No se presupone que una cuenta compartida tenga cuotas libres. Registro de imágenes, almacenamiento, transferencia, secretos, registros y programador quedan fuera de ese subtotal; se reservarían **5 USD/mes** para el piloto y se comprobaría la factura. Las fuentes y sus calculadoras se consultaron el 03/12/2026. [Google](https://cloud.google.com/run/pricing), [Azure](https://azure.microsoft.com/en-us/pricing/details/container-apps/).

El ahorro de cómputo no determina la elección: se prefiere Google por disponer de una estimación reproducible y un único entorno propuesto. No hay información económica para demostrar retorno; una reducción de exposición de solo 0,59 % no justifica afirmar rentabilidad aunque la infraestructura sea barata.

## 7. Arquitectura actualizada

```mermaid
flowchart LR
    A[CSV UCI local · REAL] --> B[Calidad y antecedentes comunes · REAL]
    B --> C[Notebook: búsqueda y evaluación · REAL]
    C --> D[model.joblib único + tarjeta · REAL]
    B --> E[lookup por fecha/hora · REAL]
    D --> F[serving.predict · REAL]
    E --> F
    F --> G[Lote CSV · REAL]
    F --> H[API FastAPI · REAL]
    F --> I[Aplicación Streamlit · REAL]
    G --> J[Responsable revisa · FLUJO PROPUESTO]
    I --> J
    K[Carga reciente + programador 07:45 · PENDIENTE] -.-> B
    L[Nube, TLS, identidad y monitorización · PENDIENTE] -.-> H
    L -.-> I
```

El prototipo ejecuta cada ruta de forma local. Ni la conexión diaria a operaciones ni el programador existen todavía. Una actualización validada reconstruiría los antecedentes mediante la función común y publicaría modelo, tabla y tarjeta coherentes, sin sustituir el archivo en mitad de una petición.

## 8. Límites y siguiente paso

Ridge conserva el resultado de la segunda entrega: MAE 265,33 frente a 342,36 semanal. Su mejora del 22,50 % no alcanza el objetivo de reducir exposición un 15 %: solo consigue 0,59 % en 55 días. Los festivos presentan MAE 769,37 con nueve horas de un único día. Los antecedentes semanales pueden prolongar actividad alta cuando aparece una caída inesperada; no hay información por estación, cierres futuros ni capacidad de equipos.

Si falta el servicio o la carga, se conserva el horario fijo, verificando disponibilidad real. La responsable sigue pudiendo descartar una alternativa por seguridad. No se imputa silenciosamente una carga fallida en producción. La lección 11 deberá vigilar MAE semanal y por grupo, cobertura, antigüedad de datos, percentil de errores, exposición, latencia, rechazos y costes. Reentrenar exige una versión nueva y validación reciente independiente; octubre–noviembre ya fueron vistos en la entrega anterior.

## 9. Referencias

- UCI Machine Learning Repository. (2020). *Seoul Bike Sharing Demand* [Conjunto de datos]. https://doi.org/10.24432/C5F62R
- Google Cloud. (s. f.). *Cloud Run pricing*. Recuperado el 3 de diciembre de 2026, de https://cloud.google.com/run/pricing
- Google Cloud. (2026, 3 de diciembre). *Cost estimate summary* [Calculadora configurada]. https://cloud.google.com/products/calculator/estimate-preview/CiQ1YzU3MzNkYi1lOTA1LTQ3ZGQtYThjYi04Yjk4NmU0OGU1NDMQAQ%3D%3D
- Google Cloud. (s. f.). *Using WebSockets*. https://docs.cloud.google.com/run/docs/triggering/websockets
- Microsoft Azure. (s. f.). *Azure Container Apps pricing*. Recuperado el 3 de diciembre de 2026, de https://azure.microsoft.com/en-us/pricing/details/container-apps/
- Comisión Europea. (s. f.). *Application of the GDPR*. https://commission.europa.eu/law/law-topic/data-protection/information-business-and-organisations/application-gdpr_en
- Scikit-learn developers. (s. f.). *Model persistence*. https://scikit-learn.org/stable/model_persistence.html
- Material docente de Unit 17. (s. f.). *The end-to-end project: Brief for model selection, evaluation and deployment (lesson 10)* [Enunciado facilitado]. [Copia local](../../fuentes/L03_PROJECT.md).
