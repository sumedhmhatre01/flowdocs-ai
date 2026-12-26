"""
FlowDocs AI - Secure XML Validator Tests
"""

from dataclasses import FrozenInstanceError
from io import BytesIO
from pathlib import Path

import pytest

from app.security.xml_validator import (
    XMLValidator,
    XMLValidationError,
    ValidatedXML,
    _BoundedXMLReader,
)

# ==========================================
# Constants
# ==========================================

MB = 1024 * 1024

BPMN_NAMESPACE = "http://www.omg.org/spec/BPMN/20100524/MODEL"


# ==========================================
# Fixtures
# ==========================================


@pytest.fixture
def validator():

    return XMLValidator()


@pytest.fixture
def xml_file(tmp_path):

    def create_file(content, filename="TestFlow.iflw"):

        file_path = tmp_path / filename

        if isinstance(content, bytes):

            file_path.write_bytes(content)

        else:

            file_path.write_text(content, encoding="utf-8")

        return file_path

    return create_file


# ==========================================
# Validator Initialization Tests
# ==========================================


def test_default_initialization(validator):

    assert validator.max_file_size_bytes == 10 * MB

    assert validator.max_depth == 150

    assert validator.max_elements == 100000

    assert validator.max_attributes_per_element == 100

    assert validator.max_total_attributes == 300000


def test_custom_initialization():

    validator = XMLValidator(
        max_file_size_bytes=5 * MB,
        max_depth=50,
        max_elements=5000,
        max_attributes_per_element=25,
        max_total_attributes=10000,
    )

    assert validator.max_file_size_bytes == 5 * MB

    assert validator.max_depth == 50

    assert validator.max_elements == 5000

    assert validator.max_attributes_per_element == 25

    assert validator.max_total_attributes == 10000


@pytest.mark.parametrize(
    "parameter",
    [
        "max_file_size_bytes",
        "max_depth",
        "max_elements",
        "max_attributes_per_element",
        "max_total_attributes",
    ],
)
@pytest.mark.parametrize(
    "invalid_value", [0, -1, True, False, None, "100", 1.5, [], {}]
)
def test_invalid_configuration(parameter, invalid_value):

    with pytest.raises(ValueError):

        XMLValidator(**{parameter: invalid_value})


# ==========================================
# Valid XML Tests
# ==========================================


def test_simple_xml(validator, xml_file):

    path = xml_file("<root/>")

    result = validator.validate(path)

    assert isinstance(result, ValidatedXML)

    assert result.root_tag == "root"

    assert result.namespace is None

    assert result.total_elements == 1

    assert result.maximum_depth == 1


def test_xml_declaration(validator, xml_file):

    path = xml_file('<?xml version="1.0" encoding="UTF-8"?>' "<root><child/></root>")

    result = validator.validate(path)

    assert result.root_tag == "root"

    assert result.total_elements == 2


def test_nested_xml(validator, xml_file):

    path = xml_file("<root>" "<parent>" "<child/>" "</parent>" "</root>")

    result = validator.validate(path)

    assert result.total_elements == 3

    assert result.maximum_depth == 3


def test_multiple_sibling_elements(validator, xml_file):

    path = xml_file("<root>" "<first/>" "<second/>" "<third/>" "</root>")

    result = validator.validate(path)

    assert result.total_elements == 4

    assert result.maximum_depth == 2


def test_xml_attributes(validator, xml_file):

    path = xml_file('<root id="1" name="Flow">' '<child type="Test"/>' "</root>")

    result = validator.validate(path)

    assert result.total_attributes == 3


def test_xml_comments(validator, xml_file):

    path = xml_file("<root>" "<!-- Integration flow comment -->" "<child/>" "</root>")

    result = validator.validate(path)

    assert result.total_elements == 2


def test_xml_cdata(validator, xml_file):

    path = xml_file("<root>" "<![CDATA[<sample>value</sample>]]>" "</root>")

    result = validator.validate(path)

    assert result.root_element.text == ("<sample>value</sample>")


