"""
FlowDocs AI - SAP CPI Namespace Regression Tests.

Ensures that SAP CPI extension namespaces remain
supported independently of confidential ZIP samples.
"""

from pathlib import Path

import pytest

from app.security.xml_validator import XMLValidator

from app.security.artifact_validator import (
    ArtifactValidator,
    ArtifactValidationError,
)

# ==========================================
# Namespace Constants
# ==========================================

SAP_NAMESPACE = "http:///com.sap.ifl.model/Ifl.xsd"

BPMN_NAMESPACE = "http://www.omg.org/spec/BPMN/20100524/MODEL"


# ==========================================
# Fixtures
# ==========================================


@pytest.fixture
def validator():

    return ArtifactValidator(XMLValidator())


# ==========================================
# XML Generation Helper
# ==========================================


def create_iflow(
    tmp_path: Path,
    namespace: str = SAP_NAMESPACE,
    prefix: str = "ifl",
    property_count: int = 1,
) -> Path:

    properties = "".join(f"""
        <{prefix}:property>
            <key>property_{index}</key>
            <value>value_{index}</value>
        </{prefix}:property>
        """ for index in range(property_count))

    xml_content = f"""
    <bpmn:definitions
        xmlns:bpmn="{BPMN_NAMESPACE}"
        xmlns:{prefix}="{namespace}"
        id="Definitions_1">

        <bpmn:process
            id="Process_1"
            name="Integration Process">

            <bpmn:extensionElements>
                {properties}
            </bpmn:extensionElements>

            <bpmn:startEvent id="Start_1"/>

            <bpmn:endEvent id="End_1"/>

            <bpmn:sequenceFlow
                id="Sequence_1"
                sourceRef="Start_1"
                targetRef="End_1"/>

        </bpmn:process>

    </bpmn:definitions>
    """

    file_path = tmp_path / "IntegrationFlow.iflw"

    file_path.write_text(xml_content.strip(), encoding="utf-8")

    return file_path


# ==========================================
# Namespace Recognition
# ==========================================


def test_real_sap_namespace_registered():

    assert SAP_NAMESPACE in (ArtifactValidator.SAP_EXTENSION_NAMESPACES)


def test_real_sap_namespace_accepted(tmp_path, validator):

    file_path = create_iflow(tmp_path)

    result = validator.validate(file_path)

    assert result.sap_extension_count == 1

    assert result.process_count == 1


# ==========================================
# Namespace Prefix Independence
# ==========================================


@pytest.mark.parametrize(
    "prefix",
    [
        "ifl",
        "sap",
        "integration",
        "ns1",
        "custom",
    ],
)
def test_namespace_prefix_independence(tmp_path, validator, prefix):

    file_path = create_iflow(tmp_path, prefix=prefix)

    result = validator.validate(file_path)

    assert result.sap_extension_count == 1


# ==========================================
# Multiple SAP Properties
# ==========================================


@pytest.mark.parametrize(
    "property_count",
    [
        1,
        10,
        53,
        100,
        250,
        500,
        1000,
    ],
)
def test_multiple_sap_properties(tmp_path, validator, property_count):

    file_path = create_iflow(tmp_path, property_count=property_count)

    result = validator.validate(file_path)

    assert result.sap_extension_count == property_count


# ==========================================
# Invalid Namespace Rejection
# ==========================================


@pytest.mark.parametrize(
    "namespace",
    [
        "http://example.com/fake",
        "http://com.sap.ifl.model/Ifl.xsd",
        "http:///com.sap.ifl.model/Fake.xsd",
        "http:///com.sap.ifl.model/Ifl.xsd.fake",
        "https://example.com/sap",
    ],
)
def test_unrecognized_namespace_rejected(tmp_path, validator, namespace):

    file_path = create_iflow(tmp_path, namespace=namespace)

    with pytest.raises(
        ArtifactValidationError, match="recognized SAP integration extensions"
    ):

        validator.validate(file_path)


# ==========================================
# Missing SAP Extension Evidence
# ==========================================


def test_namespace_declaration_alone_rejected(tmp_path, validator):

    file_path = create_iflow(tmp_path, property_count=0)

    with pytest.raises(
        ArtifactValidationError, match="recognized SAP integration extensions"
    ):

        validator.validate(file_path)


def test_sap_extension_outside_bpmn_extensions_rejected(tmp_path, validator):

    xml_content = f"""
    <bpmn:definitions
        xmlns:bpmn="{BPMN_NAMESPACE}"
        xmlns:ifl="{SAP_NAMESPACE}">

        <bpmn:process id="Process_1">

            <ifl:property>
                <key>example</key>
                <value>example</value>
            </ifl:property>

        </bpmn:process>

    </bpmn:definitions>
    """

    file_path = tmp_path / "InvalidFlow.iflw"

    file_path.write_text(xml_content.strip(), encoding="utf-8")

    with pytest.raises(
        ArtifactValidationError, match="recognized SAP integration extensions"
    ):

        validator.validate(file_path)


# ==========================================
# Original File Integrity
# ==========================================


def test_namespace_validation_preserves_original_file(tmp_path, validator):

    file_path = create_iflow(tmp_path, property_count=53)

    original_content = file_path.read_bytes()

    validator.validate(file_path)

    assert file_path.read_bytes() == original_content


# ==========================================
# Structural Statistics
# ==========================================


def test_sap_namespace_structural_statistics(tmp_path, validator):

    file_path = create_iflow(tmp_path, property_count=53)

    result = validator.validate(file_path)

    assert result.process_count == 1

    assert result.sequence_flow_count == 1

    assert result.extension_element_count == 1

    assert result.sap_extension_count == 53

    assert result.xml_document.root_tag == ("definitions")

    assert result.xml_document.namespace == (BPMN_NAMESPACE)
