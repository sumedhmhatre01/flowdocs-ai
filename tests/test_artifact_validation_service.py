"""
FlowDocs AI - Artifact Validation Service Tests

Tests the integration between archive extraction,
nested extraction, export detection, XML validation
and SAP CPI artifact validation.
"""

from dataclasses import FrozenInstanceError, replace
from io import BytesIO
from pathlib import Path

from zipfile import ZIP_DEFLATED, ZipFile

import pytest

from app.security.xml_validator import XMLValidator

from app.security.artifact_validator import ArtifactValidator, ValidatedArtifact

from app.security.zip_validator import ZipValidator

from app.services.workspace_service import WorkspaceService

from app.services.extraction_service import ExtractionService

from app.services.export_detection_service import ExportType

from app.services.nested_extraction_service import NestedExtractionService

from app.services.artifact_validation_service import (
    ArtifactValidationService,
    ArtifactValidationServiceError,
    ArtifactValidationResult,
    ValidatedIntegrationFlow,
)

# ==========================================
# Constants
# ==========================================

MB = 1024 * 1024

BPMN_NAMESPACE = "http://www.omg.org/spec/BPMN/20100524/MODEL"

SAP_NAMESPACE = "http://sap.com/it/"

IFLOW_DIRECTORY = "src/main/resources/scenarioflows/" "integrationflow"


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
def workspace(workspace_service):

    current_workspace = workspace_service.create_workspace()

    yield current_workspace

    workspace_service.delete_workspace(current_workspace.workspace_id)


@pytest.fixture
def zip_validator():

    return ZipValidator(
        max_entries=500,
        max_extracted_size_bytes=50 * MB,
        max_single_file_size_bytes=10 * MB,
        max_compression_ratio=100,
    )


@pytest.fixture
def artifact_validator():

    return ArtifactValidator(XMLValidator())


@pytest.fixture
def service(artifact_validator):

    return ArtifactValidationService(artifact_validator)


# ==========================================
# Test Data Helpers
# ==========================================


def create_iflow(
    process_id="Process_1", process_name="Integration Process", additional_content=""
):

    return f"""
    <bpmn:definitions
        xmlns:bpmn="{BPMN_NAMESPACE}"
        xmlns:ifl="{SAP_NAMESPACE}">

        <bpmn:collaboration id="Collaboration_1">

            <bpmn:participant
                id="Participant_1"
                name="Integration"
                processRef="{process_id}"/>

            <bpmn:participant
                id="Sender_1"
                name="Sender"/>

            <bpmn:participant
                id="Receiver_1"
                name="Receiver"/>

            <bpmn:messageFlow
                id="MessageFlow_1"
                sourceRef="Sender_1"
                targetRef="Participant_1"/>

            <bpmn:messageFlow
                id="MessageFlow_2"
                sourceRef="Participant_1"
                targetRef="Receiver_1"/>

        </bpmn:collaboration>

        <bpmn:process
            id="{process_id}"
            name="{process_name}">

            <bpmn:extensionElements>

                <ifl:property>
                    <key>ComponentType</key>
                    <value>IntegrationProcess</value>
                </ifl:property>

            </bpmn:extensionElements>

            <bpmn:startEvent id="Start_1"/>

            <bpmn:serviceTask id="Task_1"/>

            <bpmn:endEvent id="End_1"/>

            <bpmn:sequenceFlow
                id="Flow_1"
                sourceRef="Start_1"
                targetRef="Task_1"/>

            <bpmn:sequenceFlow
                id="Flow_2"
                sourceRef="Task_1"
                targetRef="End_1"/>

            {additional_content}

        </bpmn:process>

    </bpmn:definitions>
    """


def create_minimal_iflow():

    return f"""
    <bpmn:definitions
        xmlns:bpmn="{BPMN_NAMESPACE}"
        xmlns:ifl="{SAP_NAMESPACE}">

        <bpmn:process id="Process_1">

            <bpmn:extensionElements>

                <ifl:property>
                    <key>Test</key>
                    <value>Integration</value>
                </ifl:property>

            </bpmn:extensionElements>

        </bpmn:process>

    </bpmn:definitions>
    """


