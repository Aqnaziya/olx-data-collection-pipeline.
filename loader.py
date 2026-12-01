import sqlite3
import pandas as pd
import numpy as np
import sys

DB_PATH = "data/car_listings.db"

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

conn = sqlite3.connect(DB_PATH)
cursor = conn.cursor()

# 1. Создание таблицы с типами данных и первичным ключом
cursor.execute("""
CREATE TABLE IF NOT EXISTS car_listings (
    record_id TEXT PRIMARY KEY,
    created_at TEXT,
    model TEXT,
    body_type TEXT,
    year INTEGER,
    age INTEGER,
    transmission TEXT,
    color TEXT,
    fuel_type TEXT,
    condition TEXT,
    owners INTEGER,
    owners_known INTEGER,
    options TEXT,
    options_listed INTEGER,
    description TEXT,
    mileage_km INTEGER,
    mileage_km_filled REAL,
    engine_l REAL,
    engine_source TEXT,
    km_per_year REAL,
    mileage_log REAL
)
""")

db_cols = [
    "record_id", "created_at", "model", "body_type", "year", "age",
    "transmission", "color", "fuel_type", "condition", "owners",
    "owners_known", "options", "options_listed", "description",
    "mileage_km", "mileage_km_filled", "engine_l", "engine_source",
    "km_per_year", "mileage_log",
]

df = pd.read_csv("data/Cars_data_olx_clean.csv")
# Подготовка данных: переводим pandas/numpy типы (включая NA/NaN/Timestamp/Category) в нативные Python-типы
records = []
for row in df[db_cols].itertuples(index=False, name=None):
    cleaned_row = []
    for val in row:
        if val is None or (isinstance(val, float) and np.isnan(val)) or pd.isna(val):
            cleaned_row.append(None)
        elif isinstance(val, (pd.Timestamp,)):
            cleaned_row.append(val.isoformat())
        elif isinstance(val, (np.integer,)):
            cleaned_row.append(int(val))
        elif isinstance(val, (np.floating,)):
            cleaned_row.append(float(val))
        elif isinstance(val, (np.bool_, bool)):
            cleaned_row.append(int(val))
        else:
            cleaned_row.append(str(val))
    records.append(tuple(cleaned_row))

# 2. Вставка записей с защитой от дублей при повторном запуске
placeholders = ", ".join(["?"] * len(db_cols))
col_names_sql = ", ".join(db_cols)

cursor.executemany(
    f"INSERT OR IGNORE INTO car_listings ({col_names_sql}) VALUES ({placeholders})",
    records,
)
conn.commit()

# 3. Проверка сохранённых данных SQL-запросами и сравнение объёмов
processed_count = len(df)
stored_count = cursor.execute("SELECT COUNT(*) FROM car_listings").fetchone()[0]

print(f"\nProcessed records in df : {processed_count}")
print(f"Stored records in SQLite: {stored_count}")
print(f"New rows inserted       : {cursor.rowcount}")

print("\nSample rows from SQLite:")
for r in cursor.execute("""
    SELECT record_id, model, year, engine_l, mileage_km_filled, km_per_year
    FROM car_listings
    LIMIT 3
"""):
    print(r)

print("\nTop 3 models in SQLite:")
for r in cursor.execute("""
    SELECT model, COUNT(*) AS cnt, ROUND(AVG(mileage_km_filled), 0) AS avg_mileage
    FROM car_listings
    GROUP BY model
    ORDER BY cnt DESC
    LIMIT 3
"""):
    print(r)

conn.close()