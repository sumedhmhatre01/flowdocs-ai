"""
FlowDocs AI - Nested Extraction Service Tests
"""

from dataclasses import FrozenInstanceError
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile, ZIP_STORED

import pytest

from app.security.zip_validator import ZipValidator

from app.services.workspace_service import WorkspaceService

from app.services.extraction_service import ExtractionService

from app.services.export_detection_service import ExportType

from app.services.nested_extraction_service import (
    NestedExtractionService,
    NestedExtractionError,
    NestedExtractionResult,
    ExtractedArtifact,
)

# ==========================================
# Constants
# ==========================================

MB = 1024 * 1024


# ==========================================
# Fixtures
# ==========================================


@pytest.fixture
def validator():

    return ZipValidator(
        max_entries=500,
        max_extracted_size_bytes=50 * MB,
        max_single_file_size_bytes=10 * MB,
        max_compression_ratio=100,
    )


@pytest.fixture
def service(validator):

    return NestedExtractionService(validator)


@pytest.fixture
def workspace(tmp_path, monkeypatch):

    monkeypatch.setattr(
        "app.services.workspace_service.tempfile.tempdir", str(tmp_path)
    )

    manager = WorkspaceService(expiry_minutes=30)

    current_workspace = manager.create_workspace()

    try:

        yield current_workspace

    finally:

        manager.delete_workspace(current_workspace.workspace_id)


# ==========================================
# Helper Functions
# ==========================================


def create_nested_zip(files=None):

    if files is None:

        files = {
            "META-INF/MANIFEST.MF": "Manifest-Version: 1.0",
            "src/main/resources/scenarioflows/"
            "integrationflow/TestFlow.iflw": "<definitions/>",
            "src/main/resources/parameters.prop": "parameter=value",
            ".project": "<projectDescription/>",
        }

    buffer = BytesIO()

    with ZipFile(buffer, "w", compression=ZIP_STORED) as archive:

        for filename, content in files.items():

            archive.writestr(filename, content)

    return buffer.getvalue()


def create_outer_archive(workspace, files):

    archive_path = workspace.uploads_path / "IntegrationPackage.zip"

    with ZipFile(archive_path, "w", compression=ZIP_STORED) as archive:

        for filename, content in files.items():

            archive.writestr(filename, content)

    return archive_path


def prepare_archive(workspace, validator, files):

    archive_path = create_outer_archive(workspace, files)

    extraction_service = ExtractionService(validator)

    extraction_service.extract(archive_path, workspace)

    return archive_path


def assert_no_staging_directories(workspace):

    staging_directories = list(workspace.extracted_path.glob("nested-staging-*"))

    assert staging_directories == []


# ==========================================
# Service Initialization Tests
# ==========================================


def test_service_initialization(validator):

    service = NestedExtractionService(validator)

    assert service.zip_validator is validator

    assert isinstance(service.extraction_service, ExtractionService)


@pytest.mark.parametrize(
    "invalid_validator", [None, True, False, 100, "validator", [], {}]
)
def test_invalid_validator(invalid_validator):

    with pytest.raises(ValueError):

        NestedExtractionService(invalid_validator)


# ==========================================
# Direct iFlow Tests
# ==========================================


def test_direct_iflow(service, workspace, validator):

    archive_path = prepare_archive(
        workspace,
        validator,
        {
            "src/main/resources/scenarioflows/"
            "integrationflow/Employee.iflw": "<definitions/>"
        },
    )

    result = service.extract(archive_path, workspace)

    assert result.export_type == (ExportType.DIRECT_IFLOW)

    assert result.artifact_count == 0

    assert result.nested_root is None

    assert result.has_nested_artifacts is False


def test_direct_multiple_iflows(service, workspace, validator):

    archive_path = prepare_archive(
        workspace,
        validator,
        {
            "flows/Employee.iflw": "<definitions/>",
            "flows/Orders.iflw": "<definitions/>",
            "flows/Materials.iflw": "<definitions/>",
        },
    )

    result = service.extract(archive_path, workspace)

    assert result.artifact_count == 0

    assert result.budget_state.used_entries == 3


