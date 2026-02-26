"""Main entry point for IncrementsPriorization."""

import argparse
import logging
import uuid

from pyspark.sql import SparkSession

from application.priorization_application_service import PriorizationApplicationService
from infrastructure.config_loader import ConfigLoader
from infrastructure.spark_repositories import SparkPriorizationRepository
from infrastructure.spark_session import SparkSessionManager

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)

logging.getLogger("py4j").setLevel(logging.WARNING)
logging.getLogger("py4j.java_gateway").setLevel(logging.WARNING)
logging.getLogger("urllib3").setLevel(logging.WARNING)


def run(
    spark: SparkSession,
    config_s3_path: str,
    pipeline_execution_id: str,
    execution_id: str,
) -> None:
    """Run the IncrementsPriorization pipeline.

    Args:
        spark: Active SparkSession.
        config_s3_path: S3 path to YAML configuration file.
        pipeline_execution_id: Unique identifier for the pipeline execution being processed.
        execution_id: Unique identifier for this run (for logging and tracking).
    """
    logger.info("=" * 80)
    logger.info("Starting IncrementsPriorization")
    logger.info("=" * 80)
    logger.info(f"Config S3 path         : {config_s3_path}")
    logger.info(f"Pipeline Execution ID  : {pipeline_execution_id}")
    logger.info(f"Execution UUID         : {execution_id}")

    try:
        config = ConfigLoader().load_from_s3(config_s3_path)

        logger.info(f"Client ID      : {config.client_id}")
        logger.info(f"Input table    : {config.priorization.input_table}")
        logger.info(f"Output table   : {config.priorization.output_table}")
        logger.info(f"Top N          : {config.priorization.top_n}")

        repo = SparkPriorizationRepository(
            spark=spark,
            input_table=config.priorization.input_table,
            output_table=config.priorization.output_table,
        )

        service = PriorizationApplicationService(
            priorization_repo=repo,
            client_id=config.client_id,
            top_n=config.priorization.top_n,
        )

        result = service.execute(execution_id=execution_id, pipeline_execution_id=pipeline_execution_id)

        logger.info(f"Pipeline finished. Success={result.success}, Records={result.records_processed}")

    except Exception as e:
        logger.error("=" * 80)
        logger.error(f"IncrementsPriorization failed: {e}")
        logger.error("=" * 80)
        raise


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Reads ML recommendations and applies prioritization rules.")
    parser.add_argument("--database_catalog", type=str, required=True)
    parser.add_argument("--database_schema", type=str, required=True)
    parser.add_argument("--config_s3_path", type=str, required=True)
    parser.add_argument("--pipeline_execution_id", type=str, required=True)
    parser.add_argument("--uuid", type=str, default=str(uuid.uuid4()))
    args = parser.parse_args()

    logger.info("Starting IncrementsPriorization with parameters:")
    logger.info(f"Database Catalog       : {args.database_catalog}")
    logger.info(f"Database Schema        : {args.database_schema}")
    logger.info(f"Config S3 Path         : {args.config_s3_path}")
    logger.info(f"Pipeline Execution ID  : {args.pipeline_execution_id}")
    logger.info(f"Execution UUID         : {args.uuid}")

    spark = SparkSessionManager(catalog=args.database_catalog, schema=args.database_schema).get_spark()

    run(
        spark=spark,
        config_s3_path=args.config_s3_path,
        pipeline_execution_id=args.pipeline_execution_id,
        execution_id=args.uuid,
    )
