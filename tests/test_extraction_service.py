"""
FlowDocs AI - Secure Extraction Service Tests
"""

import stat
from io import BytesIO
from unittest.mock import MagicMock
from zipfile import ZipFile, ZipInfo, ZIP_STORED, ZIP_DEFLATED

import pytest

from app.services.workspace_service import WorkspaceService

from app.security.zip_validator import ZipValidator

from app.services.extraction_service import (
    ExtractionService,
    ExtractionError,
    ExtractionResult,
)

# ==========================================
# Test Fixtures
# ==========================================


@pytest.fixture
def workspace_service(tmp_path, monkeypatch):

    monkeypatch.setattr(
        "app.services.workspace_service.tempfile.tempdir", str(tmp_path)
    )

    return WorkspaceService(expiry_minutes=30)


@pytest.fixture
def workspace(workspace_service):

    workspace = workspace_service.create_workspace()

    yield workspace

    workspace_service.delete_workspace(workspace.workspace_id)


@pytest.fixture
def validator():

    return ZipValidator(
        max_entries=500,
        max_extracted_size_bytes=50 * 1024 * 1024,
        max_single_file_size_bytes=10 * 1024 * 1024,
        max_compression_ratio=100,
    )


@pytest.fixture
def service(validator):

    return ExtractionService(zip_validator=validator)


# ==========================================
# Test Helper Function
# ==========================================


def create_archive(
    workspace, entries, filename="integration.zip", compression=ZIP_STORED
):

    archive_path = workspace.uploads_path / filename

    with ZipFile(archive_path, "w", compression=compression) as archive:

        for name, content in entries:

            archive.writestr(name, content)

    return archive_path


# ==========================================
# 1. Successful Extraction
# ==========================================


def test_successful_extraction(service, workspace):

    archive_path = create_archive(
        workspace, [("flow.iflw", "<flow/>"), ("script.groovy", "// Test")]
    )

    result = service.extract(archive_path, workspace)

    assert isinstance(result, ExtractionResult)

    assert result.total_files == 2

    assert result.extracted_path.is_dir()

    assert result.total_extracted_bytes > 0


# ==========================================
# 2. Extracted File Content
# ==========================================


def test_extracted_file_content(service, workspace):

    archive_path = create_archive(workspace, [("flow.iflw", "<integration/>")])

    result = service.extract(archive_path, workspace)

    extracted_file = result.extracted_path / "flow.iflw"

    assert extracted_file.exists()

    assert extracted_file.read_text(encoding="utf-8") == "<integration/>"


# ==========================================
# 3. Nested Directory Extraction
# ==========================================


def test_nested_directories(service, workspace):

    archive_path = create_archive(
        workspace, [("src/main/resources/flow.iflw", "<flow/>")]
    )

    result = service.extract(archive_path, workspace)

    extracted_file = result.extracted_path / "src" / "main" / "resources" / "flow.iflw"

    assert extracted_file.is_file()

    assert result.total_directories == 3


# ==========================================
# 4. Supported Compression Methods
# ==========================================


@pytest.mark.parametrize("compression", [ZIP_STORED, ZIP_DEFLATED])
def test_supported_compression(service, workspace, compression):

    archive_path = create_archive(
        workspace, [("flow.iflw", "<flow/>")], compression=compression
    )

    result = service.extract(archive_path, workspace)

    assert result.total_files == 1


# ==========================================
# 5. Multiple Resource Extraction
# ==========================================


def test_multiple_resources(service, workspace):

    entries = [
        ("META-INF/MANIFEST.MF", "Manifest"),
        ("src/flow.iflw", "<flow/>"),
        ("script/script1.groovy", "// Test"),
        ("mapping/employee.mmap", "<mapping/>"),
        ("xsd/employee.xsd", "<schema/>"),
        ("wsdl/service.wsdl", "<definitions/>"),
    ]

    archive_path = create_archive(workspace, entries)

    result = service.extract(archive_path, workspace)

    assert result.total_files == 6

    for filename, content in entries:

        extracted_file = result.extracted_path / filename

        assert extracted_file.is_file()

        assert extracted_file.read_text(encoding="utf-8") == content


# ==========================================
# 6. Empty File Extraction
# ==========================================


def test_empty_file(service, workspace):

    archive_path = create_archive(workspace, [("empty.txt", b"")])

    result = service.extract(archive_path, workspace)

    assert result.total_files == 1

    assert result.total_extracted_bytes == 0

    assert (result.extracted_path / "empty.txt").is_file()


# ==========================================
# 7. Binary File Extraction
# ==========================================


def test_binary_file(service, workspace):

    content = bytes(range(256))

    archive_path = create_archive(workspace, [("resource.bin", content)])

    result = service.extract(archive_path, workspace)

    extracted_file = result.extracted_path / "resource.bin"

    assert extracted_file.read_bytes() == content


# ==========================================
# 8. Chunk Based Extraction
# ==========================================


def test_chunk_based_extraction(service, workspace):

    content = b"A" * (256 * 1024)

    archive_path = create_archive(workspace, [("large.txt", content)])

    result = service.extract(archive_path, workspace)

    extracted_file = result.extracted_path / "large.txt"

    assert result.total_extracted_bytes == len(content)

    assert extracted_file.read_bytes() == content


