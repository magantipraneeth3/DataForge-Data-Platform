import logging
from pathlib import Path
from uuid import UUID, uuid4
from zipfile import ZipFile

import pandas as pd
from fastapi import HTTPException, UploadFile, status
from starlette.concurrency import run_in_threadpool


logger = logging.getLogger(__name__)

ALLOWED_EXTENSIONS = {".csv", ".json", ".xlsx"}
MAX_UPLOAD_BYTES = 50 * 1024 * 1024
MAX_UNCOMPRESSED_XLSX_BYTES = 200 * 1024 * 1024
MAX_XLSX_ENTRIES = 10_000
UPLOAD_CHUNK_BYTES = 1024 * 1024

BACKEND_DIR = Path(__file__).resolve().parents[2]
UPLOAD_DIR = BACKEND_DIR / "storage" / "uploads"
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)


def _read_dataframe(file_path: Path, extension: str) -> pd.DataFrame:
    if extension == ".csv":
        return pd.read_csv(file_path)
    if extension == ".json":
        return pd.read_json(file_path)
    return pd.read_excel(file_path)


async def save_and_validate_file(
    file: UploadFile,
    organization_id: UUID,
    dataset_id: UUID,
):
    if not file.filename:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="File name is required.",
        )

    # Treat both slash styles as path separators so client supplied paths
    # cannot escape the organization and dataset storage directories.
    file_name = file.filename.replace("\\", "/").rsplit("/", 1)[-1].strip()
    if not file_name or file_name in {".", ".."}:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="A valid file name is required.",
        )

    extension = Path(file_name).suffix.lower()
    if extension not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unsupported file type. Allowed types: CSV, JSON, XLSX.",
        )

    dataset_dir = UPLOAD_DIR / str(organization_id) / str(dataset_id)
    dataset_dir.mkdir(parents=True, exist_ok=True)

    # A unique on-disk name preserves older dataset versions and does not
    # trust a path supplied in the multipart request.
    file_path = dataset_dir / f"{uuid4().hex}{extension}"
    file_size = 0

    try:
        with file_path.open("xb") as destination:
            while chunk := await file.read(UPLOAD_CHUNK_BYTES):
                file_size += len(chunk)
                if file_size > MAX_UPLOAD_BYTES:
                    raise HTTPException(
                        status_code=status.HTTP_413_CONTENT_TOO_LARGE,
                        detail="The uploaded file exceeds the 50 MB limit.",
                    )
                destination.write(chunk)

        if file_size == 0:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Uploaded file is empty.",
            )

        if extension == ".xlsx":
            with ZipFile(file_path) as workbook:
                entries = workbook.infolist()
                expanded_size = sum(entry.file_size for entry in entries)
            if (
                len(entries) > MAX_XLSX_ENTRIES
                or expanded_size > MAX_UNCOMPRESSED_XLSX_BYTES
            ):
                raise HTTPException(
                    status_code=status.HTTP_413_CONTENT_TOO_LARGE,
                    detail="The workbook expands beyond the supported size limit.",
                )

        dataframe = await run_in_threadpool(
            _read_dataframe,
            file_path,
            extension,
        )

        normalized_columns = [
            str(column).strip().lower().replace(" ", "_")
            for column in dataframe.columns
        ]
        if len(normalized_columns) != len(set(normalized_columns)):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Column names must be unique after normalization.",
            )

        if dataframe.empty or dataframe.dropna(how="all").empty:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="The uploaded dataset contains no rows.",
            )

        return {
            "file_name": file_name,
            "file_path": str(file_path),
            "file_size": file_size,
            "row_count": len(dataframe),
            "column_count": len(dataframe.columns),
            "columns": [str(column) for column in dataframe.columns],
        }
    except HTTPException:
        file_path.unlink(missing_ok=True)
        raise
    except Exception as exc:
        file_path.unlink(missing_ok=True)
        logger.exception("Unable to validate uploaded dataset file")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unable to parse the uploaded file. Verify that it is a valid CSV, JSON, or XLSX dataset.",
        ) from exc