def test_direct_export_no_nested_directory(service, workspace, validator):

    archive_path = prepare_archive(
        workspace, validator, {"Flow.iflw": "<definitions/>"}
    )

    service.extract(archive_path, workspace)

    assert not (workspace.extracted_path / "nested").exists()


# ==========================================
# Nested Package Extraction Tests
# ==========================================


def test_single_nested_archive(service, workspace, validator):

    archive_path = prepare_archive(
        workspace, validator, {"abc123_content": create_nested_zip()}
    )

    result = service.extract(archive_path, workspace)

    assert result.export_type == (ExportType.INTEGRATION_PACKAGE)

    assert result.artifact_count == 1

    assert result.has_nested_artifacts is True

    assert result.nested_root.is_dir()


def test_multiple_nested_archives(service, workspace, validator):

    files = {f"artifact_{index}_content": create_nested_zip() for index in range(5)}

    archive_path = prepare_archive(workspace, validator, files)

    result = service.extract(archive_path, workspace)

    assert result.artifact_count == 5

    assert result.total_nested_files == 20


def test_nested_archive_with_metadata(service, workspace, validator):

    archive_path = prepare_archive(
        workspace,
        validator,
        {
            "abc123_content": create_nested_zip(),
            "resources.cnt": "1",
            "contentmetadata.md": "metadata",
            "hash": "sample",
            "ExportInformation.info": "export",
        },
    )

    result = service.extract(archive_path, workspace)

    assert result.artifact_count == 1

    assert result.budget_state.used_entries == 9


def test_uppercase_nested_archive(service, workspace, validator):

    archive_path = prepare_archive(
        workspace, validator, {"ABC123_CONTENT": create_nested_zip()}
    )

    result = service.extract(archive_path, workspace)

    assert result.artifact_count == 1


def test_nested_archive_in_subdirectory(service, workspace, validator):

    archive_path = prepare_archive(
        workspace, validator, {"resources/package/abc_content": create_nested_zip()}
    )

    result = service.extract(archive_path, workspace)

    assert result.artifact_count == 1


def test_nested_iflow_file_exists(service, workspace, validator):

    archive_path = prepare_archive(
        workspace, validator, {"abc_content": create_nested_zip()}
    )

    result = service.extract(archive_path, workspace)

    artifact = result.artifacts[0]

    iflow_path = (
        artifact.extracted_path
        / "src/main/resources/scenarioflows"
        / "integrationflow/TestFlow.iflw"
    )

    assert iflow_path.is_file()

    assert iflow_path.read_text(encoding="utf-8") == "<definitions/>"


def test_nested_manifest_exists(service, workspace, validator):

    archive_path = prepare_archive(
        workspace, validator, {"abc_content": create_nested_zip()}
    )

    result = service.extract(archive_path, workspace)

    manifest_path = result.artifacts[0].extracted_path / "META-INF/MANIFEST.MF"

    assert manifest_path.is_file()


# ==========================================
# Artifact Isolation Tests
# ==========================================


def test_artifact_directory_names(service, workspace, validator):

    archive_path = prepare_archive(
        workspace,
        validator,
        {
            "A_content": create_nested_zip(),
            "B_content": create_nested_zip(),
            "C_content": create_nested_zip(),
        },
    )

    result = service.extract(archive_path, workspace)

    artifact_ids = [artifact.artifact_id for artifact in result.artifacts]

    assert artifact_ids == ["artifact-0001", "artifact-0002", "artifact-0003"]


