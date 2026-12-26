"""
FlowDocs AI - Secure XML Validator

Provides secure XML validation for SAP CPI
integration artifacts using defusedxml.

This module validates XML security and structure.
SAP CPI-specific validation is performed separately.
"""

import logging

from dataclasses import dataclass
from pathlib import Path

from xml.etree.ElementTree import Element, ParseError

from defusedxml import ElementTree as SafeET

from defusedxml.common import DefusedXmlException

logger = logging.getLogger(__name__)


# ==========================================
# XML Validation Exception
# ==========================================


class XMLValidationError(Exception):
    """Raised when XML security validation fails."""


# ==========================================
# Validated XML Result
# ==========================================


@dataclass(frozen=True, slots=True)
class ValidatedXML:
    """Information about a validated XML document."""

    file_path: Path

    file_size_bytes: int

    root_element: Element

    root_tag: str

    namespace: str | None

    total_elements: int

    total_attributes: int

    maximum_depth: int


# ==========================================
# Secure XML Validator
# ==========================================


class XMLValidator:
    """Validate XML documents using security limits."""

    DEFAULT_MAX_FILE_SIZE = 10 * 1024 * 1024

    DEFAULT_MAX_DEPTH = 150

    DEFAULT_MAX_ELEMENTS = 100000

    DEFAULT_MAX_ATTRIBUTES_PER_ELEMENT = 100

    DEFAULT_MAX_TOTAL_ATTRIBUTES = 300000

    def __init__(
        self,
        max_file_size_bytes: int = DEFAULT_MAX_FILE_SIZE,
        max_depth: int = DEFAULT_MAX_DEPTH,
        max_elements: int = DEFAULT_MAX_ELEMENTS,
        max_attributes_per_element: int = (DEFAULT_MAX_ATTRIBUTES_PER_ELEMENT),
        max_total_attributes: int = (DEFAULT_MAX_TOTAL_ATTRIBUTES),
    ):

        limits = {
            "Maximum XML file size": max_file_size_bytes,
            "Maximum XML depth": max_depth,
            "Maximum XML elements": max_elements,
            "Maximum attributes per element": (max_attributes_per_element),
            "Maximum total attributes": (max_total_attributes),
        }

        for field_name, value in limits.items():

            self._validate_positive_integer(value, field_name)

        self.max_file_size_bytes = max_file_size_bytes

        self.max_depth = max_depth

        self.max_elements = max_elements

        self.max_attributes_per_element = max_attributes_per_element

        self.max_total_attributes = max_total_attributes

    # ======================================
    # Configuration Validation
    # ======================================

    @staticmethod
    def _validate_positive_integer(value: int, field_name: str) -> None:

        if not isinstance(value, int) or isinstance(value, bool) or value <= 0:

            raise ValueError(f"{field_name} must be a positive integer.")

    # ======================================
    # Main Validation Method
    # ======================================

    def validate(self, file_path: Path) -> ValidatedXML:
        """Securely validate and parse an XML document."""

        try:

            # Validate file location and size

            resolved_path = self._validate_file(file_path)

            # Parse using secure XML processing

            result = self._parse_xml(resolved_path)

            logger.info(
                "XML validation completed. "
                "Elements: %d, "
                "Attributes: %d, "
                "Maximum depth: %d",
                result.total_elements,
                result.total_attributes,
                result.maximum_depth,
            )

            return result

        except XMLValidationError:

            raise

        except DefusedXmlException as exc:

            logger.warning("Unsafe XML declaration detected.")

            raise XMLValidationError(
                "Unsafe XML declarations or " "entities are not allowed."
            ) from exc

        except ParseError as exc:

            logger.warning("Malformed XML document detected.")

            raise XMLValidationError("The XML document is malformed.") from exc

        except (OSError, UnicodeError, LookupError, ValueError, RuntimeError) as exc:

            logger.error("XML document validation failed.")

            raise XMLValidationError(
                "Unable to safely process " "the XML document."
            ) from exc

    # ======================================
    # File Validation
    # ======================================

    def _validate_file(self, file_path: Path) -> Path:
        """Validate XML file availability and size."""

        if not isinstance(file_path, Path):

            raise XMLValidationError("Invalid XML file path.")

        if file_path.is_symlink():

            raise XMLValidationError("Symbolic links are not allowed.")

        if not file_path.is_file():

            raise XMLValidationError("XML file is unavailable.")

        resolved_path = file_path.resolve(strict=True)

        file_size = resolved_path.stat().st_size

        if file_size <= 0:

            raise XMLValidationError("XML file is empty.")

        if file_size > self.max_file_size_bytes:

            raise XMLValidationError("XML file exceeds the " "permitted size limit.")

        return resolved_path

    # ======================================
    # Secure XML Parsing
    # ======================================

    def _parse_xml(self, file_path: Path) -> ValidatedXML:
        """Parse XML while enforcing structural limits."""

        total_elements = 0

        total_attributes = 0

        current_depth = 0

        maximum_depth = 0

        root_element = None

        with file_path.open("rb") as source:

            bounded_source = _BoundedXMLReader(
                source=source, max_bytes=self.max_file_size_bytes
            )

            parser = SafeET.iterparse(
                bounded_source,
                events=("start", "end"),
                forbid_dtd=True,
                forbid_entities=True,
                forbid_external=True,
            )

            for event, element in parser:

                if event == "start":

                    current_depth += 1

                    total_elements += 1

                    # Verify XML nesting depth

                    if current_depth > self.max_depth:

                        raise XMLValidationError(
                            "XML nesting depth exceeds " "the permitted limit."
                        )

                    maximum_depth = max(maximum_depth, current_depth)

                    # Verify XML element count

                    if total_elements > self.max_elements:

                        raise XMLValidationError(
                            "XML element count exceeds " "the permitted limit."
                        )

                    # Verify attributes per element

                    attribute_count = len(element.attrib)

                    if attribute_count > self.max_attributes_per_element:

                        raise XMLValidationError(
                            "XML element contains too " "many attributes."
                        )

                    total_attributes += attribute_count

                    # Verify cumulative attributes

                    if total_attributes > self.max_total_attributes:

                        raise XMLValidationError(
                            "Total XML attribute count " "exceeds the permitted limit."
                        )

                    # Preserve document root

                    if root_element is None:

                        root_element = element

                elif event == "end":

                    current_depth -= 1

            file_size_bytes = bounded_source.bytes_read

        # Verify root availability

        if root_element is None:

            raise XMLValidationError("XML document has no root element.")

        # Verify balanced XML structure

        if current_depth != 0:

            raise XMLValidationError("XML document structure is incomplete.")

        # Extract namespace and local root tag

        namespace, root_tag = self._split_tag(root_element.tag)

        return ValidatedXML(
            file_path=file_path,
            file_size_bytes=file_size_bytes,
            root_element=root_element,
            root_tag=root_tag,
            namespace=namespace,
            total_elements=total_elements,
            total_attributes=total_attributes,
            maximum_depth=maximum_depth,
        )

    # ======================================
    # XML Namespace Extraction
    # ======================================

    @staticmethod
    def _split_tag(tag: str) -> tuple[str | None, str]:
        """Separate XML namespace and local tag."""

        if not isinstance(tag, str) or not tag:

            raise XMLValidationError("Invalid XML element tag.")

        if tag.startswith("{"):

            namespace, separator, local_name = tag[1:].partition("}")

            if not separator or not namespace or not local_name:

                raise XMLValidationError("Invalid XML namespace structure.")

            return namespace, local_name

        return None, tag


# ==========================================
# Bounded XML Reader
# ==========================================


class _BoundedXMLReader:
    """Enforce XML byte limits during parsing."""

    def __init__(self, source, max_bytes: int):

        self._source = source

        self._max_bytes = max_bytes

        self._bytes_read = 0

    @property
    def bytes_read(self) -> int:

        return self._bytes_read

    def read(self, size: int = -1) -> bytes:
        """Read XML bytes within the permitted limit."""

        remaining = self._max_bytes - self._bytes_read

        if size is None or size < 0:

            read_size = remaining + 1

        else:

            read_size = min(size, remaining + 1)

        data = self._source.read(read_size)

        self._bytes_read += len(data)

        if self._bytes_read > self._max_bytes:

            raise XMLValidationError(
                "XML document exceeds the " "permitted runtime size limit."
            )

        return data
