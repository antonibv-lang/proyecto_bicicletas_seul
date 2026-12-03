"""Prueba reproducible de igualdad y rechazos; nunca imprime ni guarda la clave."""
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
import time

import numpy as np
import pandas as pd
from fastapi.testclient import TestClient
from streamlit.testing.v1 import AppTest
from .api import app
from .serving import HERE, Request, artifacts, batch, predict, read_requests, schedule

def main():
    os.environ['API_KEY']=secrets.token_urlsafe(32)
    headers={'X-API-Key':os.environ['API_KEY']}
    requests=read_requests(HERE/'sample_requests.csv')
    expected=pd.read_csv(HERE/'evidence/predicciones_notebook.csv')
    batch_result=batch(HERE/'sample_requests.csv',HERE/'evidence/batch_output.csv')
    batch_prediction=np.array([r['alquileres_previstos'] for r in batch_result])
    np.testing.assert_allclose(batch_prediction,expected.alquileres_previstos,rtol=0,atol=1e-10)
    client=TestClient(app)
    api_results=[]
    for r in requests:
        response=client.post('/predict',json=r.model_dump(),headers=headers)
        assert response.status_code==200,response.text
        api_results.append(response.json()['alquileres_previstos'])
    np.testing.assert_allclose(api_results,batch_prediction,rtol=0,atol=0)
    first=requests[0].model_dump()
    day={k:first[k] for k in ['fecha','festivo']}
    response=client.post('/schedule',json=day,headers=headers)
    assert response.status_code==200,response.text
    scheduled=response.json()
    for r in scheduled['horas']:
        assert r['alquileres_previstos']==predict({**day,'hora':r['hora']})['alquileres_previstos']
    # Cinco fallos exigidos, más controles de tipo, fuga y disponibilidad.
    cases=[
        ('Sin clave',first,{},401),
        ('Hora fuera de franja',{**first,'hora':23},headers,422),
        ('Fecha inexistente',{**first,'fecha':'2018-02-30'},headers,422),
        ('Festivo incorrecto',{**first,'festivo':'desconocido'},headers,422),
        ('Fecha sin antecedentes',{**first,'fecha':'2026-12-03'},headers,422),
        ('Clave incorrecta',first,{'X-API-Key':secrets.token_urlsafe(32)},401),
        ('Fuga: objetivo adicional',{**first,'Rented Bike Count':100},headers,422),
        ('Hora fraccionaria',{**first,'hora':9.5},headers,422),
    ]
    lookup=artifacts()[1]
    incomplete=lookup.loc[lookup[['lag_168','lag_336','previous_day_total']].isna().any(axis=1)]
    if len(incomplete):
        date,hour=incomplete.index[0]
        cases.append(('Carga incompleta',{'fecha':date,'hora':int(hour),'festivo':False},headers,422))
    invalid=[]
    for name,payload,h,status in cases:
        r=client.post('/predict',json=payload,headers=h)
        assert r.status_code==status,(name,r.status_code,r.text)
        invalid.append({'caso':name,'estado_HTTP':r.status_code,'respuesta':r.json()['detail']})
    oversized=client.post('/predict',content='x'*9000,headers=headers)
    assert oversized.status_code==413
    configured=os.environ.pop('API_KEY')
    assert client.post('/predict',json=first,headers=headers).status_code==503
    os.environ['API_KEY']=configured
    pd.DataFrame(invalid).to_csv(HERE/'evidence/solicitudes_rechazadas.csv',index=False)
    # La interfaz real llama a schedule -> predict. Probar widgets y tabla descargable.
    ui=AppTest.from_file(str(HERE/'app.py'),default_timeout=30).run()
    assert not ui.exception
    ui.text_input[0].set_value(os.environ['API_KEY']).run()
    assert not ui.exception,ui.exception
    days=expected[['fecha','festivo']].drop_duplicates().to_dict('records')
    for day in days:
        ui.selectbox[0].select(day['fecha'])
        ui.checkbox[0].set_value(day['festivo']).run()
        assert not ui.exception,ui.exception
        assert ui.metric[0].value=='10:00–12:00'
        assert len(ui.dataframe)==1
        ui_table=ui.dataframe[0].value
        planned=schedule(day)
        np.testing.assert_allclose(ui_table['Alquileres previstos / 2 h'],[r['alquileres_previstos'] for r in planned['ventanas']],rtol=0,atol=0)
        np.testing.assert_allclose([r['alquileres_previstos'] for r in planned['horas']],expected.loc[expected.fecha.eq(day['fecha']),'alquileres_previstos'],rtol=0,atol=1e-10)
    # Elegir un día sin carga completa muestra un rechazo visible, no cifras inventadas.
    if len(incomplete):
        ui.selectbox[0].select(str(incomplete.index[0][0])).run()
        assert len(ui.error)>0 and not ui.exception
    proof={'solicitudes':len(requests),'diferencia_maxima_lote_notebook':float(np.max(abs(batch_prediction-expected.alquileres_previstos.to_numpy()))),
           'diferencia_maxima_api_lote':float(np.max(abs(np.array(api_results)-batch_prediction))),
           'app_ventanas_iguales':True,'app_fechas_comprobadas':len(days),'rechazos_comprobados':len(invalid),'cuerpo_excesivo_HTTP':413,'sin_configuracion_HTTP':503}
    (HERE/'evidence/verificacion.json').write_text(json.dumps(proof,indent=2,ensure_ascii=False))
    print(json.dumps(proof,indent=2,ensure_ascii=False))

if __name__=='__main__':
    main()