def create_zip_bytes(files):

    buffer = BytesIO()

    with ZipFile(buffer, mode="w", compression=ZIP_DEFLATED) as archive:

        for filename, content in files.items():

            archive.writestr(filename, content)

    return buffer.getvalue()


def create_nested_artifact(filename="Employee.iflw", content=None):

    if content is None:

        content = create_iflow()

    return create_zip_bytes(
        {
            f"{IFLOW_DIRECTORY}/{filename}": content,
            "META-INF/MANIFEST.MF": ("Manifest-Version: 1.0\n"),
            "src/main/resources/parameters.prop": ("Environment=Test"),
            ".project": ("<projectDescription/>"),
        }
    )


def prepare_export(workspace, zip_validator, files):

    archive_path = workspace.uploads_path / "integration.zip"

    archive_path.write_bytes(create_zip_bytes(files))

    extraction_service = ExtractionService(zip_validator)

    extraction_service.extract(archive_path, workspace)

    nested_service = NestedExtractionService(zip_validator)

    return nested_service.extract(archive_path, workspace)


# ==========================================
# Initialization Tests
# ==========================================


def test_default_initialization(service, artifact_validator):

    assert service.artifact_validator is (artifact_validator)

    assert service.max_iflows == 100

    assert service.max_total_xml_bytes == 25 * MB

    assert service.max_total_xml_elements == 250000

    assert service.max_total_xml_attributes == 500000


def test_custom_initialization(artifact_validator):

    service = ArtifactValidationService(
        artifact_validator,
        max_iflows=10,
        max_total_xml_bytes=5 * MB,
        max_total_xml_elements=50000,
        max_total_xml_attributes=75000,
    )

    assert service.max_iflows == 10

    assert service.max_total_xml_bytes == 5 * MB

    assert service.max_total_xml_elements == 50000

    assert service.max_total_xml_attributes == 75000


@pytest.mark.parametrize(
    "invalid_validator", [None, True, False, 123, "validator", [], {}]
)
def test_invalid_artifact_validator(invalid_validator):

    with pytest.raises(ValueError):

        ArtifactValidationService(invalid_validator)


@pytest.mark.parametrize(
    "parameter",
    [
        "max_iflows",
        "max_total_xml_bytes",
        "max_total_xml_elements",
        "max_total_xml_attributes",
    ],
)
@pytest.mark.parametrize(
    "invalid_value", [0, -1, True, False, None, "100", 1.5, [], {}]
)
def test_invalid_configuration(artifact_validator, parameter, invalid_value):

    with pytest.raises(ValueError):

        ArtifactValidationService(artifact_validator, **{parameter: invalid_value})


# ==========================================
# Direct Export Tests
# ==========================================


def test_single_direct_iflow(service, workspace, zip_validator):

    extraction_result = prepare_export(
        workspace, zip_validator, {f"{IFLOW_DIRECTORY}/Employee.iflw": create_iflow()}
    )

    result = service.validate(workspace, extraction_result)

    assert isinstance(result, ArtifactValidationResult)

    assert result.export_type == (ExportType.DIRECT_IFLOW)

    assert result.total_iflows == 1

    assert result.direct_iflow_count == 1

    assert result.nested_iflow_count == 0


def test_multiple_direct_iflows(service, workspace, zip_validator):

    extraction_result = prepare_export(
        workspace,
        zip_validator,
        {
            f"{IFLOW_DIRECTORY}/Employee.iflw": create_iflow(),
            f"{IFLOW_DIRECTORY}/Material.iflw": create_iflow(),
            f"{IFLOW_DIRECTORY}/Vendor.iflw": create_iflow(),
        },
    )

    result = service.validate(workspace, extraction_result)

    assert result.total_iflows == 3

    assert result.direct_iflow_count == 3

    assert result.nested_iflow_count == 0

    assert result.has_multiple_iflows is True


def test_direct_flow_identifier(service, workspace, zip_validator):

    extraction_result = prepare_export(
        workspace, zip_validator, {"Employee.iflw": create_iflow()}
    )

    result = service.validate(workspace, extraction_result)

    flow = result.flows[0]

    assert isinstance(flow, ValidatedIntegrationFlow)

    assert flow.flow_id == "iflow-0001"

    assert flow.source_artifact_id is None

    assert flow.is_nested is False

    assert flow.file_name == "Employee.iflw"


