"""Funciones comunes: mismos antecedentes y transformaciones en análisis y servicio."""
import numpy as np
import pandas as pd
from sklearn.pipeline import Pipeline
from sklearn.compose import ColumnTransformer
from sklearn.impute import SimpleImputer
from sklearn.preprocessing import StandardScaler, OneHotEncoder
from sklearn.ensemble import RandomForestRegressor, HistGradientBoostingRegressor
from sklearn.model_selection import TimeSeriesSplit, GridSearchCV
from sklearn.metrics import mean_absolute_error, mean_squared_error
from model_features import ForecastFeatures, NonNegativeRidge, RAW_COLUMNS, NUMERIC, CATEGORICAL

RANDOM_STATE = 17
TARGET = 'Rented Bike Count'
FAMILIES = ['Ridge', 'Bosque', 'Boosting']
GRIDS = {
    'Ridge': {'model__alpha': [1, 10, 30, 100, 300, 1000]},
    'Bosque': {'model__max_depth': [6, 12, None], 'model__min_samples_leaf': [5, 20]},
    'Boosting': {'model__max_leaf_nodes': [7, 15, 31], 'model__l2_regularization': [1, 10]},
}

def load_data(path):
    raw = pd.read_csv(path, encoding='cp1252')
    raw['date'] = pd.to_datetime(raw['Date'], format='%d/%m/%Y')
    raw['timestamp'] = raw['date'] + pd.to_timedelta(raw.Hour, unit='h')
    raw = raw.sort_values('timestamp').reset_index(drop=True)
    assert len(raw) == 8760 and raw.timestamp.is_unique
    assert raw.timestamp.diff().dropna().eq(pd.Timedelta(hours=1)).all()
    assert raw.isna().sum().sum() == 0 and raw[TARGET].ge(0).all()
    raw['operating'] = raw['Functioning Day'].eq('Yes')
    history = raw[TARGET].where(raw.operating)
    raw['lag_168'] = history.shift(168)
    raw['lag_336'] = history.shift(336)
    daily = raw.groupby('date').agg(total=(TARGET, 'sum'), hours=('operating', 'sum'))
    raw['previous_day_total'] = (raw.date - pd.Timedelta(days=1)).map(daily.total.where(daily.hours.eq(24)))
    raw['day_type'] = np.where(raw.Holiday.eq('Holiday'), 'Festivo', np.where(raw.date.dt.dayofweek.ge(5), 'Fin de semana', 'Laborable'))
    return raw

def make_model(family):
    prep = ColumnTransformer([
        ('num', Pipeline([('impute', SimpleImputer(strategy='median')), ('scale', StandardScaler())]), NUMERIC),
        ('cat', OneHotEncoder(handle_unknown='ignore', sparse_output=False), CATEGORICAL),
    ])
    estimators = {
        'Ridge': NonNegativeRidge(),
        'Bosque': RandomForestRegressor(n_estimators=60, random_state=RANDOM_STATE, n_jobs=1),
        'Boosting': HistGradientBoostingRegressor(max_iter=120, early_stopping=False, random_state=RANDOM_STATE),
    }
    return Pipeline([('features', ForecastFeatures()), ('prep', prep), ('model', estimators[family])])

def daytime_score(estimator, X, y):
    mask = X.Hour.between(9, 17).to_numpy()
    return -mean_absolute_error(np.asarray(y)[mask], np.maximum(estimator.predict(X)[mask], 0))

def folds(frame, splits=3, test_days=35):
    dates = np.array(sorted(frame.date.unique()))
    out = []
    for a, b in TimeSeriesSplit(n_splits=splits, test_size=test_days).split(dates):
        tr, va = np.flatnonzero(frame.date.isin(dates[a])), np.flatnonzero(frame.date.isin(dates[b]))
        assert frame.iloc[tr].date.max() < frame.iloc[va].date.min()
        out.append((tr, va))
    return out

def search_family(family, frame, cv):
    return GridSearchCV(make_model(family), GRIDS[family], scoring=daytime_score, cv=cv,
                        n_jobs=1, return_train_score=True, error_score='raise').fit(frame[RAW_COLUMNS], frame[TARGET])

def choose(searches):
    rows = []
    for family in FAMILIES:
        s = searches[family]; i = s.best_index_; r = s.cv_results_
        values = np.array([-r[f'split{k}_test_score'][i] for k in range(s.n_splits_)])
        rows.append({'familia': family, 'MAE': values.mean(), 'desviación': values.std(ddof=1),
                     'error_estándar': values.std(ddof=1)/np.sqrt(len(values)), 'parámetros': str(s.best_params_)})
    table = pd.DataFrame(rows).set_index('familia')
    best = table.MAE.idxmin()
    limit = table.loc[best, 'MAE'] + table.loc[best, 'error_estándar']
    selected = next(f for f in FAMILIES if table.loc[f, 'MAE'] <= limit)
    return selected, table, float(limit)

def metrics(frame, prediction):
    m = frame.Hour.between(9, 17)
    y = frame.loc[m, TARGET]; p = np.asarray(prediction)[m]
    return {'MAE': float(mean_absolute_error(y, p)), 'RMSE': float(np.sqrt(mean_squared_error(y, p))), 'horas': int(m.sum())}

def windows(frame, prediction=None):
    q = frame.copy(); q['pred'] = q[TARGET] if prediction is None else np.asarray(prediction)
    rows = []
    for d, g in q.groupby('date'):
        g = g.set_index('Hour')
        if not set(range(9, 18)).issubset(g.index): continue
        for h in range(9, 17):
            rows.append({'fecha': d, 'inicio': h, 'real': float(g.loc[[h,h+1],TARGET].sum()),
                         'previsto': float(g.loc[[h,h+1],'pred'].sum())})
    return pd.DataFrame(rows)

def fixed_window(frame):
    return int(windows(frame).groupby('inicio').real.mean().idxmin())

def decisions(frame, prediction, fixed):
    w = windows(frame, prediction)
    chosen = w.loc[w.groupby('fecha').previsto.idxmin()].set_index('fecha')
    actual_fixed = w.loc[w.inicio.eq(fixed)].set_index('fecha').real
    return pd.DataFrame({'inicio': chosen.inicio, 'modelo': chosen.real, 'fijo': actual_fixed,
                         'oráculo': w.groupby('fecha').real.min()})
