"""Transformación portable de solicitudes de previsión emitidas a las 08:00."""
import numpy as np
import pandas as pd
from sklearn.base import BaseEstimator, TransformerMixin

RAW_COLUMNS = ['Date', 'Hour', 'Holiday', 'lag_168', 'lag_336', 'previous_day_total']
NUMERIC = ['hour_sin', 'hour_cos', 'year_sin', 'year_cos', 'lag_168', 'lag_336', 'previous_day_total']
CATEGORICAL = ['hour', 'weekday', 'day_type', 'season']

class ForecastFeatures(TransformerMixin, BaseEstimator):
    """No aprende del futuro. El servicio debe aportar históricos anteriores a emisión."""
    def fit(self, X, y=None):
        return self

    def transform(self, X):
        d = pd.to_datetime(X['Date'], dayfirst=True)
        h = X['Hour'].astype(int)
        out = pd.DataFrame(index=X.index)
        out['hour_sin'] = np.sin(2*np.pi*h/24)
        out['hour_cos'] = np.cos(2*np.pi*h/24)
        out['year_sin'] = np.sin(2*np.pi*d.dt.dayofyear/365.25)
        out['year_cos'] = np.cos(2*np.pi*d.dt.dayofyear/365.25)
        out['hour'] = h.astype(str)
        out['weekday'] = d.dt.dayofweek.astype(str)
        out['day_type'] = np.where(X['Holiday'].eq('Holiday'), 'Holiday',
                                   np.where(d.dt.dayofweek.ge(5), 'Weekend', 'Workday'))
        out['season'] = d.dt.month.map({12:'Winter',1:'Winter',2:'Winter',3:'Spring',4:'Spring',5:'Spring',6:'Summer',7:'Summer',8:'Summer',9:'Autumn',10:'Autumn',11:'Autumn'})
        for c in ['lag_168', 'lag_336', 'previous_day_total']:
            out[c] = pd.to_numeric(X[c], errors='raise')
        return out

from sklearn.linear_model import Ridge

class NonNegativeRidge(Ridge):
    """Ridge con salida no negativa para recuentos, también tras recargar joblib."""
    def predict(self, X):
        return np.maximum(super().predict(X), 0)