def test_direct_relative_path(service, workspace, zip_validator):

    relative_path = f"{IFLOW_DIRECTORY}/Employee.iflw"

    extraction_result = prepare_export(
        workspace, zip_validator, {relative_path: create_iflow()}
    )

    result = service.validate(workspace, extraction_result)

    flow = result.flows[0]

    assert flow.relative_path == Path(relative_path)

    assert flow.source_root == (workspace.extracted_path / "content")


def test_direct_export_with_resources(service, workspace, zip_validator):

    extraction_result = prepare_export(
        workspace,
        zip_validator,
        {
            f"{IFLOW_DIRECTORY}/Employee.iflw": create_iflow(),
            "META-INF/MANIFEST.MF": "Manifest-Version: 1.0",
            "src/main/resources/parameters.prop": "Environment=Development",
            "src/main/resources/script/Test.groovy": "// Test resource only",
            "src/main/resources/mapping/Test.mmap": "<mapping/>",
            ".project": "<projectDescription/>",
        },
    )

    result = service.validate(workspace, extraction_result)

    assert result.total_iflows == 1

    assert result.flows[0].file_name == ("Employee.iflw")


def test_uppercase_iflow_extension(service, workspace, zip_validator):

    extraction_result = prepare_export(
        workspace, zip_validator, {"Employee.IFLW": create_iflow()}
    )

    result = service.validate(workspace, extraction_result)

    assert result.total_iflows == 1


# ==========================================
# Nested Export Tests
# ==========================================


def test_single_nested_iflow(service, workspace, zip_validator):

    extraction_result = prepare_export(
        workspace, zip_validator, {"abc123_content": create_nested_artifact()}
    )

    result = service.validate(workspace, extraction_result)

    assert result.export_type == (ExportType.INTEGRATION_PACKAGE)

    assert result.total_iflows == 1

    assert result.direct_iflow_count == 0

    assert result.nested_iflow_count == 1


def test_multiple_nested_artifacts(service, workspace, zip_validator):

    extraction_result = prepare_export(
        workspace,
        zip_validator,
        {
            "artifactA_content": create_nested_artifact("Employee.iflw"),
            "artifactB_content": create_nested_artifact("Material.iflw"),
            "artifactC_content": create_nested_artifact("Vendor.iflw"),
        },
    )

    result = service.validate(workspace, extraction_result)

    assert result.total_iflows == 3

    assert result.nested_iflow_count == 3

    assert result.direct_iflow_count == 0


def test_nested_flow_identifier(service, workspace, zip_validator):

    extraction_result = prepare_export(
        workspace, zip_validator, {"abc123_content": create_nested_artifact()}
    )

    result = service.validate(workspace, extraction_result)

    flow = result.flows[0]

    assert flow.flow_id == "iflow-0001"

    assert flow.source_artifact_id == ("artifact-0001")

    assert flow.is_nested is True


def test_multiple_iflows_inside_one_artifact(service, workspace, zip_validator):

    nested_archive = create_zip_bytes(
        {
            f"{IFLOW_DIRECTORY}/First.iflw": create_iflow(),
            f"{IFLOW_DIRECTORY}/Second.iflw": create_iflow(),
        }
    )

    extraction_result = prepare_export(
        workspace, zip_validator, {"abc123_content": nested_archive}
    )

    result = service.validate(workspace, extraction_result)

    assert result.total_iflows == 2

    assert result.nested_iflow_count == 2

    assert result.flows[0].source_artifact_id == ("artifact-0001")

    assert result.flows[1].source_artifact_id == ("artifact-0001")


def test_same_filename_different_artifacts(service, workspace, zip_validator):

    extraction_result = prepare_export(
        workspace,
        zip_validator,
        {
            "first_content": create_nested_artifact("Employee.iflw"),
            "second_content": create_nested_artifact("Employee.iflw"),
        },
    )

    result = service.validate(workspace, extraction_result)

    assert result.total_iflows == 2

    assert result.flows[0].file_name == (result.flows[1].file_name)

    assert result.flows[0].file_path != (result.flows[1].file_path)

    assert result.flows[0].flow_id != (result.flows[1].flow_id)


