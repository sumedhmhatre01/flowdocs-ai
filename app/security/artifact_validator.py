"""
FlowDocs AI - SAP CPI Artifact Validator

Validates SAP Cloud Integration iFlow artifacts
using secure XML validation, BPMN structure
and SAP integration extension evidence.

This module does not execute scripts,
resolve external resources or interpret
integration business logic.
"""

import logging

from dataclasses import dataclass
from pathlib import Path

from xml.etree.ElementTree import Element

from app.security.xml_validator import XMLValidator, XMLValidationError, ValidatedXML

logger = logging.getLogger(__name__)


# ==========================================
# Artifact Validation Exception
# ==========================================


class ArtifactValidationError(Exception):
    """Raised when SAP CPI artifact validation fails."""


# ==========================================
# Validated Artifact Result
# ==========================================


@dataclass(frozen=True, slots=True)
class ValidatedArtifact:
    """Information about a validated iFlow artifact."""

    file_path: Path

    file_name: str

    file_size_bytes: int

    xml_document: ValidatedXML

    process_count: int

    subprocess_count: int

    collaboration_count: int

    participant_count: int

    message_flow_count: int

    sequence_flow_count: int

    extension_element_count: int

    sap_extension_count: int

    warnings: tuple[str, ...]

    @property
    def has_multiple_processes(self) -> bool:

        return self.process_count > 1

    @property
    def has_subprocesses(self) -> bool:

        return self.subprocess_count > 0

    @property
    def has_collaboration(self) -> bool:

        return self.collaboration_count > 0

    @property
    def has_message_flows(self) -> bool:

        return self.message_flow_count > 0

    @property
    def has_warnings(self) -> bool:

        return bool(self.warnings)


# ==========================================
# SAP CPI Artifact Validator
# ==========================================


