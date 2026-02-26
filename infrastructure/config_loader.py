"""Loads YAML configuration from S3 for IncrementsPriorization."""

import yaml

from domain.config import IncrementsPriorizationConfig, PriorizationConfig


class ConfigLoader:
    """Loads YAML configuration from S3."""

    def load_from_s3(self, s3_path: str) -> IncrementsPriorizationConfig:
        """Load and parse config from S3.

        Args:
            s3_path: S3 URI pointing to the YAML config file (e.g., s3://bucket/path/config.yml).

        Returns:
            Parsed and validated IncrementsPriorizationConfig instance.
        """
        import boto3

        bucket, key = self._parse_s3_path(s3_path)
        s3 = boto3.client("s3")
        response = s3.get_object(Bucket=bucket, Key=key)
        raw = yaml.safe_load(response["Body"].read().decode("utf-8"))
        return self._parse(raw)

    def load_from_file(self, file_path: str) -> IncrementsPriorizationConfig:
        """Load and parse config from a local file (useful for testing).

        Args:
            file_path: Local filesystem path to the YAML config file.

        Returns:
            Parsed and validated IncrementsPriorizationConfig instance.
        """
        with open(file_path) as f:
            raw = yaml.safe_load(f)
        return self._parse(raw)

    def _parse(self, raw: dict) -> IncrementsPriorizationConfig:  # type: ignore[type-arg]
        priorization_raw = raw["priorization"]
        return IncrementsPriorizationConfig(
            client_id=str(raw["client_id"]),
            priorization=PriorizationConfig(
                input_table=priorization_raw["input_table"],
                output_table=priorization_raw["output_table"],
                top_n=int(priorization_raw.get("top_n", 30)),
            ),
        )

    @staticmethod
    def _parse_s3_path(s3_path: str) -> tuple[str, str]:
        """Parse an S3 URI into (bucket, key).

        Args:
            s3_path: S3 URI in the format s3://bucket/key.

        Returns:
            Tuple of (bucket, key).
        """
        without_scheme = s3_path.replace("s3://", "")
        bucket, _, key = without_scheme.partition("/")
        return bucket, key
