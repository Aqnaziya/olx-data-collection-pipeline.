from airflow.sdk import DAG
from airflow.providers.standard.operators.bash import BashOperator
from datetime import datetime, timedelta

with DAG(
    dag_id="olx_pipeline",
    start_date=datetime(2026, 12, 1),
    schedule="@daily",
    catchup=False,
    default_args={
        "retries": 2,
        "retry_delay": timedelta(minutes=1)
    },
    max_active_runs=1
) as dag:

    scraping = BashOperator(
        task_id="scraping",
        bash_command="cd /opt/airflow/project && python api_client_playwright.py --limit 300 --out data/test_df.csv"
    )

    cleaning = BashOperator(
        task_id="cleaning",
        bash_command="cd /opt/airflow/project && python cleaner.py"
    )

    loading = BashOperator(
        task_id="loading",
        bash_command="cd /opt/airflow/project && python loader.py"
    )

    scraping >> cleaning >> loading
    
    