def test_unicode_content(validator, xml_file):

    path = xml_file("<root>नमस्कार Integration 日本語</root>")

    result = validator.validate(path)

    assert result.root_element.text == ("नमस्कार Integration 日本語")


def test_predefined_xml_entities(validator, xml_file):

    path = xml_file("<root>A &amp; B &lt; C &gt; D</root>")

    result = validator.validate(path)

    assert result.root_element.text == ("A & B < C > D")


def test_utf8_bom(validator, xml_file):

    path = xml_file(b"\xef\xbb\xbf<root/>")

    result = validator.validate(path)

    assert result.root_tag == "root"


def test_utf16_document(validator, xml_file):

    content = '<?xml version="1.0" encoding="UTF-16"?>' "<root>Integration</root>"

    path = xml_file(content.encode("utf-16"))

    result = validator.validate(path)

    assert result.root_tag == "root"


def test_file_size_reporting(validator, xml_file):

    path = xml_file("<root>Integration</root>")

    result = validator.validate(path)

    assert result.file_size_bytes == (path.stat().st_size)


def test_resolved_file_path(validator, xml_file):

    path = xml_file("<root/>")

    result = validator.validate(path)

    assert result.file_path == path.resolve()


# ==========================================
# XML Namespace Tests
# ==========================================


def test_default_namespace(validator, xml_file):

    path = xml_file('<definitions xmlns="urn:example"/>')

    result = validator.validate(path)

    assert result.root_tag == "definitions"

    assert result.namespace == "urn:example"


def test_prefixed_namespace(validator, xml_file):

    path = xml_file('<abc:definitions xmlns:abc="urn:example"/>')

    result = validator.validate(path)

    assert result.root_tag == "definitions"

    assert result.namespace == "urn:example"


def test_multiple_namespaces(validator, xml_file):

    path = xml_file(
        '<a:root xmlns:a="urn:first" ' 'xmlns:b="urn:second">' "<b:child/>" "</a:root>"
    )

    result = validator.validate(path)

    assert result.namespace == "urn:first"

    assert result.total_elements == 2


def test_bpmn_namespace(validator, xml_file):

    path = xml_file(
        f"<bpmn:definitions "
        f'xmlns:bpmn="{BPMN_NAMESPACE}">'
        '<bpmn:process id="Process_1"/>'
        "</bpmn:definitions>"
    )

    result = validator.validate(path)

    assert result.namespace == BPMN_NAMESPACE

    assert result.root_tag == "definitions"


# ==========================================
# Malformed XML Tests
# ==========================================


@pytest.mark.parametrize(
    "content",
    [
        "<root>",
        "</root>",
        "<root></wrong>",
        "<root><child></root>",
        "<root/><second/>",
        "Not an XML document",
        "   ",
        "<root>&unknown;</root>",
        '<root id="1" id="2"/>',
        "<root><</root>",
        "<root>\x00</root>",
        "<root><!-- Unclosed comment</root>",
        "<root><![CDATA[Invalid</root>",
        "<unknown:root/>",
    ],
)
def test_malformed_xml(validator, xml_file, content):

    path = xml_file(content)

    with pytest.raises(XMLValidationError):

        validator.validate(path)


def test_invalid_encoding(validator, xml_file):

    path = xml_file(b"<root>\xff\xfe</root>")

    with pytest.raises(XMLValidationError):

        validator.validate(path)


def test_unsupported_encoding(validator, xml_file):

    path = xml_file('<?xml version="1.0" ' 'encoding="INVALID-ENCODING"?>' "<root/>")

    with pytest.raises(XMLValidationError):

        validator.validate(path)


# ==========================================
# File Security Tests
# ==========================================


@pytest.mark.parametrize("invalid_path", [None, "", "test.xml", 123, True, [], {}])
def test_invalid_path_type(validator, invalid_path):

    with pytest.raises(XMLValidationError):

        validator.validate(invalid_path)


def test_missing_file(validator, tmp_path):

    with pytest.raises(XMLValidationError):

        validator.validate(tmp_path / "missing.iflw")


def test_directory_rejected(validator, tmp_path):

    with pytest.raises(XMLValidationError):

        validator.validate(tmp_path)


