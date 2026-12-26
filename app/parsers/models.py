"""
FlowDocs AI - Integration Parsing Models

Structured internal data models for SAP CPI
integration flow analysis.

These models are intended for internal processing.
They must not be directly exposed through public APIs
or submitted to AI providers without sanitization.
"""

from __future__ import annotations

from enum import Enum

from pydantic import BaseModel, ConfigDict, Field

# ==========================================
# Base Model
# ==========================================


class ParserModel(BaseModel):
    """Base model for structured parser results."""

    model_config = ConfigDict(
        frozen=True,
        extra="forbid",
        strict=True,
        hide_input_in_errors=True,
    )


# ==========================================
# Participant Types
# ==========================================


class ParticipantType(str, Enum):

    SENDER = "sender"

    RECEIVER = "receiver"

    INTEGRATION_PROCESS = "integration_process"

    UNKNOWN = "unknown"


# ==========================================
# Adapter Direction
# ==========================================


class AdapterDirection(str, Enum):

    SENDER = "sender"

    RECEIVER = "receiver"

    UNKNOWN = "unknown"


# ==========================================
# Component Categories
# ==========================================


class ComponentCategory(str, Enum):

    EVENT = "event"

    TRANSFORMATION = "transformation"

    ROUTING = "routing"

    SCRIPTING = "scripting"

    MAPPING = "mapping"

    CONVERSION = "conversion"

    COMMUNICATION = "communication"

    PROCESSING = "processing"

    SECURITY = "security"

    PERSISTENCE = "persistence"

    EXCEPTION_HANDLING = "exception_handling"

    SUBPROCESS = "subprocess"

    UNKNOWN = "unknown"


# ==========================================
# Resource Types
# ==========================================


class ResourceType(str, Enum):

    GROOVY = "groovy"

    JAVASCRIPT = "javascript"

    MESSAGE_MAPPING = "message_mapping"

    XSLT = "xslt"

    XSD = "xsd"

    WSDL = "wsdl"

    EDMX = "edmx"

    PROPERTIES = "properties"

    PROPERTY_DEFINITION = "property_definition"

    XML = "xml"

    JSON = "json"

    MANIFEST = "manifest"

    ARCHIVE = "archive"

    OTHER = "other"


# ==========================================
# Warning Severity
# ==========================================


class WarningSeverity(str, Enum):

    INFO = "info"

    WARNING = "warning"

    ERROR = "error"


# ==========================================
# Parser Warning
# ==========================================


class ParserWarning(ParserModel):

    code: str = Field(min_length=1)

    message: str = Field(min_length=1)

    severity: WarningSeverity = WarningSeverity.WARNING

    element_id: str | None = None


# ==========================================
# SAP Extension Property
# ==========================================


class SAPProperty(ParserModel):
    """
    An individual SAP extension property.

    Duplicate property keys are preserved
    using ordered tuples of these objects.
    """

    key: str = Field(min_length=1)

    value: str | None = Field(
        default=None,
        repr=False,
    )

    namespace: str | None = None

    is_sensitive: bool = False

    is_externalized: bool = False


# ==========================================
# Integration Participant
# ==========================================


class IntegrationParticipant(ParserModel):

    participant_id: str = Field(min_length=1)

    name: str | None = None

    participant_type: ParticipantType = ParticipantType.UNKNOWN

    technical_type: str | None = None

    process_ref: str | None = None

    collaboration_id: str | None = None

    properties: tuple[SAPProperty, ...] = Field(
        default=(),
        repr=False,
    )


# ==========================================
# Integration Adapter
# ==========================================


class IntegrationAdapter(ParserModel):

    adapter_id: str = Field(min_length=1)

    name: str | None = None

    adapter_type: str | None = None

    direction: AdapterDirection = AdapterDirection.UNKNOWN

    message_flow_id: str | None = None

    source_ref: str | None = None

    target_ref: str | None = None

    transport_protocol: str | None = None

    message_protocol: str | None = None

    component_version: str | None = None

    authentication_type: str | None = None

    properties: tuple[SAPProperty, ...] = Field(
        default=(),
        repr=False,
    )


