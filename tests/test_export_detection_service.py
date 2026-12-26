"""
FlowDocs AI - Export Detection Service Tests
"""

from pathlib import Path
from zipfile import ZipFile
from dataclasses import FrozenInstanceError

import pytest

from app.services.export_detection_service import (
    ExportDetectionService,
    ExportDetectionError,
    ExportDetectionResult,
    ExportType,
)

# ==========================================
# Fixtures
# ==========================================


@pytest.fixture
def service():
    return ExportDetectionService()


@pytest.fixture
def extracted_path(tmp_path):

    path = tmp_path / "content"

    path.mkdir()

    return path


# ==========================================
# Helper Functions
# ==========================================


def create_file(root, relative_path, content="test"):

    file_path = root / relative_path

    file_path.parent.mkdir(parents=True, exist_ok=True)

    file_path.write_text(content, encoding="utf-8")

    return file_path


def create_nested_archive(root, filename):

    archive_path = root / filename

    archive_path.parent.mkdir(parents=True, exist_ok=True)

    with ZipFile(archive_path, "w") as archive:

        archive.writestr(
            "src/main/resources/scenarioflows/" "integrationflow/TestFlow.iflw",
            "<definitions/>",
        )

        archive.writestr("META-INF/MANIFEST.MF", "Manifest-Version: 1.0")

    return archive_path


# ==========================================
# Direct iFlow Detection
# ==========================================


def test_direct_iflow(service, extracted_path):

    create_file(
        extracted_path,
        "src/main/resources/scenarioflows/" "integrationflow/Employee.iflw",
    )

    result = service.detect(extracted_path)

    assert result.export_type == ExportType.DIRECT_IFLOW
    assert result.iflow_count == 1
    assert result.nested_archive_count == 0


def test_multiple_iflows(service, extracted_path):

    for index in range(10):

        create_file(extracted_path, f"flows/Integration_{index}.iflw")

    result = service.detect(extracted_path)

    assert result.iflow_count == 10
    assert result.has_multiple_iflows is True


def test_single_iflow_flag(service, extracted_path):

    create_file(extracted_path, "Flow.iflw")

    result = service.detect(extracted_path)

    assert result.has_multiple_iflows is False


def test_uppercase_extension(service, extracted_path):

    create_file(extracted_path, "Employee.IFLW")

    result = service.detect(extracted_path)

    assert result.iflow_count == 1


def test_mixed_case_extension(service, extracted_path):

    create_file(extracted_path, "Employee.iFlW")

    result = service.detect(extracted_path)

    assert result.iflow_count == 1


def test_custom_iflow_name(service, extracted_path):

    create_file(extracted_path, "SAP_S4HANA_Order_Processing_V2.iflw")

    result = service.detect(extracted_path)

    assert result.iflow_count == 1


def test_iflow_with_spaces(service, extracted_path):

    create_file(extracted_path, "Purchase Order Integration.iflw")

    result = service.detect(extracted_path)

    assert result.iflow_count == 1


def test_deep_directory_structure(service, extracted_path):

    create_file(extracted_path, "a/b/c/d/e/f/g/h/i/j/Complex.iflw")

    result = service.detect(extracted_path)

    assert result.iflow_count == 1


def test_same_filename_different_directories(service, extracted_path):

    create_file(extracted_path, "A/Flow.iflw")
    create_file(extracted_path, "B/Flow.iflw")

    result = service.detect(extracted_path)

    assert result.iflow_count == 2


# ==========================================
# Integration Package Detection
# ==========================================


def test_package_export(service, extracted_path):

    create_nested_archive(extracted_path, "abc123_content")

    result = service.detect(extracted_path)

    assert result.export_type == (ExportType.INTEGRATION_PACKAGE)

    assert result.nested_archive_count == 1
    assert result.iflow_count == 0


def test_multiple_nested_archives(service, extracted_path):

    for index in range(10):

        create_nested_archive(extracted_path, f"artifact_{index}_content")

    result = service.detect(extracted_path)

    assert result.nested_archive_count == 10


def test_nested_archive_flag(service, extracted_path):

    create_nested_archive(extracted_path, "artifact_content")

    result = service.detect(extracted_path)

    assert result.has_nested_archives is True


