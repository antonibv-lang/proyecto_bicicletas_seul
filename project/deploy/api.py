"""API local autenticada. La configuración de red pública se deja al operador."""
import os
import secrets
from fastapi import FastAPI, Depends, Header, HTTPException, Request as HTTPRequest
from fastapi.responses import JSONResponse
from fastapi.exceptions import RequestValidationError
from .serving import Request, DayRequest, ServiceError, predict, schedule

app = FastAPI(title='Mantenimiento de bicicletas · Ensayo histórico', version='3.0.0',
              description='Respuestas de alquileres por hora; no autoriza cambios operativos.',
              docs_url=None, redoc_url=None, openapi_url=None)

def authorize(x_api_key: str | None = Header(default=None)):
    expected=os.environ.get('API_KEY','')
    if len(expected)<24:
        raise HTTPException(503,'Configure API_KEY con al menos 24 caracteres antes de usar el servicio.')
    if x_api_key is None or not secrets.compare_digest(x_api_key.encode(),expected.encode()):
        raise HTTPException(401,'Clave ausente o incorrecta.')

@app.middleware('http')
async def limit_body(request: HTTPRequest, call_next):
    if request.method == 'POST':
        # Leer por fragmentos limita también cuerpos sin Content-Length.
        body=b''
        async for chunk in request.stream():
            body += chunk
            if len(body)>8192:
                return JSONResponse(status_code=413,content={'detail':'Solicitud demasiado grande: máximo 8 KiB.'})
        request._body=body
    response=await call_next(request)
    response.headers['Cache-Control']='no-store'
    return response

@app.exception_handler(RequestValidationError)
async def readable_validation(request, exc):
    # No devolver el cuerpo recibido ni secretos en mensajes de error.
    return JSONResponse(status_code=422,content={'detail':'Solicitud inválida: fecha AAAA-MM-DD existente, hora entera 9–17, festivo booleano y ningún campo adicional.',
                                                 'campos':[str(e['loc'][-1]) for e in exc.errors()]})

@app.exception_handler(ServiceError)
async def unavailable_history(request, exc):
    return JSONResponse(status_code=422,content={'detail':str(exc)})

@app.exception_handler(RuntimeError)
async def unavailable_model(request, exc):
    return JSONResponse(status_code=503,content={'detail':'Artefactos no disponibles o incoherentes; mantenga el horario fijo.'})

@app.get('/health')
def health():
    return {'estado':'activo','modo':'simulacion_historica'}

@app.post('/predict',dependencies=[Depends(authorize)])
def prediction(request: Request):
    return predict(request)

@app.post('/schedule',dependencies=[Depends(authorize)])
def planning(request: DayRequest):
    return schedule(request)