# ==========================================
# Integration Component
# ==========================================


class IntegrationComponent(ParserModel):

    component_id: str = Field(min_length=1)

    name: str | None = None

    bpmn_type: str = Field(min_length=1)

    component_type: str | None = None

    activity_type: str | None = None

    category: ComponentCategory = ComponentCategory.UNKNOWN

    process_id: str = Field(min_length=1)

    parent_subprocess_id: str | None = None

    called_element: str | None = None

    default_flow_id: str | None = None

    attached_to_ref: str | None = None

    event_definitions: tuple[str, ...] = ()

    incoming: tuple[str, ...] = ()

    outgoing: tuple[str, ...] = ()

    resource_references: tuple[str, ...] = ()

    properties: tuple[SAPProperty, ...] = Field(
        default=(),
        repr=False,
    )


# ==========================================
# Sequence Flow
# ==========================================


class SequenceFlow(ParserModel):

    flow_id: str = Field(min_length=1)

    name: str | None = None

    source_ref: str = Field(min_length=1)

    target_ref: str = Field(min_length=1)

    process_id: str = Field(min_length=1)

    parent_subprocess_id: str | None = None

    condition_expression: str | None = Field(
        default=None,
        repr=False,
    )

    condition_language: str | None = None

    is_default: bool = False

    properties: tuple[SAPProperty, ...] = Field(
        default=(),
        repr=False,
    )


# ==========================================
# Message Flow
# ==========================================


class MessageFlow(ParserModel):

    flow_id: str = Field(min_length=1)

    name: str | None = None

    source_ref: str = Field(min_length=1)

    target_ref: str = Field(min_length=1)

    collaboration_id: str | None = None

    adapter_id: str | None = None

    properties: tuple[SAPProperty, ...] = Field(
        default=(),
        repr=False,
    )


# ==========================================
# Integration Subprocess
# ==========================================


class IntegrationSubprocess(ParserModel):

    subprocess_id: str = Field(min_length=1)

    name: str | None = None

    process_id: str = Field(min_length=1)

    parent_subprocess_id: str | None = None

    triggered_by_event: bool = False

    is_exception_subprocess: bool | None = None

    properties: tuple[SAPProperty, ...] = Field(
        default=(),
        repr=False,
    )


# ==========================================
# Integration Process
# ==========================================


class IntegrationProcess(ParserModel):

    process_id: str = Field(min_length=1)

    name: str | None = None

    process_type: str | None = None

    is_executable: bool | None = None

    components: tuple[IntegrationComponent, ...] = ()

    subprocesses: tuple[IntegrationSubprocess, ...] = ()

    sequence_flows: tuple[SequenceFlow, ...] = ()

    properties: tuple[SAPProperty, ...] = Field(
        default=(),
        repr=False,
    )

    @property
    def component_count(self) -> int:

        return len(self.components)

    @property
    def sequence_flow_count(self) -> int:

        return len(self.sequence_flows)

    @property
    def subprocess_count(self) -> int:

        return len(self.subprocesses)


# ==========================================
# Integration Resource
# ==========================================


class IntegrationResource(ParserModel):

    resource_id: str = Field(min_length=1)

    file_name: str = Field(min_length=1)

    relative_path: str = Field(
        min_length=1,
        repr=False,
    )

    resource_type: ResourceType = ResourceType.OTHER

    size_bytes: int = Field(ge=0)

    referenced_by: tuple[str, ...] = ()

    is_binary: bool = False


# ==========================================
# Externalized Parameter
# ==========================================


class ExternalizedParameter(ParserModel):

    name: str = Field(min_length=1)

    description: str | None = Field(
        default=None,
        repr=False,
    )

    data_type: str | None = None

    has_configured_value: bool = False

    has_default_value: bool = False

    is_sensitive: bool | None = None

    referenced_by: tuple[str, ...] = ()


# ==========================================
# Execution Graph Node
# ==========================================


class GraphNode(ParserModel):

    node_id: str = Field(min_length=1)

    name: str | None = None

    node_type: str = Field(min_length=1)

    process_id: str | None = None

    parent_subprocess_id: str | None = None


