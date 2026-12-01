"""
Section 4 - Data Cleaning and Transformation (Simplified)
Dataset : valid_records.csv
Tools   : pandas + NumPy
"""
import re
from difflib import SequenceMatcher
from pathlib import Path
import sys
import numpy as np
import pandas as pd

IN_PATH = Path("data/test_df.csv")
OUT_DIR = Path("data/Cars_data_olx_clean.csv")

REFERENCE_DATE = pd.Timestamp("2026-12-1")
pd.set_option("display.width", 200)
pd.set_option("display.max_columns", 30)
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

# 1. Загрузка и переименование колонок
raw = pd.read_csv(IN_PATH)
df = raw.copy()

# Добавляем id могли удалиться из-за переноса в valid/invalid
if "record_id" not in df.columns:
    df.insert(0, "record_id", [f"R{i:04d}" for i in range(1, len(df) + 1)])

print("shape:", df.shape)

df = df.rename(columns={
    "модель": "model",
    "тип_кузова": "body_type",
    "год_выпуска": "year",
    "коробка_передач": "transmission",
    "цвет": "color",
    "вид_топлива": "fuel_type",
    "состояние_машины": "condition",
    "количество_хозяев": "owners",
    "доп_опции": "options",
    "пробег": "mileage",
    "объем_двигателя": "engine_volume",
    "дата_создания": "created_at",
    "описание": "description"
})

# 2. Стандартизация текста
cat_cols = ["model", "body_type", "transmission", "color", "fuel_type", "condition", "options"]
for c in cat_cols:
    df[c] = (
        df[c]
        .str.strip()
        .str.lower()
        .str.replace("ё", "е", regex=False)
        .str.replace(r"\s+", " ", regex=True)
    )

df["description"] = (
    df["description"]
    .str.replace(r"\\n|\n|\r", " ", regex=True)
    .str.replace(r"\s+", " ", regex=True)
    .str.strip()
    .str.lower()
)

# 3. Типы данных и даты
digits = lambda s: pd.to_numeric(s.str.replace(r"\D", "", regex=True), errors="coerce")

df["year"] = df["year"].astype("Int64")
df["mileage_km"] = digits(df["mileage"]).astype("Int64")
df["owners"] = pd.to_numeric(
    df["owners"].str.replace("+", "", regex=False), errors="coerce"
).astype("Int64")
df["engine_raw_cc"] = digits(df["engine_volume"]).astype("Int64")

MONTHS = {
    "января": 1, "февраля": 2, "марта": 3, "апреля": 4, "мая": 5, "июня": 6,
    "июля": 7, "августа": 8, "сентября": 9, "октября": 10, "ноября": 11, "декабря": 12,
}


def parse_date(s):
    if pd.isna(s):
        return pd.NaT
    m = re.match(r"сегодня в (\d{2}):(\d{2})", str(s), flags=re.I)
    if m:
        return REFERENCE_DATE + pd.Timedelta(hours=int(m[1]), minutes=int(m[2]))
    m = re.match(r"(\d{1,2}) (\w+) (\d{4})", str(s))
    if m:
        return pd.Timestamp(int(m[3]), MONTHS[m[2]], int(m[1]))
    return pd.to_datetime(s, errors="coerce")


df["created_at"] = df["created_at"].apply(parse_date)
for c in ["model", "body_type", "transmission", "color", "fuel_type", "condition"]:
    df[c] = df[c].astype("category")

df = df.drop(columns=["mileage", "engine_volume"])
print(df.dtypes.to_string())

# 4. Удаление дубликатов
print("exact duplicates:", df.duplicated().sum())
print("duplicate record_id:", df["record_id"].duplicated().sum())

dup_ids = set()
for _, g in df.groupby(["model", "year"], observed=True):
    rows = g.sort_values("record_id")[["record_id", "description"]].fillna("").values.tolist()
    for i in range(len(rows)):
        for j in range(i + 1, len(rows)):
            if SequenceMatcher(None, rows[i][1], rows[j][1]).ratio() >= 0.90:
                dup_ids.add(rows[j][0])

before = len(df)
df = df[~df["record_id"].isin(dup_ids)].reset_index(drop=True)
print(f"rows after dedup: {before} -> {len(df)}")

# 5. Восстановление объёма двигателя и обработка пропусков

ENGINE_PATTERNS = [
    r"(?:объ[её]м\w*|обьем\w*|двигател\w*|мотор\w*)[^\d]{0,15}(\d[.,]\d{1,2})",
    r"\b(\d[.,]\d)\s*(?:л\b|литр\w*|l\b)",
    r"^(\d[.,]\d)\b",
]


def engine_from_text(desc, cc):
    for pat in ENGINE_PATTERNS:
        for m in re.finditer(pat, desc):
            v = float(m[1].replace(",", "."))
            if 0.6 <= v <= 7.0 and (cc >= 10 or int(v) == cc):
                return v
    return np.nan


def repair_engine(row):
    cc = 0 if pd.isna(row["engine_raw_cc"]) else int(row["engine_raw_cc"])
    desc = row["description"] if isinstance(row["description"], str) else ""
    if cc >= 500:
        return cc / 1000, "original"
    if 13 <= cc <= 29:
        return cc / 10, "scaled_x0.1"
    if 100 <= cc < 500:
        return cc / 100, "scaled_x0.01"
    v = engine_from_text(desc, cc)
    return (v, "from_description") if not np.isnan(v) else (np.nan, "unrecoverable")


res = df.apply(repair_engine, axis=1, result_type="expand")
df["engine_l"], df["engine_source"] = res[0].astype(float), res[1]
df = df.drop(columns=["engine_raw_cc"])

df["owners_known"] = df["owners"].notna()
df["options_listed"] = df["options"].notna()
df["options"] = df["options"].fillna("")

df["age"] = (REFERENCE_DATE.year - df["year"]).astype("Int64")
df["mileage_km_filled"] = df["mileage_km"].astype(float).fillna(
    df["mileage_km"].astype(float).median()
)

# 6. Простые операции с NumPy
m = df["mileage_km_filled"].to_numpy(dtype=float)
a = df["age"].to_numpy(dtype=float)

df["km_per_year"] = np.round(np.divide(m, np.maximum(a, 1)), 0)
df["mileage_log"] = np.log1p(m)

# 7. Фильтрация, группировка и сохранение
shortlist = df[
    (df["transmission"] == "автоматическая")
    & (df["fuel_type"] == "бензин")
    & (df["year"] >= 2010)
    & (df["mileage_km_filled"] < 150_000)
]
print("shortlist count:", len(shortlist))

by_body = (
    df.groupby("body_type", observed=True)
    .agg(
        listings=("record_id", "count"),
        avg_age=("age", "mean"),
        median_mileage=("mileage_km_filled", "median"),
    )
    .round(1)
)

df.to_csv(OUT_DIR, index=False, encoding="utf-8-sig")