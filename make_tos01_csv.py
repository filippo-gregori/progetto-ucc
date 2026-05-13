#!/usr/bin/env python3
"""
Converte i CSV grezzi del logger TOS-01 (Antro del Corchia) in:
  data/tos01.csv        — medie giornaliere, stessa struttura di fvg01.csv
  data/tos01_meta.json  — metadati per dati.html

Logger presenti:
  R1W1  Black Probe = W1 (acqua)    White Probe = R1 (roccia 10 cm)
  R4A1  Black Probe = A1 (aria)     White Probe = R4 (roccia profonda)
Nessun sensore esterno (E1 assente → colonna vuota, pulsante inattivo).
"""

import pandas as pd
import numpy as np
import json
from pathlib import Path

RAW_DIR = Path('Archivio_dati_grezzi/TOS-01')
OUT_DIR = Path('data')

def parse_temp(val):
    if pd.isna(val):
        return np.nan
    s = str(val).replace('°C', '').replace('°', '').strip().replace(',', '.')
    try:
        return float(s)
    except ValueError:
        return np.nan

def read_logger(path):
    """Read a raw TGP-4520 CSV (comma or semicolon, 5 metadata rows)."""
    raw = path.read_bytes()
    # Detect encoding and separator from data row (row 6)
    for enc in ('utf-8-sig', 'iso-8859-1', 'cp1252'):
        try:
            lines = raw.decode(enc).splitlines()
            break
        except UnicodeDecodeError:
            continue
    sep = ';' if lines[5].count(';') > lines[5].count(',') else ','

    df = pd.read_csv(path, sep=sep, header=None, skiprows=5,
                     encoding=enc, on_bad_lines='skip')
    # cols: [index, datetime, probe1(Black), probe2(White)]
    df = df.iloc[:, [1, 2, 3]].copy()
    df.columns = ['dt', 'probe1', 'probe2']
    df['dt']     = pd.to_datetime(df['dt'], dayfirst=True, errors='coerce')
    df['probe1'] = df['probe1'].apply(parse_temp)
    df['probe2'] = df['probe2'].apply(parse_temp)
    df = df.dropna(subset=['dt']).set_index('dt').sort_index()
    return df

def daily_stats(series, prefix):
    return pd.DataFrame({
        f'{prefix}_mean': series.resample('D').mean().round(2),
        f'{prefix}_max':  series.resample('D').max().round(2),
        f'{prefix}_min':  series.resample('D').min().round(2),
    })

# ── Load and concatenate periods ─────────────────────────────────────────────
r1w1 = pd.concat([read_logger(f) for f in sorted(RAW_DIR.glob('*R1W1*.csv'))])
r1w1 = r1w1[~r1w1.index.duplicated(keep='last')].sort_index()

r4a1 = pd.concat([read_logger(f) for f in sorted(RAW_DIR.glob('*R4A1*.csv'))])
r4a1 = r4a1[~r4a1.index.duplicated(keep='last')].sort_index()

# ── Daily resample ────────────────────────────────────────────────────────────
water = daily_stats(r1w1['probe1'], 'water')   # R1W1 Black → W1
rock  = daily_stats(r1w1['probe2'], 'rock')    # R1W1 White → R1
air1  = daily_stats(r4a1['probe1'], 'air1')    # R4A1 Black → A1
air2  = daily_stats(r4a1['probe2'], 'air2')    # R4A1 White → R4

merged = (air1.join(air2, how='outer')
              .join(water, how='outer')
              .join(rock,  how='outer'))
merged.index.name = 'date'
merged.index = merged.index.strftime('%Y-%m-%d')
merged = merged.reset_index().sort_values('date').reset_index(drop=True)

# ── Add empty ext (E1) columns — same schema as fvg01.csv ────────────────────
for col in ['ext_mean', 'ext_max', 'ext_min']:
    merged[col] = np.nan

col_order = ['date',
             'ext_mean',   'ext_max',   'ext_min',
             'air1_mean',  'air1_max',  'air1_min',
             'air2_mean',  'air2_max',  'air2_min',
             'water_mean', 'water_max', 'water_min',
             'rock_mean',  'rock_max',  'rock_min']
merged = merged[col_order]

# ── Write outputs ─────────────────────────────────────────────────────────────
OUT_DIR.mkdir(exist_ok=True)
merged.to_csv(OUT_DIR / 'tos01.csv', index=False)
print(f"CSV: {len(merged)} righe  {merged['date'].min()} → {merged['date'].max()}")

meta = {
    'station_id': 'TOS-01',
    'name': 'Antro del Corchia',
    'sensors': {
        'air1':  'A1',
        'water': 'W1',
        'rock':  'R1',
        'air2':  'R4',
        'ext':   'E1',
    },
    'date_min': merged['date'].min(),
    'date_max': merged['date'].max(),
}
(OUT_DIR / 'tos01_meta.json').write_text(json.dumps(meta, ensure_ascii=False, indent=2))
print('Meta: tos01_meta.json')
