"""
FlowDocs AI - SAP CPI Artifact Validator Tests
"""

from dataclasses import FrozenInstanceError
from pathlib import Path

import pytest

from app.security.xml_validator import XMLValidator, ValidatedXML

from app.security.artifact_validator import (
    ArtifactValidator,
    ArtifactValidationError,
    ValidatedArtifact,
)

# ==========================================
# Constants
# ==========================================

BPMN_NAMESPACE = "http://www.omg.org/spec/BPMN/20100524/MODEL"

SAP_NAMESPACE = "http://sap.com/it/"


# ==========================================
# Fixtures
# ==========================================


@pytest.fixture
def xml_validator():

    return XMLValidator()


@pytest.fixture
def validator(xml_validator):

    return ArtifactValidator(xml_validator)


@pytest.fixture
def artifact_file(tmp_path):

    def create_file(content, filename="TestFlow.iflw"):

        file_path = tmp_path / filename

        if isinstance(content, bytes):

            file_path.write_bytes(content)

        else:

            file_path.write_text(content, encoding="utf-8")

        return file_path

    return create_file


# ==========================================
# Helper Functions
# ==========================================


def create_iflow(
    process_id="Process_1",
    process_name="Integration Process",
    sap_namespace=SAP_NAMESPACE,
    bpmn_namespace=BPMN_NAMESPACE,
    additional_content="",
):

    return f"""
    <bpmn:definitions
        xmlns:bpmn="{bpmn_namespace}"
        xmlns:ifl="{sap_namespace}">

        <bpmn:collaboration id="Collaboration_1">

            <bpmn:participant
                id="Participant_1"
                name="Integration"
                processRef="{process_id}"/>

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


# ==========================================
# Initialization Tests
# ==========================================


def test_validator_initialization(validator, xml_validator):

    assert validator.xml_validator is xml_validator


def test_validator_constants(validator):

    assert validator.BPMN_NAMESPACE == (BPMN_NAMESPACE)

    assert validator.ALLOWED_EXTENSION == ".iflw"

    assert validator.ROOT_ELEMENT == "definitions"


@pytest.mark.parametrize(
    "invalid_validator", [None, True, False, 123, "validator", [], {}]
)
def test_invalid_validator(invalid_validator):

    with pytest.raises(ValueError):

        ArtifactValidator(invalid_validator)


# ==========================================
# Valid Artifact Tests
# ==========================================


def test_valid_iflow(validator, artifact_file):

    path = artifact_file(create_iflow())

    result = validator.validate(path)

    assert isinstance(result, ValidatedArtifact)

    assert result.process_count == 1

    assert result.sap_extension_count == 1


def test_minimal_iflow(validator, artifact_file):

    path = artifact_file(create_minimal_iflow())

    result = validator.validate(path)

    assert result.process_count == 1

    assert result.has_warnings is True


def test_artifact_filename(validator, artifact_file):

    path = artifact_file(create_iflow(), "EmployeeIntegration.iflw")

    result = validator.validate(path)

    assert result.file_name == ("EmployeeIntegration.iflw")


def test_artifact_resolved_path(validator, artifact_file):

    path = artifact_file(create_iflow())

    result = validator.validate(path)

    assert result.file_path == path.resolve()


def test_artifact_file_size(validator, artifact_file):

    path = artifact_file(create_iflow())

    result = validator.validate(path)

    assert result.file_size_bytes == (path.stat().st_size)


def test_xml_document_preserved(validator, artifact_file):

    path = artifact_file(create_iflow())

    result = validator.validate(path)

    assert isinstance(result.xml_document, ValidatedXML)

    assert result.xml_document.root_tag == ("definitions")


@pytest.mark.parametrize(
    "filename",
    [
        "Flow.iflw",
        "Flow.IFLW",
        "Flow.Iflw",
        "Employee_Integration.iflw",
        "Order-Processing.iflw",
        "Material Integration.iflw",
        "Integration.v2.iflw",
    ],
)
def test_valid_file_extensions(validator, artifact_file, filename):

    path = artifact_file(create_iflow(), filename)

    result = validator.validate(path)

    assert result.file_name == filename


# ==========================================
# Invalid File Extension Tests
# ==========================================


@pytest.mark.parametrize(
    "filename",
    [
        "Flow.xml",
        "Flow.zip",
        "Flow.json",
        "Flow.txt",
        "Flow.groovy",
        "Flow.js",
        "Flow.bpmn",
        "Flow.iflw.txt",
        "Flow",
        "Flow.iflow",
    ],
)
def test_invalid_file_extensions(validator, artifact_file, filename):

    path = artifact_file(create_iflow(), filename)

    with pytest.raises(ArtifactValidationError, match="iflw"):

        validator.validate(path)


@pytest.mark.parametrize("invalid_path", [None, "", "Flow.iflw", 123, True, [], {}])
def test_invalid_path_types(validator, invalid_path):

    with pytest.raises(ArtifactValidationError):

        validator.validate(invalid_path)


def test_missing_artifact(validator, tmp_path):

    path = tmp_path / "missing.iflw"

    with pytest.raises(ArtifactValidationError):

        validator.validate(path)


def test_empty_artifact(validator, artifact_file):

    path = artifact_file("")

    with pytest.raises(ArtifactValidationError):

        validator.validate(path)


def test_directory_as_artifact(validator, tmp_path):

    path = tmp_path / "Directory.iflw"

    path.mkdir()

    with pytest.raises(ArtifactValidationError):

        validator.validate(path)


# ==========================================
# XML Security Integration Tests
# ==========================================


@pytest.mark.parametrize(
    "content",
    [
        "<definitions>",
        "<root></wrong>",
        "Not XML",
        "   ",
        "<root>\x00</root>",
        "<root/><second/>",
        "<root>&unknown;</root>",
    ],
)
def test_malformed_artifact_xml(validator, artifact_file, content):

    path = artifact_file(content)

    with pytest.raises(ArtifactValidationError, match="invalid or unsafe XML"):

        validator.validate(path)


def test_dtd_rejected(validator, artifact_file):

    content = "<!DOCTYPE bpmn:definitions>" + create_iflow()

    path = artifact_file(content)

    with pytest.raises(ArtifactValidationError, match="invalid or unsafe XML"):

        validator.validate(path)


def test_entity_declaration_rejected(validator, artifact_file):

    content = (
        "<!DOCTYPE bpmn:definitions [" '<!ENTITY sample "Test">' "]>" + create_iflow()
    )

    path = artifact_file(content)

    with pytest.raises(ArtifactValidationError, match="invalid or unsafe XML"):

        validator.validate(path)


def test_xml_size_limit(artifact_file):

    validator = ArtifactValidator(XMLValidator(max_file_size_bytes=50))

    path = artifact_file(create_iflow())

    with pytest.raises(ArtifactValidationError):

        validator.validate(path)


def test_xml_depth_limit(artifact_file):

    validator = ArtifactValidator(XMLValidator(max_depth=2))

    path = artifact_file(create_iflow())

    with pytest.raises(ArtifactValidationError):

        validator.validate(path)


def test_xml_element_limit(artifact_file):

    validator = ArtifactValidator(XMLValidator(max_elements=3))

    path = artifact_file(create_iflow())

    with pytest.raises(ArtifactValidationError):

        validator.validate(path)


# ==========================================
# BPMN Root Validation Tests
# ==========================================


@pytest.mark.parametrize(
    "root_tag",
    ["root", "process", "integration", "Definitions", "workflow", "artifact"],
)
def test_invalid_bpmn_root(validator, artifact_file, root_tag):

    content = f"<bpmn:{root_tag} " f'xmlns:bpmn="{BPMN_NAMESPACE}"/>'

    path = artifact_file(content)

    with pytest.raises(ArtifactValidationError, match="definitions root"):

        validator.validate(path)


def test_missing_bpmn_namespace(validator, artifact_file):

    path = artifact_file("<definitions/>")

    with pytest.raises(ArtifactValidationError, match="namespace"):

        validator.validate(path)


@pytest.mark.parametrize(
    "namespace",
    [
        "urn:example",
        "http://example.com/bpmn",
        "http://sap.com/it/",
        "urn:custom:integration",
    ],
)
def test_invalid_bpmn_namespace(validator, artifact_file, namespace):

    path = artifact_file(create_iflow(bpmn_namespace=namespace))

    with pytest.raises(ArtifactValidationError, match="namespace"):

        validator.validate(path)


def test_alternative_bpmn_prefix(validator, artifact_file):

    content = create_iflow()

    content = content.replace("xmlns:bpmn=", "xmlns:model=")

    content = content.replace("bpmn:", "model:")

    path = artifact_file(content)

    result = validator.validate(path)

    assert result.process_count == 1


def test_default_bpmn_namespace(validator, artifact_file):

    content = create_iflow()

    content = content.replace("xmlns:bpmn=", "xmlns=")

    content = content.replace("bpmn:", "")

    path = artifact_file(content)

    result = validator.validate(path)

    assert result.process_count == 1


# ==========================================
# Process Validation Tests
# ==========================================


def test_missing_process(validator, artifact_file):

    content = f"""
    <bpmn:definitions
        xmlns:bpmn="{BPMN_NAMESPACE}">

        <bpmn:collaboration id="Collaboration_1"/>

    </bpmn:definitions>
    """

    path = artifact_file(content)

    with pytest.raises(ArtifactValidationError, match="no BPMN processes"):

        validator.validate(path)


def test_missing_process_id(validator, artifact_file):

    content = create_iflow().replace('id="Process_1"', "")

    path = artifact_file(content)

    with pytest.raises(ArtifactValidationError, match="identifier"):

        validator.validate(path)


@pytest.mark.parametrize("process_id", ["", " ", "   "])
def test_empty_process_id(validator, artifact_file, process_id):

    path = artifact_file(create_iflow(process_id=process_id))

    with pytest.raises(ArtifactValidationError, match="identifier"):

        validator.validate(path)


def test_duplicate_process_ids(validator, artifact_file):

    content = create_iflow().replace(
        "</bpmn:definitions>",
        """
        <bpmn:process
            id="Process_1"
            name="Duplicate Process"/>
        </bpmn:definitions>
        """,
    )

    path = artifact_file(content)

    with pytest.raises(ArtifactValidationError, match="Duplicate"):

        validator.validate(path)


def test_multiple_processes(validator, artifact_file):

    content = create_iflow().replace(
        "</bpmn:definitions>",
        """
        <bpmn:process
            id="LocalProcess_1"
            name="Local Integration Process">

            <bpmn:startEvent id="LocalStart_1"/>
            <bpmn:endEvent id="LocalEnd_1"/>

        </bpmn:process>

        </bpmn:definitions>
        """,
    )

    path = artifact_file(content)

    result = validator.validate(path)

    assert result.process_count == 2

    assert result.has_multiple_processes is True


def test_many_integration_processes(validator, artifact_file):

    processes = "".join(
        f"<bpmn:process " f'id="Local_{index}" ' f'name="Local Process {index}"/>'
        for index in range(20)
    )

    content = create_iflow().replace(
        "</bpmn:definitions>", processes + "</bpmn:definitions>"
    )

    path = artifact_file(content)

    result = validator.validate(path)

    assert result.process_count == 21


def test_single_process_property(validator, artifact_file):

    path = artifact_file(create_iflow())

    result = validator.validate(path)

    assert result.has_multiple_processes is False


# ==========================================
# SAP Extension Identification Tests
# ==========================================


def test_missing_sap_extensions(validator, artifact_file):

    content = f"""
    <bpmn:definitions
        xmlns:bpmn="{BPMN_NAMESPACE}">

        <bpmn:process id="Process_1">
            <bpmn:startEvent id="Start_1"/>
            <bpmn:endEvent id="End_1"/>
        </bpmn:process>

    </bpmn:definitions>
    """

    path = artifact_file(content)

    with pytest.raises(ArtifactValidationError, match="recognized SAP"):

        validator.validate(path)


def test_namespace_declaration_only_rejected(validator, artifact_file):

    content = f"""
    <bpmn:definitions
        xmlns:bpmn="{BPMN_NAMESPACE}"
        xmlns:ifl="{SAP_NAMESPACE}">

        <bpmn:process id="Process_1"/>

    </bpmn:definitions>
    """

    path = artifact_file(content)

    with pytest.raises(ArtifactValidationError, match="recognized SAP"):

        validator.validate(path)


@pytest.mark.parametrize(
    "namespace",
    ["urn:custom", "http://example.com/", "http://sap.com/unknown/", "urn:integration"],
)
def test_unrecognized_sap_namespace(validator, artifact_file, namespace):

    path = artifact_file(create_iflow(sap_namespace=namespace))

    with pytest.raises(ArtifactValidationError, match="recognized SAP"):

        validator.validate(path)


@pytest.mark.parametrize("namespace", ["http://sap.com/it/", "http://sap.com/it"])
def test_recognized_sap_namespace(validator, artifact_file, namespace):

    path = artifact_file(create_iflow(sap_namespace=namespace))

    result = validator.validate(path)

    assert result.sap_extension_count == 1


def test_alternative_sap_prefix(validator, artifact_file):

    content = create_iflow()

    content = content.replace("xmlns:ifl=", "xmlns:customsap=")

    content = content.replace("ifl:", "customsap:")

    path = artifact_file(content)

    result = validator.validate(path)

    assert result.sap_extension_count == 1


def test_sap_element_outside_extension_rejected(validator, artifact_file):

    content = f"""
    <bpmn:definitions
        xmlns:bpmn="{BPMN_NAMESPACE}"
        xmlns:ifl="{SAP_NAMESPACE}">

        <bpmn:process id="Process_1">

            <ifl:property>
                <key>Test</key>
                <value>Example</value>
            </ifl:property>

        </bpmn:process>

    </bpmn:definitions>
    """

    path = artifact_file(content)

    with pytest.raises(ArtifactValidationError, match="recognized SAP"):

        validator.validate(path)


def test_multiple_sap_extensions(validator, artifact_file):

    additional_content = """
    <bpmn:serviceTask id="Task_2">

        <bpmn:extensionElements>

            <ifl:property>
                <key>ComponentType</key>
                <value>Example</value>
            </ifl:property>

            <ifl:property>
                <key>Version</key>
                <value>1.0</value>
            </ifl:property>

        </bpmn:extensionElements>

    </bpmn:serviceTask>
    """

    path = artifact_file(create_iflow(additional_content=additional_content))

    result = validator.validate(path)

    assert result.sap_extension_count == 3

    assert result.extension_element_count == 2


# ==========================================
# Structural Statistics Tests
# ==========================================


def test_process_statistics(validator, artifact_file):

    path = artifact_file(create_iflow())

    result = validator.validate(path)

    assert result.process_count == 1

    assert result.subprocess_count == 0

    assert result.collaboration_count == 1

    assert result.participant_count == 1

    assert result.sequence_flow_count == 2

    assert result.message_flow_count == 0

    assert result.extension_element_count == 1


def test_collaboration_property(validator, artifact_file):

    path = artifact_file(create_iflow())

    result = validator.validate(path)

    assert result.has_collaboration is True


def test_multiple_participants(validator, artifact_file):

    content = create_iflow().replace(
        "</bpmn:collaboration>",
        """
        <bpmn:participant
            id="Sender_1"
            name="Sender"/>

        <bpmn:participant
            id="Receiver_1"
            name="Receiver"/>

        <bpmn:participant
            id="Receiver_2"
            name="Receiver Two"/>

        </bpmn:collaboration>
        """,
    )

    path = artifact_file(content)

    result = validator.validate(path)

    assert result.participant_count == 4


def test_message_flows(validator, artifact_file):

    content = create_iflow().replace(
        "</bpmn:collaboration>",
        """
        <bpmn:participant id="Sender_1"/>

        <bpmn:participant id="Receiver_1"/>

        <bpmn:messageFlow
            id="MessageFlow_1"
            sourceRef="Sender_1"
            targetRef="Participant_1"/>

        <bpmn:messageFlow
            id="MessageFlow_2"
            sourceRef="Participant_1"
            targetRef="Receiver_1"/>

        </bpmn:collaboration>
        """,
    )

    path = artifact_file(content)

    result = validator.validate(path)

    assert result.message_flow_count == 2

    assert result.has_message_flows is True


# ==========================================
# Complex Integration Scenario Tests
# ==========================================


def test_exception_subprocess(validator, artifact_file):

    additional_content = """
    <bpmn:subProcess
        id="ExceptionProcess_1"
        name="Exception Subprocess"
        triggeredByEvent="true">

        <bpmn:startEvent id="ErrorStart_1">

            <bpmn:errorEventDefinition/>

        </bpmn:startEvent>

        <bpmn:serviceTask
            id="ErrorHandler_1"/>

        <bpmn:endEvent id="ErrorEnd_1"/>

    </bpmn:subProcess>
    """

    path = artifact_file(create_iflow(additional_content=additional_content))

    result = validator.validate(path)

    assert result.subprocess_count == 1

    assert result.has_subprocesses is True


def test_multiple_subprocesses(validator, artifact_file):

    additional_content = """
    <bpmn:subProcess id="SubProcess_1"/>

    <bpmn:subProcess id="SubProcess_2"/>

    <bpmn:subProcess id="SubProcess_3"/>
    """

    path = artifact_file(create_iflow(additional_content=additional_content))

    result = validator.validate(path)

    assert result.subprocess_count == 3


@pytest.mark.parametrize(
    "component",
    [
        "serviceTask",
        "scriptTask",
        "callActivity",
        "exclusiveGateway",
        "parallelGateway",
        "inclusiveGateway",
        "eventBasedGateway",
        "receiveTask",
        "sendTask",
        "intermediateCatchEvent",
        "intermediateThrowEvent",
    ],
)
def test_various_bpmn_components(validator, artifact_file, component):

    additional_content = f'<bpmn:{component} id="Component_1"/>'

    path = artifact_file(create_iflow(additional_content=additional_content))

    result = validator.validate(path)

    root = result.xml_document.root_element

    element = root.find(f".//{{{BPMN_NAMESPACE}}}{component}" "[@id='Component_1']")

    assert element is not None


def test_dynamic_expression_preserved(validator, artifact_file):

    additional_content = """
    <bpmn:sequenceFlow
        id="DynamicFlow_1"
        sourceRef="Task_1"
        targetRef="End_1">

        <bpmn:conditionExpression>
            ${header.RequestMethod} = 'GET'
        </bpmn:conditionExpression>

    </bpmn:sequenceFlow>
    """

    path = artifact_file(create_iflow(additional_content=additional_content))

    result = validator.validate(path)

    expression = result.xml_document.root_element.find(
        f".//{{{BPMN_NAMESPACE}}}" "conditionExpression"
    )

    assert expression is not None

    assert expression.text.strip() == ("${header.RequestMethod} = 'GET'")


def test_unknown_component_preserved(validator, artifact_file):

    additional_content = """
    <future:CustomComponent
        xmlns:future="urn:future"
        id="Custom_1"
        name="Future Integration Component"/>
    """

    path = artifact_file(create_iflow(additional_content=additional_content))

    result = validator.validate(path)

    component = result.xml_document.root_element.find(".//{urn:future}CustomComponent")

    assert component is not None

    assert component.get("id") == "Custom_1"


def test_script_reference_preserved(validator, artifact_file):

    additional_content = """
    <bpmn:scriptTask id="Script_1">

        <bpmn:extensionElements>

            <ifl:property>
                <key>script</key>
                <value>TransformPayload.groovy</value>
            </ifl:property>

        </bpmn:extensionElements>

    </bpmn:scriptTask>
    """

    path = artifact_file(create_iflow(additional_content=additional_content))

    result = validator.validate(path)

    values = result.xml_document.root_element.findall(".//value")

    assert any(value.text == "TransformPayload.groovy" for value in values)


def test_large_integration_structure(validator, artifact_file):

    additional_content = "".join(
        f'<bpmn:serviceTask id="LargeTask_{index}"/>' for index in range(1000)
    )

    path = artifact_file(create_iflow(additional_content=additional_content))

    result = validator.validate(path)

    tasks = result.xml_document.root_element.findall(
        f".//{{{BPMN_NAMESPACE}}}serviceTask"
    )

    assert len(tasks) == 1001


# ==========================================
# Non-Blocking Warning Tests
# ==========================================


def test_complete_artifact_without_warnings(validator, artifact_file):

    path = artifact_file(create_iflow())

    result = validator.validate(path)

    assert result.has_warnings is False

    assert result.warnings == ()


def test_missing_process_name_warning(validator, artifact_file):

    path = artifact_file(create_iflow(process_name=""))

    result = validator.validate(path)

    assert result.has_warnings is True

    assert any("display name" in warning for warning in result.warnings)


@pytest.mark.parametrize(
    "expected_warning",
    [
        "collaboration",
        "participants",
        "sequence flows",
        "start events",
        "end events",
        "display name",
    ],
)
def test_minimal_artifact_warnings(validator, artifact_file, expected_warning):

    path = artifact_file(create_minimal_iflow())

    result = validator.validate(path)

    assert any(expected_warning in warning for warning in result.warnings)


def test_warning_collection_type(validator, artifact_file):

    path = artifact_file(create_minimal_iflow())

    result = validator.validate(path)

    assert isinstance(result.warnings, tuple)

    assert len(result.warnings) == 6


# ==========================================
# Namespace Utility Tests
# ==========================================


def test_get_namespace():

    result = ArtifactValidator._get_namespace("{urn:example}property")

    assert result == "urn:example"


@pytest.mark.parametrize(
    "tag", [None, "", 123, "property", "{", "{}property", "{invalid"]
)
def test_empty_namespace(tag):

    assert ArtifactValidator._get_namespace(tag) is None


# ==========================================
# Result Integrity Tests
# ==========================================


def test_result_fields_immutable(validator, artifact_file):

    path = artifact_file(create_iflow())

    result = validator.validate(path)

    with pytest.raises(FrozenInstanceError):

        result.process_count = 100


def test_original_artifact_unchanged(validator, artifact_file):

    path = artifact_file(create_iflow())

    original_data = path.read_bytes()

    validator.validate(path)

    assert path.read_bytes() == original_data


def test_independent_validation_results(validator, artifact_file):

    first_path = artifact_file(create_iflow(), "First.iflw")

    second_path = artifact_file(create_minimal_iflow(), "Second.iflw")

    first_result = validator.validate(first_path)

    second_result = validator.validate(second_path)

    assert first_result.file_name == "First.iflw"

    assert second_result.file_name == "Second.iflw"

    assert first_result.has_warnings is False

    assert second_result.has_warnings is True


def test_validation_deterministic(validator, artifact_file):

    path = artifact_file(create_iflow())

    first_result = validator.validate(path)

    second_result = validator.validate(path)

    assert first_result.process_count == (second_result.process_count)

    assert first_result.participant_count == (second_result.participant_count)

    assert first_result.sap_extension_count == (second_result.sap_extension_count)

    assert first_result.warnings == (second_result.warnings)
