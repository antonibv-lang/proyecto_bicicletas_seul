"""Contrato único para notebook, lotes, API y aplicación. Sin conexiones externas."""
from __future__ import annotations
import argparse
from datetime import datetime, timedelta
from functools import lru_cache
import hashlib
import importlib.metadata as metadata
import json
import platform
from pathlib import Path
import sys
import warnings

import joblib
import numpy as np
import pandas as pd
from pydantic import BaseModel, ConfigDict, Field, StrictBool, field_validator

HERE = Path(__file__).resolve().parent
PROJECT = HERE.parent
if str(PROJECT) not in sys.path:
    sys.path.insert(0, str(PROJECT))

SETTINGS = {
    'modo': 'simulacion_historica',
    'campos': ['fecha', 'hora', 'festivo'],
    'hora_minima': 9, 'hora_maxima': 17,
    'max_solicitudes': 1000,
    'antecedentes': ['lag_168', 'lag_336', 'previous_day_total'],
    'respuesta': 'alquileres_previstos',
}

class DayRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')
    fecha: str = Field(pattern=r'^\d{4}-\d{2}-\d{2}$', description='Fecha histórica, AAAA-MM-DD')
    festivo: StrictBool

    @field_validator('fecha')
    @classmethod
    def valid_date(cls, value):
        try:
            datetime.strptime(value, '%Y-%m-%d')
        except ValueError as exc:
            raise ValueError('La fecha no existe; use AAAA-MM-DD.') from exc
        return value

class Request(DayRequest):
    hora: int = Field(strict=True, ge=SETTINGS['hora_minima'], le=SETTINGS['hora_maxima'])

class ServiceError(ValueError):
    """Solicitud sin datos operativos suficientes."""

@lru_cache(maxsize=1)
def artifacts():
    card = json.loads((HERE/'model_card.json').read_text(encoding='utf-8'))
    for path, key in [(PROJECT/'model.joblib', 'sha256_modelo'), (HERE/'lookup.parquet','sha256_lookup')]:
        if hashlib.sha256(path.read_bytes()).hexdigest() != card[key]:
            raise RuntimeError('La huella del artefacto no coincide con la tarjeta. Reconstruya y revise la versión.')
    for package, expected in card['versiones'].items():
        actual = platform.python_version() if package == 'python' else metadata.version(package)
        if actual != expected:
            warnings.warn(f'Versión diferente de {package}: instalada {actual}; entrenada {expected}. Verifique compatibilidad.', RuntimeWarning)
    # Cargar únicamente el modelo revisado y distribuido con este proyecto.
    model = joblib.load(PROJECT/'model.joblib')
    lookup = pd.read_parquet(HERE/'lookup.parquet')
    if lookup.duplicated(['fecha','hora']).any():
        raise RuntimeError('La tabla histórica contiene claves duplicadas.')
    return model, lookup.set_index(['fecha','hora']), card

def model_input(request: Request) -> pd.DataFrame:
    _, lookup, _ = artifacts()
    try:
        row = lookup.loc[(request.fecha, request.hora)]
    except KeyError as exc:
        raise ServiceError('Fecha u hora sin histórico validado. Use el horario fijo y solicite una nueva carga.') from exc
    maximum = datetime.strptime(request.fecha, '%Y-%m-%d').date() - timedelta(days=1)
    if row['datos_hasta'] != maximum.isoformat():
        raise ServiceError('La carga no está cerrada hasta ayer: no se emite previsión.')
    values = row[SETTINGS['antecedentes']].to_numpy(dtype=float)
    if not np.isfinite(values).all() or (values < 0).any():
        raise ServiceError('Antecedentes incompletos o inválidos por cierre o falta de carga. Mantenga el horario fijo.')
    return pd.DataFrame([{
        'Date': datetime.strptime(request.fecha,'%Y-%m-%d').strftime('%d/%m/%Y'),
        'Hour': request.hora,
        'Holiday': 'Holiday' if request.festivo else 'No Holiday',
        **dict(zip(SETTINGS['antecedentes'], values)),
    }])

def predict(request: Request | dict) -> dict:
    """Única función de inferencia; todas las rutas conservan el valor sin redondear."""
    if not isinstance(request, Request):
        request = Request.model_validate(request)
    model, _, card = artifacts()
    frame = model_input(request)
    value = max(float(model.predict(frame)[0]), 0.0)
    if not np.isfinite(value):
        raise RuntimeError('El modelo produjo un resultado no finito; mantenga el horario fijo.')
    e = card['error_absoluto_p90_externo']
    return {
        'fecha': request.fecha, 'hora': request.hora, 'alquileres_previstos': value,
        'banda_orientativa_inferior': max(0.0, value-e),
        'banda_orientativa_superior': value+e,
        'datos_hasta': (datetime.strptime(request.fecha,'%Y-%m-%d').date()-timedelta(days=1)).isoformat(),
        'modelo': card['version'], 'modo': SETTINGS['modo'],
        'aviso': 'Ensayo histórico; no autorizado para operaciones actuales. Banda orientativa, sin garantía de cobertura.',
    }

def schedule(request: DayRequest | dict) -> dict:
    if not isinstance(request, DayRequest):
        request = DayRequest.model_validate(request)
    predictions = [predict({**request.model_dump(), 'hora':h}) for h in range(9,18)]
    alternatives = [{'inicio':h, 'fin':h+2, 'alquileres_previstos': predictions[h-9]['alquileres_previstos']+predictions[h-8]['alquileres_previstos']} for h in range(9,17)]
    alternatives.sort(key=lambda r:(r['alquileres_previstos'],r['inicio']))
    return {'fecha':request.fecha, 'horas':predictions, 'ventanas':alternatives,
            'inicio_fijo':artifacts()[2]['fixed_start'],
            'recomendacion':'Mantener el horario fijo y estudiar estas alternativas en paralelo; confirmar servicio y revisión humana.'}

def read_requests(path):
    frame = pd.read_csv(path, dtype={'fecha':str})
    if set(frame.columns) != set(SETTINGS['campos']):
        raise ServiceError('El CSV debe contener exactamente fecha, hora y festivo.')
    if not 1 <= len(frame) <= SETTINGS['max_solicitudes']:
        raise ServiceError('El lote debe contener de 1 a 1000 solicitudes.')
    requests = []
    for record in frame.to_dict('records'):
        value=record['festivo']
        if str(value).lower() not in ('true','false'):
            raise ServiceError('festivo debe ser true o false.')
        record['festivo']=str(value).lower()=='true'
        requests.append(Request.model_validate(record))
    return requests

def batch(input_path, output_path):
    # Validar todo antes de escribir para no dejar un lote parcial.
    results=[predict(r) for r in read_requests(input_path)]
    output=Path(output_path)
    output.parent.mkdir(parents=True,exist_ok=True)
    temporary=output.with_suffix(output.suffix+'.tmp')
    pd.DataFrame(results).to_csv(temporary,index=False,float_format='%.17g')
    temporary.replace(output)
    return results

def main():
    parser=argparse.ArgumentParser(description='Previsión histórica por lotes, con validación de antecedentes.')
    parser.add_argument('--input',required=True,help='CSV con fecha, hora y festivo')
    parser.add_argument('--output',required=True,help='CSV de salida')
    args=parser.parse_args()
    try:
        result=batch(args.input,args.output)
    except (ValueError,RuntimeError) as exc:
        parser.exit(2, f'Lote rechazado: {exc}\n')
    print(f'Lote completo: {len(result)} predicciones; archivo {args.output}.')

if __name__ == '__main__':
    main()