def test_nested_export_with_package_metadata(service, workspace, zip_validator):

    extraction_result = prepare_export(
        workspace,
        zip_validator,
        {
            "abc123_content": create_nested_artifact(),
            "ExportInformation.info": "Integration export",
            "contentmetadata.md": "Package metadata",
            "resources.cnt": "Resource information",
        },
    )

    result = service.validate(workspace, extraction_result)

    assert result.total_iflows == 1


# ==========================================
# Hybrid Export Tests
# ==========================================


def test_hybrid_export(service, workspace, zip_validator):

    extraction_result = prepare_export(
        workspace,
        zip_validator,
        {
            "DirectFlow.iflw": create_iflow(),
            "abc123_content": create_nested_artifact("NestedFlow.iflw"),
        },
    )

    result = service.validate(workspace, extraction_result)

    assert result.export_type == (ExportType.HYBRID_EXPORT)

    assert result.total_iflows == 2

    assert result.direct_iflow_count == 1

    assert result.nested_iflow_count == 1


def test_multiple_hybrid_iflows(service, workspace, zip_validator):

    extraction_result = prepare_export(
        workspace,
        zip_validator,
        {
            "DirectA.iflw": create_iflow(),
            "DirectB.iflw": create_iflow(),
            "first_content": create_nested_artifact("NestedA.iflw"),
            "second_content": create_nested_artifact("NestedB.iflw"),
        },
    )

    result = service.validate(workspace, extraction_result)

    assert result.total_iflows == 4

    assert result.direct_iflow_count == 2

    assert result.nested_iflow_count == 2


def test_hybrid_identifier_order(service, workspace, zip_validator):

    extraction_result = prepare_export(
        workspace,
        zip_validator,
        {"DirectFlow.iflw": create_iflow(), "abc123_content": create_nested_artifact()},
    )

    result = service.validate(workspace, extraction_result)

    assert result.flows[0].flow_id == ("iflow-0001")

    assert result.flows[1].flow_id == ("iflow-0002")

    assert result.flows[0].is_nested is False

    assert result.flows[1].is_nested is True


# ==========================================
# Consolidated Statistics Tests
# ==========================================


def test_total_processes(service, workspace, zip_validator):

    extraction_result = prepare_export(
        workspace,
        zip_validator,
        {"First.iflw": create_iflow(), "Second.iflw": create_iflow()},
    )

    result = service.validate(workspace, extraction_result)

    assert result.total_processes == 2


def test_total_participants(service, workspace, zip_validator):

    extraction_result = prepare_export(
        workspace,
        zip_validator,
        {"First.iflw": create_iflow(), "Second.iflw": create_iflow()},
    )

    result = service.validate(workspace, extraction_result)

    assert result.total_participants == 6


def test_total_message_flows(service, workspace, zip_validator):

    extraction_result = prepare_export(
        workspace,
        zip_validator,
        {"First.iflw": create_iflow(), "Second.iflw": create_iflow()},
    )

    result = service.validate(workspace, extraction_result)

    assert result.total_message_flows == 4


def test_total_sequence_flows(service, workspace, zip_validator):

    extraction_result = prepare_export(
        workspace,
        zip_validator,
        {"First.iflw": create_iflow(), "Second.iflw": create_iflow()},
    )

    result = service.validate(workspace, extraction_result)

    assert result.total_sequence_flows == 4


def test_total_subprocesses(service, workspace, zip_validator):

    content = create_iflow(additional_content="""
        <bpmn:subProcess
            id="ExceptionProcess_1"
            triggeredByEvent="true"/>

        <bpmn:subProcess
            id="SubProcess_2"/>
        """)

    extraction_result = prepare_export(
        workspace, zip_validator, {"First.iflw": content, "Second.iflw": content}
    )

    result = service.validate(workspace, extraction_result)

    assert result.total_subprocesses == 4


