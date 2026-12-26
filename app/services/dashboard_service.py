"""
FlowDocs AI - Dashboard Service

Prepares structured SAP CPI integration analysis
for safe frontend presentation.
"""

from typing import Any

from app.parsers.models import (
    ParsedIntegrationFlow,
    IntegrationProcess,
    IntegrationComponent,
    IntegrationSubprocess,
    SequenceFlow,
    MessageFlow,
    IntegrationParticipant,
    IntegrationAdapter,
    IntegrationResource,
    ExternalizedParameter,
    ExecutionGraph,
    ParserWarning,
)

# ==========================================
# Dashboard Service
# ==========================================


class DashboardService:
    """Prepare integration analysis for frontend presentation."""

    # ======================================
    # Build Dashboard
    # ======================================

    def build_dashboard(
        self,
        flows: tuple[ParsedIntegrationFlow, ...],
    ) -> dict[str, Any]:

        return {
            "integration_flow_count": len(flows),
            "multiple_flows": len(flows) > 1,
            "integration_flows": [self._build_integration_flow(flow) for flow in flows],
        }

    # ======================================
    # Safe Model Serialization
    # ======================================

    @staticmethod
    def _select_fields(
        model: Any,
        fields: set[str],
    ) -> dict[str, Any]:

        return model.model_dump(
            mode="json",
            include=fields,
        )

    # ======================================
    # Integration Flow
    # ======================================

    def _build_integration_flow(
        self,
        flow: ParsedIntegrationFlow,
    ) -> dict[str, Any]:

        data = self._select_fields(
            flow,
            {
                "flow_id",
                "source_artifact_id",
                "file_name",
                "definitions_id",
                "name",
                "version",
            },
        )

        data.update(
            {
                "participants": [
                    self._build_participant(participant)
                    for participant in flow.participants
                ],
                "adapters": [self._build_adapter(adapter) for adapter in flow.adapters],
                "processes": [
                    self._build_process(process) for process in flow.processes
                ],
                "message_flows": [
                    self._build_message_flow(message_flow)
                    for message_flow in flow.message_flows
                ],
                "resources": [
                    self._build_resource(resource) for resource in flow.resources
                ],
                "parameters": [
                    self._build_parameter(parameter) for parameter in flow.parameters
                ],
                "execution_graph": self._build_execution_graph(flow.execution_graph),
                "warnings": [self._build_warning(warning) for warning in flow.warnings],
                "statistics": self._build_statistics(flow),
            }
        )

        return data

    # ======================================
    # Integration Participants
    # ======================================

    def _build_participant(
        self,
        participant: IntegrationParticipant,
    ) -> dict[str, Any]:

        return self._select_fields(
            participant,
            {
                "participant_id",
                "name",
                "participant_type",
                "technical_type",
                "process_ref",
                "collaboration_id",
            },
        )

    # ======================================
    # Integration Adapters
    # ======================================

    def _build_adapter(
        self,
        adapter: IntegrationAdapter,
    ) -> dict[str, Any]:

        return self._select_fields(
            adapter,
            {
                "adapter_id",
                "name",
                "adapter_type",
                "direction",
                "message_flow_id",
                "source_ref",
                "target_ref",
                "transport_protocol",
                "message_protocol",
                "component_version",
                "authentication_type",
            },
        )

    # ======================================
    # Integration Process
    # ======================================

    def _build_process(
        self,
        process: IntegrationProcess,
    ) -> dict[str, Any]:
        """
        Reconstruct the subprocess hierarchy using
        parent subprocess relationships.
        """

        data = self._select_fields(
            process,
            {
                "process_id",
                "name",
                "process_type",
                "is_executable",
            },
        )

        data.update(
            {
                "components": [],
                "subprocesses": [],
                "sequence_flows": [],
            }
        )

        # Prepare subprocess lookup tables.

        subprocess_models = {
            subprocess.subprocess_id: subprocess for subprocess in process.subprocesses
        }

        subprocess_nodes = {
            subprocess.subprocess_id: self._build_subprocess(subprocess)
            for subprocess in process.subprocesses
        }

        # Organize subprocesses into a hierarchy.

        for subprocess in process.subprocesses:

            subprocess_id = subprocess.subprocess_id

            parent_id = subprocess.parent_subprocess_id

            node = subprocess_nodes[subprocess_id]

            if self._has_valid_subprocess_parent(
                subprocess_id,
                parent_id,
                subprocess_models,
            ):

                subprocess_nodes[parent_id]["subprocesses"].append(node)

            else:

                data["subprocesses"].append(node)

        # Group components by their parent subprocess.

        for component in process.components:

            component_data = self._build_component(component)

            parent_id = component.parent_subprocess_id

            if parent_id in subprocess_nodes:

                subprocess_nodes[parent_id]["components"].append(component_data)

            else:

                data["components"].append(component_data)

        # Group sequence flows by their parent subprocess.

        for sequence_flow in process.sequence_flows:

            sequence_data = self._build_sequence_flow(sequence_flow)

            parent_id = sequence_flow.parent_subprocess_id

            if parent_id in subprocess_nodes:

                subprocess_nodes[parent_id]["sequence_flows"].append(sequence_data)

            else:

                data["sequence_flows"].append(sequence_data)

        return data

    # ======================================
    # Validate Subprocess Relationships
    # ======================================

    @staticmethod
    def _has_valid_subprocess_parent(
        subprocess_id: str,
        parent_id: str | None,
        subprocess_models: dict[str, IntegrationSubprocess],
    ) -> bool:
        """
        Prevent invalid or circular subprocess
        containment relationships.
        """

        if not parent_id:

            return False

        if parent_id not in subprocess_models:

            return False

        visited = {subprocess_id}

        current_id = parent_id

        while current_id is not None:

            if current_id in visited:

                return False

            visited.add(current_id)

            current = subprocess_models.get(current_id)

            if current is None:

                break

            current_id = current.parent_subprocess_id

        return True

    # ======================================
    # Integration Subprocess
    # ======================================

    def _build_subprocess(
        self,
        subprocess: IntegrationSubprocess,
    ) -> dict[str, Any]:

        data = self._select_fields(
            subprocess,
            {
                "subprocess_id",
                "name",
                "process_id",
                "parent_subprocess_id",
                "triggered_by_event",
                "is_exception_subprocess",
            },
        )

        data.update(
            {
                "components": [],
                "sequence_flows": [],
                "subprocesses": [],
            }
        )

        return data

    # ======================================
    # Integration Components
    # ======================================

    def _build_component(
        self,
        component: IntegrationComponent,
    ) -> dict[str, Any]:

        return self._select_fields(
            component,
            {
                "component_id",
                "name",
                "bpmn_type",
                "component_type",
                "activity_type",
                "category",
                "process_id",
                "parent_subprocess_id",
                "called_element",
                "default_flow_id",
                "attached_to_ref",
                "event_definitions",
                "incoming",
                "outgoing",
            },
        )

    # ======================================
    # Sequence Flows
    # ======================================

    def _build_sequence_flow(
        self,
        sequence_flow: SequenceFlow,
    ) -> dict[str, Any]:

        data = self._select_fields(
            sequence_flow,
            {
                "flow_id",
                "name",
                "source_ref",
                "target_ref",
                "process_id",
                "parent_subprocess_id",
                "is_default",
            },
        )

        # Expose the existence of a condition without
        # revealing the actual routing expression.

        data["is_conditional"] = bool(
            sequence_flow.condition_expression
            and sequence_flow.condition_expression.strip()
        )

        return data

    # ======================================
    # Message Flows
    # ======================================

    def _build_message_flow(
        self,
        message_flow: MessageFlow,
    ) -> dict[str, Any]:

        return self._select_fields(
            message_flow,
            {
                "flow_id",
                "name",
                "source_ref",
                "target_ref",
                "collaboration_id",
                "adapter_id",
            },
        )

    # ======================================
    # Supporting Resources
    # ======================================

    def _build_resource(
        self,
        resource: IntegrationResource,
    ) -> dict[str, Any]:

        return self._select_fields(
            resource,
            {
                "resource_id",
                "file_name",
                "resource_type",
                "size_bytes",
                "referenced_by",
                "is_binary",
            },
        )

    # ======================================
    # Externalized Parameters
    # ======================================

    def _build_parameter(
        self,
        parameter: ExternalizedParameter,
    ) -> dict[str, Any]:

        return self._select_fields(
            parameter,
            {
                "name",
                "data_type",
                "has_configured_value",
                "has_default_value",
                "is_sensitive",
                "referenced_by",
            },
        )

    # ======================================
    # Execution Graph
    # ======================================

    def _build_execution_graph(
        self,
        graph: ExecutionGraph | None,
    ) -> dict[str, Any]:

        if graph is None:

            return {
                "nodes": [],
                "edges": [],
                "start_node_ids": [],
                "end_node_ids": [],
                "disconnected_node_ids": [],
                "has_cycles": None,
                "has_branches": None,
                "unresolved_reference_count": 0,
            }

        data = self._select_fields(
            graph,
            {
                "start_node_ids",
                "end_node_ids",
                "disconnected_node_ids",
                "has_cycles",
                "has_branches",
            },
        )

        data.update(
            {
                "nodes": [
                    self._select_fields(
                        node,
                        {
                            "node_id",
                            "name",
                            "node_type",
                            "process_id",
                            "parent_subprocess_id",
                        },
                    )
                    for node in graph.nodes
                ],
                "edges": [
                    self._select_fields(
                        edge,
                        {
                            "edge_id",
                            "source_ref",
                            "target_ref",
                            "edge_type",
                            "is_conditional",
                            "is_default",
                        },
                    )
                    for edge in graph.edges
                ],
                "unresolved_reference_count": len(graph.unresolved_references),
            }
        )

        return data

    # ======================================
    # Analysis Warnings
    # ======================================

    def _build_warning(
        self,
        warning: ParserWarning,
    ) -> dict[str, Any]:

        return self._select_fields(
            warning,
            {
                "code",
                "severity",
                "element_id",
            },
        )

    # ======================================
    # Integration Statistics
    # ======================================

    @staticmethod
    def _build_statistics(
        flow: ParsedIntegrationFlow,
    ) -> dict[str, Any]:

        graph = flow.execution_graph

        return {
            "processes": flow.total_processes,
            "participants": flow.total_participants,
            "adapters": flow.total_adapters,
            "components": flow.total_components,
            "subprocesses": flow.total_subprocesses,
            "sequence_flows": flow.total_sequence_flows,
            "message_flows": flow.total_message_flows,
            "resources": len(flow.resources),
            "parameters": len(flow.parameters),
            "graph_nodes": graph.node_count if graph else 0,
            "graph_edges": graph.edge_count if graph else 0,
            "has_cycles": graph.has_cycles if graph else None,
            "has_branches": graph.has_branches if graph else None,
            "disconnected_nodes": (len(graph.disconnected_node_ids) if graph else 0),
            "unresolved_references": (len(graph.unresolved_references) if graph else 0),
            "warning_count": len(flow.warnings),
            "has_warnings": flow.has_warnings,
        }