def test_empty_file(validator, xml_file):

    path = xml_file("")

    with pytest.raises(XMLValidationError, match="empty"):

        validator.validate(path)


def test_symbolic_link_rejected(validator, xml_file, tmp_path):

    original = xml_file("<root/>")

    link = tmp_path / "linked.iflw"

    try:

        link.symlink_to(original)

    except (OSError, NotImplementedError):

        pytest.skip("Symbolic links unavailable.")

    with pytest.raises(XMLValidationError, match="Symbolic"):

        validator.validate(link)


# ==========================================
# XML File Size Limit Tests
# ==========================================


def test_file_size_exceeded(xml_file):

    validator = XMLValidator(max_file_size_bytes=20)

    path = xml_file("<root>" + ("A" * 100) + "</root>")

    with pytest.raises(XMLValidationError, match="size"):

        validator.validate(path)


def test_exact_file_size_limit(xml_file):

    content = "<root>Test</root>"

    validator = XMLValidator(max_file_size_bytes=len(content.encode("utf-8")))

    path = xml_file(content)

    result = validator.validate(path)

    assert result.root_tag == "root"


# ==========================================
# XML Depth Limit Tests
# ==========================================


def test_depth_limit_exceeded(xml_file):

    validator = XMLValidator(max_depth=3)

    path = xml_file("<a><b><c><d/></c></b></a>")

    with pytest.raises(XMLValidationError, match="depth"):

        validator.validate(path)


def test_exact_depth_limit(xml_file):

    validator = XMLValidator(max_depth=3)

    path = xml_file("<a><b><c/></b></a>")

    result = validator.validate(path)

    assert result.maximum_depth == 3


def test_deeply_nested_xml(xml_file):

    validator = XMLValidator()

    content = "<node>" * 200 + "</node>" * 200

    path = xml_file(content)

    with pytest.raises(XMLValidationError, match="depth"):

        validator.validate(path)


# ==========================================
# XML Element Limit Tests
# ==========================================


def test_element_limit_exceeded(xml_file):

    validator = XMLValidator(max_elements=3)

    path = xml_file("<root><a/><b/><c/></root>")

    with pytest.raises(XMLValidationError, match="element count"):

        validator.validate(path)


def test_exact_element_limit(xml_file):

    validator = XMLValidator(max_elements=3)

    path = xml_file("<root><a/><b/></root>")

    result = validator.validate(path)

    assert result.total_elements == 3


def test_large_element_collection(validator, xml_file):

    content = "<root>" + "<element/>" * 5000 + "</root>"

    path = xml_file(content)

    result = validator.validate(path)

    assert result.total_elements == 5001

    assert result.maximum_depth == 2


# ==========================================
# XML Attribute Limit Tests
# ==========================================


def test_attributes_per_element_exceeded(xml_file):

    validator = XMLValidator(max_attributes_per_element=2)

    path = xml_file('<root a="1" b="2" c="3"/>')

    with pytest.raises(XMLValidationError, match="attributes"):

        validator.validate(path)


def test_exact_attribute_limit(xml_file):

    validator = XMLValidator(max_attributes_per_element=2)

    path = xml_file('<root a="1" b="2"/>')

    result = validator.validate(path)

    assert result.total_attributes == 2


def test_total_attribute_limit_exceeded(xml_file):

    validator = XMLValidator(max_total_attributes=3)

    path = xml_file('<root a="1" b="2">' '<child c="3" d="4"/>' "</root>")

    with pytest.raises(XMLValidationError, match="attribute count"):

        validator.validate(path)


def test_exact_total_attribute_limit(xml_file):

    validator = XMLValidator(max_total_attributes=4)

    path = xml_file('<root a="1" b="2">' '<child c="3" d="4"/>' "</root>")

    result = validator.validate(path)

    assert result.total_attributes == 4


# ==========================================
# XML Security Declaration Tests
# ==========================================


def test_dtd_rejected(validator, xml_file):

    path = xml_file("<!DOCTYPE root>" "<root/>")

    with pytest.raises(XMLValidationError, match="Unsafe XML"):

        validator.validate(path)


