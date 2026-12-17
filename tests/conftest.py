import os
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from src.api.main import create_app
from src.config import Settings


@pytest.fixture
def cfg(tmp_path):
    with patch.dict(os.environ, {}, clear=True):
        return Settings(_env_file=None, data_dir=tmp_path, api_keys="a" * 32 + "," + "b" * 32)


@pytest.fixture
def api(cfg):
    with TestClient(create_app(cfg)) as client:
        client.headers.update({"Authorization": "Bearer " + "a" * 32})
        yield client


@pytest.fixture
def connected(api):
    assert api.post("/api/v1/database/connect", json={"source": "demo"}).status_code == 200
    return api