def test_artifact_isolation(service, workspace, validator):

    first = create_nested_zip({"Flow.iflw": "First artifact"})

    second = create_nested_zip({"Flow.iflw": "Second artifact"})

    archive_path = prepare_archive(
        workspace, validator, {"A_content": first, "B_content": second}
    )

    result = service.extract(archive_path, workspace)

    first_path = result.artifacts[0].extracted_path / "Flow.iflw"

    second_path = result.artifacts[1].extracted_path / "Flow.iflw"

    assert first_path != second_path

    assert first_path.read_text() == ("First artifact")

    assert second_path.read_text() == ("Second artifact")


def test_original_archive_preserved(service, workspace, validator):

    archive_path = prepare_archive(
        workspace, validator, {"abc_content": create_nested_zip()}
    )

    original_data = archive_path.read_bytes()

    service.extract(archive_path, workspace)

    assert archive_path.is_file()

    assert archive_path.read_bytes() == original_data


def test_original_nested_archive_preserved(service, workspace, validator):

    nested_data = create_nested_zip()

    archive_path = prepare_archive(workspace, validator, {"abc_content": nested_data})

    service.extract(archive_path, workspace)

    nested_path = workspace.extracted_path / "content" / "abc_content"

    assert nested_path.read_bytes() == nested_data


# ==========================================
# Hybrid Export Tests
# ==========================================


def test_hybrid_export(service, workspace, validator):

    archive_path = prepare_archive(
        workspace,
        validator,
        {"Direct.iflw": "<definitions/>", "abc_content": create_nested_zip()},
    )

    result = service.extract(archive_path, workspace)

    assert result.export_type == (ExportType.HYBRID_EXPORT)

    assert result.artifact_count == 1


def test_multiple_hybrid_artifacts(service, workspace, validator):

    archive_path = prepare_archive(
        workspace,
        validator,
        {
            "FlowA.iflw": "<definitions/>",
            "FlowB.iflw": "<definitions/>",
            "A_content": create_nested_zip(),
            "B_content": create_nested_zip(),
            "C_content": create_nested_zip(),
        },
    )

    result = service.extract(archive_path, workspace)

    assert result.export_type == (ExportType.HYBRID_EXPORT)

    assert result.artifact_count == 3

    assert result.total_nested_files == 12


# ==========================================
# Complex Artifact Resource Tests
# ==========================================


def test_complex_nested_artifact(service, workspace, validator):

    resources = {
        "integrationflow/Complex.iflw": "<definitions/>",
        "script/Validation.groovy": "Script resource",
        "script/Transformation.groovy": "Script resource",
        "script/Processing.js": "Script resource",
        "mapping/OrderMapping.mmap": "Mapping resource",
        "mapping/Transformation.xsl": "XSLT resource",
        "schema/Order.xsd": "Schema resource",
        "wsdl/OrderService.wsdl": "WSDL resource",
        "edmx/Employee.edmx": "EDMX resource",
        "parameters.prop": "key=value",
        "parameters.propdef": "Parameter definition",
        "META-INF/MANIFEST.MF": "Manifest-Version: 1.0",
        ".project": "<projectDescription/>",
    }

    archive_path = prepare_archive(
        workspace, validator, {"complex_content": create_nested_zip(resources)}
    )

    result = service.extract(archive_path, workspace)

    assert result.total_nested_files == 13

    artifact = result.artifacts[0]

    for resource in resources:

        assert (artifact.extracted_path / resource).is_file()


def test_unknown_resource_preserved(service, workspace, validator):

    archive_path = prepare_archive(
        workspace,
        validator,
        {
            "abc_content": create_nested_zip(
                {"Flow.iflw": "<definitions/>", "custom.future": "Unknown resource"}
            )
        },
    )

    result = service.extract(archive_path, workspace)

    unknown_resource = result.artifacts[0].extracted_path / "custom.future"

    assert unknown_resource.is_file()


# ==========================================
# Cumulative Budget Tests
# ==========================================


