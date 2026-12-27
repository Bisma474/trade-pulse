"""One Spark session, shared by every task in a run."""
from functools import cache

from app.core.config import settings


@cache
def get_spark():
    """Start Spark on first use, so that the runner itself works without it."""
    from pyspark.sql import SparkSession

    return (
        SparkSession.builder.appName("tradepulse")
        .config("spark.sql.session.timeZone", "UTC")
        .config("spark.ui.showConsoleProgress", "false")
        .config("spark.jars", settings.pg_jdbc_jar)
        .getOrCreate()
    )