class ArtifactValidator:
    """Validate SAP CPI integration flow artifacts."""

    BPMN_NAMESPACE = "http://www.omg.org/spec/BPMN/20100524/MODEL"

    SAP_EXTENSION_NAMESPACES = frozenset(
        {"http:///com.sap.ifl.model/Ifl.xsd", "http://sap.com/it/", "http://sap.com/it"}
    )

    ALLOWED_EXTENSION = ".iflw"

    ROOT_ELEMENT = "definitions"

    def __init__(self, xml_validator: XMLValidator):

        if not isinstance(xml_validator, XMLValidator):

            raise ValueError("A valid XMLValidator is required.")

        self.xml_validator = xml_validator

    # ======================================
    # Main Validation Method
    # ======================================

    def validate(self, file_path: Path) -> ValidatedArtifact:
        """Validate an individual iFlow artifact."""

        try:

            # Validate file extension

            self._validate_file_extension(file_path)

            # Reuse secure XML validation

            xml_document = self.xml_validator.validate(file_path)

            # Validate BPMN root structure

            self._validate_bpmn_root(xml_document)

            root = xml_document.root_element

            # Discover top-level BPMN processes

            processes = self._find_processes(root)

            # Validate integration processes

            self._validate_processes(processes)

            # Collect structural information

            statistics = self._collect_statistics(root)

            # Identify SAP extension evidence

            sap_extension_count = self._count_sap_extensions(root)

            # Verify SAP CPI structural evidence

            self._validate_sap_evidence(sap_extension_count)

            # Generate non-blocking warnings

            warnings = self._generate_warnings(
                processes=processes, statistics=statistics
            )

            logger.info(
                "SAP CPI artifact validation completed. "
                "Processes: %d, "
                "Subprocesses: %d, "
                "Participants: %d, "
                "Warnings: %d",
                len(processes),
                statistics["subProcess"],
                statistics["participant"],
                len(warnings),
            )

            return ValidatedArtifact(
                file_path=xml_document.file_path,
                file_name=xml_document.file_path.name,
                file_size_bytes=(xml_document.file_size_bytes),
                xml_document=xml_document,
                process_count=len(processes),
                subprocess_count=(statistics["subProcess"]),
                collaboration_count=(statistics["collaboration"]),
                participant_count=(statistics["participant"]),
                message_flow_count=(statistics["messageFlow"]),
                sequence_flow_count=(statistics["sequenceFlow"]),
                extension_element_count=(statistics["extensionElements"]),
                sap_extension_count=sap_extension_count,
                warnings=warnings,
            )

        except ArtifactValidationError:

            raise

        except XMLValidationError as exc:

            logger.warning("Artifact XML validation failed.")

            raise ArtifactValidationError(
                "The integration artifact contains " "invalid or unsafe XML."
            ) from exc

        except (OSError, UnicodeError, RuntimeError) as exc:

            logger.error("SAP CPI artifact validation failed.")

            raise ArtifactValidationError(
                "Unable to validate the " "integration artifact."
            ) from exc

    # ======================================
    # File Extension Validation
    # ======================================

    def _validate_file_extension(self, file_path: Path) -> None:
        """Allow integration flow files only."""

        if not isinstance(file_path, Path):

            raise ArtifactValidationError("Invalid integration artifact path.")

        if file_path.suffix.casefold() != self.ALLOWED_EXTENSION:

            raise ArtifactValidationError(
                "Only .iflw integration artifacts " "are supported."
            )

    # ======================================
    # BPMN Root Validation
    # ======================================

    def _validate_bpmn_root(self, xml_document: ValidatedXML) -> None:
        """Verify BPMN definitions and namespace."""

        if xml_document.root_tag != self.ROOT_ELEMENT:

            raise ArtifactValidationError(
                "The artifact does not contain " "a BPMN definitions root."
            )

        if xml_document.namespace != self.BPMN_NAMESPACE:

            raise ArtifactValidationError(
                "The artifact does not contain " "a supported BPMN namespace."
            )

    # ======================================
    # BPMN Process Discovery
    # ======================================

    def _find_processes(self, root: Element) -> tuple[Element, ...]:
        """Discover top-level BPMN processes."""

        process_tag = f"{{{self.BPMN_NAMESPACE}}}process"

        return tuple(root.findall(process_tag))

    # ======================================
    # Process Validation
    # ======================================

    @staticmethod
    def _validate_processes(processes: tuple[Element, ...]) -> None:
        """Verify BPMN process availability."""

        if not processes:

            raise ArtifactValidationError(
                "The integration artifact contains " "no BPMN processes."
            )

        registered_ids = set()

        for process in processes:

            process_id = process.get("id")

            if process_id is None or not process_id.strip():

                raise ArtifactValidationError(
                    "A BPMN process is missing " "its identifier."
                )

            normalized_id = process_id.strip()

            if normalized_id in registered_ids:

                raise ArtifactValidationError(
                    "Duplicate BPMN process " "identifiers detected."
                )

            registered_ids.add(normalized_id)

    # ======================================
    # Structural Statistics
    # ======================================

    def _collect_statistics(self, root: Element) -> dict[str, int]:
        """Collect BPMN structural information."""

        statistics = {
            "subProcess": 0,
            "collaboration": 0,
            "participant": 0,
            "messageFlow": 0,
            "sequenceFlow": 0,
            "extensionElements": 0,
            "startEvent": 0,
            "endEvent": 0,
        }

        qualified_tags = {
            f"{{{self.BPMN_NAMESPACE}}}{name}": name for name in statistics
        }

        for element in root.iter():

            element_name = qualified_tags.get(element.tag)

            if element_name is not None:

                statistics[element_name] += 1

        return statistics

    # ======================================
    # SAP CPI Extension Identification
    # ======================================

    def _count_sap_extensions(self, root: Element) -> int:
        """Count SAP namespaced extension elements."""

        extension_tag = f"{{{self.BPMN_NAMESPACE}}}" "extensionElements"

        sap_extension_count = 0

        # Iterative traversal prevents recursive
        # Python function calls.

        stack = [(root, False)]

        while stack:

            element, inside_extension = stack.pop()

            current_inside_extension = inside_extension or element.tag == extension_tag

            if current_inside_extension:

                namespace = self._get_namespace(element.tag)

                if namespace in self.SAP_EXTENSION_NAMESPACES:

                    sap_extension_count += 1

            for child in element:

                stack.append((child, current_inside_extension))

        return sap_extension_count

    # ======================================
    # Namespace Utility
    # ======================================

    @staticmethod
    def _get_namespace(tag: str) -> str | None:
        """Return an XML element namespace."""

        if not isinstance(tag, str):

            return None

        if not tag.startswith("{"):

            return None

        namespace, separator, _ = tag[1:].partition("}")

        if not separator or not namespace:

            return None

        return namespace

    # ======================================
    # SAP CPI Evidence Validation
    # ======================================

    @staticmethod
    def _validate_sap_evidence(sap_extension_count: int) -> None:
        """Verify SAP integration extension evidence."""

        if sap_extension_count <= 0:

            raise ArtifactValidationError(
                "The BPMN document does not contain "
                "recognized SAP integration extensions."
            )

    # ======================================
    # Non-Blocking Validation Warnings
    # ======================================

    @staticmethod
    def _generate_warnings(
        processes: tuple[Element, ...], statistics: dict[str, int]
    ) -> tuple[str, ...]:
        """Identify incomplete structural information."""

        warnings = []

        if statistics["collaboration"] == 0:

            warnings.append("No BPMN collaboration was detected.")

        if statistics["participant"] == 0:

            warnings.append("No BPMN participants were detected.")

        if statistics["sequenceFlow"] == 0:

            warnings.append("No BPMN sequence flows were detected.")

        if statistics["startEvent"] == 0:

            warnings.append("No BPMN start events were detected.")

        if statistics["endEvent"] == 0:

            warnings.append("No BPMN end events were detected.")

        unnamed_processes = sum(
            1 for process in processes if not process.get("name", "").strip()
        )

        if unnamed_processes > 0:

            warnings.append(
                f"{unnamed_processes} BPMN process(es) "
                "do not contain a display name."
            )

        return tuple(warnings)