def test_cumulative_entry_count(service, workspace, validator):

    archive_path = prepare_archive(
        workspace,
        validator,
        {"A_content": create_nested_zip(), "B_content": create_nested_zip()},
    )

    result = service.extract(archive_path, workspace)

    # 2 outer entries + 8 nested entries

    assert result.budget_state.used_entries == 10

    assert result.budget_state.remaining_entries == 490


def test_cumulative_extracted_bytes(service, workspace, validator):

    nested_data = create_nested_zip({"Flow.iflw": b"1234567890"})

    archive_path = prepare_archive(workspace, validator, {"abc_content": nested_data})

    result = service.extract(archive_path, workspace)

    expected_bytes = len(nested_data) + 10

    assert result.budget_state.used_extracted_bytes == expected_bytes

    assert result.total_nested_extracted_bytes == 10


def test_cumulative_entry_limit_exceeded(workspace):

    validator = ZipValidator(
        max_entries=8,
        max_extracted_size_bytes=50 * MB,
        max_single_file_size_bytes=10 * MB,
        max_compression_ratio=100,
    )

    service = NestedExtractionService(validator)

    archive_path = prepare_archive(
        workspace,
        validator,
        {"A_content": create_nested_zip(), "B_content": create_nested_zip()},
    )

    with pytest.raises(NestedExtractionError, match="cumulative"):

        service.extract(archive_path, workspace)

    assert not (workspace.extracted_path / "nested").exists()

    assert_no_staging_directories(workspace)


def test_cumulative_size_limit_exceeded(workspace):

    nested_data = create_nested_zip({"Flow.iflw": b"A" * 1000})

    validator = ZipValidator(
        max_entries=500,
        max_extracted_size_bytes=(len(nested_data) + 999),
        max_single_file_size_bytes=10 * MB,
        max_compression_ratio=100,
    )

    service = NestedExtractionService(validator)

    archive_path = prepare_archive(workspace, validator, {"abc_content": nested_data})

    with pytest.raises(NestedExtractionError, match="cumulative"):

        service.extract(archive_path, workspace)

    assert_no_staging_directories(workspace)


def test_exact_cumulative_entry_limit(workspace):

    validator = ZipValidator(
        max_entries=5,
        max_extracted_size_bytes=50 * MB,
        max_single_file_size_bytes=10 * MB,
        max_compression_ratio=100,
    )

    service = NestedExtractionService(validator)

    archive_path = prepare_archive(
        workspace, validator, {"abc_content": create_nested_zip()}
    )

    result = service.extract(archive_path, workspace)

    assert result.budget_state.remaining_entries == 0


def test_exact_cumulative_size_limit(workspace):

    nested_data = create_nested_zip({"Flow.iflw": b"A" * 1000})

    validator = ZipValidator(
        max_entries=500,
        max_extracted_size_bytes=(len(nested_data) + 1000),
        max_single_file_size_bytes=10 * MB,
        max_compression_ratio=100,
    )

    service = NestedExtractionService(validator)

    archive_path = prepare_archive(workspace, validator, {"abc_content": nested_data})

    result = service.extract(archive_path, workspace)

    assert result.budget_state.remaining_bytes == 0


# ==========================================
# Invalid Nested Archive Tests
# ==========================================


def test_invalid_nested_archive(service, workspace, validator):

    archive_path = prepare_archive(
        workspace, validator, {"abc_content": b"Invalid ZIP data"}
    )

    with pytest.raises(NestedExtractionError):

        service.extract(archive_path, workspace)


def test_empty_nested_archive_file(service, workspace, validator):

    archive_path = prepare_archive(workspace, validator, {"abc_content": b""})

    with pytest.raises(NestedExtractionError):

        service.extract(archive_path, workspace)


def test_empty_nested_zip(service, workspace, validator):

    archive_path = prepare_archive(
        workspace, validator, {"abc_content": create_nested_zip({})}
    )

    with pytest.raises(NestedExtractionError):

        service.extract(archive_path, workspace)