def test_total_xml_bytes(service, workspace, zip_validator):

    content = create_iflow()

    extraction_result = prepare_export(
        workspace, zip_validator, {"First.iflw": content, "Second.iflw": content}
    )

    result = service.validate(workspace, extraction_result)

    expected_bytes = len(content.encode("utf-8")) * 2

    assert result.total_xml_bytes == expected_bytes


def test_total_xml_elements(service, workspace, zip_validator):

    extraction_result = prepare_export(
        workspace,
        zip_validator,
        {"First.iflw": create_iflow(), "Second.iflw": create_iflow()},
    )

    result = service.validate(workspace, extraction_result)

    assert result.total_xml_elements > 0

    assert result.total_xml_elements == sum(
        flow.artifact.xml_document.total_elements for flow in result.flows
    )


def test_total_xml_attributes(service, workspace, zip_validator):

    extraction_result = prepare_export(
        workspace,
        zip_validator,
        {"First.iflw": create_iflow(), "Second.iflw": create_iflow()},
    )

    result = service.validate(workspace, extraction_result)

    assert result.total_xml_attributes > 0

    assert result.total_xml_attributes == sum(
        flow.artifact.xml_document.total_attributes for flow in result.flows
    )


# ==========================================
# Invalid Artifact Tests
# ==========================================


@pytest.mark.parametrize(
    "invalid_content",
    [
        "<root/>",
        "<definitions/>",
        "<invalid>",
        "Not XML",
        "<root></wrong>",
        "<root/><second/>",
    ],
)
def test_invalid_direct_artifact(service, workspace, zip_validator, invalid_content):

    extraction_result = prepare_export(
        workspace, zip_validator, {"Invalid.iflw": invalid_content}
    )

    with pytest.raises(ArtifactValidationServiceError):

        service.validate(workspace, extraction_result)


def test_invalid_nested_artifact(service, workspace, zip_validator):

    extraction_result = prepare_export(
        workspace,
        zip_validator,
        {"abc123_content": create_nested_artifact(content="<invalid/>")},
    )

    with pytest.raises(ArtifactValidationServiceError):

        service.validate(workspace, extraction_result)


def test_mixed_valid_invalid_artifacts(service, workspace, zip_validator):

    extraction_result = prepare_export(
        workspace,
        zip_validator,
        {"Valid.iflw": create_iflow(), "Invalid.iflw": "<invalid/>"},
    )

    with pytest.raises(ArtifactValidationServiceError):

        service.validate(workspace, extraction_result)


def test_invalid_nested_artifact_rejects_package(service, workspace, zip_validator):

    extraction_result = prepare_export(
        workspace,
        zip_validator,
        {
            "first_content": create_nested_artifact(),
            "second_content": create_nested_artifact(content="<invalid/>"),
        },
    )

    with pytest.raises(ArtifactValidationServiceError):

        service.validate(workspace, extraction_result)


def test_nested_artifact_without_iflow(service, workspace, zip_validator):

    nested_archive = create_zip_bytes({"README.txt": "No integration flow"})

    extraction_result = prepare_export(
        workspace, zip_validator, {"abc123_content": nested_archive}
    )

    with pytest.raises(ArtifactValidationServiceError):

        service.validate(workspace, extraction_result)


def test_additional_nested_archive_rejected(service, workspace, zip_validator):

    deeper_archive = create_nested_artifact()

    nested_archive = create_zip_bytes(
        {"Employee.iflw": create_iflow(), "deeper_content": deeper_archive}
    )

    extraction_result = prepare_export(
        workspace, zip_validator, {"abc123_content": nested_archive}
    )

    with pytest.raises(ArtifactValidationServiceError, match="Additional nested"):

        service.validate(workspace, extraction_result)


# ==========================================
# Cumulative Security Limit Tests
# ==========================================


def test_maximum_iflow_limit(artifact_validator, workspace, zip_validator):

    service = ArtifactValidationService(artifact_validator, max_iflows=1)

    extraction_result = prepare_export(
        workspace,
        zip_validator,
        {"First.iflw": create_iflow(), "Second.iflw": create_iflow()},
    )

    with pytest.raises(ArtifactValidationServiceError, match="maximum number"):

        service.validate(workspace, extraction_result)


