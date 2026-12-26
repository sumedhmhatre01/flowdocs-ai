"""
FlowDocs AI - Real SAP CPI Integration Tests

Automatically discovers and validates real SAP CPI
ZIP exports from the local sample directory.

No integration names, adapter types or business
processes are hardcoded.
"""

from io import BytesIO
from pathlib import Path

import pytest

from werkzeug.datastructures import FileStorage

from app.security.file_validator import FileValidator

from app.security.zip_validator import ZipValidator

from app.security.xml_validator import XMLValidator

from app.security.artifact_validator import ArtifactValidator

from app.services.workspace_service import WorkspaceService

from app.services.extraction_service import ExtractionService

from app.services.nested_extraction_service import NestedExtractionService

from app.services.artifact_validation_service import (
    ArtifactValidationService,
    ArtifactValidationResult,
)

# ==========================================
# Constants
# ==========================================

MB = 1024 * 1024

PROJECT_ROOT = Path(__file__).resolve().parent.parent

SAMPLE_DIRECTORY = PROJECT_ROOT / "samples" / "real_iflows"


# ==========================================
# Automatic ZIP Discovery
# ==========================================


def discover_real_exports():

    if not SAMPLE_DIRECTORY.is_dir():

        return []

    return sorted(
        (
            path
            for path in SAMPLE_DIRECTORY.iterdir()
            if path.is_file()
            and not path.is_symlink()
            and path.suffix.casefold() == ".zip"
        ),
        key=lambda path: path.name.casefold(),
    )


REAL_EXPORTS = discover_real_exports()


# ==========================================
# Fixtures
# ==========================================


@pytest.fixture
def workspace_service(tmp_path, monkeypatch):

    monkeypatch.setattr(
        "app.services.workspace_service.tempfile.tempdir", str(tmp_path)
    )

    return WorkspaceService(expiry_minutes=30)


@pytest.fixture
def zip_validator():

    return ZipValidator(
        max_entries=500,
        max_extracted_size_bytes=50 * MB,
        max_single_file_size_bytes=10 * MB,
        max_compression_ratio=100,
    )


@pytest.fixture
def artifact_validation_service():

    xml_validator = XMLValidator(max_file_size_bytes=10 * MB)

    artifact_validator = ArtifactValidator(xml_validator)

    return ArtifactValidationService(artifact_validator)


# ==========================================
# Real SAP CPI Integration Test
# ==========================================