def test_no_nested_archive_flag(service, extracted_path):

    create_file(extracted_path, "Flow.iflw")

    result = service.detect(extracted_path)

    assert result.has_nested_archives is False


def test_uppercase_nested_archive(service, extracted_path):

    create_nested_archive(extracted_path, "ARTIFACT_CONTENT")

    result = service.detect(extracted_path)

    assert result.nested_archive_count == 1


def test_nested_archive_in_subdirectory(service, extracted_path):

    create_nested_archive(extracted_path, "package/resources/abc_content")

    result = service.detect(extracted_path)

    assert result.nested_archive_count == 1


def test_package_with_metadata(service, extracted_path):

    create_nested_archive(extracted_path, "abc123_content")

    create_file(extracted_path, "resources.cnt")
    create_file(extracted_path, "contentmetadata.md")
    create_file(extracted_path, "hash")
    create_file(extracted_path, "ExportInformation.info")

    result = service.detect(extracted_path)

    assert result.total_files == 5

    assert result.export_type == (ExportType.INTEGRATION_PACKAGE)


# ==========================================
# Hybrid Export Detection
# ==========================================


def test_hybrid_export(service, extracted_path):

    create_file(extracted_path, "Flow.iflw")

    create_nested_archive(extracted_path, "artifact_content")

    result = service.detect(extracted_path)

    assert result.export_type == ExportType.HYBRID_EXPORT
    assert result.iflow_count == 1
    assert result.nested_archive_count == 1


def test_complex_hybrid_export(service, extracted_path):

    for index in range(5):

        create_file(extracted_path, f"flows/Flow_{index}.iflw")

        create_nested_archive(extracted_path, f"packages/artifact_{index}_content")

    result = service.detect(extracted_path)

    assert result.export_type == ExportType.HYBRID_EXPORT
    assert result.iflow_count == 5
    assert result.nested_archive_count == 5
    assert result.total_files == 10


# ==========================================
# Resource Detection
# ==========================================


def test_manifest_detection(service, extracted_path):

    create_file(extracted_path, "Flow.iflw")

    create_file(extracted_path, "META-INF/MANIFEST.MF")

    result = service.detect(extracted_path)

    assert len(result.manifest_files) == 1


def test_project_detection(service, extracted_path):

    create_file(extracted_path, "Flow.iflw")
    create_file(extracted_path, ".project")

    result = service.detect(extracted_path)

    assert len(result.project_files) == 1


def test_parameter_detection(service, extracted_path):

    create_file(extracted_path, "Flow.iflw")
    create_file(extracted_path, "parameters.prop")
    create_file(extracted_path, "parameters.propdef")

    result = service.detect(extracted_path)

    assert len(result.parameter_files) == 2


def test_metainfo_detection(service, extracted_path):

    create_file(extracted_path, "Flow.iflw")
    create_file(extracted_path, "metainfo.prop")

    result = service.detect(extracted_path)

    assert len(result.parameter_files) == 1


def test_multiple_manifests(service, extracted_path):

    create_file(extracted_path, "Flow.iflw")
    create_file(extracted_path, "A/META-INF/MANIFEST.MF")
    create_file(extracted_path, "B/META-INF/MANIFEST.MF")

    result = service.detect(extracted_path)

    assert len(result.manifest_files) == 2


def test_optional_resources_absent(service, extracted_path):

    create_file(extracted_path, "Flow.iflw")

    result = service.detect(extracted_path)

    assert len(result.manifest_files) == 0
    assert len(result.project_files) == 0
    assert len(result.parameter_files) == 0


def test_complex_resource_collection(service, extracted_path):

    resources = [
        "integrationflow/Complex.iflw",
        "script/Validation.groovy",
        "script/Transformation.groovy",
        "script/Processing.js",
        "mapping/OrderMapping.mmap",
        "mapping/Transformation.xsl",
        "schema/Order.xsd",
        "wsdl/OrderService.wsdl",
        "edmx/Employee.edmx",
        "parameters.prop",
        "parameters.propdef",
        "META-INF/MANIFEST.MF",
        ".project",
    ]

    for resource in resources:

        create_file(extracted_path, resource)

    result = service.detect(extracted_path)

    assert result.total_files == 13
    assert result.iflow_count == 1
    assert len(result.parameter_files) == 2
    assert len(result.manifest_files) == 1
    assert len(result.project_files) == 1