def test_exact_iflow_limit(artifact_validator, workspace, zip_validator):

    service = ArtifactValidationService(artifact_validator, max_iflows=2)

    extraction_result = prepare_export(
        workspace,
        zip_validator,
        {"First.iflw": create_iflow(), "Second.iflw": create_iflow()},
    )

    result = service.validate(workspace, extraction_result)

    assert result.total_iflows == 2


def test_cumulative_xml_byte_limit(artifact_validator, workspace, zip_validator):

    content = create_iflow()

    individual_size = len(content.encode("utf-8"))

    service = ArtifactValidationService(
        artifact_validator, max_total_xml_bytes=individual_size + 1
    )

    extraction_result = prepare_export(
        workspace, zip_validator, {"First.iflw": content, "Second.iflw": content}
    )

    with pytest.raises(ArtifactValidationServiceError, match="XML file size"):

        service.validate(workspace, extraction_result)


def test_exact_xml_byte_limit(artifact_validator, workspace, zip_validator):

    content = create_iflow()

    total_size = len(content.encode("utf-8")) * 2

    service = ArtifactValidationService(
        artifact_validator, max_total_xml_bytes=total_size
    )

    extraction_result = prepare_export(
        workspace, zip_validator, {"First.iflw": content, "Second.iflw": content}
    )

    result = service.validate(workspace, extraction_result)

    assert result.total_xml_bytes == total_size


def test_cumulative_element_limit(artifact_validator, workspace, zip_validator):

    extraction_result = prepare_export(
        workspace,
        zip_validator,
        {"First.iflw": create_iflow(), "Second.iflw": create_iflow()},
    )

    first_path = workspace.extracted_path / "content" / "First.iflw"

    individual = artifact_validator.validate(first_path)

    service = ArtifactValidationService(
        artifact_validator,
        max_total_xml_elements=(individual.xml_document.total_elements),
    )

    with pytest.raises(ArtifactValidationServiceError, match="XML element"):

        service.validate(workspace, extraction_result)


def test_cumulative_attribute_limit(artifact_validator, workspace, zip_validator):

    extraction_result = prepare_export(
        workspace,
        zip_validator,
        {"First.iflw": create_iflow(), "Second.iflw": create_iflow()},
    )

    first_path = workspace.extracted_path / "content" / "First.iflw"

    individual = artifact_validator.validate(first_path)

    service = ArtifactValidationService(
        artifact_validator,
        max_total_xml_attributes=(individual.xml_document.total_attributes),
    )

    with pytest.raises(ArtifactValidationServiceError, match="XML attribute"):

        service.validate(workspace, extraction_result)


def test_hybrid_cumulative_iflow_limit(artifact_validator, workspace, zip_validator):

    service = ArtifactValidationService(artifact_validator, max_iflows=1)

    extraction_result = prepare_export(
        workspace,
        zip_validator,
        {"Direct.iflw": create_iflow(), "abc123_content": create_nested_artifact()},
    )

    with pytest.raises(ArtifactValidationServiceError):

        service.validate(workspace, extraction_result)


# ==========================================
# Workspace Security Tests
# ==========================================


@pytest.mark.parametrize(
    "invalid_workspace", [None, True, False, 123, "workspace", [], {}]
)
def test_invalid_workspace(service, invalid_workspace):

    with pytest.raises(ArtifactValidationServiceError):

        service.validate(invalid_workspace, None)


def test_missing_content_directory(service, workspace):

    with pytest.raises(ArtifactValidationServiceError):

        service.validate(workspace, None)


def test_invalid_extraction_result(service, workspace, zip_validator):

    prepare_export(workspace, zip_validator, {"Employee.iflw": create_iflow()})

    with pytest.raises(ArtifactValidationServiceError):

        service.validate(workspace, None)


def test_invalid_extracted_workspace_path(service, workspace, zip_validator, tmp_path):

    extraction_result = prepare_export(
        workspace, zip_validator, {"Employee.iflw": create_iflow()}
    )

    external_directory = tmp_path / "external"

    external_directory.mkdir()

    modified_workspace = replace(workspace, extracted_path=external_directory)

    with pytest.raises(ArtifactValidationServiceError):

        service.validate(modified_workspace, extraction_result)