# ==========================================
# Execution Graph Edge
# ==========================================


class GraphEdge(ParserModel):

    edge_id: str = Field(min_length=1)

    source_ref: str = Field(min_length=1)

    target_ref: str = Field(min_length=1)

    edge_type: str = Field(min_length=1)

    label: str | None = Field(
        default=None,
        repr=False,
    )

    is_conditional: bool = False

    is_default: bool = False


# ==========================================
# Execution Graph
# ==========================================


class ExecutionGraph(ParserModel):

    nodes: tuple[GraphNode, ...] = ()

    edges: tuple[GraphEdge, ...] = ()

    start_node_ids: tuple[str, ...] = ()

    end_node_ids: tuple[str, ...] = ()

    disconnected_node_ids: tuple[str, ...] = ()

    unresolved_references: tuple[str, ...] = ()

    has_cycles: bool | None = None

    has_branches: bool | None = None

    @property
    def node_count(self) -> int:

        return len(self.nodes)

    @property
    def edge_count(self) -> int:

        return len(self.edges)


# ==========================================
# Parsed Integration Flow
# ==========================================


class ParsedIntegrationFlow(ParserModel):

    flow_id: str = Field(min_length=1)

    source_artifact_id: str | None = None

    file_name: str = Field(min_length=1)

    definitions_id: str | None = None

    name: str | None = None

    version: str | None = None

    description: str | None = Field(
        default=None,
        repr=False,
    )

    participants: tuple[IntegrationParticipant, ...] = ()

    adapters: tuple[IntegrationAdapter, ...] = ()

    processes: tuple[IntegrationProcess, ...] = ()

    message_flows: tuple[MessageFlow, ...] = ()

    resources: tuple[IntegrationResource, ...] = ()

    parameters: tuple[ExternalizedParameter, ...] = ()

    properties: tuple[SAPProperty, ...] = Field(
        default=(),
        repr=False,
    )

    execution_graph: ExecutionGraph | None = None

    warnings: tuple[ParserWarning, ...] = ()

    @property
    def total_processes(self) -> int:

        return len(self.processes)

    @property
    def total_components(self) -> int:

        return sum(process.component_count for process in self.processes)

    @property
    def total_subprocesses(self) -> int:

        return sum(process.subprocess_count for process in self.processes)

    @property
    def total_sequence_flows(self) -> int:

        return sum(process.sequence_flow_count for process in self.processes)

    @property
    def total_message_flows(self) -> int:

        return len(self.message_flows)

    @property
    def total_participants(self) -> int:

        return len(self.participants)

    @property
    def total_adapters(self) -> int:

        return len(self.adapters)

    @property
    def has_warnings(self) -> bool:

        return bool(self.warnings)


# ==========================================
# Complete Integration Analysis
# ==========================================


class IntegrationAnalysis(ParserModel):

    schema_version: str = "1.0"

    export_type: str = Field(min_length=1)

    flows: tuple[ParsedIntegrationFlow, ...] = Field(
        min_length=1,
    )

    warnings: tuple[ParserWarning, ...] = ()

    @property
    def total_iflows(self) -> int:

        return len(self.flows)

    @property
    def total_processes(self) -> int:

        return sum(flow.total_processes for flow in self.flows)

    @property
    def total_components(self) -> int:

        return sum(flow.total_components for flow in self.flows)

    @property
    def total_adapters(self) -> int:

        return sum(flow.total_adapters for flow in self.flows)

    @property
    def total_participants(self) -> int:

        return sum(flow.total_participants for flow in self.flows)

    @property
    def total_subprocesses(self) -> int:

        return sum(flow.total_subprocesses for flow in self.flows)

    @property
    def total_sequence_flows(self) -> int:

        return sum(flow.total_sequence_flows for flow in self.flows)

    @property
    def total_message_flows(self) -> int:

        return sum(flow.total_message_flows for flow in self.flows)

    @property
    def warning_count(self) -> int:

        return len(self.warnings) + sum(len(flow.warnings) for flow in self.flows)

    @property
    def has_warnings(self) -> bool:

        return self.warning_count > 0
