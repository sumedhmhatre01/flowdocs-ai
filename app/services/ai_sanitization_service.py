"""
FlowDocs AI - AI Data Sanitization Service

Prepares privacy-conscious, structured SAP CPI
integration information for external AI processing.

Raw configuration values, user-defined names,
original identifiers and resource contents are
not included in the AI payload.
"""

from dataclasses import dataclass, field
import json
from typing import Any

from app.parsers.models import ParsedIntegrationFlow

# ==========================================
# AI Sanitization Exception
# ==========================================


class AISanitizationError(Exception):
    """Raised when safe AI input cannot be prepared."""


# ==========================================
# Sanitized AI Input
# ==========================================


@dataclass(frozen=True, slots=True)
class SanitizedAIInput:
    """Sanitized AI payload and private identifier mapping."""

    payload_json: str

    flow_count: int

    size_bytes: int

    private_alias_mapping: dict[str, dict[str, str]] = field(
        repr=False,
        compare=False,
    )

    def to_payload(self) -> dict[str, Any]:
        """Return only the sanitized external AI payload."""

        return json.loads(self.payload_json)


# ==========================================
# Private Identifier Mapping
# ==========================================


class _IdentifierMapper:
    """Replace original identifiers with generated aliases."""

    def __init__(self, flow_alias: str) -> None:

        self.flow_alias = flow_alias

        self._aliases: dict[tuple[str, str], str] = {}

        self._counters: dict[str, int] = {}

        self.private_mapping: dict[str, str] = {}

    def get_alias(
        self,
        original_id: str | None,
        kind: str = "element",
    ) -> str | None:

        if not original_id:

            return None

        key = (kind, original_id)

        if key not in self._aliases:

            number = self._counters.get(kind, 0) + 1

            self._counters[kind] = number

            alias = f"{self.flow_alias}-{kind}-{number:04d}"

            self._aliases[key] = alias

            self.private_mapping[alias] = original_id

        return self._aliases[key]


# ==========================================
# AI Data Sanitization Service
# ==========================================


