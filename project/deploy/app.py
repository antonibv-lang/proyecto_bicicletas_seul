"""Interfaz para la responsable: llama a la misma inferencia que lotes y API."""
import os
import secrets
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import pandas as pd
import plotly.express as px
import streamlit as st
from deploy.serving import artifacts, schedule, ServiceError

st.set_page_config(page_title='Ventanas de mantenimiento',page_icon='🚲',layout='wide')
st.markdown('''<style>
.stApp{background:#f5f7fa;color:#142d46}
.block-container{padding-top:2.5rem;max-width:1180px}
h1,h2,h3{letter-spacing:-.03em}
[data-testid="stMetric"]{background:white;border:1px solid #dfe7ef;padding:18px;border-radius:12px}
[data-testid="stMetricValue"]{color:#142d46;font-size:1.55rem}
[data-testid="stMetricLabel"]{color:#465d71}
</style>''',unsafe_allow_html=True)
st.caption('UNIT 17 / BICICLETAS COMPARTIDAS EN SEÚL')
st.title('Una ventana con menos actividad')
st.write('Compara franjas diurnas de dos horas antes de planificar el mantenimiento.')
st.warning('Demostración con datos de 2018. Mantener el horario fijo; las alternativas del modelo requieren revisión humana y una prueba con datos recientes.')
key=os.environ.get('API_KEY','')
if len(key)<24:
    st.error('Falta configurar la clave de acceso del servicio. Consulte el informe de despliegue.')
    st.stop()
with st.sidebar:
    st.header('Acceso de operaciones')
    entered=st.text_input('Clave de acceso',type='password')
    st.caption('Acceso local para personal autorizado. La clave no se guarda en el proyecto.')
if not secrets.compare_digest(entered.encode(),key.encode()):
    st.info('Introduce la clave de acceso en el panel lateral para consultar las previsiones.')
    st.stop()
try:
    _,lookup,card=artifacts()
except Exception:
    st.error('No se puede cargar el modelo verificado. Mantenga el horario fijo y revise la instalación.')
    st.stop()
dates=sorted(lookup.index.get_level_values('fecha').unique())
complete=lookup.reset_index().groupby('fecha')[['lag_168','lag_336','previous_day_total']].apply(lambda g:len(g)==9 and g.notna().all().all())
default_date=next((d for d in dates if complete.loc[d]),dates[0])
with st.sidebar:
    date=st.selectbox('Fecha histórica',dates,index=dates.index(default_date))
    holiday=st.checkbox('Es festivo',value=False)
    st.caption('Confirma el calendario de la fecha elegida. Emisión simulada a las 08:00, hora de Seúl.')
try:
    result=schedule({'fecha':date,'festivo':holiday})
except ServiceError as exc:
    st.error(str(exc));st.stop()
best=result['ventanas'][0]
a,b,c=st.columns(3)
a.metric('Horario fijo de referencia',f'{card["fixed_start"]:02d}:00–{card["fixed_start"]+2:02d}:00')
b.metric('Alternativa prevista',f'{best["inicio"]:02d}:00–{best["fin"]:02d}:00')
c.metric('Actividad prevista',f'{best["alquileres_previstos"]:,.0f} alquileres'.replace(',','.'))
st.caption(f'Modelo {card["familia"]} · versión {card["version"]} · antecedentes hasta {result["horas"][0]["datos_hasta"]}. Alquileres previstos del sistema completo, sin información por estación.')
hours=pd.DataFrame(result['horas'])
fig=px.line(hours,x='hora',y='alquileres_previstos',markers=True,template='plotly_white',title='Actividad prevista durante la jornada',labels={'hora':'Hora del día (Seúl)','alquileres_previstos':'Alquileres previstos por hora'})
fig.update_traces(line_color='#147c80',line_width=3)
fig.update_xaxes(dtick=1)
st.plotly_chart(fig,width='stretch',theme=None)
left,right=st.columns([1.2,1])
with left:
    st.subheader('Ventanas comparables')
    alternatives=pd.DataFrame(result['ventanas'])
    alternatives['Franja']=alternatives.apply(lambda r:f'{int(r.inicio):02d}:00–{int(r.fin):02d}:00',axis=1)
    st.dataframe(alternatives[['Franja','alquileres_previstos']].rename(columns={'alquileres_previstos':'Alquileres previstos / 2 h'}),hide_index=True,width='stretch')
with right:
    st.subheader('Antes de decidir')
    st.write('Confirma que el servicio está operativo, revisa las condiciones previstas y la disponibilidad del equipo. Las tareas urgentes quedan fuera de esta comparación.')
    st.write(f'El percentil 90 del error externo fue {card["error_absoluto_p90_externo"]:.0f} alquileres/hora. Es una referencia histórica y no garantiza la precisión de esta jornada.')
    st.caption('La reducción de actividad coincidente no mide viajes salvados ni ahorro de dinero. Los festivos requieren especial cautela por su escasa representación.')
st.download_button('Descargar previsiones de la jornada',hours.to_csv(index=False).encode(),file_name=f'previsiones_{date}.csv',mime='text/csv')
st.caption('Fuente: Seoul Bike Sharing Demand · UCI · CC BY 4.0. Proyecto académico de Antoni Bertran Velasco.')