# ==========================================
# 9. Missing Archive
# ==========================================


def test_missing_archive(service, workspace):

    archive_path = workspace.uploads_path / "missing.zip"

    with pytest.raises(ExtractionError, match="unavailable"):

        service.extract(archive_path, workspace)


# ==========================================
# 10. Invalid Archive Extensions
# ==========================================


@pytest.mark.parametrize(
    "filename",
    [
        "integration.pdf",
        "integration.exe",
        "integration.txt",
        "integration.xml",
        "integration.rar",
    ],
)
def test_invalid_extensions(service, workspace, filename):

    archive_path = create_archive(
        workspace, [("flow.iflw", "<flow/>")], filename=filename
    )

    with pytest.raises(ExtractionError, match="Only ZIP archives"):

        service.extract(archive_path, workspace)


# ==========================================
# 11. Corrupted Archive
# ==========================================


def test_corrupted_archive(service, workspace):

    archive_path = workspace.uploads_path / "invalid.zip"

    archive_path.write_bytes(b"Invalid ZIP content")

    with pytest.raises(ExtractionError, match="Unable to extract"):

        service.extract(archive_path, workspace)


# ==========================================
# 12. Empty Archive
# ==========================================


def test_empty_archive(service, workspace):

    archive_path = create_archive(workspace, [])

    with pytest.raises(ExtractionError, match="security validation"):

        service.extract(archive_path, workspace)


# ==========================================
# 13. Invalid Workspace
# ==========================================


def test_invalid_workspace(service, workspace):

    archive_path = create_archive(workspace, [("flow.iflw", "Test")])

    with pytest.raises(ExtractionError, match="Invalid workspace"):

        service.extract(archive_path, None)


# ==========================================
# 14. Archive Outside Upload Directory
# ==========================================


def test_external_archive(service, workspace, tmp_path):

    archive_path = tmp_path / "external.zip"

    with ZipFile(archive_path, "w") as archive:

        archive.writestr("flow.iflw", "<flow/>")

    with pytest.raises(ExtractionError, match="outside the upload directory"):

        service.extract(archive_path, workspace)


# ==========================================
# 15. Path Traversal Prevention
# ==========================================


@pytest.mark.parametrize(
    "filename",
    [
        "../outside.txt",
        "../../outside.txt",
        "src/../outside.txt",
        "/tmp/outside.txt",
        "C:/Windows/outside.txt",
        "folder//file.txt",
    ],
)
def test_path_traversal(service, workspace, filename):

    archive_path = create_archive(workspace, [(filename, "Test")])

    with pytest.raises(ExtractionError, match="security validation"):

        service.extract(archive_path, workspace)

    assert not (workspace.extracted_path / "content").exists()

    assert not (workspace.root_path / "outside.txt").exists()


# ==========================================
# 16. Symbolic Link Prevention
# ==========================================


def test_symbolic_link(service, workspace):

    archive_path = workspace.uploads_path / "integration.zip"

    entry = ZipInfo("link.txt")

    entry.create_system = 3

    entry.external_attr = (stat.S_IFLNK | 0o777) << 16

    with ZipFile(archive_path, "w") as archive:

        archive.writestr(entry, "target.txt")

    with pytest.raises(ExtractionError, match="security validation"):

        service.extract(archive_path, workspace)


# ==========================================
# 17. Duplicate Extraction Prevention
# ==========================================


def test_duplicate_extraction(service, workspace):

    archive_path = create_archive(workspace, [("flow.iflw", "<flow/>")])

    service.extract(archive_path, workspace)

    with pytest.raises(ExtractionError, match="destination already exists"):

        service.extract(archive_path, workspace)


# ==========================================
# 18. Original ZIP Preservation
# ==========================================


def test_original_archive_preserved(service, workspace):

    archive_path = create_archive(workspace, [("flow.iflw", "<flow/>")])

    original_content = archive_path.read_bytes()

    service.extract(archive_path, workspace)

    assert archive_path.exists()

    assert archive_path.read_bytes() == original_content


# ==========================================
# 19. Successful Staging Cleanup
# ==========================================


def test_staging_cleanup(service, workspace):

    archive_path = create_archive(workspace, [("flow.iflw", "Test")])

    service.extract(archive_path, workspace)

    staging_directories = list(workspace.extracted_path.glob("staging-*"))

    assert len(staging_directories) == 0


# ==========================================
# 20. Failed Extraction Cleanup
# ==========================================


def test_failed_extraction_cleanup(service, workspace, monkeypatch):

    archive_path = create_archive(
        workspace, [("first.txt", "First"), ("second.txt", "Second")]
    )

    original_extract = service._extract_file

    def simulate_failure(**kwargs):

        if kwargs["entry"].filename == "second.txt":

            raise ExtractionError("Simulated extraction failure")

        return original_extract(**kwargs)

    monkeypatch.setattr(service, "_extract_file", simulate_failure)

    with pytest.raises(ExtractionError, match="Simulated extraction failure"):

        service.extract(archive_path, workspace)

    assert not (workspace.extracted_path / "content").exists()

    assert not list(workspace.extracted_path.glob("staging-*"))