def test_valid_and_invalid_nested_archives(service, workspace, validator):

    archive_path = prepare_archive(
        workspace,
        validator,
        {"A_content": create_nested_zip(), "B_content": b"Corrupted archive"},
    )

    with pytest.raises(NestedExtractionError):

        service.extract(archive_path, workspace)

    assert_no_staging_directories(workspace)


def test_invalid_nested_archive_with_direct_iflow(service, workspace, validator):

    archive_path = prepare_archive(
        workspace,
        validator,
        {"Flow.iflw": "<definitions/>", "invalid_content": b"Invalid archive"},
    )

    with pytest.raises(NestedExtractionError):

        service.extract(archive_path, workspace)


# ==========================================
# Path Traversal Security Tests
# ==========================================


@pytest.mark.parametrize(
    "unsafe_filename",
    [
        "../escape.txt",
        "../../escape.txt",
        "/absolute.txt",
        "C:/unsafe.txt",
        "folder/../../escape.txt",
        "folder/../escape.txt",
        "folder//unsafe.txt",
        "folder/./unsafe.txt",
        "CON.txt",
        "NUL.txt",
    ],
)
def test_unsafe_nested_paths(service, workspace, validator, unsafe_filename):

    nested_data = create_nested_zip(
        {"Flow.iflw": "<definitions/>", unsafe_filename: "Invalid resource"}
    )

    archive_path = prepare_archive(workspace, validator, {"abc_content": nested_data})

    with pytest.raises(NestedExtractionError):

        service.extract(archive_path, workspace)

    assert not (workspace.extracted_path / "nested").exists()

    assert_no_staging_directories(workspace)


# ==========================================
# Recursive Extraction Prevention
# ==========================================


def test_no_recursive_extraction(service, workspace, validator):

    inner_archive = create_nested_zip({"DeepFlow.iflw": "<definitions/>"})

    nested_archive = create_nested_zip(
        {"Flow.iflw": "<definitions/>", "deep_content": inner_archive}
    )

    archive_path = prepare_archive(
        workspace, validator, {"abc_content": nested_archive}
    )

    result = service.extract(archive_path, workspace)

    assert result.artifact_count == 1

    artifact = result.artifacts[0]

    assert (artifact.extracted_path / "deep_content").is_file()

    deep_files = list(artifact.extracted_path.rglob("DeepFlow.iflw"))

    assert deep_files == []


# ==========================================
# Workspace Security Tests
# ==========================================


def test_invalid_workspace(service, tmp_path):

    with pytest.raises(NestedExtractionError):

        service.extract(tmp_path / "archive.zip", None)


@pytest.mark.parametrize("invalid_path", [None, "", 123, [], {}])
def test_invalid_archive_path_type(service, workspace, invalid_path):

    with pytest.raises(NestedExtractionError):

        service.extract(invalid_path, workspace)


def test_missing_original_archive(service, workspace):

    with pytest.raises(NestedExtractionError):

        service.extract(workspace.uploads_path / "missing.zip", workspace)


def test_missing_content_directory(service, workspace):

    archive_path = create_outer_archive(workspace, {"abc_content": create_nested_zip()})

    with pytest.raises(NestedExtractionError):

        service.extract(archive_path, workspace)


def test_archive_outside_workspace(service, workspace, tmp_path):

    archive_path = tmp_path / "external.zip"

    archive_path.write_bytes(create_nested_zip())

    with pytest.raises(NestedExtractionError):

        service.extract(archive_path, workspace)


def test_existing_destination_rejected(service, workspace, validator):

    archive_path = prepare_archive(
        workspace, validator, {"abc_content": create_nested_zip()}
    )

    destination = workspace.extracted_path / "nested"

    destination.mkdir()

    marker = destination / "existing.txt"

    marker.write_text("Preserve me")

    with pytest.raises(NestedExtractionError):

        service.extract(archive_path, workspace)

    assert marker.read_text() == "Preserve me"