def test_invalid_nested_root(service, workspace, zip_validator, tmp_path):

    extraction_result = prepare_export(
        workspace, zip_validator, {"abc123_content": create_nested_artifact()}
    )

    external_directory = tmp_path / "external"

    external_directory.mkdir()

    modified_result = replace(extraction_result, nested_root=external_directory)

    with pytest.raises(ArtifactValidationServiceError):

        service.validate(workspace, modified_result)


def test_modified_nested_artifact_id(service, workspace, zip_validator):

    extraction_result = prepare_export(
        workspace, zip_validator, {"abc123_content": create_nested_artifact()}
    )

    artifact = extraction_result.artifacts[0]

    modified_artifact = replace(artifact, artifact_id="unexpected-id")

    modified_result = replace(extraction_result, artifacts=(modified_artifact,))

    with pytest.raises(ArtifactValidationServiceError):

        service.validate(workspace, modified_result)


def test_modified_nested_artifact_path(service, workspace, zip_validator, tmp_path):

    extraction_result = prepare_export(
        workspace, zip_validator, {"abc123_content": create_nested_artifact()}
    )

    artifact = extraction_result.artifacts[0]

    external_directory = tmp_path / "external"

    external_directory.mkdir()

    modified_artifact = replace(artifact, extracted_path=external_directory)

    modified_result = replace(extraction_result, artifacts=(modified_artifact,))

    with pytest.raises(ArtifactValidationServiceError):

        service.validate(workspace, modified_result)


def test_modified_export_type(service, workspace, zip_validator):

    extraction_result = prepare_export(
        workspace, zip_validator, {"Employee.iflw": create_iflow()}
    )

    modified_result = replace(
        extraction_result, export_type=ExportType.INTEGRATION_PACKAGE
    )

    with pytest.raises(ArtifactValidationServiceError):

        service.validate(workspace, modified_result)


def test_deleted_iflow_after_extraction(service, workspace, zip_validator):

    extraction_result = prepare_export(
        workspace, zip_validator, {"Employee.iflw": create_iflow()}
    )

    file_path = workspace.extracted_path / "content" / "Employee.iflw"

    file_path.unlink()

    with pytest.raises(ArtifactValidationServiceError):

        service.validate(workspace, extraction_result)


def test_external_candidate_rejected(service, workspace, tmp_path):

    content_root = workspace.extracted_path / "content"

    content_root.mkdir()

    external_file = tmp_path / "External.iflw"

    external_file.write_text(create_iflow(), encoding="utf-8")

    with pytest.raises(ArtifactValidationServiceError, match="outside"):

        service._create_candidate(
            file_path=external_file,
            source_root=content_root,
            source_artifact_id=None,
            registered_paths=set(),
        )


def test_duplicate_candidate_rejected(service, workspace):

    content_root = workspace.extracted_path / "content"

    content_root.mkdir()

    file_path = content_root / "Test.iflw"

    file_path.write_text(create_iflow(), encoding="utf-8")

    registered_paths = set()

    service._create_candidate(
        file_path=file_path,
        source_root=content_root,
        source_artifact_id=None,
        registered_paths=registered_paths,
    )

    with pytest.raises(ArtifactValidationServiceError, match="Duplicate"):

        service._create_candidate(
            file_path=file_path,
            source_root=content_root,
            source_artifact_id=None,
            registered_paths=registered_paths,
        )


def test_symbolic_link_rejected(service, workspace, zip_validator, tmp_path):

    extraction_result = prepare_export(
        workspace, zip_validator, {"Employee.iflw": create_iflow()}
    )

    external_file = tmp_path / "External.iflw"

    external_file.write_text(create_iflow(), encoding="utf-8")

    link = workspace.extracted_path / "content" / "Linked.iflw"

    try:

        link.symlink_to(external_file)

    except (OSError, NotImplementedError):

        pytest.skip("Symbolic links unavailable.")

    with pytest.raises(ArtifactValidationServiceError):

        service.validate(workspace, extraction_result)


# ==========================================
# Warning Collection Tests
# ==========================================


