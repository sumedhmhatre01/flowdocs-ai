"""
FlowDocs AI - SAP CPI Parsing Engine

Public interfaces for integration parsing,
component identification, resource discovery
and execution graph construction.
"""

from app.parsers.bpmn_parser import (
    BPMNParser,
    BPMNParserError,
)

from app.parsers.component_parser import (
    ComponentParser,
    ComponentParserError,
)

from app.parsers.resource_parser import (
    ResourceParser,
    ResourceParserError,
)

from app.parsers.graph_builder import (
    GraphBuilder,
    GraphBuilderError,
)

from app.parsers.models import (
    AdapterDirection,
    ComponentCategory,
    ExecutionGraph,
    ExternalizedParameter,
    GraphEdge,
    GraphNode,
    IntegrationAdapter,
    IntegrationAnalysis,
    IntegrationComponent,
    IntegrationParticipant,
    IntegrationProcess,
    IntegrationResource,
    IntegrationSubprocess,
    MessageFlow,
    ParsedIntegrationFlow,
    ParserModel,
    ParserWarning,
    ParticipantType,
    ResourceType,
    SAPProperty,
    SequenceFlow,
    WarningSeverity,
)

__all__ = [
    # Parsers
    "BPMNParser",
    "ComponentParser",
    "ResourceParser",
    "GraphBuilder",
    # Exceptions
    "BPMNParserError",
    "ComponentParserError",
    "ResourceParserError",
    "GraphBuilderError",
    # Base model
    "ParserModel",
    # Integration models
    "IntegrationAnalysis",
    "ParsedIntegrationFlow",
    "IntegrationParticipant",
    "IntegrationAdapter",
    "IntegrationProcess",
    "IntegrationComponent",
    "IntegrationSubprocess",
    "IntegrationResource",
    "ExternalizedParameter",
    # BPMN models
    "SequenceFlow",
    "MessageFlow",
    "SAPProperty",
    # Graph models
    "ExecutionGraph",
    "GraphNode",
    "GraphEdge",
    # Warnings
    "ParserWarning",
    "WarningSeverity",
    # Enumerations
    "AdapterDirection",
    "ComponentCategory",
    "ParticipantType",
    "ResourceType",
]
