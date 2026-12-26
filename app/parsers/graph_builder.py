"""
FlowDocs AI - Execution Graph Builder

Builds structured execution graphs from parsed
SAP CPI integration flows.

Execution relationships are derived from BPMN
references rather than XML document ordering.

This module does not execute integration logic,
evaluate routing expressions or invoke external
systems.
"""

from __future__ import annotations

import logging

from collections import defaultdict, deque

from app.parsers.models import (
    ExecutionGraph,
    GraphEdge,
    GraphNode,
    IntegrationComponent,
    ParsedIntegrationFlow,
    ParserWarning,
    ParticipantType,
    WarningSeverity,
)

logger = logging.getLogger(__name__)


# ==========================================
# Graph Builder Exception
# ==========================================


class GraphBuilderError(Exception):
    """Raised when graph construction fails."""


# ==========================================
# Execution Graph Builder
# ==========================================


class GraphBuilder:
    """
    Build a structured BPMN execution graph.

    Supports:

    - Multiple integration processes
    - Sender and receiver participants
    - Sequence flows
    - Message flows
    - Conditional branches
    - Default routes
    - Nested subprocesses
    - Boundary events
    - Local process references
    - Cycle detection
    - Disconnected nodes
    - Unresolved references
    """

    MAX_GRAPH_NODES = 20000

    MAX_GRAPH_EDGES = 50000

    MAX_GRAPH_WARNINGS = 2000

    EXECUTION_EDGE_TYPES = frozenset(
        {
            "sequence_flow",
        }
    )

    GATEWAY_TYPES = frozenset(
        {
            "exclusiveGateway",
            "inclusiveGateway",
            "parallelGateway",
            "complexGateway",
            "eventBasedGateway",
        }
    )

    SUBPROCESS_TYPES = frozenset(
        {
            "subProcess",
            "transaction",
            "adHocSubProcess",
        }
    )

    # ======================================
    # Main Graph Construction
    # ======================================

    def build(
        self,
        flow: ParsedIntegrationFlow,
    ) -> ParsedIntegrationFlow:
        """
        Construct an execution graph and attach
        it to a new integration flow model.

        The original model remains unchanged.
        """

        if not isinstance(flow, ParsedIntegrationFlow):

            raise GraphBuilderError("A parsed integration flow is required.")

        warnings = list(flow.warnings)

        nodes: dict[str, GraphNode] = {}

        edges: list[GraphEdge] = []

        registered_edges: set[str] = set()

        unresolved_references: set[str] = set()

        components: dict[
            str,
            IntegrationComponent,
        ] = {}

        process_ids = {process.process_id for process in flow.processes}

        # Build participant nodes.

        self._build_participant_nodes(
            flow,
            nodes,
        )

        # Build process container nodes.

        self._build_process_nodes(
            flow,
            nodes,
        )

        # Build integration component nodes.

        self._build_component_nodes(
            flow,
            nodes,
            components,
        )

        # Build actual BPMN sequence flows.

        self._build_sequence_edges(
            flow,
            nodes,
            components,
            edges,
            registered_edges,
            unresolved_references,
            warnings,
        )

        # Build message flow relationships.

        self._build_message_edges(
            flow,
            nodes,
            edges,
            registered_edges,
            unresolved_references,
            warnings,
        )

        # Associate participants with processes.

        self._build_process_associations(
            flow,
            nodes,
            process_ids,
            edges,
            registered_edges,
            unresolved_references,
            warnings,
        )

        # Build structural containment relationships.

        self._build_containment_edges(
            components,
            nodes,
            edges,
            registered_edges,
            unresolved_references,
            warnings,
        )

        # Build boundary event relationships.

        self._build_boundary_edges(
            components,
            nodes,
            edges,
            registered_edges,
            unresolved_references,
            warnings,
        )

        # Resolve explicit local process references.

        self._build_process_call_edges(
            components,
            nodes,
            process_ids,
            edges,
            registered_edges,
            unresolved_references,
            warnings,
        )

        # Validate incoming and outgoing references.

        self._validate_component_references(
            components,
            edges,
            unresolved_references,
            warnings,
        )

        # Validate default routing references.

        self._validate_default_routes(
            components,
            edges,
            unresolved_references,
            warnings,
        )

        # Build execution adjacency indexes.

        outgoing, incoming = self._build_execution_indexes(
            components,
            edges,
        )

        # Identify BPMN start events.

        start_node_ids = self._find_start_nodes(components)

        # Identify BPMN end events.

        end_node_ids = self._find_end_nodes(components)

        # Detect execution cycles.

        has_cycles = self._detect_cycles(
            components,
            outgoing,
            incoming,
        )

        # Detect multiple outgoing execution paths.

        has_branches = self._detect_branches(outgoing)

        # Detect isolated participants and components.

        disconnected_nodes = self._find_disconnected_nodes(
            flow,
            components,
            edges,
        )

        # Detect components unreachable through
        # their local sequence-flow graph.

        self._validate_reachability(
            components,
            outgoing,
            warnings,
        )

        # Validate process-level event structure.

        self._validate_process_events(
            flow,
            warnings,
        )

        # Register disconnected node warnings.

        for node_id in disconnected_nodes:

            self._add_warning(
                warnings,
                code="DISCONNECTED_GRAPH_NODE",
                message=(
                    "An integration participant or component "
                    "has no resolved communication or "
                    "execution relationship."
                ),
                element_id=node_id,
                severity=WarningSeverity.INFO,
            )

        unique_warnings = tuple(dict.fromkeys(warnings))

        graph = ExecutionGraph(
            nodes=tuple(nodes.values()),
            edges=tuple(edges),
            start_node_ids=start_node_ids,
            end_node_ids=end_node_ids,
            disconnected_node_ids=disconnected_nodes,
            unresolved_references=tuple(sorted(unresolved_references)),
            has_cycles=has_cycles,
            has_branches=has_branches,
        )

        result = flow.model_copy(
            update={
                "execution_graph": graph,
                "warnings": unique_warnings,
            }
        )

        logger.info(
            "Execution graph completed. "
            "Nodes: %d, Edges: %d, "
            "Start events: %d, End events: %d, "
            "Branches: %s, Cycles: %s, "
            "Disconnected nodes: %d, "
            "Unresolved references: %d.",
            graph.node_count,
            graph.edge_count,
            len(graph.start_node_ids),
            len(graph.end_node_ids),
            graph.has_branches,
            graph.has_cycles,
            len(graph.disconnected_node_ids),
            len(graph.unresolved_references),
        )

        return result

    # ======================================
    # Participant Nodes
    # ======================================

    def _build_participant_nodes(
        self,
        flow: ParsedIntegrationFlow,
        nodes: dict[str, GraphNode],
    ) -> None:

        for participant in flow.participants:

            participant_type = participant.participant_type

            if participant_type == ParticipantType.SENDER:

                node_type = "sender"

            elif participant_type == ParticipantType.RECEIVER:

                node_type = "receiver"

            elif participant_type == ParticipantType.INTEGRATION_PROCESS:

                node_type = "process_participant"

            else:

                node_type = "participant"

            node = GraphNode(
                node_id=participant.participant_id,
                name=participant.name,
                node_type=node_type,
                process_id=participant.process_ref,
            )

            self._register_node(
                nodes,
                node,
            )

    # ======================================
    # Process Container Nodes
    # ======================================

    def _build_process_nodes(
        self,
        flow: ParsedIntegrationFlow,
        nodes: dict[str, GraphNode],
    ) -> None:

        for process in flow.processes:

            node = GraphNode(
                node_id=process.process_id,
                name=process.name,
                node_type="integration_process",
                process_id=process.process_id,
            )

            self._register_node(
                nodes,
                node,
            )

    # ======================================
    # Integration Component Nodes
    # ======================================

    def _build_component_nodes(
        self,
        flow: ParsedIntegrationFlow,
        nodes: dict[str, GraphNode],
        components: dict[str, IntegrationComponent],
    ) -> None:

        for process in flow.processes:

            for component in process.components:

                if component.process_id != process.process_id:

                    raise GraphBuilderError("Component process ownership mismatch.")

                node = GraphNode(
                    node_id=component.component_id,
                    name=component.name,
                    node_type=(component.component_type or component.bpmn_type),
                    process_id=component.process_id,
                    parent_subprocess_id=(component.parent_subprocess_id),
                )

                self._register_node(
                    nodes,
                    node,
                )

                components[component.component_id] = component

    # ======================================
    # Sequence Flow Edges
    # ======================================

    def _build_sequence_edges(
        self,
        flow: ParsedIntegrationFlow,
        nodes: dict[str, GraphNode],
        components: dict[str, IntegrationComponent],
        edges: list[GraphEdge],
        registered_edges: set[str],
        unresolved: set[str],
        warnings: list[ParserWarning],
    ) -> None:

        for process in flow.processes:

            for sequence in process.sequence_flows:

                source = components.get(sequence.source_ref)

                target = components.get(sequence.target_ref)

                if source is None or target is None:

                    if source is None:

                        unresolved.add(sequence.source_ref)

                    if target is None:

                        unresolved.add(sequence.target_ref)

                    self._add_warning(
                        warnings,
                        code="UNRESOLVED_SEQUENCE_FLOW",
                        message=(
                            "A sequence flow references " "an unavailable component."
                        ),
                        element_id=sequence.flow_id,
                    )

                    continue

                # A sequence flow must remain
                # within its BPMN execution scope.

                if (
                    sequence.process_id != process.process_id
                    or source.process_id != process.process_id
                    or target.process_id != process.process_id
                    or source.parent_subprocess_id != sequence.parent_subprocess_id
                    or target.parent_subprocess_id != sequence.parent_subprocess_id
                ):

                    unresolved.add(sequence.flow_id)

                    self._add_warning(
                        warnings,
                        code="INVALID_SEQUENCE_FLOW_SCOPE",
                        message=(
                            "A sequence flow crosses " "incompatible execution scopes."
                        ),
                        element_id=sequence.flow_id,
                    )

                    continue

                edge = GraphEdge(
                    edge_id=sequence.flow_id,
                    source_ref=sequence.source_ref,
                    target_ref=sequence.target_ref,
                    edge_type="sequence_flow",
                    label=sequence.name,
                    is_conditional=bool(sequence.condition_expression),
                    is_default=sequence.is_default,
                )

                self._register_edge(
                    edge,
                    nodes,
                    edges,
                    registered_edges,
                )

    # ======================================
    # Message Flow Edges
    # ======================================

    def _build_message_edges(
        self,
        flow: ParsedIntegrationFlow,
        nodes: dict[str, GraphNode],
        edges: list[GraphEdge],
        registered_edges: set[str],
        unresolved: set[str],
        warnings: list[ParserWarning],
    ) -> None:

        adapters = {adapter.adapter_id: adapter for adapter in flow.adapters}

        for message in flow.message_flows:

            if message.source_ref not in nodes or message.target_ref not in nodes:

                if message.source_ref not in nodes:

                    unresolved.add(message.source_ref)

                if message.target_ref not in nodes:

                    unresolved.add(message.target_ref)

                self._add_warning(
                    warnings,
                    code="UNRESOLVED_MESSAGE_FLOW",
                    message=(
                        "A message flow references "
                        "an unavailable integration element."
                    ),
                    element_id=message.flow_id,
                )

                continue

            adapter = adapters.get(message.adapter_id)

            label = message.name

            if adapter and adapter.adapter_type:

                label = adapter.adapter_type

            edge = GraphEdge(
                edge_id=message.flow_id,
                source_ref=message.source_ref,
                target_ref=message.target_ref,
                edge_type="message_flow",
                label=label,
            )

            self._register_edge(
                edge,
                nodes,
                edges,
                registered_edges,
            )

    # ======================================
    # Process Associations
    # ======================================

    def _build_process_associations(
        self,
        flow: ParsedIntegrationFlow,
        nodes: dict[str, GraphNode],
        process_ids: set[str],
        edges: list[GraphEdge],
        registered_edges: set[str],
        unresolved: set[str],
        warnings: list[ParserWarning],
    ) -> None:

        for participant in flow.participants:

            process_ref = participant.process_ref

            if not process_ref:

                continue

            if process_ref not in process_ids:

                unresolved.add(process_ref)

                self._add_warning(
                    warnings,
                    code="UNRESOLVED_PROCESS_ASSOCIATION",
                    message=(
                        "A participant references an " "unavailable process container."
                    ),
                    element_id=participant.participant_id,
                )

                continue

            edge = GraphEdge(
                edge_id=("graph:process-association:" f"{participant.participant_id}"),
                source_ref=participant.participant_id,
                target_ref=process_ref,
                edge_type="process_association",
            )

            self._register_edge(
                edge,
                nodes,
                edges,
                registered_edges,
            )

    # ======================================
    # Structural Containment Relationships
    # ======================================

    def _build_containment_edges(
        self,
        components: dict[str, IntegrationComponent],
        nodes: dict[str, GraphNode],
        edges: list[GraphEdge],
        registered_edges: set[str],
        unresolved: set[str],
        warnings: list[ParserWarning],
    ) -> None:

        for component in components.values():

            parent_id = component.parent_subprocess_id or component.process_id

            if component.parent_subprocess_id:

                parent = components.get(parent_id)

                if (
                    parent is None
                    or parent.bpmn_type not in self.SUBPROCESS_TYPES
                    or parent.process_id != component.process_id
                    or parent_id == component.component_id
                ):

                    unresolved.add(parent_id)

                    self._add_warning(
                        warnings,
                        code="INVALID_SUBPROCESS_PARENT",
                        message=(
                            "A component references an " "invalid subprocess container."
                        ),
                        element_id=component.component_id,
                    )

                    continue

            if parent_id not in nodes:

                unresolved.add(parent_id)

                self._add_warning(
                    warnings,
                    code="UNRESOLVED_COMPONENT_PARENT",
                    message=("A component container " "could not be resolved."),
                    element_id=component.component_id,
                )

                continue

            edge = GraphEdge(
                edge_id=("graph:contains:" f"{component.component_id}"),
                source_ref=parent_id,
                target_ref=component.component_id,
                edge_type="contains",
            )

            self._register_edge(
                edge,
                nodes,
                edges,
                registered_edges,
            )

    # ======================================
    # Boundary Event Relationships
    # ======================================

    def _build_boundary_edges(
        self,
        components: dict[str, IntegrationComponent],
        nodes: dict[str, GraphNode],
        edges: list[GraphEdge],
        registered_edges: set[str],
        unresolved: set[str],
        warnings: list[ParserWarning],
    ) -> None:

        for component in components.values():

            if component.bpmn_type != "boundaryEvent":

                continue

            attached_to = component.attached_to_ref

            if not attached_to:

                self._add_warning(
                    warnings,
                    code="MISSING_BOUNDARY_ATTACHMENT",
                    message=("A boundary event has no " "attached activity reference."),
                    element_id=component.component_id,
                )

                continue

            attached_component = components.get(attached_to)

            if (
                attached_component is None
                or attached_to == component.component_id
                or attached_component.process_id != component.process_id
                or attached_component.parent_subprocess_id
                != component.parent_subprocess_id
            ):

                unresolved.add(attached_to)

                self._add_warning(
                    warnings,
                    code="UNRESOLVED_BOUNDARY_ATTACHMENT",
                    message=(
                        "A boundary event references "
                        "an unavailable or incompatible activity."
                    ),
                    element_id=component.component_id,
                )

                continue

            edge = GraphEdge(
                edge_id=("graph:boundary:" f"{component.component_id}"),
                source_ref=attached_to,
                target_ref=component.component_id,
                edge_type="boundary_attachment",
            )

            self._register_edge(
                edge,
                nodes,
                edges,
                registered_edges,
            )

    # ======================================
    # Local Process Call Relationships
    # ======================================

    def _build_process_call_edges(
        self,
        components: dict[str, IntegrationComponent],
        nodes: dict[str, GraphNode],
        process_ids: set[str],
        edges: list[GraphEdge],
        registered_edges: set[str],
        unresolved: set[str],
        warnings: list[ParserWarning],
    ) -> None:

        for component in components.values():

            called_element = component.called_element

            if not called_element:

                continue

            if called_element not in process_ids:

                unresolved.add(called_element)

                self._add_warning(
                    warnings,
                    code="UNRESOLVED_CALLED_ELEMENT",
                    message=(
                        "A called element could not "
                        "be matched to a local process "
                        "using its explicit identifier."
                    ),
                    element_id=component.component_id,
                )

                continue

            edge = GraphEdge(
                edge_id=("graph:process-call:" f"{component.component_id}"),
                source_ref=component.component_id,
                target_ref=called_element,
                edge_type="process_call",
            )

            self._register_edge(
                edge,
                nodes,
                edges,
                registered_edges,
            )

    # ======================================
    # Incoming and Outgoing Validation
    # ======================================

    def _validate_component_references(
        self,
        components: dict[str, IntegrationComponent],
        edges: list[GraphEdge],
        unresolved: set[str],
        warnings: list[ParserWarning],
    ) -> None:

        sequence_index = {
            edge.edge_id: edge for edge in edges if edge.edge_type == "sequence_flow"
        }

        for component in components.values():

            for reference in component.incoming:

                edge = sequence_index.get(reference)

                if edge is None or edge.target_ref != component.component_id:

                    unresolved.add(reference)

                    self._add_warning(
                        warnings,
                        code="INVALID_INCOMING_REFERENCE",
                        message=(
                            "An incoming BPMN reference "
                            "does not match its sequence flow."
                        ),
                        element_id=component.component_id,
                    )

            for reference in component.outgoing:

                edge = sequence_index.get(reference)

                if edge is None or edge.source_ref != component.component_id:

                    unresolved.add(reference)

                    self._add_warning(
                        warnings,
                        code="INVALID_OUTGOING_REFERENCE",
                        message=(
                            "An outgoing BPMN reference "
                            "does not match its sequence flow."
                        ),
                        element_id=component.component_id,
                    )

    # ======================================
    # Default Route Validation
    # ======================================

    def _validate_default_routes(
        self,
        components: dict[str, IntegrationComponent],
        edges: list[GraphEdge],
        unresolved: set[str],
        warnings: list[ParserWarning],
    ) -> None:

        sequence_index = {
            edge.edge_id: edge for edge in edges if edge.edge_type == "sequence_flow"
        }

        default_counts = defaultdict(int)

        for edge in sequence_index.values():

            if edge.is_default:

                default_counts[edge.source_ref] += 1

                if edge.is_conditional:

                    self._add_warning(
                        warnings,
                        code="CONDITIONAL_DEFAULT_ROUTE",
                        message=(
                            "A default route also contains " "a condition expression."
                        ),
                        element_id=edge.edge_id,
                    )

        for component in components.values():

            default_id = component.default_flow_id

            if default_id:

                edge = sequence_index.get(default_id)

                if edge is None or edge.source_ref != component.component_id:

                    unresolved.add(default_id)

                    self._add_warning(
                        warnings,
                        code="INVALID_DEFAULT_ROUTE",
                        message=(
                            "A default route references "
                            "an unavailable or unrelated "
                            "sequence flow."
                        ),
                        element_id=component.component_id,
                    )

            if default_counts[component.component_id] > 1:

                self._add_warning(
                    warnings,
                    code="MULTIPLE_DEFAULT_ROUTES",
                    message=(
                        "Multiple default routes were " "detected for one component."
                    ),
                    element_id=component.component_id,
                )

    # ======================================
    # Execution Adjacency Indexes
    # ======================================

    def _build_execution_indexes(
        self,
        components: dict[str, IntegrationComponent],
        edges: list[GraphEdge],
    ) -> tuple[
        dict[str, list[str]],
        dict[str, list[str]],
    ]:

        outgoing = {component_id: [] for component_id in components}

        incoming = {component_id: [] for component_id in components}

        for edge in edges:

            if edge.edge_type not in self.EXECUTION_EDGE_TYPES:

                continue

            if edge.source_ref not in components or edge.target_ref not in components:

                continue

            outgoing[edge.source_ref].append(edge.target_ref)

            incoming[edge.target_ref].append(edge.source_ref)

        return outgoing, incoming

    # ======================================
    # Start Event Identification
    # ======================================

    @staticmethod
    def _find_start_nodes(
        components: dict[str, IntegrationComponent],
    ) -> tuple[str, ...]:

        return tuple(
            sorted(
                component.component_id
                for component in components.values()
                if component.bpmn_type == "startEvent"
            )
        )

    # ======================================
    # End Event Identification
    # ======================================

    @staticmethod
    def _find_end_nodes(
        components: dict[str, IntegrationComponent],
    ) -> tuple[str, ...]:

        return tuple(
            sorted(
                component.component_id
                for component in components.values()
                if component.bpmn_type == "endEvent"
            )
        )

    # ======================================
    # Cycle Detection
    # ======================================

    @staticmethod
    def _detect_cycles(
        components: dict[str, IntegrationComponent],
        outgoing: dict[str, list[str]],
        incoming: dict[str, list[str]],
    ) -> bool:
        """
        Detect directed sequence-flow cycles using
        Kahn's topological sorting algorithm.

        Iterative implementation avoids recursion
        depth problems and infinite traversal.
        """

        if not components:

            return False

        in_degree = {
            component_id: len(incoming.get(component_id, []))
            for component_id in components
        }

        queue = deque(
            component_id for component_id, degree in in_degree.items() if degree == 0
        )

        processed_count = 0

        while queue:

            current = queue.popleft()

            processed_count += 1

            for target in outgoing.get(current, []):

                in_degree[target] -= 1

                if in_degree[target] == 0:

                    queue.append(target)

        return processed_count != len(components)

    # ======================================
    # Branch Detection
    # ======================================

    @staticmethod
    def _detect_branches(
        outgoing: dict[str, list[str]],
    ) -> bool:
        """
        Detect two or more outgoing sequence flows.

        Distinct routes to the same target are
        retained as separate branches.
        """

        return any(len(targets) > 1 for targets in outgoing.values())

    # ======================================
    # Disconnected Node Detection
    # ======================================

    @staticmethod
    def _find_disconnected_nodes(
        flow: ParsedIntegrationFlow,
        components: dict[str, IntegrationComponent],
        edges: list[GraphEdge],
    ) -> tuple[str, ...]:

        connected_nodes = set()

        relevant_edge_types = {
            "sequence_flow",
            "message_flow",
            "boundary_attachment",
            "process_call",
            "process_association",
        }

        for edge in edges:

            if edge.edge_type not in relevant_edge_types:

                continue

            connected_nodes.add(edge.source_ref)

            connected_nodes.add(edge.target_ref)

        candidates = set(components)

        candidates.update(
            participant.participant_id for participant in flow.participants
        )

        # Event-triggered subprocess containers
        # need not have normal sequence connections.

        for process in flow.processes:

            for subprocess in process.subprocesses:

                if subprocess.triggered_by_event or subprocess.is_exception_subprocess:

                    candidates.discard(subprocess.subprocess_id)

        return tuple(sorted(candidates - connected_nodes))

    # ======================================
    # Reachability Validation
    # ======================================

    def _validate_reachability(
        self,
        components: dict[str, IntegrationComponent],
        outgoing: dict[str, list[str]],
        warnings: list[ParserWarning],
    ) -> None:
        """
        Identify nodes that cannot be reached
        from explicit start or boundary events
        within their local BPMN execution scope.
        """

        scopes = defaultdict(list)

        for component in components.values():

            scope = (
                component.process_id,
                component.parent_subprocess_id,
            )

            scopes[scope].append(component)

        for scope_components in scopes.values():

            entry_nodes = [
                component.component_id
                for component in scope_components
                if component.bpmn_type
                in {
                    "startEvent",
                    "boundaryEvent",
                }
            ]

            if not entry_nodes:

                # Do not invent an entry point.

                continue

            visited = set(entry_nodes)

            queue = deque(entry_nodes)

            while queue:

                current = queue.popleft()

                for target in outgoing.get(current, []):

                    if target in visited:

                        continue

                    visited.add(target)

                    queue.append(target)

            for component in scope_components:

                if component.component_id in visited:

                    continue

                if component.bpmn_type in self.SUBPROCESS_TYPES:

                    # Event subprocesses may be activated
                    # without normal sequence flows.

                    continue

                self._add_warning(
                    warnings,
                    code="UNREACHABLE_SEQUENCE_COMPONENT",
                    message=(
                        "A component is not reachable "
                        "from an explicit start or boundary "
                        "event through local sequence flows."
                    ),
                    element_id=component.component_id,
                    severity=WarningSeverity.INFO,
                )

    # ======================================
    # Process Event Validation
    # ======================================

    def _validate_process_events(
        self,
        flow: ParsedIntegrationFlow,
        warnings: list[ParserWarning],
    ) -> None:

        for process in flow.processes:

            top_level_components = [
                component
                for component in process.components
                if component.parent_subprocess_id is None
            ]

            if not top_level_components:

                self._add_warning(
                    warnings,
                    code="EMPTY_INTEGRATION_PROCESS",
                    message=(
                        "An integration process contains "
                        "no recognized processing components."
                    ),
                    element_id=process.process_id,
                )

                continue

            has_start_event = any(
                component.bpmn_type == "startEvent"
                for component in top_level_components
            )

            has_end_event = any(
                component.bpmn_type == "endEvent" for component in top_level_components
            )

            if not has_start_event:

                self._add_warning(
                    warnings,
                    code="NO_EXPLICIT_START_EVENT",
                    message=("No explicit top-level start " "event was detected."),
                    element_id=process.process_id,
                    severity=WarningSeverity.INFO,
                )

            if not has_end_event:

                self._add_warning(
                    warnings,
                    code="NO_EXPLICIT_END_EVENT",
                    message=("No explicit top-level end " "event was detected."),
                    element_id=process.process_id,
                    severity=WarningSeverity.INFO,
                )

    # ======================================
    # Graph Node Registration
    # ======================================

    def _register_node(
        self,
        nodes: dict[str, GraphNode],
        node: GraphNode,
    ) -> None:

        if node.node_id in nodes:

            raise GraphBuilderError("Duplicate graph node identifier.")

        if len(nodes) >= self.MAX_GRAPH_NODES:

            raise GraphBuilderError("Maximum graph node limit exceeded.")

        nodes[node.node_id] = node

    # ======================================
    # Graph Edge Registration
    # ======================================

    def _register_edge(
        self,
        edge: GraphEdge,
        nodes: dict[str, GraphNode],
        edges: list[GraphEdge],
        registered_edges: set[str],
    ) -> None:

        if edge.edge_id in registered_edges:

            raise GraphBuilderError("Duplicate graph edge identifier.")

        if len(edges) >= self.MAX_GRAPH_EDGES:

            raise GraphBuilderError("Maximum graph edge limit exceeded.")

        if edge.source_ref not in nodes or edge.target_ref not in nodes:

            raise GraphBuilderError("Graph edge contains an unresolved endpoint.")

        registered_edges.add(edge.edge_id)

        edges.append(edge)

    # ======================================
    # Bounded Warning Registration
    # ======================================

    def _add_warning(
        self,
        warnings: list[ParserWarning],
        *,
        code: str,
        message: str,
        element_id: str | None = None,
        severity: WarningSeverity = WarningSeverity.WARNING,
    ) -> None:

        if len(warnings) >= self.MAX_GRAPH_WARNINGS:

            if not warnings or (warnings[-1].code != "GRAPH_WARNING_LIMIT"):

                warnings.append(
                    ParserWarning(
                        code="GRAPH_WARNING_LIMIT",
                        message=(
                            "Additional graph diagnostics "
                            "were omitted because the "
                            "warning limit was reached."
                        ),
                    )
                )

            return

        warnings.append(
            ParserWarning(
                code=code,
                message=message,
                element_id=element_id,
                severity=severity,
            )
        )

    # ======================================
    # Public Graph Query Methods
    # ======================================

    @staticmethod
    def get_outgoing_edges(
        graph: ExecutionGraph,
        node_id: str,
        *,
        edge_type: str | None = None,
    ) -> tuple[GraphEdge, ...]:

        return tuple(
            edge
            for edge in graph.edges
            if edge.source_ref == node_id
            and (edge_type is None or edge.edge_type == edge_type)
        )

    @staticmethod
    def get_incoming_edges(
        graph: ExecutionGraph,
        node_id: str,
        *,
        edge_type: str | None = None,
    ) -> tuple[GraphEdge, ...]:

        return tuple(
            edge
            for edge in graph.edges
            if edge.target_ref == node_id
            and (edge_type is None or edge.edge_type == edge_type)
        )

    @staticmethod
    def get_execution_edges(
        graph: ExecutionGraph,
    ) -> tuple[GraphEdge, ...]:

        return tuple(edge for edge in graph.edges if edge.edge_type == "sequence_flow")

    @staticmethod
    def get_message_edges(
        graph: ExecutionGraph,
    ) -> tuple[GraphEdge, ...]:

        return tuple(edge for edge in graph.edges if edge.edge_type == "message_flow")

    @staticmethod
    def get_branch_nodes(
        graph: ExecutionGraph,
    ) -> tuple[str, ...]:

        outgoing_counts = defaultdict(int)

        for edge in graph.edges:

            if edge.edge_type == "sequence_flow":

                outgoing_counts[edge.source_ref] += 1

        return tuple(
            sorted(node_id for node_id, count in outgoing_counts.items() if count > 1)
        )

    @staticmethod
    def get_merge_nodes(
        graph: ExecutionGraph,
    ) -> tuple[str, ...]:

        incoming_counts = defaultdict(int)

        for edge in graph.edges:

            if edge.edge_type == "sequence_flow":

                incoming_counts[edge.target_ref] += 1

        return tuple(
            sorted(node_id for node_id, count in incoming_counts.items() if count > 1)
        )

    @staticmethod
    def get_default_routes(
        graph: ExecutionGraph,
    ) -> tuple[GraphEdge, ...]:

        return tuple(
            edge
            for edge in graph.edges
            if edge.edge_type == "sequence_flow" and edge.is_default
        )

    @staticmethod
    def get_conditional_routes(
        graph: ExecutionGraph,
    ) -> tuple[GraphEdge, ...]:

        return tuple(
            edge
            for edge in graph.edges
            if edge.edge_type == "sequence_flow" and edge.is_conditional
        )

    @staticmethod
    def get_reachable_nodes(
        graph: ExecutionGraph,
        start_node_id: str,
    ) -> tuple[str, ...]:
        """
        Return nodes reachable through sequence flows.

        This is a bounded graph traversal, not a
        prediction of runtime execution order.
        """

        node_ids = {node.node_id for node in graph.nodes}

        if start_node_id not in node_ids:

            raise GraphBuilderError("Requested graph node does not exist.")

        adjacency = defaultdict(list)

        for edge in graph.edges:

            if edge.edge_type == "sequence_flow":

                adjacency[edge.source_ref].append(edge.target_ref)

        visited = {start_node_id}

        traversal = []

        queue = deque([start_node_id])

        while queue:

            current = queue.popleft()

            traversal.append(current)

            for target in adjacency.get(current, []):

                if target in visited:

                    continue

                visited.add(target)

                queue.append(target)

        return tuple(traversal)