def test_internal_entity_rejected(validator, xml_file):

    path = xml_file(
        "<!DOCTYPE root [" '<!ENTITY sample "Test">' "]>" "<root>&sample;</root>"
    )

    with pytest.raises(XMLValidationError, match="Unsafe XML"):

        validator.validate(path)


def test_external_entity_rejected(validator, xml_file):

    path = xml_file(
        "<!DOCTYPE root ["
        "<!ENTITY external SYSTEM "
        '"urn:flowdocs:blocked-resource">'
        "]>"
        "<root>&external;</root>"
    )

    with pytest.raises(XMLValidationError, match="Unsafe XML"):

        validator.validate(path)


def test_external_dtd_rejected(validator, xml_file):

    path = xml_file("<!DOCTYPE root SYSTEM " '"urn:flowdocs:blocked-dtd">' "<root/>")

    with pytest.raises(XMLValidationError, match="Unsafe XML"):

        validator.validate(path)


# ==========================================
# BPMN Structure Preservation Tests
# ==========================================


def test_bpmn_multiple_processes(validator, xml_file):

    content = f"""
    <bpmn:definitions
        xmlns:bpmn="{BPMN_NAMESPACE}">

        <bpmn:process id="MainProcess">
            <bpmn:startEvent id="Start_1"/>
            <bpmn:endEvent id="End_1"/>
        </bpmn:process>

        <bpmn:process id="LocalProcess">
            <bpmn:startEvent id="Start_2"/>
            <bpmn:endEvent id="End_2"/>
        </bpmn:process>

    </bpmn:definitions>
    """

    path = xml_file(content)

    result = validator.validate(path)

    processes = result.root_element.findall(f"{{{BPMN_NAMESPACE}}}process")

    assert len(processes) == 2

    assert result.total_elements == 7


def test_complex_bpmn_preservation(validator, xml_file):

    content = f"""
    <bpmn:definitions
        xmlns:bpmn="{BPMN_NAMESPACE}"
        xmlns:custom="urn:custom">

        <bpmn:collaboration id="Collaboration_1">

            <bpmn:participant
                id="Participant_1"
                processRef="Process_1"/>

        </bpmn:collaboration>

        <bpmn:process id="Process_1">

            <bpmn:startEvent id="Start_1"/>

            <bpmn:serviceTask id="Task_1">

                <bpmn:extensionElements>

                    <custom:property>
                        <custom:key>Component</custom:key>
                        <custom:value>Example</custom:value>
                    </custom:property>

                </bpmn:extensionElements>

            </bpmn:serviceTask>

            <bpmn:exclusiveGateway id="Router_1"/>

            <bpmn:subProcess id="SubProcess_1">
                <bpmn:startEvent id="SubStart"/>
                <bpmn:endEvent id="SubEnd"/>
            </bpmn:subProcess>

            <bpmn:endEvent id="End_1"/>

            <bpmn:sequenceFlow
                id="Flow_1"
                sourceRef="Start_1"
                targetRef="Task_1"/>

            <bpmn:sequenceFlow
                id="Flow_2"
                sourceRef="Task_1"
                targetRef="Router_1"/>

        </bpmn:process>

    </bpmn:definitions>
    """

    path = xml_file(content)

    result = validator.validate(path)

    assert result.root_tag == "definitions"

    assert result.namespace == BPMN_NAMESPACE

    assert result.maximum_depth >= 5

    sequence_flows = result.root_element.findall(f".//{{{BPMN_NAMESPACE}}}sequenceFlow")

    assert len(sequence_flows) == 2

    assert sequence_flows[0].get("sourceRef") == "Start_1"

    assert sequence_flows[0].get("targetRef") == "Task_1"


def test_unknown_components_preserved(validator, xml_file):

    content = f"""
    <bpmn:definitions
        xmlns:bpmn="{BPMN_NAMESPACE}"
        xmlns:future="urn:future">

        <bpmn:process id="Process_1">

            <future:UnknownComponent
                id="Future_1"
                name="Future Component"/>

        </bpmn:process>

    </bpmn:definitions>
    """

    path = xml_file(content)

    result = validator.validate(path)

    unknown = result.root_element.find(".//{urn:future}UnknownComponent")

    assert unknown is not None

    assert unknown.get("id") == "Future_1"

    assert unknown.get("name") == ("Future Component")


