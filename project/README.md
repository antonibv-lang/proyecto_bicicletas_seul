# Intermedia 2 — Modelo para planificar mantenimiento

Abrir **project-model.ipynb** desde esta carpeta y ejecutar «Restart kernel and run all» con el entorno del curso. No requiere descargas de datos ni paquetes adicionales. Los archivos acompañantes deben conservarse juntos.

El notebook sigue las secciones 0–13 de la plantilla del profesor, con 2.487 palabras de Markdown, gráficos Plotly y resultados guardados. La primera entrega se conserva en `project-brief.md`. No se han recibido aquí correcciones adicionales del profesor: si existen, habrá que incorporarlas antes de entregar.

## Archivos

- `project-model.ipynb`: entrega principal, ejecutada con salidas.
- `model.joblib`: pipeline entrenado hasta septiembre, con salidas no negativas.
- `model_features.py`: transformadores importables, necesarios también al cargar el modelo.
- `data/raw/SeoulBikeData.csv`: copia original UCI, sin modificar.
- `prediction-example.json`: ejemplo de entrada sin objetivo.
- `evidence/`: métricas, decisiones diarias, hipótesis, importancia, auditoría y versiones. Los gráficos HTML se abren sin conexión a Internet.
- `scripts/audit_data.py`: auditoría heredada de la primera entrega.

## Qué concluye

Ridge con históricos mejora el MAE diurno frente a la semana anterior en un 22,50 % (265,33 frente a 342,36 alquileres/hora). La reducción de actividad coincidente frente al horario fijo es solo del 0,59 % en 55 días elegibles. Se cumple el objetivo predictivo del 10 %, pero no el objetivo operativo del 15 %. Se recomienda mantener el horario fijo y probar la previsión en paralelo con datos recientes. No equivale a ahorro de viajes o dinero.

## Contrato de predicción

Una fila por fecha y hora del sistema, con estas columnas:

| Entrada | Significado |
|---|---|
| `Date` | Fecha `dd/mm/yyyy`. |
| `Hour` | Hora entera; uso operativo previsto: 9–17. |
| `Holiday` | `Holiday` o `No Holiday`, conocido al emitir. |
| `lag_168` | Alquileres de la misma hora hace siete días; nulo si estuvo cerrada o falta el dato. |
| `lag_336` | Misma hora hace catorce días, misma regla. |
| `previous_day_total` | Suma de ayer si las 24 horas fueron operativas; nulo en caso contrario. |

Emitir a las 08:00 con históricos cargados hasta ayer. No enviar el recuento actual, meteorología observada del día ni estado futuro de funcionamiento. El pipeline calcula calendario e imputación; el servicio que se construya en el bloque 4 deberá recuperar los antecedentes históricos. Las ausencias se imputan técnicamente, pero una incidencia de carga en producción debe activar la revisión o el horario fijo.

Ejemplo desde esta carpeta:

```python
import pandas as pd
import joblib
model = joblib.load('model.joblib')
request = pd.read_json('prediction-example.json')
print(model.predict(request))
```

El archivo joblib solo debe cargarse si procede de una fuente confiable. Usar las versiones de `evidence/versions.json`; scikit-learn no garantiza compatibilidad entre versiones. `requirements-reproduccion.txt` fija las versiones principales verificadas.

## Verificación y entrega

Se ha ejecutado completo en kernel nuevo, sin errores, en menos de un minuto. Ver `evidence/versions.json` para el entorno real de comprobación (Python 3.13); el curso declara Python 3.12 y las dependencias usadas respetan sus rangos, pero no se ha ejecutado aquí ese intérprete concreto.

La prueba octubre–noviembre no se usa para elegir modelo ni hiperparámetros; las secciones posteriores reutilizan predicciones congeladas. La exploración usa entrenamiento y las hipótesis se contrastan en entrenamiento/validación. No se ha subido a GitHub: copiar este `project/` al repositorio propio, conservar las salidas del notebook y enviar su enlace según el enunciado. Las fechas límite se anuncian en clase.