class AISanitizationService:
    """Build restricted AI input from internal parser models."""

    SCHEMA_VERSION = "1.0"

    DEFAULT_MAX_PAYLOAD_BYTES = 96 * 1024

    UNKNOWN_VALUE = "unknown"

    # ======================================
    # Approved Adapter Types
    # ======================================

    ALLOWED_ADAPTER_TYPES = frozenset(
        {
            "http",
            "https",
            "soap",
            "odata",
            "odata_v2",
            "odata_v4",
            "sftp",
            "ftp",
            "ftps",
            "idoc",
            "jdbc",
            "mail",
            "smtp",
            "imap",
            "pop3",
            "amqp",
            "jms",
            "as2",
            "as4",
            "process_direct",
            "successfactors",
            "ariba",
            "rfc",
            "kafka",
            "xi",
            "rest",
            "websocket",
            "timer",
            "ldap",
            "mqtt",
        }
    )

    # ======================================
    # Approved Protocols
    # ======================================

    ALLOWED_PROTOCOLS = frozenset(
        {
            "http",
            "https",
            "soap",
            "soap_1_1",
            "soap_1_2",
            "rest",
            "odata",
            "odata_v2",
            "odata_v4",
            "sftp",
            "ftp",
            "ftps",
            "tcp",
            "tls",
            "smtp",
            "smtps",
            "imap",
            "imaps",
            "pop3",
            "amqp",
            "amqps",
            "jms",
            "jdbc",
            "rfc",
            "idoc",
            "as2",
            "as4",
            "xml",
            "json",
            "edifact",
            "x12",
            "process_direct",
        }
    )

    # ======================================
    # Approved Authentication Types
    # ======================================

    ALLOWED_AUTHENTICATION_TYPES = frozenset(
        {
            "none",
            "no_authentication",
            "basic",
            "basic_authentication",
            "oauth2",
            "oauth2_client_credentials",
            "oauth2_saml_bearer_assertion",
            "client_certificate",
            "certificate",
            "mutual_tls",
            "principal_propagation",
            "saml",
            "saml_bearer",
            "api_key",
            "user_role",
            "username_password",
            "public_key",
            "ssh_public_key",
        }
    )

    # ======================================
    # Approved BPMN Types
    # ======================================

    ALLOWED_BPMN_TYPES = frozenset(
        {
            "start_event",
            "end_event",
            "intermediate_catch_event",
            "intermediate_throw_event",
            "boundary_event",
            "task",
            "service_task",
            "script_task",
            "send_task",
            "receive_task",
            "user_task",
            "manual_task",
            "business_rule_task",
            "exclusive_gateway",
            "parallel_gateway",
            "inclusive_gateway",
            "event_based_gateway",
            "complex_gateway",
            "subprocess",
            "call_activity",
            "transaction",
            "participant",
            "process",
            "collaboration",
            "data_object",
            "data_store",
            "data_store_reference",
        }
    )

    # ======================================
    # Approved Component Types
    # ======================================

    ALLOWED_COMPONENT_TYPES = frozenset(
        {
            "content_modifier",
            "enricher",
            "content_enricher",
            "router",
            "multicast",
            "parallel_multicast",
            "sequential_multicast",
            "splitter",
            "general_splitter",
            "iterating_splitter",
            "gather",
            "join",
            "aggregator",
            "message_mapping",
            "operation_mapping",
            "xslt_mapping",
            "value_mapping",
            "groovy",
            "groovy_script",
            "javascript",
            "javascript_script",
            "script",
            "request_reply",
            "send",
            "process_call",
            "local_process_call",
            "looping_process_call",
            "exception_subprocess",
            "json_to_xml_converter",
            "xml_to_json_converter",
            "csv_to_xml_converter",
            "xml_to_csv_converter",
            "edi_to_xml_converter",
            "xml_to_edi_converter",
            "filter",
            "validator",
            "xml_validator",
            "data_store_operations",
            "data_store_write",
            "data_store_get",
            "data_store_select",
            "data_store_delete",
            "write_variables",
            "message_digest",
            "encryptor",
            "decryptor",
            "signer",
            "signature_verifier",
            "compressor",
            "decompressor",
            "persist",
            "timer",
            "start_event",
            "end_event",
            "error_end_event",
        }
    )

    # ======================================
    # Approved Graph Edge Types
    # ======================================

    ALLOWED_EDGE_TYPES = frozenset(
        {
            "sequence_flow",
            "sequence",
            "message_flow",
            "message",
            "association",
            "containment",
            "boundary_event",
            "process_call",
            "call",
        }
    )

    # ======================================
    # Approved Event Definitions
    # ======================================

    ALLOWED_EVENT_TYPES = frozenset(
        {
            "message_event_definition",
            "timer_event_definition",
            "error_event_definition",
            "escalation_event_definition",
            "signal_event_definition",
            "conditional_event_definition",
            "terminate_event_definition",
            "cancel_event_definition",
            "compensate_event_definition",
            "link_event_definition",
        }
    )

    # ======================================
    # Approved Parameter Data Types
    # ======================================

    ALLOWED_PARAMETER_TYPES = frozenset(
        {
            "string",
            "boolean",
            "integer",
            "int",
            "long",
            "double",
            "float",
            "decimal",
            "date",
            "datetime",
            "time",
            "number",
        }
    )

    # ======================================
    # Constructor
    # ======================================

    def __init__(
        self,
        max_payload_bytes: int = DEFAULT_MAX_PAYLOAD_BYTES,
    ) -> None:

        if (
            isinstance(max_payload_bytes, bool)
            or not isinstance(max_payload_bytes, int)
            or max_payload_bytes <= 0
        ):

            raise ValueError("Maximum AI payload size must be a positive integer.")

        self.max_payload_bytes = max_payload_bytes

    # ======================================
    # Build Sanitized AI Input
    # ======================================

    def prepare(
        self,
        flows: tuple[ParsedIntegrationFlow, ...],
        *,
        start_index: int = 1,
    ) -> SanitizedAIInput:

        if (
            isinstance(start_index, bool)
            or not isinstance(start_index, int)
            or not 1 <= start_index <= 9999
        ):
            raise AISanitizationError(
                "Invalid integration flow starting index."
            )

        if not isinstance(flows, tuple) or not flows:

            raise AISanitizationError(
                "A valid integration flow collection is required."
            )

        sanitized_flows = []

        private_mapping = {}

        seen_ids = set()

        for index, flow in enumerate(flows, start=start_index):

            if index > 9999:
                raise AISanitizationError(
                    "Integration flow identifier limit exceeded."
                )

            if not isinstance(flow, ParsedIntegrationFlow):

                raise AISanitizationError("Invalid integration flow model.")

            if flow.flow_id in seen_ids:

                raise AISanitizationError("Duplicate integration flow identifier.")

            seen_ids.add(flow.flow_id)

            flow_alias = f"flow-{index:04d}"

            mapper = _IdentifierMapper(flow_alias)

            sanitized_flows.append(
                self._sanitize_flow(
                    flow,
                    flow_alias,
                    mapper,
                )
            )

            private_mapping[flow_alias] = {
                "original_flow_id": flow.flow_id,
                **mapper.private_mapping,
            }

        payload = {
            "schema_version": self.SCHEMA_VERSION,
            "analysis_type": "sanitized_static_integration_analysis",
            "integration_flow_count": len(sanitized_flows),
            "integration_flows": sanitized_flows,
        }

        payload_json = json.dumps(
            payload,
            ensure_ascii=True,
            allow_nan=False,
            separators=(",", ":"),
        )

        size_bytes = len(payload_json.encode("utf-8"))

        if size_bytes > self.max_payload_bytes:

            raise AISanitizationError(
                "Sanitized integration analysis exceeds " "the permitted AI input size."
            )

        return SanitizedAIInput(
            payload_json=payload_json,
            flow_count=len(sanitized_flows),
            size_bytes=size_bytes,
            private_alias_mapping=private_mapping,
        )

    # ======================================
    # Prepare Integration Flow Batches
    # ======================================

    def prepare_batches(
        self,
        flows: tuple[ParsedIntegrationFlow, ...],
        *,
        max_batches: int,
    ) -> tuple[SanitizedAIInput, ...]:
        """
        Prepare each integration flow separately.

        Preserve globally unique aliases across batches.
        Validate the full collection before preparing any batch.
        """

        if not isinstance(flows, tuple) or not flows:
            raise AISanitizationError(
                "A valid integration flow collection is required."
            )

        if (
            isinstance(max_batches, bool)
            or not isinstance(max_batches, int)
            or not 1 <= max_batches <= 500
        ):
            raise AISanitizationError(
                "Invalid maximum AI batch count."
            )

        if len(flows) > max_batches:
            raise AISanitizationError(
                "Integration flow count exceeds "
                "the permitted AI batch limit."
            )

        seen_ids = set()

        for flow in flows:
            if not isinstance(flow, ParsedIntegrationFlow):
                raise AISanitizationError("Invalid integration flow model.")

            if flow.flow_id in seen_ids:
                raise AISanitizationError(
                    "Duplicate integration flow identifier."
                )

            seen_ids.add(flow.flow_id)

        batches: list[SanitizedAIInput] = []

        for index, flow in enumerate(flows, start=1):
            sanitized_input = self.prepare(
                (flow,),
                start_index=index,
            )

            batches.append(sanitized_input)

        return tuple(batches)

    # ======================================
    # Approved Value Classification
    # ======================================

    @staticmethod
    def _normalize(value: str) -> str:
        """Normalize a value for allowlist comparison only."""

        return "".join(
            character
            for character in value.casefold()
            if character.isascii() and character.isalnum()
        )

    def _approved_value(
        self,
        value: str | None,
        allowed_values: frozenset[str],
    ) -> str | None:
        """
        Return an approved canonical value.

        Never return the original input string.
        """

        if not value:

            return None

        normalized = self._normalize(value)

        for approved_value in sorted(allowed_values):

            if normalized == self._normalize(approved_value):

                return approved_value

        return self.UNKNOWN_VALUE

    # ======================================
    # Sanitize Individual Integration Flow
    # ======================================

    def _sanitize_flow(
        self,
        flow: ParsedIntegrationFlow,
        flow_alias: str,
        mapper: _IdentifierMapper,
    ) -> dict[str, Any]:

        return {
            "flow_id": flow_alias,
            "statistics": {
                "participants": flow.total_participants,
                "adapters": flow.total_adapters,
                "processes": flow.total_processes,
                "subprocesses": flow.total_subprocesses,
                "components": flow.total_components,
                "sequence_flows": flow.total_sequence_flows,
                "message_flows": flow.total_message_flows,
                "resources": len(flow.resources),
                "parameters": len(flow.parameters),
            },
            "participants": [
                {
                    "participant_id": mapper.get_alias(participant.participant_id),
                    "participant_type": (participant.participant_type.value),
                    "process_ref": mapper.get_alias(participant.process_ref),
                }
                for participant in flow.participants
            ],
            "adapters": [
                self._sanitize_adapter(adapter, mapper) for adapter in flow.adapters
            ],
            "processes": [
                self._sanitize_process(process, mapper) for process in flow.processes
            ],
            "message_flows": [
                {
                    "flow_id": mapper.get_alias(message_flow.flow_id),
                    "source_ref": mapper.get_alias(message_flow.source_ref),
                    "target_ref": mapper.get_alias(message_flow.target_ref),
                    "adapter_id": mapper.get_alias(
                        message_flow.adapter_id,
                        "adapter",
                    ),
                }
                for message_flow in flow.message_flows
            ],
            "resources": [
                {
                    "resource_id": mapper.get_alias(
                        resource.resource_id,
                        "resource",
                    ),
                    "resource_type": resource.resource_type.value,
                    "size_bytes": resource.size_bytes,
                    "is_binary": resource.is_binary,
                    "reference_count": len(resource.referenced_by),
                }
                for resource in flow.resources
            ],
            "parameters": [
                {
                    "parameter_id": mapper.get_alias(
                        parameter.name,
                        "parameter",
                    ),
                    "data_type": self._approved_value(
                        parameter.data_type,
                        self.ALLOWED_PARAMETER_TYPES,
                    ),
                    "has_configured_value": (parameter.has_configured_value),
                    "has_default_value": (parameter.has_default_value),
                    "is_sensitive": parameter.is_sensitive,
                    "reference_count": len(parameter.referenced_by),
                }
                for parameter in flow.parameters
            ],
            "execution_graph": self._sanitize_graph(
                flow.execution_graph,
                mapper,
            ),
            "warnings": [
                {
                    "severity": warning.severity.value,
                    "element_id": mapper.get_alias(warning.element_id),
                }
                for warning in flow.warnings
            ],
        }

    # ======================================
    # Sanitize Adapter Metadata
    # ======================================

    def _sanitize_adapter(
        self,
        adapter: Any,
        mapper: _IdentifierMapper,
    ) -> dict[str, Any]:

        return {
            "adapter_id": mapper.get_alias(
                adapter.adapter_id,
                "adapter",
            ),
            "adapter_type": self._approved_value(
                adapter.adapter_type,
                self.ALLOWED_ADAPTER_TYPES,
            ),
            "direction": adapter.direction.value,
            "message_flow_id": mapper.get_alias(adapter.message_flow_id),
            "source_ref": mapper.get_alias(adapter.source_ref),
            "target_ref": mapper.get_alias(adapter.target_ref),
            "transport_protocol": self._approved_value(
                adapter.transport_protocol,
                self.ALLOWED_PROTOCOLS,
            ),
            "message_protocol": self._approved_value(
                adapter.message_protocol,
                self.ALLOWED_PROTOCOLS,
            ),
            "authentication_type": self._approved_value(
                adapter.authentication_type,
                self.ALLOWED_AUTHENTICATION_TYPES,
            ),
        }

    # ======================================
    # Sanitize Integration Process
    # ======================================

    def _sanitize_process(
        self,
        process: Any,
        mapper: _IdentifierMapper,
    ) -> dict[str, Any]:

        return {
            "process_id": mapper.get_alias(process.process_id),
            "is_executable": process.is_executable,
            "components": [
                self._sanitize_component(
                    component,
                    mapper,
                )
                for component in process.components
            ],
            "subprocesses": [
                {
                    "subprocess_id": mapper.get_alias(subprocess.subprocess_id),
                    "process_id": mapper.get_alias(subprocess.process_id),
                    "parent_subprocess_id": mapper.get_alias(
                        subprocess.parent_subprocess_id
                    ),
                    "triggered_by_event": (subprocess.triggered_by_event),
                    "is_exception_subprocess": (subprocess.is_exception_subprocess),
                }
                for subprocess in process.subprocesses
            ],
            "sequence_flows": [
                {
                    "flow_id": mapper.get_alias(sequence_flow.flow_id),
                    "source_ref": mapper.get_alias(sequence_flow.source_ref),
                    "target_ref": mapper.get_alias(sequence_flow.target_ref),
                    "process_id": mapper.get_alias(sequence_flow.process_id),
                    "parent_subprocess_id": mapper.get_alias(
                        sequence_flow.parent_subprocess_id
                    ),
                    "is_conditional": bool(
                        sequence_flow.condition_expression
                        and sequence_flow.condition_expression.strip()
                    ),
                    "is_default": sequence_flow.is_default,
                }
                for sequence_flow in process.sequence_flows
            ],
        }

    # ======================================
    # Sanitize Integration Component
    # ======================================

    def _sanitize_component(
        self,
        component: Any,
        mapper: _IdentifierMapper,
    ) -> dict[str, Any]:

        return {
            "component_id": mapper.get_alias(component.component_id),
            "bpmn_type": self._approved_value(
                component.bpmn_type,
                self.ALLOWED_BPMN_TYPES,
            ),
            "component_type": self._approved_value(
                component.component_type,
                self.ALLOWED_COMPONENT_TYPES,
            ),
            "activity_type": self._approved_value(
                component.activity_type,
                self.ALLOWED_COMPONENT_TYPES,
            ),
            "category": component.category.value,
            "process_id": mapper.get_alias(component.process_id),
            "parent_subprocess_id": mapper.get_alias(component.parent_subprocess_id),
            "default_flow_id": mapper.get_alias(component.default_flow_id),
            "attached_to_ref": mapper.get_alias(component.attached_to_ref),
            "event_definitions": [
                self._approved_value(
                    event_definition,
                    self.ALLOWED_EVENT_TYPES,
                )
                for event_definition in component.event_definitions
            ],
            "incoming": [
                mapper.get_alias(reference) for reference in component.incoming
            ],
            "outgoing": [
                mapper.get_alias(reference) for reference in component.outgoing
            ],
            "resource_reference_count": len(component.resource_references),
            "has_called_element": bool(component.called_element),
        }

    # ======================================
    # Sanitize Execution Graph
    # ======================================

    def _sanitize_graph(
        self,
        graph: Any,
        mapper: _IdentifierMapper,
    ) -> dict[str, Any] | None:

        if graph is None:

            return None

        return {
            "node_count": graph.node_count,
            "edge_count": graph.edge_count,
            "nodes": [
                {
                    "node_id": mapper.get_alias(node.node_id),
                    "node_type": self._approved_value(
                        node.node_type,
                        self.ALLOWED_BPMN_TYPES,
                    ),
                    "process_id": mapper.get_alias(node.process_id),
                    "parent_subprocess_id": mapper.get_alias(node.parent_subprocess_id),
                }
                for node in graph.nodes
            ],
            "edges": [
                {
                    "edge_id": mapper.get_alias(
                        edge.edge_id,
                        "edge",
                    ),
                    "source_ref": mapper.get_alias(edge.source_ref),
                    "target_ref": mapper.get_alias(edge.target_ref),
                    "edge_type": self._approved_value(
                        edge.edge_type,
                        self.ALLOWED_EDGE_TYPES,
                    ),
                    "is_conditional": edge.is_conditional,
                    "is_default": edge.is_default,
                }
                for edge in graph.edges
            ],
            "start_node_ids": [
                mapper.get_alias(node_id) for node_id in graph.start_node_ids
            ],
            "end_node_ids": [
                mapper.get_alias(node_id) for node_id in graph.end_node_ids
            ],
            "disconnected_node_count": len(graph.disconnected_node_ids),
            "unresolved_reference_count": len(graph.unresolved_references),
            "has_cycles": graph.has_cycles,
            "has_branches": graph.has_branches,
        }