def test_duplicate_extraction_rejected(service, workspace, validator):

    archive_path = prepare_archive(
        workspace, validator, {"abc_content": create_nested_zip()}
    )

    first_result = service.extract(archive_path, workspace)

    with pytest.raises(NestedExtractionError):

        service.extract(archive_path, workspace)

    assert first_result.nested_root.is_dir()


# ==========================================
# Cleanup Tests
# ==========================================


def test_successful_staging_cleanup(service, workspace, validator):

    archive_path = prepare_archive(
        workspace, validator, {"abc_content": create_nested_zip()}
    )

    service.extract(archive_path, workspace)

    assert_no_staging_directories(workspace)


def test_partial_failure_cleanup(service, workspace, validator):

    first_archive = create_nested_zip()

    second_archive = create_nested_zip({"../unsafe.txt": "Invalid path"})

    archive_path = prepare_archive(
        workspace, validator, {"A_content": first_archive, "B_content": second_archive}
    )

    with pytest.raises(NestedExtractionError):

        service.extract(archive_path, workspace)

    assert not (workspace.extracted_path / "nested").exists()

    assert_no_staging_directories(workspace)

    assert (workspace.extracted_path / "content").is_dir()


def test_runtime_failure_cleanup(service, workspace, validator, monkeypatch):

    archive_path = prepare_archive(
        workspace, validator, {"abc_content": create_nested_zip()}
    )

    def simulate_failure(*args, **kwargs):

        raise OSError("Simulated extraction failure")

    monkeypatch.setattr(service.extraction_service, "_extract_file", simulate_failure)

    with pytest.raises(NestedExtractionError):

        service.extract(archive_path, workspace)

    assert_no_staging_directories(workspace)

    assert not (workspace.extracted_path / "nested").exists()


# ==========================================
# Result Integrity Tests
# ==========================================


def test_result_type(service, workspace, validator):

    archive_path = prepare_archive(
        workspace, validator, {"abc_content": create_nested_zip()}
    )

    result = service.extract(archive_path, workspace)

    assert isinstance(result, NestedExtractionResult)

    assert isinstance(result.artifacts[0], ExtractedArtifact)


def test_result_immutable(service, workspace, validator):

    archive_path = prepare_archive(
        workspace, validator, {"abc_content": create_nested_zip()}
    )

    result = service.extract(archive_path, workspace)

    with pytest.raises(FrozenInstanceError):

        result.nested_root = None


def test_artifact_immutable(service, workspace, validator):

    archive_path = prepare_archive(
        workspace, validator, {"abc_content": create_nested_zip()}
    )

    result = service.extract(archive_path, workspace)

    with pytest.raises(FrozenInstanceError):

        result.artifacts[0].artifact_id = "modified"


def test_artifacts_tuple(service, workspace, validator):

    archive_path = prepare_archive(
        workspace, validator, {"abc_content": create_nested_zip()}
    )

    result = service.extract(archive_path, workspace)

    assert isinstance(result.artifacts, tuple)


def test_artifact_statistics(service, workspace, validator):

    nested_data = create_nested_zip(
        {"Flow.iflw": b"12345", "script/Test.groovy": b"1234567890"}
    )

    archive_path = prepare_archive(workspace, validator, {"abc_content": nested_data})

    result = service.extract(archive_path, workspace)

    artifact = result.artifacts[0]

    assert artifact.total_entries == 2

    assert artifact.total_files == 2

    assert artifact.total_directories == 1

    assert artifact.total_extracted_bytes == 15


def test_final_artifact_paths(service, workspace, validator):

    archive_path = prepare_archive(
        workspace, validator, {"abc_content": create_nested_zip()}
    )

    result = service.extract(archive_path, workspace)

    artifact = result.artifacts[0]

    assert artifact.extracted_path == (
        workspace.extracted_path / "nested" / "artifact-0001"
    )

    assert artifact.extracted_path.is_dir()

    assert artifact.source_path.is_file()