def test_dynamic_expression_preserved(validator, xml_file):

    content = (
        "<root>"
        "<expression>"
        "${header.RequestMethod} = 'GET'"
        "</expression>"
        "</root>"
    )

    path = xml_file(content)

    result = validator.validate(path)

    expression = result.root_element.find("expression")

    assert expression is not None

    assert expression.text == ("${header.RequestMethod} = 'GET'")


# ==========================================
# Bounded XML Reader Tests
# ==========================================


def test_bounded_reader_normal_read():

    reader = _BoundedXMLReader(source=BytesIO(b"12345"), max_bytes=10)

    assert reader.read() == b"12345"

    assert reader.bytes_read == 5


def test_bounded_reader_exact_limit():

    reader = _BoundedXMLReader(source=BytesIO(b"12345"), max_bytes=5)

    assert reader.read() == b"12345"

    assert reader.bytes_read == 5

    assert reader.read() == b""


def test_bounded_reader_exceeded():

    reader = _BoundedXMLReader(source=BytesIO(b"123456"), max_bytes=5)

    with pytest.raises(XMLValidationError, match="runtime size"):

        reader.read()


def test_bounded_reader_multiple_reads():

    reader = _BoundedXMLReader(source=BytesIO(b"123456"), max_bytes=6)

    assert reader.read(2) == b"12"

    assert reader.read(2) == b"34"

    assert reader.read(2) == b"56"

    assert reader.bytes_read == 6


def test_bounded_reader_multiple_reads_exceeded():

    reader = _BoundedXMLReader(source=BytesIO(b"123456"), max_bytes=5)

    assert reader.read(3) == b"123"

    with pytest.raises(XMLValidationError):

        reader.read(3)


def test_bounded_reader_empty_source():

    reader = _BoundedXMLReader(source=BytesIO(b""), max_bytes=10)

    assert reader.read() == b""

    assert reader.bytes_read == 0


# ==========================================
# Namespace Utility Tests
# ==========================================


def test_split_plain_tag():

    namespace, local_name = XMLValidator._split_tag("definitions")

    assert namespace is None

    assert local_name == "definitions"


def test_split_namespaced_tag():

    namespace, local_name = XMLValidator._split_tag("{urn:example}definitions")

    assert namespace == "urn:example"

    assert local_name == "definitions"


@pytest.mark.parametrize(
    "invalid_tag", [None, "", 123, "{", "{}", "{}root", "{namespace}", "{namespace"]
)
def test_invalid_tag(invalid_tag):

    with pytest.raises(XMLValidationError):

        XMLValidator._split_tag(invalid_tag)


# ==========================================
# Result Integrity Tests
# ==========================================


def test_result_immutable(validator, xml_file):

    path = xml_file("<root/>")

    result = validator.validate(path)

    with pytest.raises(FrozenInstanceError):

        result.root_tag = "modified"


def test_complete_tree_preserved(validator, xml_file):

    path = xml_file(
        "<root>" '<parent id="1">' "<child>Integration</child>" "</parent>" "</root>"
    )

    result = validator.validate(path)

    parent = result.root_element.find("parent")

    assert parent is not None

    assert parent.get("id") == "1"

    child = parent.find("child")

    assert child is not None

    assert child.text == "Integration"


def test_original_file_unchanged(validator, xml_file):

    path = xml_file("<root>Original content</root>")

    original_content = path.read_bytes()

    validator.validate(path)

    assert path.read_bytes() == original_content


def test_independent_validation_results(validator, xml_file):

    first_path = xml_file("<first/>", "First.iflw")

    second_path = xml_file("<second><child/></second>", "Second.iflw")

    first_result = validator.validate(first_path)

    second_result = validator.validate(second_path)

    assert first_result.root_tag == "first"

    assert second_result.root_tag == "second"

    assert first_result.total_elements == 1

    assert second_result.total_elements == 2