def test_unknown_resources_allowed(service, extracted_path):

    create_file(extracted_path, "Flow.iflw")
    create_file(extracted_path, "custom.resource")
    create_file(extracted_path, "future.extension")

    result = service.detect(extracted_path)

    assert result.total_files == 3


# ==========================================
# Invalid Export Detection
# ==========================================


def test_empty_directory(service, extracted_path):

    with pytest.raises(ExportDetectionError):

        service.detect(extracted_path)


def test_invalid_directory(service, tmp_path):

    with pytest.raises(ExportDetectionError):

        service.detect(tmp_path / "missing")


def test_file_instead_of_directory(service, extracted_path):

    file_path = create_file(extracted_path, "Flow.iflw")

    with pytest.raises(ExportDetectionError):

        service.detect(file_path)


@pytest.mark.parametrize("invalid_path", [None, "", 123, [], {}])
def test_invalid_path_types(service, invalid_path):

    with pytest.raises(ExportDetectionError):

        service.detect(invalid_path)


def test_unrelated_files(service, extracted_path):

    create_file(extracted_path, "document.txt")
    create_file(extracted_path, "data.json")

    with pytest.raises(ExportDetectionError):

        service.detect(extracted_path)


def test_manifest_only(service, extracted_path):

    create_file(extracted_path, "META-INF/MANIFEST.MF")

    with pytest.raises(ExportDetectionError):

        service.detect(extracted_path)


def test_fake_iflow_extension(service, extracted_path):

    create_file(extracted_path, "Employee.iflw.txt")

    with pytest.raises(ExportDetectionError):

        service.detect(extracted_path)


def test_invalid_nested_archive(service, extracted_path):

    create_file(extracted_path, "fake_content", "Not a ZIP archive")

    with pytest.raises(ExportDetectionError):

        service.detect(extracted_path)


def test_empty_nested_archive_file(service, extracted_path):

    create_file(extracted_path, "empty_content", "")

    with pytest.raises(ExportDetectionError):

        service.detect(extracted_path)


def test_directory_only_structure(service, extracted_path):

    (extracted_path / "resources").mkdir()

    with pytest.raises(ExportDetectionError):

        service.detect(extracted_path)


# ==========================================
# Result Integrity
# ==========================================


def test_result_type(service, extracted_path):

    create_file(extracted_path, "Flow.iflw")

    result = service.detect(extracted_path)

    assert isinstance(result, ExportDetectionResult)


def test_result_immutable(service, extracted_path):

    create_file(extracted_path, "Flow.iflw")

    result = service.detect(extracted_path)

    with pytest.raises(FrozenInstanceError):

        result.total_files = 100


def test_result_root_path(service, extracted_path):

    create_file(extracted_path, "Flow.iflw")

    result = service.detect(extracted_path)

    assert result.root_path == extracted_path.resolve()


def test_result_tuple_types(service, extracted_path):

    create_file(extracted_path, "Flow.iflw")

    result = service.detect(extracted_path)

    assert isinstance(result.iflow_files, tuple)
    assert isinstance(result.nested_archives, tuple)
    assert isinstance(result.manifest_files, tuple)
    assert isinstance(result.project_files, tuple)
    assert isinstance(result.parameter_files, tuple)


def test_deterministic_file_order(service, extracted_path):

    create_file(extracted_path, "C.iflw")
    create_file(extracted_path, "A.iflw")
    create_file(extracted_path, "B.iflw")

    result = service.detect(extracted_path)

    filenames = [path.name for path in result.iflow_files]

    assert filenames == ["A.iflw", "B.iflw", "C.iflw"]


def test_no_nested_extraction(service, extracted_path):

    create_nested_archive(extracted_path, "artifact_content")

    before = set(extracted_path.rglob("*"))

    service.detect(extracted_path)

    after = set(extracted_path.rglob("*"))

    assert before == after


def test_large_resource_collection(service, extracted_path):

    create_file(extracted_path, "Complex.iflw")

    for index in range(200):

        create_file(extracted_path, f"resources/resource_{index}.xml")

    result = service.detect(extracted_path)

    assert result.total_files == 201
    assert result.iflow_count == 1