# ==========================================
# 21. Workspace Isolation
# ==========================================


def test_workspace_isolation(service, workspace, workspace_service):

    second_workspace = workspace_service.create_workspace()

    try:

        archive_path = create_archive(workspace, [("flow.iflw", "Test")])

        with pytest.raises(ExtractionError, match="outside the upload directory"):

            service.extract(archive_path, second_workspace)

        assert not (second_workspace.extracted_path / "content").exists()

    finally:

        workspace_service.delete_workspace(second_workspace.workspace_id)


# ==========================================
# 22. Extracted Size Accuracy
# ==========================================


def test_extracted_size_accuracy(service, workspace):

    archive_path = create_archive(
        workspace,
        [
            ("first.txt", b"A" * 100),
            ("second.txt", b"B" * 200),
            ("third.txt", b"C" * 300),
        ],
    )

    result = service.extract(archive_path, workspace)

    assert result.total_extracted_bytes == 600

    assert result.total_files == 3


# ==========================================
# 23. Invalid Service Configuration
# ==========================================


@pytest.mark.parametrize("invalid_validator", [None, "invalid", 123, True])
def test_invalid_validator(invalid_validator):

    with pytest.raises(ValueError, match="valid ZipValidator"):

        ExtractionService(invalid_validator)


# ==========================================
# 24. Runtime Individual File Size Limit
# ==========================================


def test_runtime_file_size_limit(validator, tmp_path):

    validator.max_single_file_size_bytes = 10

    service = ExtractionService(validator)

    archive = MagicMock()

    archive.open.return_value = BytesIO(b"A" * 11)

    entry = ZipInfo("test.txt")

    entry.file_size = 11

    entry.compress_size = 11

    with pytest.raises(ExtractionError, match="Individual extracted file"):

        service._extract_file(archive, entry, tmp_path / "test.txt", 0)


# ==========================================
# 25. Runtime Total Size Limit
# ==========================================


def test_runtime_total_size_limit(validator, tmp_path):

    validator.max_extracted_size_bytes = 100

    service = ExtractionService(validator)

    archive = MagicMock()

    archive.open.return_value = BytesIO(b"A" * 60)

    entry = ZipInfo("test.txt")

    entry.file_size = 60

    entry.compress_size = 60

    with pytest.raises(ExtractionError, match="Total extracted size"):

        service._extract_file(archive, entry, tmp_path / "test.txt", 50)


# ==========================================
# 26. Runtime Declared Size Mismatch
# ==========================================


def test_declared_size_mismatch(service, tmp_path):

    archive = MagicMock()

    archive.open.return_value = BytesIO(b"A" * 20)

    entry = ZipInfo("test.txt")

    entry.file_size = 10

    entry.compress_size = 10

    with pytest.raises(ExtractionError, match="declared size"):

        service._extract_file(archive, entry, tmp_path / "test.txt", 0)


# ==========================================
# 27. Runtime Compression Ratio
# ==========================================


def test_runtime_compression_ratio(service, tmp_path):

    archive = MagicMock()

    archive.open.return_value = BytesIO(b"A" * 101)

    entry = ZipInfo("test.txt")

    entry.file_size = 101

    entry.compress_size = 1

    with pytest.raises(ExtractionError, match="Runtime compression ratio"):

        service._extract_file(archive, entry, tmp_path / "test.txt", 0)


# ==========================================
# 28. Incomplete File Extraction
# ==========================================


def test_incomplete_file_extraction(service, tmp_path):

    archive = MagicMock()

    archive.open.return_value = BytesIO(b"A" * 5)

    entry = ZipInfo("test.txt")

    entry.file_size = 10

    entry.compress_size = 10

    with pytest.raises(ExtractionError, match="file size mismatch"):

        service._extract_file(archive, entry, tmp_path / "test.txt", 0)


# ==========================================
# 29. CRC Integrity Verification
# ==========================================


def test_crc_integrity(service, workspace):

    content = b"FLOWDOCS_INTEGRITY_TEST"

    archive_path = create_archive(workspace, [("integrity.txt", content)])

    archive_bytes = bytearray(archive_path.read_bytes())

    position = archive_bytes.index(content)

    archive_bytes[position] ^= 0x01

    archive_path.write_bytes(archive_bytes)

    with pytest.raises(ExtractionError, match="Unable to extract"):

        service.extract(archive_path, workspace)

    assert not (workspace.extracted_path / "content").exists()

    assert not list(workspace.extracted_path.glob("staging-*"))


# ==========================================
# 30. Extraction Destination Containment
# ==========================================


def test_destination_containment(service, workspace):

    archive_path = create_archive(
        workspace, [("src/flow.iflw", "<flow/>"), ("script/test.groovy", "// Test")]
    )

    result = service.extract(archive_path, workspace)

    assert result.extracted_path == (workspace.extracted_path / "content")

    for path in result.extracted_path.rglob("*"):

        assert path.resolve().is_relative_to(result.extracted_path.resolve())

        assert not path.is_symlink()