@pytest.mark.parametrize(
    "archive_path", REAL_EXPORTS, ids=[archive.name for archive in REAL_EXPORTS]
)
def test_real_sap_cpi_export(
    archive_path, workspace_service, zip_validator, artifact_validation_service
):

    print("\n")
    print("=" * 65)
    print("FLOWDOCS AI - REAL SAP CPI INTEGRATION TEST")
    print("=" * 65)

    print(f"ZIP File: {archive_path.name}")

    print(f"ZIP Size: {archive_path.stat().st_size} bytes")

    workspace = workspace_service.create_workspace()

    try:

        # ==================================
        # Stage 1 - File Validation
        # ==================================

        print("\n[1] File Validation")

        file_validator = FileValidator(
            max_size_bytes=10 * MB, allowed_extensions=frozenset({"zip"})
        )

        assert archive_path.stat().st_size <= (10 * MB)

        original_data = archive_path.read_bytes()

        uploaded_file = FileStorage(
            stream=BytesIO(original_data),
            filename=archive_path.name,
            content_type="application/zip",
        )

        validated_file = file_validator.validate(uploaded_file)

        assert validated_file.size_bytes > 0

        print("Status: PASSED")

        print(f"Validated Size: " f"{validated_file.size_bytes} bytes")

        # ==================================
        # Stage 2 - Workspace Preparation
        # ==================================

        print("\n[2] Workspace Preparation")

        workspace_archive = workspace.uploads_path / "integration.zip"

        with workspace_archive.open("xb") as target:

            target.write(original_data)

        assert workspace_archive.is_file()

        assert workspace_archive.read_bytes() == original_data

        print("Status: PASSED")

        # ==================================
        # Stage 3 - ZIP Validation
        # ==================================

        print("\n[3] ZIP Security Validation")

        archive_result = zip_validator.validate(workspace_archive)

        assert archive_result.total_files > 0

        print("Status: PASSED")

        print(f"Total Entries: " f"{archive_result.total_entries}")

        print(f"Total Files: " f"{archive_result.total_files}")

        print(f"Total Directories: " f"{archive_result.total_directories}")

        print(f"Extracted Size: " f"{archive_result.total_extracted_bytes} bytes")

        # ==================================
        # Stage 4 - Secure Extraction
        # ==================================

        print("\n[4] Secure ZIP Extraction")

        extraction_service = ExtractionService(zip_validator)

        extraction_result = extraction_service.extract(workspace_archive, workspace)

        assert extraction_result.extracted_path.is_dir()

        assert extraction_result.total_files == archive_result.total_files

        print("Status: PASSED")

        print(f"Extracted Files: " f"{extraction_result.total_files}")

        # ==================================
        # Stage 5 - Nested Extraction
        # ==================================

        print("\n[5] Export Detection and Nested Extraction")

        nested_service = NestedExtractionService(zip_validator)

        nested_result = nested_service.extract(workspace_archive, workspace)

        print("Status: PASSED")

        print(f"Export Type: " f"{nested_result.export_type.value}")

        print(f"Nested Artifacts: " f"{nested_result.artifact_count}")

        print(f"Nested Files: " f"{nested_result.total_nested_files}")

        print(
            f"Nested Extracted Bytes: " f"{nested_result.total_nested_extracted_bytes}"
        )

        # ==================================
        # Stage 6 - Artifact Validation
        # ==================================

        print("\n[6] SAP CPI Artifact Validation")

        result = artifact_validation_service.validate(workspace, nested_result)

        assert isinstance(result, ArtifactValidationResult)

        assert result.total_iflows > 0

        assert result.total_processes > 0

        assert result.export_type == (nested_result.export_type)

        print("Status: PASSED")

        # ==================================
        # Stage 7 - Consolidated Statistics
        # ==================================

        print("\n[7] Integration Statistics")

        print("-" * 65)

        print(f"Total iFlows: " f"{result.total_iflows}")

        print(f"Direct iFlows: " f"{result.direct_iflow_count}")

        print(f"Nested iFlows: " f"{result.nested_iflow_count}")

        print(f"Total Processes: " f"{result.total_processes}")

        print(f"Total Subprocesses: " f"{result.total_subprocesses}")

        print(f"Total Participants: " f"{result.total_participants}")

        print(f"Total Message Flows: " f"{result.total_message_flows}")

        print(f"Total Sequence Flows: " f"{result.total_sequence_flows}")

        print(f"Total XML Elements: " f"{result.total_xml_elements}")

        print(f"Total XML Attributes: " f"{result.total_xml_attributes}")

        print(f"Total XML Bytes: " f"{result.total_xml_bytes}")

        print(f"Total Warnings: " f"{result.warning_count}")

        # ==================================
        # Stage 8 - Individual iFlow Details
        # ==================================

        print("\n[8] Individual iFlow Details")

        for flow in result.flows:

            artifact = flow.artifact

            print("-" * 65)

            print(f"Flow ID: {flow.flow_id}")

            print(f"File Name: {flow.file_name}")

            print(f"Nested: {flow.is_nested}")

            print(f"Source Artifact: " f"{flow.source_artifact_id}")

            print(f"Processes: " f"{artifact.process_count}")

            print(f"Subprocesses: " f"{artifact.subprocess_count}")

            print(f"Collaborations: " f"{artifact.collaboration_count}")

            print(f"Participants: " f"{artifact.participant_count}")

            print(f"Message Flows: " f"{artifact.message_flow_count}")

            print(f"Sequence Flows: " f"{artifact.sequence_flow_count}")

            print(f"Extension Elements: " f"{artifact.extension_element_count}")

            print(f"SAP Extensions: " f"{artifact.sap_extension_count}")

            print(f"XML Maximum Depth: " f"{artifact.xml_document.maximum_depth}")

            assert flow.file_path.is_file()

            assert flow.file_path.is_relative_to(workspace.extracted_path)

            assert artifact.process_count > 0

            assert artifact.sap_extension_count > 0

            assert artifact.xml_document.root_tag == "definitions"

            assert artifact.xml_document.total_elements > 0

        # ==================================
        # Stage 9 - Supporting Resources
        # ==================================

        print("\n[9] Supporting Resource Discovery")

        resource_extensions = {
            ".groovy": "Groovy Scripts",
            ".js": "JavaScript Files",
            ".mmap": "Message Mappings",
            ".xsd": "XML Schemas",
            ".wsdl": "WSDL Files",
            ".xslt": "XSLT Files",
            ".xsl": "XSL Files",
            ".prop": "Parameter Files",
            ".propdef": "Parameter Definitions",
            ".edmx": "EDMX Files",
            ".jar": "JAR Resources",
        }

        resource_counts = {extension: 0 for extension in resource_extensions}

        for file_path in workspace.extracted_path.rglob("*"):

            if file_path.is_symlink():

                pytest.fail("Unexpected symbolic link detected.")

            if not file_path.is_file():

                continue

            extension = file_path.suffix.casefold()

            if extension in resource_counts:

                resource_counts[extension] += 1

        for extension, count in resource_counts.items():

            if count > 0:

                print(f"{resource_extensions[extension]}: " f"{count}")

        print("Resource discovery completed.")

        # ==================================
        # Stage 10 - Warning Verification
        # ==================================

        print("\n[10] Validation Warnings")

        if result.has_warnings:

            for warning in result.warnings:

                print(f"WARNING: {warning}")

        else:

            print("No validation warnings.")

        # ==================================
        # Stage 11 - Data Integrity
        # ==================================

        print("\n[11] Data Integrity Verification")

        assert archive_path.read_bytes() == (original_data)

        assert workspace_archive.read_bytes() == (original_data)

        flow_ids = [flow.flow_id for flow in result.flows]

        assert len(flow_ids) == len(set(flow_ids))

        assert (
            result.direct_iflow_count + result.nested_iflow_count == result.total_iflows
        )

        print("Status: PASSED")

    finally:

        # ==================================
        # Stage 12 - Workspace Cleanup
        # ==================================

        print("\n[12] Workspace Cleanup")

        deleted = workspace_service.delete_workspace(workspace.workspace_id)

        assert deleted is True

        assert not workspace.root_path.exists()

        assert workspace_service.active_workspace_count() == 0

        print("Status: PASSED")

        print("Temporary workspace removed.")

    print("\n" + "=" * 65)

    print("REAL SAP CPI INTEGRATION TEST PASSED")

    print("=" * 65)
