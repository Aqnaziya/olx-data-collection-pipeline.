# OLX Car Listings Data Pipeline

## Project Overview

This project collects, cleans, and stores car listings from OLX.kz in Almaty, Kazakhstan.

## Technologies

- Python
- Playwright
- BeautifulSoup
- Pandas
- SQLite
- Apache Airflow
- Docker

## Data Source

https://www.olx.kz/

## Pipeline

1. Scraping — collecting car listings using Playwright.
2. Cleaning — removing duplicates, handling missing values, and normalizing data.
3. Loading — storing cleaned records in SQLite.

## Installation

```bash
pip install -r requirements.txt
python -m playwright install chromium
```

## Manual Execution

```bash
python api_client_playwright.py --limit 300 --out data/test_df.csv
python cleaner.py
python loader.py
```

## Airflow Automation

```bash
docker compose up airflow-init
docker compose up -d
```

Install the scraping dependencies in the Airflow worker:

```bash
docker compose exec airflow-worker python -m pip install playwright playwright-stealth beautifulsoup4 pandas numpy
docker compose exec --user root airflow-worker bash -c "apt-get update && apt-get install -y libatomic1"
docker compose exec --user root airflow-worker python -m playwright install-deps chromium
docker compose exec airflow-worker python -m playwright install chromium
```

Open http://localhost:8080 and enable the `olx_pipeline` DAG.

The pipeline is scheduled to run daily with two retries per task.

## Results

- Raw dataset: 700 records.
- Cleaned dataset: 673 records.
- SQLite database: 673 records.
- Database table: `car_listings`.

## Current Limitations

The individual pipeline stages were tested separately. Full Airflow execution encountered a DNS resolution error and a scraper exception. Successful end-to-end automated execution has not yet been confirmed. Worker dependencies must be reinstalled if the container is recreated.