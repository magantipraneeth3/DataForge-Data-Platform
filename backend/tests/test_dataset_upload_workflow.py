import asyncio
from io import BytesIO
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

from fastapi import UploadFile

from app.api.datasets import upload_dataset_file
from app.models.data_quality_result import DataQualityResult


class UploadDatabase:
    def __init__(self, dataset):
        self.dataset = dataset
        self.scalar_calls = 0
        self.added = []

    async def scalar(self, _statement):
        self.scalar_calls += 1
        if self.scalar_calls <= 2:
            return self.dataset
        return None

    def add(self, item):
        self.added.append(item)

    async def flush(self):
        for item in self.added:
            if hasattr(item, "id") and item.id is None:
                item.id = uuid4()

    async def commit(self):
        return None

    async def rollback(self):
        return None


def test_upload_creates_quality_report_for_the_uploaded_version(
    monkeypatch, tmp_path
) -> None:
    dataset_id = uuid4()
    organization_id = uuid4()
    user_id = uuid4()
    dataset = SimpleNamespace(id=dataset_id)
    current_user = SimpleNamespace(
        id=user_id,
        organization_id=organization_id,
    )
    uploaded_path = tmp_path / "upload.csv"
    uploaded_path.write_text("id,value\n1,10\n", encoding="utf-8")

    async def fake_ingest(**_kwargs):
        return {
            "file_path": str(uploaded_path),
            "file_name": "upload.csv",
            "file_size": uploaded_path.stat().st_size,
            "row_count": 1,
            "column_count": 2,
            "columns": ["id", "value"],
        }

    analysis = {
        "total_rows": 1,
        "total_columns": 2,
        "missing_values": 0,
        "duplicate_rows": 0,
        "quality_score": 100.0,
        "column_statistics": {"value": {"mean": 10.0}},
    }
    monkeypatch.setattr("app.api.datasets.save_and_validate_file", fake_ingest)
    monkeypatch.setattr("app.api.datasets.analyze_dataset", lambda _path: analysis)
    db = UploadDatabase(dataset)

    result = asyncio.run(
        upload_dataset_file(
            dataset_id=dataset_id,
            file=UploadFile(filename="upload.csv", file=BytesIO(b"id,value\n1,10\n")),
            current_user=current_user,
            db=db,
        )
    )

    quality_result = next(
        item for item in db.added if isinstance(item, DataQualityResult)
    )
    assert result["quality_analysis"] == {
        "result_id": str(quality_result.id),
        "quality_score": 100.0,
        "missing_values": 0,
        "duplicate_rows": 0,
    }
    assert quality_result.dataset_id == dataset_id
    assert quality_result.dataset_version_id is not None
    assert quality_result.created_by == user_id
