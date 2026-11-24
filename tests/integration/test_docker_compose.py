"""Static validation tests for the Docker Compose configuration.

These tests do NOT start containers — they validate structure and syntax only.
Requires Docker with the compose plugin to be installed and running for the
docker compose config test; other tests are pure file/text checks.
"""
import shutil
import subprocess
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).parent.parent.parent
COMPOSE_FILE = PROJECT_ROOT / "docker-compose.yml"
REQUIRED_SERVICES = {"postgres", "localstack", "api", "worker"}

docker_available = shutil.which("docker") is not None


def test_compose_file_exists():
    """docker-compose.yml is present in the project root."""
    assert COMPOSE_FILE.exists(), "docker-compose.yml not found in project root"


def test_dockerfiles_exist():
    """Both Dockerfiles exist in the project root."""
    for name in ("Dockerfile.api", "Dockerfile.worker"):
        assert (PROJECT_ROOT / name).exists(), f"{name} not found in project root"


def test_init_script_exists():
    """LocalStack init script is present."""
    init_script = PROJECT_ROOT / "docker-compose" / "init-localstack.sh"
    assert init_script.exists(), "docker-compose/init-localstack.sh not found"


def test_init_script_uses_queue_name_env_var():
    """Init script reads queue name from SQS_QUEUE_NAME — no hardcoded name."""
    init_script = PROJECT_ROOT / "docker-compose" / "init-localstack.sh"
    content = init_script.read_text()
    assert "SQS_QUEUE_NAME" in content, "Init script does not reference SQS_QUEUE_NAME env var"


def test_compose_references_required_services():
    """docker-compose.yml defines all four required services as top-level service keys."""
    import re
    content = COMPOSE_FILE.read_text()
    for service in REQUIRED_SERVICES:
        assert re.search(rf"^  {re.escape(service)}:", content, re.MULTILINE), (
            f"Service '{service}' not defined as a top-level service key in docker-compose.yml"
        )


def test_compose_uses_pgdata_named_volume():
    """docker-compose.yml declares the pgdata named volume for PostgreSQL."""
    content = COMPOSE_FILE.read_text()
    assert "pgdata" in content, "pgdata named volume not found in docker-compose.yml"


def test_compose_init_script_referenced():
    """docker-compose.yml references the init script for LocalStack."""
    content = COMPOSE_FILE.read_text()
    assert "init-localstack.sh" in content, "init-localstack.sh not referenced in docker-compose.yml"
    assert "/etc/localstack/init/ready.d/" in content, (
        "LocalStack hook directory /etc/localstack/init/ready.d/ not found in docker-compose.yml"
    )


def test_compose_postgres_uses_port_env_var():
    """PostgreSQL host port is driven by an env var, not hardcoded."""
    content = COMPOSE_FILE.read_text()
    assert "${POSTGRES_PORT" in content, "POSTGRES_PORT env var not used for PostgreSQL port binding"


def test_compose_localstack_uses_port_env_var():
    """LocalStack host port is driven by an env var, not hardcoded."""
    content = COMPOSE_FILE.read_text()
    assert "${LOCALSTACK_PORT" in content, "LOCALSTACK_PORT env var not used for LocalStack port binding"


def test_compose_api_uses_port_env_var():
    """API host port is driven by an env var, not hardcoded."""
    content = COMPOSE_FILE.read_text()
    assert "${API_PORT" in content, "API_PORT env var not used for API port binding"


def test_compose_no_real_aws_credentials():
    """docker-compose.yml uses 'test' as dummy AWS credentials — no real keys."""
    content = COMPOSE_FILE.read_text()
    assert "AWS_ACCESS_KEY_ID: test" in content, "Dummy AWS_ACCESS_KEY_ID 'test' not found"
    assert "AWS_SECRET_ACCESS_KEY: test" in content, "Dummy AWS_SECRET_ACCESS_KEY 'test' not found"


@pytest.mark.skipif(not docker_available, reason="Docker not available")
def test_docker_compose_config_valid():
    """docker compose config exits 0 — validates YAML syntax and interpolation."""
    result = subprocess.run(
        ["docker", "compose", "config"],
        cwd=PROJECT_ROOT,
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert result.returncode == 0, (
        f"docker compose config failed (exit {result.returncode}):\n{result.stderr}"
    )