def test_no_warnings(service, workspace, zip_validator):

    extraction_result = prepare_export(
        workspace, zip_validator, {"Employee.iflw": create_iflow()}
    )

    result = service.validate(workspace, extraction_result)

    assert result.has_warnings is False

    assert result.warning_count == 0

    assert result.warnings == ()


def test_warning_collection(service, workspace, zip_validator):

    extraction_result = prepare_export(
        workspace, zip_validator, {"Employee.iflw": create_minimal_iflow()}
    )

    result = service.validate(workspace, extraction_result)

    assert result.has_warnings is True

    assert result.warning_count == 6

    assert result.flows[0].has_warnings is True


def test_warning_flow_identifier(service, workspace, zip_validator):

    extraction_result = prepare_export(
        workspace, zip_validator, {"Employee.iflw": create_minimal_iflow()}
    )

    result = service.validate(workspace, extraction_result)

    assert all(warning.startswith("iflow-0001:") for warning in result.warnings)


def test_multiple_flow_warnings(service, workspace, zip_validator):

    extraction_result = prepare_export(
        workspace,
        zip_validator,
        {"First.iflw": create_minimal_iflow(), "Second.iflw": create_minimal_iflow()},
    )

    result = service.validate(workspace, extraction_result)

    assert result.warning_count == 12

    assert any(warning.startswith("iflow-0001:") for warning in result.warnings)

    assert any(warning.startswith("iflow-0002:") for warning in result.warnings)


# ==========================================
# Result Integrity Tests
# ==========================================


def test_result_immutable(service, workspace, zip_validator):

    extraction_result = prepare_export(
        workspace, zip_validator, {"Employee.iflw": create_iflow()}
    )

    result = service.validate(workspace, extraction_result)

    with pytest.raises(FrozenInstanceError):

        result.flows = ()


def test_flow_immutable(service, workspace, zip_validator):

    extraction_result = prepare_export(
        workspace, zip_validator, {"Employee.iflw": create_iflow()}
    )

    result = service.validate(workspace, extraction_result)

    with pytest.raises(FrozenInstanceError):

        result.flows[0].flow_id = "modified"


def test_complete_xml_tree_preserved(service, workspace, zip_validator):

    extraction_result = prepare_export(
        workspace, zip_validator, {"Employee.iflw": create_iflow()}
    )

    result = service.validate(workspace, extraction_result)

    artifact = result.flows[0].artifact

    assert isinstance(artifact, ValidatedArtifact)

    root = artifact.xml_document.root_element

    process = root.find(f"{{{BPMN_NAMESPACE}}}process")

    assert process is not None

    assert process.get("id") == "Process_1"


def test_original_artifact_unchanged(service, workspace, zip_validator):

    extraction_result = prepare_export(
        workspace, zip_validator, {"Employee.iflw": create_iflow()}
    )

    file_path = workspace.extracted_path / "content" / "Employee.iflw"

    original_data = file_path.read_bytes()

    service.validate(workspace, extraction_result)

    assert file_path.read_bytes() == original_data


def test_repeatable_validation(service, workspace, zip_validator):

    extraction_result = prepare_export(
        workspace,
        zip_validator,
        {"Employee.iflw": create_iflow(), "Material.iflw": create_iflow()},
    )

    first_result = service.validate(workspace, extraction_result)

    second_result = service.validate(workspace, extraction_result)

    assert first_result.total_iflows == (second_result.total_iflows)

    assert first_result.total_processes == (second_result.total_processes)

    assert first_result.warnings == (second_result.warnings)

    assert [flow.flow_id for flow in first_result.flows] == [
        flow.flow_id for flow in second_result.flows
    ]


def test_unique_flow_identifiers(service, workspace, zip_validator):

    files = {f"Flow_{index:03d}.iflw": create_iflow() for index in range(20)}

    extraction_result = prepare_export(workspace, zip_validator, files)

    result = service.validate(workspace, extraction_result)

    identifiers = [flow.flow_id for flow in result.flows]

    assert len(identifiers) == 20

    assert len(set(identifiers)) == 20

    assert identifiers[0] == "iflow-0001"

    assert identifiers[-1] == "iflow-0020"
