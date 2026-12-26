"""
FlowDocs AI - Technical Integration Analysis Service

Performs deterministic technical analysis of
parsed SAP CPI integration flows.

No AI requests, script execution or external
network communication are performed.
"""

from collections import Counter
from typing import Any

from app.parsers.models import (
    ParsedIntegrationFlow,
    IntegrationComponent,
    ComponentCategory,
    AdapterDirection,
    ResourceType,
)

from app.services.dashboard_service import DashboardService

# ==========================================
# Technical Analysis Exception
# ==========================================


class TechnicalAnalysisError(Exception):
    """Raised when technical analysis cannot be completed."""


# ==========================================
# Technical Analysis Service
# ==========================================


class TechnicalAnalysisService:
    """Analyze parsed SAP CPI integration flows."""

    SCHEMA_VERSION = "1.0"

    def __init__(self) -> None:

        self.dashboard_service = DashboardService()

    # ======================================
    # Main Analysis Method
    # ======================================

    def analyze(
        self,
        flows: tuple[ParsedIntegrationFlow, ...],
    ) -> dict[str, Any]:

        self._validate_flows(flows)

        return {
            "schema_version": self.SCHEMA_VERSION,
            "analysis_type": "static_technical_analysis",
            "summary": self._build_summary(flows),
            "integration_flows": [self.analyze_flow(flow) for flow in flows],
            "limitations": [
                "Analysis is based on exported integration artifacts.",
                "Runtime execution and deployment status are not verified.",
                "External system availability is not verified.",
                "Uploaded scripts are not executed.",
                "Missing configuration values are not inferred.",
            ],
        }

    # ======================================
    # Validate Integration Analysis
    # ======================================

    @staticmethod
    def _validate_flows(
        flows: tuple[ParsedIntegrationFlow, ...],
    ) -> None:

        if not isinstance(flows, tuple):

            raise TechnicalAnalysisError("Invalid integration flow collection.")

        if not flows:

            raise TechnicalAnalysisError("No integration flows are available.")

        flow_ids = set()

        for flow in flows:

            if not isinstance(flow, ParsedIntegrationFlow):

                raise TechnicalAnalysisError("Invalid integration flow model.")

            if flow.flow_id in flow_ids:

                raise TechnicalAnalysisError("Duplicate integration flow identifier.")

            flow_ids.add(flow.flow_id)

    # ======================================
    # Individual Integration Analysis
    # ======================================

    def analyze_flow(
        self,
        flow: ParsedIntegrationFlow,
    ) -> dict[str, Any]:

        if not isinstance(flow, ParsedIntegrationFlow):

            raise TechnicalAnalysisError("Invalid integration flow model.")

        dashboard_data = self.dashboard_service.build_dashboard((flow,))[
            "integration_flows"
        ][0]

        components = self._collect_components(flow)

        return {
            "flow_id": flow.flow_id,
            "name": flow.name,
            "file_name": flow.file_name,
            "version": flow.version,
            "statistics": dashboard_data["statistics"],
            "architecture": {
                "participants": dashboard_data["participants"],
                "processes": dashboard_data["processes"],
                "message_flows": dashboard_data["message_flows"],
                "execution_graph": dashboard_data["execution_graph"],
            },
            "adapter_analysis": self._analyze_adapters(
                flow,
                dashboard_data,
            ),
            "component_analysis": self._analyze_components(components),
            "routing_analysis": self._analyze_routing(
                flow,
                components,
            ),
            "transformation_analysis": self._analyze_transformations(components),
            "exception_handling": self._analyze_exception_handling(
                flow,
                components,
            ),
            "resource_analysis": self._analyze_resources(
                flow,
                dashboard_data,
            ),
            "parameter_analysis": self._analyze_parameters(
                flow,
                dashboard_data,
            ),
            "security_analysis": self._analyze_security(
                flow,
                components,
            ),
            "connectivity_analysis": self._analyze_connectivity(flow),
            "validation_warnings": dashboard_data["warnings"],
        }

    # ======================================
    # Overall Integration Summary
    # ======================================

    @staticmethod
    def _build_summary(
        flows: tuple[ParsedIntegrationFlow, ...],
    ) -> dict[str, Any]:

        return {
            "integration_flows": len(flows),
            "multiple_flows": len(flows) > 1,
            "processes": sum(flow.total_processes for flow in flows),
            "subprocesses": sum(flow.total_subprocesses for flow in flows),
            "participants": sum(flow.total_participants for flow in flows),
            "adapters": sum(flow.total_adapters for flow in flows),
            "components": sum(flow.total_components for flow in flows),
            "sequence_flows": sum(flow.total_sequence_flows for flow in flows),
            "message_flows": sum(flow.total_message_flows for flow in flows),
            "resources": sum(len(flow.resources) for flow in flows),
            "parameters": sum(len(flow.parameters) for flow in flows),
            "warnings": sum(len(flow.warnings) for flow in flows),
        }

    # ======================================
    # Component Collection
    # ======================================

    @staticmethod
    def _collect_components(
        flow: ParsedIntegrationFlow,
    ) -> tuple[IntegrationComponent, ...]:

        return tuple(
            component for process in flow.processes for component in process.components
        )

    # ======================================
    # Component Metadata
    # ======================================

    @staticmethod
    def _component_metadata(
        component: IntegrationComponent,
    ) -> dict[str, Any]:

        return {
            "component_id": component.component_id,
            "name": component.name,
            "bpmn_type": component.bpmn_type,
            "component_type": component.component_type,
            "activity_type": component.activity_type,
            "category": component.category.value,
            "process_id": component.process_id,
            "parent_subprocess_id": component.parent_subprocess_id,
            "event_definitions": list(component.event_definitions),
        }

    # ======================================
    # Adapter Analysis
    # ======================================

    @staticmethod
    def _analyze_adapters(
        flow: ParsedIntegrationFlow,
        dashboard_data: dict[str, Any],
    ) -> dict[str, Any]:

        adapters = dashboard_data["adapters"]

        sender_adapters = [
            adapter
            for adapter in adapters
            if adapter["direction"] == AdapterDirection.SENDER.value
        ]

        receiver_adapters = [
            adapter
            for adapter in adapters
            if adapter["direction"] == AdapterDirection.RECEIVER.value
        ]

        unknown_adapters = [
            adapter
            for adapter in adapters
            if adapter["direction"] == AdapterDirection.UNKNOWN.value
        ]

        adapter_types = Counter(
            adapter.adapter_type or "Unknown" for adapter in flow.adapters
        )

        return {
            "total_adapters": len(adapters),
            "sender_adapter_count": len(sender_adapters),
            "receiver_adapter_count": len(receiver_adapters),
            "unknown_direction_count": len(unknown_adapters),
            "adapter_types": dict(sorted(adapter_types.items())),
            "sender_adapters": sender_adapters,
            "receiver_adapters": receiver_adapters,
            "unknown_direction_adapters": unknown_adapters,
        }

    # ======================================
    # Component Analysis
    # ======================================

    def _analyze_components(
        self,
        components: tuple[IntegrationComponent, ...],
    ) -> dict[str, Any]:

        categories = Counter(component.category.value for component in components)

        component_types = Counter(
            component.component_type or component.bpmn_type for component in components
        )

        return {
            "total_components": len(components),
            "category_distribution": dict(sorted(categories.items())),
            "component_type_distribution": dict(sorted(component_types.items())),
            "unknown_category_count": categories.get(
                ComponentCategory.UNKNOWN.value,
                0,
            ),
            "components": [
                self._component_metadata(component) for component in components
            ],
        }

    # ======================================
    # Routing Analysis
    # ======================================

    def _analyze_routing(
        self,
        flow: ParsedIntegrationFlow,
        components: tuple[IntegrationComponent, ...],
    ) -> dict[str, Any]:

        routing_components = [
            self._component_metadata(component)
            for component in components
            if (
                component.category == ComponentCategory.ROUTING
                or "gateway" in component.bpmn_type.lower()
            )
        ]

        conditional_flows = []

        default_flows = []

        gateway_types = Counter(
            component.bpmn_type
            for component in components
            if "gateway" in component.bpmn_type.lower()
        )

        for process in flow.processes:

            for sequence_flow in process.sequence_flows:

                connection = {
                    "flow_id": sequence_flow.flow_id,
                    "source_ref": sequence_flow.source_ref,
                    "target_ref": sequence_flow.target_ref,
                    "process_id": sequence_flow.process_id,
                    "parent_subprocess_id": (sequence_flow.parent_subprocess_id),
                }

                if (
                    sequence_flow.condition_expression
                    and sequence_flow.condition_expression.strip()
                ):

                    conditional_flows.append(connection.copy())

                if sequence_flow.is_default:

                    default_flows.append(connection.copy())

        graph = flow.execution_graph

        return {
            "routing_component_count": len(routing_components),
            "routing_components": routing_components,
            "gateway_types": dict(sorted(gateway_types.items())),
            "conditional_flow_count": len(conditional_flows),
            "conditional_flows": conditional_flows,
            "default_flow_count": len(default_flows),
            "default_flows": default_flows,
            "has_branches": (graph.has_branches if graph else None),
            "has_cycles": (graph.has_cycles if graph else None),
        }

    # ======================================
    # Message Transformation Analysis
    # ======================================

    def _analyze_transformations(
        self,
        components: tuple[IntegrationComponent, ...],
    ) -> dict[str, Any]:

        categories = {
            "transformations": ComponentCategory.TRANSFORMATION,
            "mappings": ComponentCategory.MAPPING,
            "conversions": ComponentCategory.CONVERSION,
            "scripts": ComponentCategory.SCRIPTING,
        }

        result = {}

        for section, category in categories.items():

            matched_components = [
                self._component_metadata(component)
                for component in components
                if component.category == category
            ]

            result[section] = {
                "count": len(matched_components),
                "components": matched_components,
            }

        return result

    # ======================================
    # Exception Handling Analysis
    # ======================================

    def _analyze_exception_handling(
        self,
        flow: ParsedIntegrationFlow,
        components: tuple[IntegrationComponent, ...],
    ) -> dict[str, Any]:

        exception_subprocesses = []

        possible_event_subprocesses = []

        for process in flow.processes:

            for subprocess in process.subprocesses:

                metadata = {
                    "subprocess_id": subprocess.subprocess_id,
                    "name": subprocess.name,
                    "process_id": subprocess.process_id,
                    "parent_subprocess_id": (subprocess.parent_subprocess_id),
                }

                if subprocess.is_exception_subprocess is True:

                    exception_subprocesses.append(metadata)

                elif (
                    subprocess.triggered_by_event
                    and subprocess.is_exception_subprocess is None
                ):

                    possible_event_subprocesses.append(metadata)

        exception_components = [
            self._component_metadata(component)
            for component in components
            if (component.category == ComponentCategory.EXCEPTION_HANDLING)
        ]

        error_events = []

        for component in components:

            event_definitions = {
                definition.lower() for definition in component.event_definitions
            }

            if event_definitions.intersection(
                {
                    "erroreventdefinition",
                    "error",
                }
            ):

                error_events.append(self._component_metadata(component))

        return {
            "exception_subprocess_count": len(exception_subprocesses),
            "exception_subprocesses": exception_subprocesses,
            "exception_component_count": len(exception_components),
            "exception_components": exception_components,
            "error_event_count": len(error_events),
            "error_events": error_events,
            "unclassified_event_subprocesses": (possible_event_subprocesses),
            "exception_handling_detected": bool(
                exception_subprocesses or exception_components or error_events
            ),
        }

    # ======================================
    # Supporting Resource Analysis
    # ======================================

    @staticmethod
    def _analyze_resources(
        flow: ParsedIntegrationFlow,
        dashboard_data: dict[str, Any],
    ) -> dict[str, Any]:

        resources = flow.resources

        resource_types = Counter(resource.resource_type.value for resource in resources)

        script_types = {
            ResourceType.GROOVY,
            ResourceType.JAVASCRIPT,
        }

        mapping_types = {
            ResourceType.MESSAGE_MAPPING,
            ResourceType.XSLT,
        }

        schema_types = {
            ResourceType.XSD,
            ResourceType.WSDL,
            ResourceType.EDMX,
        }

        return {
            "total_resources": len(resources),
            "total_resource_bytes": sum(resource.size_bytes for resource in resources),
            "resource_type_distribution": dict(sorted(resource_types.items())),
            "script_resource_count": sum(
                resource.resource_type in script_types for resource in resources
            ),
            "mapping_resource_count": sum(
                resource.resource_type in mapping_types for resource in resources
            ),
            "schema_resource_count": sum(
                resource.resource_type in schema_types for resource in resources
            ),
            "referenced_resource_count": sum(
                bool(resource.referenced_by) for resource in resources
            ),
            "resources_without_identified_references": sum(
                not resource.referenced_by for resource in resources
            ),
            "resources": dashboard_data["resources"],
        }

    # ======================================
    # Externalized Parameter Analysis
    # ======================================

    @staticmethod
    def _analyze_parameters(
        flow: ParsedIntegrationFlow,
        dashboard_data: dict[str, Any],
    ) -> dict[str, Any]:

        parameters = flow.parameters

        return {
            "total_parameters": len(parameters),
            "configured_parameter_count": sum(
                parameter.has_configured_value for parameter in parameters
            ),
            "default_value_count": sum(
                parameter.has_default_value for parameter in parameters
            ),
            "sensitive_parameter_count": sum(
                parameter.is_sensitive is True for parameter in parameters
            ),
            "unknown_sensitivity_count": sum(
                parameter.is_sensitive is None for parameter in parameters
            ),
            "parameters": dashboard_data["parameters"],
        }

    # ======================================
    # Security Metadata Analysis
    # ======================================

    def _analyze_security(
        self,
        flow: ParsedIntegrationFlow,
        components: tuple[IntegrationComponent, ...],
    ) -> dict[str, Any]:

        security_components = [
            self._component_metadata(component)
            for component in components
            if component.category == ComponentCategory.SECURITY
        ]

        authentication_types = Counter(
            adapter.authentication_type
            for adapter in flow.adapters
            if adapter.authentication_type
        )

        return {
            "security_component_count": len(security_components),
            "security_components": security_components,
            "authentication_types": dict(sorted(authentication_types.items())),
            "authentication_metadata_available_count": sum(
                bool(adapter.authentication_type) for adapter in flow.adapters
            ),
            "authentication_metadata_unavailable_count": sum(
                not adapter.authentication_type for adapter in flow.adapters
            ),
            "sensitive_parameter_count": sum(
                parameter.is_sensitive is True for parameter in flow.parameters
            ),
            "security_effectiveness_verified": False,
            "credential_values_included": False,
        }

    # ======================================
    # Structural Connectivity Analysis
    # ======================================

    @staticmethod
    def _analyze_connectivity(
        flow: ParsedIntegrationFlow,
    ) -> dict[str, Any]:

        graph = flow.execution_graph

        if graph is None:

            return {
                "graph_available": False,
                "node_count": 0,
                "edge_count": 0,
                "start_event_count": None,
                "end_event_count": None,
                "disconnected_node_count": None,
                "unresolved_reference_count": None,
                "has_cycles": None,
                "has_branches": None,
            }

        edge_types = Counter(edge.edge_type for edge in graph.edges)

        return {
            "graph_available": True,
            "node_count": graph.node_count,
            "edge_count": graph.edge_count,
            "edge_type_distribution": dict(sorted(edge_types.items())),
            "start_node_ids": list(graph.start_node_ids),
            "end_node_ids": list(graph.end_node_ids),
            "start_event_count": len(graph.start_node_ids),
            "end_event_count": len(graph.end_node_ids),
            "disconnected_node_count": len(graph.disconnected_node_ids),
            "disconnected_node_ids": list(graph.disconnected_node_ids),
            "unresolved_reference_count": len(graph.unresolved_references),
            "has_cycles": graph.has_cycles,
            "has_branches": graph.has_branches,
        }
