import asyncio
from io import BytesIO
from pathlib import Path
from uuid import uuid4

import pytest
from fastapi import HTTPException, UploadFile

from app.services import data_ingestion


def test_upload_uses_safe_unique_storage_names_and_keeps_versions(monkeypatch, tmp_path):
    monkeypatch.setattr(data_ingestion, "UPLOAD_DIR", tmp_path)
    organization_id = uuid4()
    dataset_id = uuid4()

    first = asyncio.run(
        data_ingestion.save_and_validate_file(
            UploadFile(
                filename="../../customer data.csv",
                file=BytesIO(b"id,value\n1,first\n"),
            ),
            organization_id,
            dataset_id,
        )
    )
    second = asyncio.run(
        data_ingestion.save_and_validate_file(
            UploadFile(
                filename="../../customer data.csv",
                file=BytesIO(b"id,value\n2,second\n"),
            ),
            organization_id,
            dataset_id,
        )
    )

    first_path = Path(first["file_path"])
    second_path = Path(second["file_path"])
    expected_directory = tmp_path / str(organization_id) / str(dataset_id)

    assert first["file_name"] == "customer data.csv"
    assert first_path.parent == expected_directory
    assert second_path.parent == expected_directory
    assert first_path != second_path
    assert first_path.read_text(encoding="utf-8") == "id,value\n1,first\n"
    assert second_path.read_text(encoding="utf-8") == "id,value\n2,second\n"


def test_upload_rejects_files_over_the_configured_limit(monkeypatch, tmp_path):
    monkeypatch.setattr(data_ingestion, "UPLOAD_DIR", tmp_path)
    monkeypatch.setattr(data_ingestion, "MAX_UPLOAD_BYTES", 4)

    with pytest.raises(HTTPException) as error:
        asyncio.run(
            data_ingestion.save_and_validate_file(
                UploadFile(filename="large.csv", file=BytesIO(b"id\n12345\n")),
                uuid4(),
                uuid4(),
            )
        )

    assert error.value.status_code == 413
    assert list(tmp_path.rglob("*.csv")) == []


def test_upload_rejects_normalized_duplicate_columns(monkeypatch, tmp_path):
    monkeypatch.setattr(data_ingestion, "UPLOAD_DIR", tmp_path)

    with pytest.raises(HTTPException) as error:
        asyncio.run(
            data_ingestion.save_and_validate_file(
                UploadFile(
                    filename="duplicate.csv",
                    file=BytesIO(b"Account ID,account_id\n1,2\n"),
                ),
                uuid4(),
                uuid4(),
            )
        )

    assert error.value.status_code == 400
    assert "unique" in error.value.detail
    assert list(tmp_path.rglob("*.csv")) == []
