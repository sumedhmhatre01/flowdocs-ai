"""
FlowDocs AI - BPMN and SAP Extension Parser

Extracts structured integration information from
previously validated SAP CPI integration artifacts.

This module does not reopen XML files, execute
scripts or communicate with external systems.
"""

from __future__ import annotations

import logging
import re

from xml.etree.ElementTree import Element

from app.security.artifact_validator import (
    ArtifactValidator,
    ValidatedArtifact,
)

from app.parsers.models import (
    ComponentCategory,
    IntegrationComponent,
    IntegrationParticipant,
    IntegrationProcess,
    IntegrationSubprocess,
    MessageFlow,
    ParsedIntegrationFlow,
    ParserWarning,
    ParticipantType,
    SAPProperty,
    SequenceFlow,
)

logger = logging.getLogger(__name__)


# ==========================================
# BPMN Parser Exception
# ==========================================


class BPMNParserError(Exception):
    """Raised when BPMN parsing fails."""


# ==========================================
# BPMN Parser
# ==========================================


class BPMNParser:
    """Parse validated SAP CPI BPMN artifacts."""

    BPMN_NAMESPACE = ArtifactValidator.BPMN_NAMESPACE

    SAP_NAMESPACES = ArtifactValidator.SAP_EXTENSION_NAMESPACES

    SENSITIVE_KEY_PATTERN = re.compile(
        r"password|passwd|secret|token|"
        r"apikey|accesskey|privatekey|"
        r"credential|authorization|"
        r"clientsecret|bearer|signature|"
        r"securitymaterial|connectionstring",
        re.IGNORECASE,
    )

    EXTERNALIZED_PATTERN = re.compile(r"\{\{[^{}]+\}\}")

    SUBPROCESS_TYPES = frozenset(
        {
            "subProcess",
            "transaction",
            "adHocSubProcess",
        }
    )

    NON_COMPONENT_TYPES = frozenset(
        {
            "extensionElements",
            "documentation",
            "sequenceFlow",
            "laneSet",
            "property",
            "ioSpecification",
            "dataObject",
            "dataObjectReference",
            "dataStoreReference",
            "association",
            "textAnnotation",
            "group",
            "correlationSubscription",
            "resourceRole",
            "supports",
            "auditing",
            "monitoring",
            "incoming",
            "outgoing",
            "standardLoopCharacteristics",
            "multiInstanceLoopCharacteristics",
            "dataInputAssociation",
            "dataOutputAssociation",
            "inputSet",
            "outputSet",
            "dataInput",
            "dataOutput",
            "completionCondition",
        }
    )

    KNOWN_COMPONENT_TYPES = frozenset(
        {
            "startEvent",
            "endEvent",
            "intermediateCatchEvent",
            "intermediateThrowEvent",
            "boundaryEvent",
            "task",
            "serviceTask",
            "sendTask",
            "receiveTask",
            "scriptTask",
            "businessRuleTask",
            "manualTask",
            "userTask",
            "callActivity",
            "exclusiveGateway",
            "inclusiveGateway",
            "parallelGateway",
            "complexGateway",
            "eventBasedGateway",
            "subProcess",
            "transaction",
            "adHocSubProcess",
        }
    )

    # ======================================
    # Main Parser
    # ======================================

    def parse(
        self,
        artifact: ValidatedArtifact,
        *,
        flow_id: str,
        source_artifact_id: str | None = None,
    ) -> ParsedIntegrationFlow:
        """Parse a previously validated iFlow."""

        if not isinstance(artifact, ValidatedArtifact):
            raise BPMNParserError("A validated integration artifact is required.")

        if not isinstance(flow_id, str) or not flow_id.strip():
            raise BPMNParserError("Invalid integration flow identifier.")

        root = artifact.xml_document.root_element

        if root.tag != self._bpmn_tag("definitions"):
            raise BPMNParserError("Invalid BPMN definitions element.")

        warnings: list[ParserWarning] = []

        registered_ids: set[str] = set()

        participants = []
        message_flows = []
        processes = []

        self._validate_identifiers(root)

        # Parse BPMN collaborations

        for collaboration in root.findall(self._bpmn_tag("collaboration")):

            collaboration_id = self._attribute(
                collaboration,
                "id",
            )

            for element in collaboration:

                element_type = self._bpmn_type(element)

                if element_type == "participant":

                    participant = self._parse_participant(
                        element,
                        collaboration_id,
                        registered_ids,
                    )

                    participants.append(participant)

                elif element_type == "messageFlow":

                    message_flow = self._parse_message_flow(
                        element,
                        collaboration_id,
                        registered_ids,
                    )

                    message_flows.append(message_flow)

        # Parse all top-level processes

        for process_element in root.findall(self._bpmn_tag("process")):

            process = self._parse_process(
                process_element,
                registered_ids,
                warnings,
            )

            processes.append(process)

        if not processes:
            raise BPMNParserError("No integration processes were detected.")

        # Validate process references

        process_ids = {process.process_id for process in processes}

        for participant in participants:

            if participant.process_ref and participant.process_ref not in process_ids:

                warnings.append(
                    ParserWarning(
                        code="UNRESOLVED_PROCESS_REFERENCE",
                        message=(
                            "A participant references an "
                            "unavailable integration process."
                        ),
                        element_id=participant.participant_id,
                    )
                )

        # Preserve available BPMN documentation

        documentation = self._child_text(
            root,
            "documentation",
        )

        result = ParsedIntegrationFlow(
            flow_id=flow_id.strip(),
            source_artifact_id=source_artifact_id,
            file_name=artifact.file_name,
            definitions_id=self._attribute(root, "id"),
            name=self._attribute(root, "name"),
            description=documentation,
            participants=tuple(participants),
            processes=tuple(processes),
            message_flows=tuple(message_flows),
            properties=self._parse_properties(root),
            warnings=tuple(warnings),
        )

        logger.info(
            "BPMN parsing completed. "
            "Processes: %d, Components: %d, "
            "Participants: %d, Message flows: %d, "
            "Sequence flows: %d, Warnings: %d",
            result.total_processes,
            result.total_components,
            result.total_participants,
            result.total_message_flows,
            result.total_sequence_flows,
            len(result.warnings),
        )

        return result

    # ======================================
    # BPMN Identifier Validation
    # ======================================

    def _validate_identifiers(
        self,
        root: Element,
    ) -> None:
        """Reject duplicate BPMN identifiers."""

        registered_ids = set()

        for element in root.iter():

            if self._bpmn_type(element) is None:
                continue

            element_id = self._attribute(
                element,
                "id",
            )

            if element_id is None:
                continue

            if element_id in registered_ids:
                raise BPMNParserError("Duplicate BPMN element identifiers detected.")

            registered_ids.add(element_id)

    # ======================================
    # Participant Parsing
    # ======================================

    def _parse_participant(
        self,
        element: Element,
        collaboration_id: str | None,
        registered_ids: set[str],
    ) -> IntegrationParticipant:

        participant_id = self._register_id(
            element,
            registered_ids,
        )

        technical_type = self._sap_attribute(
            element,
            "type",
        )

        process_ref = self._attribute(
            element,
            "processRef",
        )

        normalized_type = (technical_type or "").casefold()

        if normalized_type in {
            "endpointsender",
            "sender",
        }:

            participant_type = ParticipantType.SENDER

        elif normalized_type in {
            "endpointreceiver",
            "endpointrecevier",
            "receiver",
            "recevier",
        }:

            participant_type = ParticipantType.RECEIVER

        elif normalized_type == "integrationprocess" or process_ref:

            participant_type = ParticipantType.INTEGRATION_PROCESS

        else:

            participant_type = ParticipantType.UNKNOWN

        return IntegrationParticipant(
            participant_id=participant_id,
            name=self._attribute(element, "name"),
            participant_type=participant_type,
            technical_type=technical_type,
            process_ref=process_ref,
            collaboration_id=collaboration_id,
            properties=self._parse_properties(element),
        )

    # ======================================
    # Message Flow Parsing
    # ======================================

    def _parse_message_flow(
        self,
        element: Element,
        collaboration_id: str | None,
        registered_ids: set[str],
    ) -> MessageFlow:

        flow_id = self._register_id(
            element,
            registered_ids,
        )

        return MessageFlow(
            flow_id=flow_id,
            name=self._attribute(element, "name"),
            source_ref=self._required_attribute(
                element,
                "sourceRef",
            ),
            target_ref=self._required_attribute(
                element,
                "targetRef",
            ),
            collaboration_id=collaboration_id,
            properties=self._parse_properties(element),
        )

    # ======================================
    # Integration Process Parsing
    # ======================================

    def _parse_process(
        self,
        element: Element,
        registered_ids: set[str],
        warnings: list[ParserWarning],
    ) -> IntegrationProcess:

        process_id = self._register_id(
            element,
            registered_ids,
        )

        properties = self._parse_properties(element)

        components = []
        subprocesses = []

        pending_sequence_flows = []

        # Iterative traversal supports nested
        # subprocesses without recursive calls.

        stack: list[tuple[Element, str | None]] = [(element, None)]

        while stack:

            container, parent_subprocess_id = stack.pop()

            nested_containers = []

            for child in container:

                element_type = self._bpmn_type(child)

                if element_type is None:
                    continue

                if element_type == "sequenceFlow":

                    pending_sequence_flows.append((child, parent_subprocess_id))

                    continue

                if element_type in self.NON_COMPONENT_TYPES:
                    continue

                if element_type.endswith("EventDefinition"):
                    continue

                # Skip non-component metadata without IDs.

                if (
                    element_type not in self.KNOWN_COMPONENT_TYPES
                    and not self._attribute(child, "id")
                ):

                    warnings.append(
                        ParserWarning(
                            code="UNSUPPORTED_BPMN_ELEMENT",
                            message=(
                                "An unsupported BPMN element "
                                "without an identifier was skipped."
                            ),
                            element_id=process_id,
                        )
                    )

                    continue

                component = self._parse_component(
                    child,
                    element_type,
                    process_id,
                    parent_subprocess_id,
                    registered_ids,
                )

                components.append(component)

                if element_type not in self.KNOWN_COMPONENT_TYPES:

                    warnings.append(
                        ParserWarning(
                            code="UNKNOWN_BPMN_COMPONENT",
                            message=(
                                "An unfamiliar BPMN component "
                                "was retained for further analysis."
                            ),
                            element_id=component.component_id,
                        )
                    )

                if element_type in self.SUBPROCESS_TYPES:

                    subprocess = self._parse_subprocess(
                        child,
                        component,
                    )

                    subprocesses.append(subprocess)

                    nested_containers.append((child, component.component_id))

            stack.extend(reversed(nested_containers))

        # Resolve default branches independently
        # of XML element ordering.

        default_flows = {
            component.component_id: component.default_flow_id
            for component in components
            if component.default_flow_id
        }

        sequence_flows = []

        for flow_element, parent_id in pending_sequence_flows:

            sequence_flow = self._parse_sequence_flow(
                flow_element,
                process_id,
                parent_id,
                default_flows,
                registered_ids,
            )

            sequence_flows.append(sequence_flow)

        return IntegrationProcess(
            process_id=process_id,
            name=self._attribute(element, "name"),
            process_type=(
                self._sap_attribute(element, "type")
                or self._property_value(
                    properties,
                    "processType",
                )
            ),
            is_executable=self._boolean_attribute(
                element,
                "isExecutable",
            ),
            components=tuple(components),
            subprocesses=tuple(subprocesses),
            sequence_flows=tuple(sequence_flows),
            properties=properties,
        )

    # ======================================
    # Component Parsing
    # ======================================

    def _parse_component(
        self,
        element: Element,
        element_type: str,
        process_id: str,
        parent_subprocess_id: str | None,
        registered_ids: set[str],
    ) -> IntegrationComponent:

        component_id = self._register_id(
            element,
            registered_ids,
        )

        properties = self._parse_properties(element)

        activity_type = self._property_value(
            properties,
            "activityType",
        )

        component_type = self._property_value(
            properties,
            "ComponentType",
        )

        event_definitions = tuple(
            child_type
            for child in element
            if (
                (child_type := self._bpmn_type(child))
                and child_type.endswith("EventDefinition")
            )
        )

        category = self._basic_component_category(element_type)

        return IntegrationComponent(
            component_id=component_id,
            name=self._attribute(element, "name"),
            bpmn_type=element_type,
            component_type=component_type,
            activity_type=activity_type,
            category=category,
            process_id=process_id,
            parent_subprocess_id=parent_subprocess_id,
            called_element=self._attribute(
                element,
                "calledElement",
            ),
            default_flow_id=self._attribute(
                element,
                "default",
            ),
            attached_to_ref=self._attribute(
                element,
                "attachedToRef",
            ),
            event_definitions=event_definitions,
            incoming=self._reference_list(
                element,
                "incoming",
            ),
            outgoing=self._reference_list(
                element,
                "outgoing",
            ),
            properties=properties,
        )

    # ======================================
    # Basic Component Classification
    # ======================================

    def _basic_component_category(
        self,
        element_type: str,
    ) -> ComponentCategory:

        if element_type.endswith("Event"):
            return ComponentCategory.EVENT

        if element_type.endswith("Gateway"):
            return ComponentCategory.ROUTING

        if element_type in self.SUBPROCESS_TYPES:
            return ComponentCategory.SUBPROCESS

        if element_type == "scriptTask":
            return ComponentCategory.SCRIPTING

        if element_type in {
            "sendTask",
            "receiveTask",
        }:
            return ComponentCategory.COMMUNICATION

        if element_type in {
            "task",
            "serviceTask",
            "callActivity",
            "businessRuleTask",
            "manualTask",
            "userTask",
        }:
            return ComponentCategory.PROCESSING

        return ComponentCategory.UNKNOWN

    # ======================================
    # Subprocess Parsing
    # ======================================

    def _parse_subprocess(
        self,
        element: Element,
        component: IntegrationComponent,
    ) -> IntegrationSubprocess:

        triggered_by_event = self._boolean_attribute(
            element,
            "triggeredByEvent",
        )

        has_error_start_event = any(
            start_event.find(self._bpmn_tag("errorEventDefinition")) is not None
            for start_event in element.findall(self._bpmn_tag("startEvent"))
        )

        return IntegrationSubprocess(
            subprocess_id=component.component_id,
            name=component.name,
            process_id=component.process_id,
            parent_subprocess_id=(component.parent_subprocess_id),
            triggered_by_event=bool(triggered_by_event),
            is_exception_subprocess=(True if has_error_start_event else None),
            properties=component.properties,
        )

    # ======================================
    # Sequence Flow Parsing
    # ======================================

    def _parse_sequence_flow(
        self,
        element: Element,
        process_id: str,
        parent_subprocess_id: str | None,
        default_flows: dict[str, str],
        registered_ids: set[str],
    ) -> SequenceFlow:

        flow_id = self._register_id(
            element,
            registered_ids,
        )

        source_ref = self._required_attribute(
            element,
            "sourceRef",
        )

        target_ref = self._required_attribute(
            element,
            "targetRef",
        )

        condition = element.find(self._bpmn_tag("conditionExpression"))

        condition_expression = None
        condition_language = None

        if condition is not None:

            condition_expression = self._element_text(condition)

            condition_language = self._attribute(
                condition,
                "language",
            )

        properties = self._parse_properties(element)

        return SequenceFlow(
            flow_id=flow_id,
            name=self._attribute(element, "name"),
            source_ref=source_ref,
            target_ref=target_ref,
            process_id=process_id,
            parent_subprocess_id=parent_subprocess_id,
            condition_expression=condition_expression,
            condition_language=condition_language,
            is_default=(default_flows.get(source_ref) == flow_id),
            properties=properties,
        )

    # ======================================
    # SAP Extension Property Parsing
    # ======================================

    def _parse_properties(
        self,
        element: Element,
    ) -> tuple[SAPProperty, ...]:

        properties = []

        # Only inspect extensions belonging
        # directly to the current BPMN element.

        for extension in element.findall(self._bpmn_tag("extensionElements")):

            for property_element in extension:

                namespace, local_name = self._split_tag(property_element.tag)

                if namespace not in self.SAP_NAMESPACES:
                    continue

                if local_name != "property":
                    continue

                key = None
                value = None

                for child in property_element:

                    child_namespace, child_name = self._split_tag(child.tag)

                    if (
                        child_namespace is not None
                        and child_namespace not in self.SAP_NAMESPACES
                    ):
                        continue

                    if child_name == "key":

                        key = self._element_text(child)

                    elif child_name == "value":

                        value = "".join(child.itertext())

                if not key:
                    continue

                normalized_key = re.sub(
                    r"[^a-zA-Z0-9]",
                    "",
                    key,
                )

                is_sensitive = bool(self.SENSITIVE_KEY_PATTERN.search(normalized_key))

                is_externalized = bool(
                    value and self.EXTERNALIZED_PATTERN.search(value)
                )

                # Do not retain recognized sensitive
                # configuration values.

                if is_sensitive:
                    value = None

                properties.append(
                    SAPProperty(
                        key=key,
                        value=value,
                        namespace=namespace,
                        is_sensitive=is_sensitive,
                        is_externalized=is_externalized,
                    )
                )

        return tuple(properties)

    # ======================================
    # Property Lookup
    # ======================================

    @staticmethod
    def _property_value(
        properties: tuple[SAPProperty, ...],
        key: str,
    ) -> str | None:

        normalized_key = key.casefold()

        for property_item in properties:

            if (
                property_item.key.casefold() == normalized_key
                and not property_item.is_sensitive
                and property_item.value is not None
            ):

                value = property_item.value.strip()

                if value:
                    return value

        return None

    # ======================================
    # Incoming and Outgoing References
    # ======================================

    def _reference_list(
        self,
        element: Element,
        reference_type: str,
    ) -> tuple[str, ...]:

        references = []

        for reference in element.findall(self._bpmn_tag(reference_type)):

            value = self._element_text(reference)

            if value:
                references.append(value)

        return tuple(references)

    # ======================================
    # Element Identifier Registration
    # ======================================

    def _register_id(
        self,
        element: Element,
        registered_ids: set[str],
    ) -> str:

        element_id = self._required_attribute(
            element,
            "id",
        )

        if element_id in registered_ids:
            raise BPMNParserError("Duplicate integration element identifier.")

        registered_ids.add(element_id)

        return element_id

    # ======================================
    # Required XML Attribute
    # ======================================

    def _required_attribute(
        self,
        element: Element,
        name: str,
    ) -> str:

        value = self._attribute(element, name)

        if not value:
            raise BPMNParserError(f"Missing required BPMN attribute: {name}.")

        return value

    # ======================================
    # Optional XML Attribute
    # ======================================

    @staticmethod
    def _attribute(
        element: Element,
        name: str,
    ) -> str | None:

        value = element.get(name)

        if value is None:
            return None

        return value.strip() or None

    # ======================================
    # SAP Namespaced Attribute
    # ======================================

    def _sap_attribute(
        self,
        element: Element,
        name: str,
    ) -> str | None:

        for namespace in sorted(self.SAP_NAMESPACES):

            value = self._attribute(
                element,
                f"{{{namespace}}}{name}",
            )

            if value:
                return value

        return None

    # ======================================
    # Boolean XML Attribute
    # ======================================

    def _boolean_attribute(
        self,
        element: Element,
        name: str,
    ) -> bool | None:

        value = self._attribute(element, name)

        if value is None:
            return None

        normalized = value.casefold()

        if normalized in {"true", "1"}:
            return True

        if normalized in {"false", "0"}:
            return False

        return None

    # ======================================
    # XML Child Text
    # ======================================

    def _child_text(
        self,
        element: Element,
        child_name: str,
    ) -> str | None:

        child = element.find(self._bpmn_tag(child_name))

        if child is None:
            return None

        return self._element_text(child)

    # ======================================
    # XML Element Text
    # ======================================

    @staticmethod
    def _element_text(
        element: Element,
    ) -> str | None:

        value = "".join(element.itertext()).strip()

        return value or None

    # ======================================
    # BPMN Namespace Utilities
    # ======================================

    def _bpmn_tag(
        self,
        local_name: str,
    ) -> str:

        return f"{{{self.BPMN_NAMESPACE}}}{local_name}"

    def _bpmn_type(
        self,
        element: Element,
    ) -> str | None:

        namespace, local_name = self._split_tag(element.tag)

        if namespace != self.BPMN_NAMESPACE:
            return None

        return local_name

    @staticmethod
    def _split_tag(
        tag: str,
    ) -> tuple[str | None, str]:

        if not isinstance(tag, str):
            return None, ""

        if tag.startswith("{"):

            namespace, separator, local_name = tag[1:].partition("}")

            if separator:
                return namespace, local_name

        return None, tag
