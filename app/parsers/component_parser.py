"""
FlowDocs AI - SAP CPI Component Parser

Enriches parsed BPMN integration flows with
adapter identities, communication directions,
component classifications and resource references.

This module operates only on validated internal
parser models.

It does not execute scripts, access external systems,
read resource files or invoke AI providers.
"""

from __future__ import annotations

import logging
import re

from app.parsers.models import (
    AdapterDirection,
    ComponentCategory,
    IntegrationAdapter,
    IntegrationComponent,
    IntegrationProcess,
    MessageFlow,
    ParsedIntegrationFlow,
    ParserWarning,
    ParticipantType,
    SAPProperty,
)

logger = logging.getLogger(__name__)


# ==========================================
# Component Parser Exception
# ==========================================


class ComponentParserError(Exception):
    """Raised when component enrichment fails."""


# ==========================================
# SAP CPI Component Parser
# ==========================================


class ComponentParser:
    """
    Identify SAP CPI adapters and integration
    components using technical metadata.
    """

    # ======================================
    # Technical Activity Classifications
    # ======================================

    ACTIVITY_TYPES = {
        # Transformation
        "enricher": (
            "Content Modifier",
            ComponentCategory.TRANSFORMATION,
        ),
        "contentmodifier": (
            "Content Modifier",
            ComponentCategory.TRANSFORMATION,
        ),
        "contentenricher": (
            "Content Enricher",
            ComponentCategory.TRANSFORMATION,
        ),
        "filter": (
            "Filter",
            ComponentCategory.TRANSFORMATION,
        ),
        "messagefilter": (
            "Filter",
            ComponentCategory.TRANSFORMATION,
        ),
        # Scripting
        "script": (
            "Script",
            ComponentCategory.SCRIPTING,
        ),
        "groovyscript": (
            "Groovy Script",
            ComponentCategory.SCRIPTING,
        ),
        "javascript": (
            "JavaScript",
            ComponentCategory.SCRIPTING,
        ),
        # Mapping
        "messagemapping": (
            "Message Mapping",
            ComponentCategory.MAPPING,
        ),
        "xsltmapping": (
            "XSLT Mapping",
            ComponentCategory.MAPPING,
        ),
        "valuemapping": (
            "Value Mapping",
            ComponentCategory.MAPPING,
        ),
        "mapping": (
            "Mapping",
            ComponentCategory.MAPPING,
        ),
        # Conversion
        "jsonToXml".casefold(): (
            "JSON to XML Converter",
            ComponentCategory.CONVERSION,
        ),
        "xmlToJson".casefold(): (
            "XML to JSON Converter",
            ComponentCategory.CONVERSION,
        ),
        "jsontoxmlconverter": (
            "JSON to XML Converter",
            ComponentCategory.CONVERSION,
        ),
        "xmltojsonconverter": (
            "XML to JSON Converter",
            ComponentCategory.CONVERSION,
        ),
        "csvtoxmlconverter": (
            "CSV to XML Converter",
            ComponentCategory.CONVERSION,
        ),
        "xmltocsvconverter": (
            "XML to CSV Converter",
            ComponentCategory.CONVERSION,
        ),
        "csvtoxml": (
            "CSV to XML Converter",
            ComponentCategory.CONVERSION,
        ),
        "xmltocsv": (
            "XML to CSV Converter",
            ComponentCategory.CONVERSION,
        ),
        "converter": (
            "Converter",
            ComponentCategory.CONVERSION,
        ),
        # Routing
        "router": (
            "Router",
            ComponentCategory.ROUTING,
        ),
        "multicast": (
            "Multicast",
            ComponentCategory.ROUTING,
        ),
        "parallelmulticast": (
            "Parallel Multicast",
            ComponentCategory.ROUTING,
        ),
        "sequentialmulticast": (
            "Sequential Multicast",
            ComponentCategory.ROUTING,
        ),
        "recipientlist": (
            "Recipient List",
            ComponentCategory.ROUTING,
        ),
        # Communication
        "requestreply": (
            "Request Reply",
            ComponentCategory.COMMUNICATION,
        ),
        "externalcall": (
            "External Call",
            ComponentCategory.COMMUNICATION,
        ),
        "send": (
            "Send",
            ComponentCategory.COMMUNICATION,
        ),
        "receive": (
            "Receive",
            ComponentCategory.COMMUNICATION,
        ),
        "pollEnrich".casefold(): (
            "Poll Enrich",
            ComponentCategory.COMMUNICATION,
        ),
        # Processing
        "processcall": (
            "Process Call",
            ComponentCategory.PROCESSING,
        ),
        "loopingprocesscall": (
            "Looping Process Call",
            ComponentCategory.PROCESSING,
        ),
        "localintegrationprocess": (
            "Local Integration Process",
            ComponentCategory.PROCESSING,
        ),
        "splitter": (
            "Splitter",
            ComponentCategory.PROCESSING,
        ),
        "generalsplitter": (
            "General Splitter",
            ComponentCategory.PROCESSING,
        ),
        "iteratingsplitter": (
            "Iterating Splitter",
            ComponentCategory.PROCESSING,
        ),
        "gather": (
            "Gather",
            ComponentCategory.PROCESSING,
        ),
        "join": (
            "Join",
            ComponentCategory.PROCESSING,
        ),
        "aggregator": (
            "Aggregator",
            ComponentCategory.PROCESSING,
        ),
        "validator": (
            "Validator",
            ComponentCategory.PROCESSING,
        ),
        "xmlvalidator": (
            "XML Validator",
            ComponentCategory.PROCESSING,
        ),
        "idempotentprocesscall": (
            "Idempotent Process Call",
            ComponentCategory.PROCESSING,
        ),
        # Persistence
        "datastore": (
            "Data Store Operation",
            ComponentCategory.PERSISTENCE,
        ),
        "datastoreoperation": (
            "Data Store Operation",
            ComponentCategory.PERSISTENCE,
        ),
        "writedatastore": (
            "Data Store Write",
            ComponentCategory.PERSISTENCE,
        ),
        "getdatastore": (
            "Data Store Get",
            ComponentCategory.PERSISTENCE,
        ),
        "deletedatastore": (
            "Data Store Delete",
            ComponentCategory.PERSISTENCE,
        ),
        "persist": (
            "Persist",
            ComponentCategory.PERSISTENCE,
        ),
        "writevariables": (
            "Write Variables",
            ComponentCategory.PERSISTENCE,
        ),
        # Security
        "encryptor": (
            "Encryptor",
            ComponentCategory.SECURITY,
        ),
        "decryptor": (
            "Decryptor",
            ComponentCategory.SECURITY,
        ),
        "signer": (
            "Signer",
            ComponentCategory.SECURITY,
        ),
        "verifier": (
            "Signature Verifier",
            ComponentCategory.SECURITY,
        ),
        "pgpencryptor": (
            "PGP Encryptor",
            ComponentCategory.SECURITY,
        ),
        "pgpdecryptor": (
            "PGP Decryptor",
            ComponentCategory.SECURITY,
        ),
        # Exception handling
        "exceptionsubprocess": (
            "Exception Subprocess",
            ComponentCategory.EXCEPTION_HANDLING,
        ),
    }

    # ======================================
    # BPMN Component Classifications
    # ======================================

    BPMN_TYPES = {
        "startEvent": (
            "Start Event",
            ComponentCategory.EVENT,
        ),
        "endEvent": (
            "End Event",
            ComponentCategory.EVENT,
        ),
        "intermediateCatchEvent": (
            "Intermediate Catch Event",
            ComponentCategory.EVENT,
        ),
        "intermediateThrowEvent": (
            "Intermediate Throw Event",
            ComponentCategory.EVENT,
        ),
        "boundaryEvent": (
            "Boundary Event",
            ComponentCategory.EVENT,
        ),
        "exclusiveGateway": (
            "Exclusive Gateway",
            ComponentCategory.ROUTING,
        ),
        "inclusiveGateway": (
            "Inclusive Gateway",
            ComponentCategory.ROUTING,
        ),
        "parallelGateway": (
            "Parallel Gateway",
            ComponentCategory.ROUTING,
        ),
        "complexGateway": (
            "Complex Gateway",
            ComponentCategory.ROUTING,
        ),
        "eventBasedGateway": (
            "Event-Based Gateway",
            ComponentCategory.ROUTING,
        ),
        "scriptTask": (
            "Script",
            ComponentCategory.SCRIPTING,
        ),
        "sendTask": (
            "Send",
            ComponentCategory.COMMUNICATION,
        ),
        "receiveTask": (
            "Receive",
            ComponentCategory.COMMUNICATION,
        ),
        "subProcess": (
            "Subprocess",
            ComponentCategory.SUBPROCESS,
        ),
        "transaction": (
            "Transaction",
            ComponentCategory.SUBPROCESS,
        ),
        "adHocSubProcess": (
            "Ad Hoc Subprocess",
            ComponentCategory.SUBPROCESS,
        ),
    }

    # ======================================
    # Resource Reference Properties
    # ======================================

    RESOURCE_PROPERTY_KEYS = frozenset(
        {
            "script",
            "scriptfile",
            "scriptname",
            "scriptpath",
            "scriptresource",
            "scriptresourcepath",
            "mapping",
            "mappingfile",
            "mappingname",
            "mappingpath",
            "mappingresource",
            "xslt",
            "xsltfile",
            "xsltpath",
            "xsltresource",
            "schema",
            "schemafile",
            "schemapath",
            "xsd",
            "xsdfile",
            "wsdl",
            "wsdlfile",
            "resource",
            "resourcepath",
            "resourcefile",
            "edmx",
            "edmxfile",
        }
    )

    RESOURCE_SUFFIXES = (
        ".groovy",
        ".js",
        ".mmap",
        ".xslt",
        ".xsl",
        ".xsd",
        ".wsdl",
        ".edmx",
        ".xml",
        ".json",
        ".properties",
        ".prop",
        ".propdef",
    )

    # ======================================
    # Main Component Enrichment
    # ======================================

    def parse(
        self,
        flow: ParsedIntegrationFlow,
    ) -> ParsedIntegrationFlow:
        """
        Enrich an existing parsed integration flow.

        The input model remains unchanged.
        """

        if not isinstance(flow, ParsedIntegrationFlow):

            raise ComponentParserError("A parsed integration flow is required.")

        warnings = list(flow.warnings)

        participants = {
            participant.participant_id: participant for participant in flow.participants
        }

        adapters = []

        message_flows = []

        processes = []

        # Identify communication adapters.

        for message_flow in flow.message_flows:

            adapter = self._parse_adapter(
                message_flow,
                participants,
                warnings,
            )

            if adapter is None:

                message_flows.append(
                    message_flow.model_copy(update={"adapter_id": None})
                )

                continue

            adapters.append(adapter)

            message_flows.append(
                message_flow.model_copy(
                    update={
                        "adapter_id": adapter.adapter_id,
                    }
                )
            )

        # Classify integration components.

        for process in flow.processes:

            enriched_process = self._parse_process(
                process,
                warnings,
            )

            processes.append(enriched_process)

        # Remove repeated identical warnings.

        unique_warnings = tuple(dict.fromkeys(warnings))

        result = flow.model_copy(
            update={
                "adapters": tuple(adapters),
                "message_flows": tuple(message_flows),
                "processes": tuple(processes),
                "warnings": unique_warnings,
            }
        )

        logger.info(
            "Component parsing completed. "
            "Adapters: %d, Components: %d, "
            "Warnings: %d.",
            result.total_adapters,
            result.total_components,
            len(result.warnings),
        )

        return result

    # ======================================
    # Adapter Parsing
    # ======================================

    def _parse_adapter(
        self,
        message_flow: MessageFlow,
        participants: dict,
        warnings: list[ParserWarning],
    ) -> IntegrationAdapter | None:

        properties = message_flow.properties

        adapter_type = self._property_value(
            properties,
            "ComponentType",
            "adapterType",
            "adapterName",
        )

        transport_protocol = self._property_value(
            properties,
            "TransportProtocol",
        )

        message_protocol = self._property_value(
            properties,
            "MessageProtocol",
        )

        component_version = self._property_value(
            properties,
            "componentVersion",
            "adapterVersion",
        )

        authentication_type = self._property_value(
            properties,
            "senderAuthType",
            "receiverAuthType",
            "authenticationType",
            "authType",
            "authenticationMethod",
        )

        configured_direction = self._property_value(
            properties,
            "direction",
            "adapterDirection",
        )

        # Do not invent an adapter when the
        # message flow has no adapter evidence.

        if not any(
            (
                adapter_type,
                transport_protocol,
                message_protocol,
            )
        ):

            warnings.append(
                ParserWarning(
                    code="ADAPTER_METADATA_UNAVAILABLE",
                    message=(
                        "A message flow has no recognized "
                        "adapter identification metadata."
                    ),
                    element_id=message_flow.flow_id,
                )
            )

            return None

        direction = self._resolve_adapter_direction(
            message_flow,
            participants,
            configured_direction,
            warnings,
        )

        if not adapter_type:

            warnings.append(
                ParserWarning(
                    code="ADAPTER_TYPE_UNAVAILABLE",
                    message=(
                        "An adapter was detected without "
                        "an explicit technical adapter type."
                    ),
                    element_id=message_flow.flow_id,
                )
            )

        if direction == AdapterDirection.UNKNOWN:

            warnings.append(
                ParserWarning(
                    code="UNKNOWN_ADAPTER_DIRECTION",
                    message=(
                        "The communication direction of "
                        "an adapter could not be established."
                    ),
                    element_id=message_flow.flow_id,
                )
            )

        return IntegrationAdapter(
            adapter_id=f"adapter:{message_flow.flow_id}",
            name=message_flow.name,
            adapter_type=adapter_type,
            direction=direction,
            message_flow_id=message_flow.flow_id,
            source_ref=message_flow.source_ref,
            target_ref=message_flow.target_ref,
            transport_protocol=transport_protocol,
            message_protocol=message_protocol,
            component_version=component_version,
            authentication_type=authentication_type,
            properties=properties,
        )

    # ======================================
    # Adapter Direction Identification
    # ======================================

    def _resolve_adapter_direction(
        self,
        message_flow: MessageFlow,
        participants: dict,
        configured_direction: str | None,
        warnings: list[ParserWarning],
    ) -> AdapterDirection:

        normalized_direction = self._normalize(configured_direction)

        metadata_direction = AdapterDirection.UNKNOWN

        if normalized_direction in {
            "sender",
            "inbound",
            "incoming",
        }:

            metadata_direction = AdapterDirection.SENDER

        elif normalized_direction in {
            "receiver",
            "recevier",
            "outbound",
            "outgoing",
        }:

            metadata_direction = AdapterDirection.RECEIVER

        source = participants.get(message_flow.source_ref)

        target = participants.get(message_flow.target_ref)

        source_is_sender = (
            source is not None and source.participant_type == ParticipantType.SENDER
        )

        target_is_receiver = (
            target is not None and target.participant_type == ParticipantType.RECEIVER
        )

        relationship_direction = AdapterDirection.UNKNOWN

        if source_is_sender and not target_is_receiver:

            relationship_direction = AdapterDirection.SENDER

        elif target_is_receiver and not source_is_sender:

            relationship_direction = AdapterDirection.RECEIVER

        if (
            metadata_direction != AdapterDirection.UNKNOWN
            and relationship_direction != AdapterDirection.UNKNOWN
            and metadata_direction != relationship_direction
        ):

            warnings.append(
                ParserWarning(
                    code="CONFLICTING_ADAPTER_DIRECTION",
                    message=(
                        "Adapter configuration conflicts "
                        "with the participant relationship."
                    ),
                    element_id=message_flow.flow_id,
                )
            )

            return AdapterDirection.UNKNOWN

        if metadata_direction != AdapterDirection.UNKNOWN:

            return metadata_direction

        return relationship_direction

    # ======================================
    # Process Enrichment
    # ======================================

    def _parse_process(
        self,
        process: IntegrationProcess,
        warnings: list[ParserWarning],
    ) -> IntegrationProcess:

        exception_subprocess_ids = {
            subprocess.subprocess_id
            for subprocess in process.subprocesses
            if subprocess.is_exception_subprocess is True
        }

        components = []

        for component in process.components:

            enriched_component = self._parse_component(
                component,
                exception_subprocess_ids,
                warnings,
            )

            components.append(enriched_component)

        return process.model_copy(
            update={
                "components": tuple(components),
            }
        )

    # ======================================
    # Individual Component Enrichment
    # ======================================

    def _parse_component(
        self,
        component: IntegrationComponent,
        exception_subprocess_ids: set[str],
        warnings: list[ParserWarning],
    ) -> IntegrationComponent:

        properties = component.properties

        activity_type = component.activity_type or self._property_value(
            properties,
            "activityType",
        )

        technical_component_type = self._property_value(
            properties,
            "ComponentType",
            "componentType",
        )

        if not technical_component_type:

            technical_component_type = component.component_type

        resource_references = self._extract_resource_references(properties)

        component_type, category = self._classify_component(
            component,
            activity_type,
            technical_component_type,
            exception_subprocess_ids,
            resource_references,
        )

        if category == ComponentCategory.UNKNOWN:

            warnings.append(
                ParserWarning(
                    code="UNCLASSIFIED_SAP_COMPONENT",
                    message=(
                        "An integration component could "
                        "not be classified reliably. "
                        "Its technical metadata was retained."
                    ),
                    element_id=component.component_id,
                )
            )

        elif (
            activity_type
            and self._normalize(activity_type) not in self.ACTIVITY_TYPES
            and component.bpmn_type
            in {
                "callActivity",
                "serviceTask",
                "task",
            }
        ):

            warnings.append(
                ParserWarning(
                    code="UNRECOGNIZED_ACTIVITY_TYPE",
                    message=(
                        "An unfamiliar SAP activity type "
                        "was retained for further analysis."
                    ),
                    element_id=component.component_id,
                )
            )

        return component.model_copy(
            update={
                "component_type": component_type,
                "activity_type": activity_type,
                "category": category,
                "resource_references": (resource_references),
            }
        )

    # ======================================
    # Technical Component Classification
    # ======================================

    def _classify_component(
        self,
        component: IntegrationComponent,
        activity_type: str | None,
        technical_component_type: str | None,
        exception_subprocess_ids: set[str],
        resource_references: tuple[str, ...],
    ) -> tuple[str, ComponentCategory]:

        # Exception handling takes priority
        # when detected from BPMN relationships.

        if component.component_id in exception_subprocess_ids:

            return (
                "Exception Subprocess",
                ComponentCategory.EXCEPTION_HANDLING,
            )

        # Preserve explicit BPMN event semantics.

        if component.bpmn_type.endswith("Event"):

            return self._classify_event(component)

        normalized_activity = self._normalize(activity_type)

        normalized_component = self._normalize(technical_component_type)

        # Identify script language from explicit
        # technical evidence.

        if (
            normalized_activity
            in {
                "script",
                "groovyscript",
                "javascript",
            }
            or normalized_component
            in {
                "script",
                "groovyscript",
                "javascript",
            }
            or component.bpmn_type == "scriptTask"
        ):

            return self._classify_script(
                component,
                activity_type,
                technical_component_type,
                resource_references,
            )

        # Prefer specific technical component
        # identities over generic activity classes.

        if normalized_activity in {
            "converter",
            "mapping",
            "splitter",
            "externalcall",
        }:

            specialized = self.ACTIVITY_TYPES.get(normalized_component)

            generic = self.ACTIVITY_TYPES.get(normalized_activity)

            if (
                specialized is not None
                and generic is not None
                and specialized[1] == generic[1]
            ):

                return specialized

        # SAP activity type identification.

        classification = self.ACTIVITY_TYPES.get(normalized_activity)

        if classification is not None:

            return classification

        # SAP technical component identification.

        classification = self.ACTIVITY_TYPES.get(normalized_component)

        if classification is not None:

            return classification

        # Standard BPMN fallback.

        classification = self.BPMN_TYPES.get(component.bpmn_type)

        if classification is not None:

            return classification

        # Preserve explicit process call evidence.

        if (
            component.bpmn_type == "callActivity"
            and component.called_element
            and not activity_type
            and not technical_component_type
        ):

            return (
                "Call Activity",
                ComponentCategory.PROCESSING,
            )

        # Preserve unknown SAP components without
        # attempting display-name-based guesses.

        return (
            technical_component_type or activity_type or component.bpmn_type,
            ComponentCategory.UNKNOWN,
        )

    # ======================================
    # Event Classification
    # ======================================

    def _classify_event(
        self,
        component: IntegrationComponent,
    ) -> tuple[str, ComponentCategory]:

        event_types = {
            "messageEventDefinition": "Message",
            "timerEventDefinition": "Timer",
            "errorEventDefinition": "Error",
            "signalEventDefinition": "Signal",
            "escalationEventDefinition": "Escalation",
            "terminateEventDefinition": "Terminate",
            "conditionalEventDefinition": "Conditional",
            "cancelEventDefinition": "Cancel",
            "compensateEventDefinition": "Compensation",
            "linkEventDefinition": "Link",
        }

        base_name, category = self.BPMN_TYPES.get(
            component.bpmn_type,
            (
                component.bpmn_type,
                ComponentCategory.EVENT,
            ),
        )

        definitions = component.event_definitions

        if len(definitions) != 1:

            return base_name, category

        event_name = event_types.get(definitions[0])

        if not event_name:

            return base_name, category

        if definitions[0] == "errorEventDefinition":

            category = ComponentCategory.EXCEPTION_HANDLING

        return (
            f"{event_name} {base_name}",
            category,
        )

    # ======================================
    # Script Classification
    # ======================================

    def _classify_script(
        self,
        component: IntegrationComponent,
        activity_type: str | None,
        technical_component_type: str | None,
        resource_references: tuple[str, ...],
    ) -> tuple[str, ComponentCategory]:

        language = self._property_value(
            component.properties,
            "scriptLanguage",
            "scriptType",
            "language",
        )

        evidence = {
            self._normalize(language),
            self._normalize(activity_type),
            self._normalize(technical_component_type),
        }

        groovy_evidence = bool(
            evidence.intersection(
                {
                    "groovy",
                    "groovyscript",
                }
            )
        )

        javascript_evidence = bool(
            evidence.intersection(
                {
                    "javascript",
                    "js",
                }
            )
        )

        for reference in resource_references:

            normalized_reference = reference.casefold()

            if normalized_reference.endswith(".groovy"):

                groovy_evidence = True

            elif normalized_reference.endswith(".js"):

                javascript_evidence = True

        if groovy_evidence and not javascript_evidence:

            return (
                "Groovy Script",
                ComponentCategory.SCRIPTING,
            )

        if javascript_evidence and not groovy_evidence:

            return (
                "JavaScript",
                ComponentCategory.SCRIPTING,
            )

        return (
            "Script",
            ComponentCategory.SCRIPTING,
        )

    # ======================================
    # Resource Reference Extraction
    # ======================================

    def _extract_resource_references(
        self,
        properties: tuple[SAPProperty, ...],
    ) -> tuple[str, ...]:
        """
        Extract potential resource references.

        No filesystem access is performed here.
        Actual resource matching occurs separately.
        """

        references = []

        seen = set()

        for property_item in properties:

            if (
                property_item.is_sensitive
                or property_item.is_externalized
                or property_item.value is None
            ):

                continue

            normalized_key = self._normalize(property_item.key)

            if normalized_key not in self.RESOURCE_PROPERTY_KEYS:

                continue

            candidate = property_item.value.strip()

            if not candidate or len(candidate) > 512:

                continue

            if not candidate.casefold().endswith(self.RESOURCE_SUFFIXES):

                continue

            # Reject unsafe or non-file expressions.

            if any(
                character in candidate
                for character in (
                    "\x00",
                    "\r",
                    "\n",
                    "<",
                    ">",
                    "{",
                    "}",
                    "?",
                    "#",
                    ":",
                )
            ):

                continue

            if any(ord(character) < 32 for character in candidate):

                continue

            candidate = candidate.replace(
                "\\",
                "/",
            )

            if candidate.startswith("/"):

                continue

            path_parts = candidate.split("/")

            if any(part in {"", ".", ".."} for part in path_parts):

                continue

            if candidate in seen:

                continue

            seen.add(candidate)

            references.append(candidate)

        return tuple(references)

    # ======================================
    # SAP Property Lookup
    # ======================================

    def _property_value(
        self,
        properties: tuple[SAPProperty, ...],
        *keys: str,
    ) -> str | None:
        """
        Retrieve available non-sensitive
        technical metadata.
        """

        for key in keys:

            normalized_key = self._normalize(key)

            for property_item in properties:

                if (
                    property_item.is_sensitive
                    or property_item.is_externalized
                    or property_item.value is None
                ):

                    continue

                if self._normalize(property_item.key) != normalized_key:

                    continue

                value = property_item.value.strip()

                if not value or len(value) > 256:

                    continue

                if any(ord(character) < 32 for character in value):

                    continue

                return value

        return None

    # ======================================
    # Technical Identifier Normalization
    # ======================================

    @staticmethod
    def _normalize(
        value: str | None,
    ) -> str:

        if not value:

            return ""

        return re.sub(
            r"[^a-z0-9]",
            "",
            value.casefold(),
        )
