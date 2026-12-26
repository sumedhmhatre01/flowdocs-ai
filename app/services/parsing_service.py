"""
FlowDocs AI - Integration Parsing Service

Coordinates the complete SAP CPI parsing pipeline.

Responsibilities:

- Process validated integration artifacts
- Extract BPMN structures
- Identify adapters and integration components
- Discover supporting resources
- Resolve execution relationships
- Generate structured analysis results
- Protect temporary workspaces during parsing

This service does not invoke AI providers,
execute scripts or generate documentation.
"""

from __future__ import annotations

import logging

from time import perf_counter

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
    ParsedIntegrationFlow,
)

from app.services.upload_service import (
    UploadResult,
)

from app.services.workspace_service import (
    Workspace,
    WorkspaceError,
    WorkspaceService,
)

logger = logging.getLogger(__name__)


# ==========================================
# Parsing Service Exception
# ==========================================


class ParsingServiceError(Exception):
    """
    Raised when integration analysis
    cannot be completed.
    """

    def __init__(
        self,
        message: str,
        *,
        code: str = "PARSING_ERROR",
    ) -> None:

        super().__init__(message)

        self.message = message

        self.code = code


# ==========================================
# Integration Parsing Service
# ==========================================


class ParsingService:
    """
    Coordinate SAP CPI integration parsing
    and structured analysis.
    """

    MAX_INTEGRATION_FLOWS = 500

    MAX_TOTAL_COMPONENTS = 50000

    MAX_TOTAL_GRAPH_NODES = 100000

    MAX_TOTAL_GRAPH_EDGES = 200000

    MAX_TOTAL_RESOURCES = 10000

    MAX_TOTAL_PARAMETERS = 10000

    # ======================================
    # Constructor
    # ======================================

    def __init__(
        self,
        workspace_service: WorkspaceService,
    ) -> None:

        if not isinstance(
            workspace_service,
            WorkspaceService,
        ):

            raise TypeError("A valid workspace service is required.")

        self.workspace_service = workspace_service

        self.bpmn_parser = BPMNParser()

        self.component_parser = ComponentParser()

        self.resource_parser = ResourceParser()

        self.graph_builder = GraphBuilder()

        logger.info("Integration parsing service initialized.")

    # ======================================
    # Main Parsing Pipeline
    # ======================================

    def parse_upload(
        self,
        upload_result: UploadResult,
    ) -> tuple[ParsedIntegrationFlow, ...]:
        """
        Process all validated integration flows
        belonging to an uploaded artifact.

        Returns an immutable collection of
        structured integration flow models.
        """

        if not isinstance(
            upload_result,
            UploadResult,
        ):

            raise ParsingServiceError(
                "A validated upload result is required.",
                code="INVALID_UPLOAD_RESULT",
            )

        started_at = perf_counter()

        workspace_id = upload_result.workspace_id

        try:

            with self.workspace_service.workspace_operation(workspace_id) as workspace:

                self._validate_workspace(
                    workspace,
                    upload_result,
                )

                flows = upload_result.artifact_validation_result.flows

                self._validate_flow_collection(flows)

                logger.info(
                    "Integration parsing started. " "Integration flows: %d.",
                    len(flows),
                )

                parsed_flows = []

                processed_ids = set()

                totals = {
                    "components": 0,
                    "graph_nodes": 0,
                    "graph_edges": 0,
                    "resources": 0,
                    "parameters": 0,
                }

                for position, validated_flow in enumerate(
                    flows,
                    start=1,
                ):

                    self._ensure_workspace_active(workspace)

                    flow_id = validated_flow.flow_id

                    if flow_id in processed_ids:

                        raise ParsingServiceError(
                            "Duplicate integration flow " "identifier detected.",
                            code="DUPLICATE_FLOW_ID",
                        )

                    processed_ids.add(flow_id)

                    self._validate_source_root(
                        validated_flow.source_root,
                        workspace,
                    )

                    logger.info(
                        "Processing integration flow " "%d of %d.",
                        position,
                        len(flows),
                    )

                    parsed_flow = self._parse_flow(validated_flow)

                    self._validate_parsed_flow(
                        parsed_flow,
                        expected_flow_id=flow_id,
                    )

                    self._update_totals(
                        totals,
                        parsed_flow,
                    )

                    self._validate_analysis_limits(totals)

                    parsed_flows.append(parsed_flow)

                self._ensure_workspace_active(workspace)

                results = tuple(parsed_flows)

                elapsed_ms = (perf_counter() - started_at) * 1000

                total_warnings = sum(len(flow.warnings) for flow in results)

                logger.info(
                    "Integration parsing completed. "
                    "Flows: %d, Components: %d, "
                    "Resources: %d, Parameters: %d, "
                    "Graph nodes: %d, Graph edges: %d, "
                    "Warnings: %d, Duration: %.2f ms.",
                    len(results),
                    totals["components"],
                    totals["resources"],
                    totals["parameters"],
                    totals["graph_nodes"],
                    totals["graph_edges"],
                    total_warnings,
                    elapsed_ms,
                )

                return results

        except ParsingServiceError:

            raise

        except WorkspaceError as exc:

            logger.warning("Workspace unavailable during parsing.")

            raise ParsingServiceError(
                "The temporary integration workspace " "is unavailable or has expired.",
                code="WORKSPACE_UNAVAILABLE",
            ) from exc

        except (
            OSError,
            RuntimeError,
        ) as exc:

            logger.error(
                "Integration parsing infrastructure " "failure. Error type: %s.",
                type(exc).__name__,
            )

            raise ParsingServiceError(
                "Unable to access integration resources.",
                code="PARSING_INFRASTRUCTURE_ERROR",
            ) from exc

        except Exception as exc:

            logger.error(
                "Unexpected integration parsing failure. " "Error type: %s.",
                type(exc).__name__,
            )

            raise ParsingServiceError(
                "An unexpected integration analysis " "error occurred.",
                code="INTERNAL_PARSING_ERROR",
            ) from exc

    # ======================================
    # Individual Integration Flow Parsing
    # ======================================

    def _parse_flow(
        self,
        validated_flow,
    ) -> ParsedIntegrationFlow:
        """
        Execute all parsing stages for
        one validated integration flow.
        """

        try:

            # Stage 1 - BPMN parsing.

            parsed_flow = self.bpmn_parser.parse(
                validated_flow.artifact,
                flow_id=validated_flow.flow_id,
                source_artifact_id=(validated_flow.source_artifact_id),
            )

            logger.debug("BPMN extraction completed.")

            # Stage 2 - Adapter and component
            # identification.

            enriched_flow = self.component_parser.parse(parsed_flow)

            logger.debug("Component identification completed.")

            # Stage 3 - Resource discovery
            # and parameter extraction.

            resource_flow = self.resource_parser.parse(
                enriched_flow,
                source_root=validated_flow.source_root,
            )

            logger.debug("Resource discovery completed.")

            # Stage 4 - Execution graph
            # construction.

            completed_flow = self.graph_builder.build(resource_flow)

            logger.debug("Execution graph construction completed.")

            return completed_flow

        except BPMNParserError as exc:

            logger.warning("BPMN parsing failed.")

            raise ParsingServiceError(
                "Unable to interpret the integration " "process definition.",
                code="BPMN_PARSING_ERROR",
            ) from exc

        except ComponentParserError as exc:

            logger.warning("Component parsing failed.")

            raise ParsingServiceError(
                "Unable to identify integration " "components.",
                code="COMPONENT_PARSING_ERROR",
            ) from exc

        except ResourceParserError as exc:

            logger.warning("Resource parsing failed.")

            raise ParsingServiceError(
                "Unable to analyze integration " "supporting resources.",
                code="RESOURCE_PARSING_ERROR",
            ) from exc

        except GraphBuilderError as exc:

            logger.warning("Execution graph construction failed.")

            raise ParsingServiceError(
                "Unable to construct integration " "execution relationships.",
                code="GRAPH_BUILDING_ERROR",
            ) from exc

    # ======================================
    # Workspace Validation
    # ======================================

    def _validate_workspace(
        self,
        workspace: Workspace,
        upload_result: UploadResult,
    ) -> None:

        if workspace.workspace_id != upload_result.workspace_id:

            raise ParsingServiceError(
                "Workspace identity mismatch.",
                code="WORKSPACE_IDENTITY_MISMATCH",
            )

        if workspace.root_path != upload_result.workspace.root_path:

            raise ParsingServiceError(
                "Workspace location mismatch.",
                code="WORKSPACE_LOCATION_MISMATCH",
            )

        self._ensure_workspace_active(workspace)

    # ======================================
    # Workspace Expiration Protection
    # ======================================

    def _ensure_workspace_active(
        self,
        workspace: Workspace,
    ) -> None:

        if self.workspace_service.is_expired(workspace):

            raise ParsingServiceError(
                "The integration workspace expired " "during analysis.",
                code="WORKSPACE_EXPIRED",
            )

    # ======================================
    # Artifact Source Validation
    # ======================================

    @staticmethod
    def _validate_source_root(
        source_root,
        workspace: Workspace,
    ) -> None:

        if not source_root.is_absolute():

            raise ParsingServiceError(
                "Invalid integration artifact location.",
                code="INVALID_ARTIFACT_LOCATION",
            )

        if source_root.is_symlink():

            raise ParsingServiceError(
                "Linked artifact directories " "are not permitted.",
                code="UNSAFE_ARTIFACT_LOCATION",
            )

        is_junction = getattr(
            source_root,
            "is_junction",
            None,
        )

        if is_junction and is_junction():

            raise ParsingServiceError(
                "Artifact junctions are not permitted.",
                code="UNSAFE_ARTIFACT_LOCATION",
            )

        if not source_root.is_dir():

            raise ParsingServiceError(
                "The integration artifact directory " "is unavailable.",
                code="ARTIFACT_DIRECTORY_MISSING",
            )

        resolved_source = source_root.resolve(strict=True)

        extracted_root = workspace.extracted_path.resolve(strict=True)

        if resolved_source != source_root or not resolved_source.is_relative_to(
            extracted_root
        ):

            raise ParsingServiceError(
                "The integration artifact is outside "
                "the validated extraction directory.",
                code="ARTIFACT_BOUNDARY_VIOLATION",
            )

    # ======================================
    # Integration Collection Validation
    # ======================================

    def _validate_flow_collection(
        self,
        flows,
    ) -> None:

        if not flows:

            raise ParsingServiceError(
                "No validated integration flows " "are available.",
                code="NO_INTEGRATION_FLOWS",
            )

        if len(flows) > self.MAX_INTEGRATION_FLOWS:

            raise ParsingServiceError(
                "The number of integration flows " "exceeds the supported limit.",
                code="FLOW_LIMIT_EXCEEDED",
            )

    # ======================================
    # Parsed Integration Validation
    # ======================================

    @staticmethod
    def _validate_parsed_flow(
        flow: ParsedIntegrationFlow,
        *,
        expected_flow_id: str,
    ) -> None:

        if not isinstance(
            flow,
            ParsedIntegrationFlow,
        ):

            raise ParsingServiceError(
                "The parser returned an invalid model.",
                code="INVALID_PARSER_RESULT",
            )

        if flow.flow_id != expected_flow_id:

            raise ParsingServiceError(
                "Integration flow identity was " "not preserved.",
                code="FLOW_IDENTITY_MISMATCH",
            )

        if flow.execution_graph is None:

            raise ParsingServiceError(
                "The execution graph is unavailable.",
                code="EXECUTION_GRAPH_MISSING",
            )

        graph = flow.execution_graph

        node_ids = {node.node_id for node in graph.nodes}

        if len(node_ids) != len(graph.nodes):

            raise ParsingServiceError(
                "Duplicate execution graph nodes " "were detected.",
                code="DUPLICATE_GRAPH_NODES",
            )

        edge_ids = set()

        for edge in graph.edges:

            if edge.edge_id in edge_ids:

                raise ParsingServiceError(
                    "Duplicate execution graph edges " "were detected.",
                    code="DUPLICATE_GRAPH_EDGES",
                )

            edge_ids.add(edge.edge_id)

            if edge.source_ref not in node_ids or edge.target_ref not in node_ids:

                raise ParsingServiceError(
                    "An execution relationship contains " "an invalid endpoint.",
                    code="INVALID_GRAPH_ENDPOINT",
                )

    # ======================================
    # Combined Analysis Statistics
    # ======================================

    @staticmethod
    def _update_totals(
        totals: dict[str, int],
        flow: ParsedIntegrationFlow,
    ) -> None:

        totals["components"] += flow.total_components

        totals["resources"] += len(flow.resources)

        totals["parameters"] += len(flow.parameters)

        totals["graph_nodes"] += len(flow.execution_graph.nodes)

        totals["graph_edges"] += len(flow.execution_graph.edges)

    # ======================================
    # Aggregate Analysis Limits
    # ======================================

    def _validate_analysis_limits(
        self,
        totals: dict[str, int],
    ) -> None:

        limits = {
            "components": self.MAX_TOTAL_COMPONENTS,
            "graph_nodes": self.MAX_TOTAL_GRAPH_NODES,
            "graph_edges": self.MAX_TOTAL_GRAPH_EDGES,
            "resources": self.MAX_TOTAL_RESOURCES,
            "parameters": self.MAX_TOTAL_PARAMETERS,
        }

        for category, maximum in limits.items():

            if totals[category] > maximum:

                raise ParsingServiceError(
                    "The combined integration analysis "
                    "exceeds the supported processing limits.",
                    code="ANALYSIS_LIMIT_EXCEEDED",
                )

    # ======================================
    # Public Analysis Summary
    # ======================================

    @staticmethod
    def build_summary(
        flows: tuple[ParsedIntegrationFlow, ...],
    ) -> dict:
        """
        Produce a metadata-only summary.

        Raw SAP properties, script contents,
        parameter values and filesystem paths
        are not included.
        """

        if not flows:

            raise ParsingServiceError(
                "Integration analysis is unavailable.",
                code="EMPTY_ANALYSIS",
            )

        if any(
            not isinstance(flow, ParsedIntegrationFlow) or flow.execution_graph is None
            for flow in flows
        ):

            raise ParsingServiceError(
                "Incomplete integration analysis.",
                code="INCOMPLETE_ANALYSIS",
            )

        return {
            "integration_flows": len(flows),
            "processes": sum(flow.total_processes for flow in flows),
            "participants": sum(flow.total_participants for flow in flows),
            "components": sum(flow.total_components for flow in flows),
            "adapters": sum(flow.total_adapters for flow in flows),
            "sequence_flows": sum(flow.total_sequence_flows for flow in flows),
            "message_flows": sum(len(flow.message_flows) for flow in flows),
            "subprocesses": sum(
                len(process.subprocesses)
                for flow in flows
                for process in flow.processes
            ),
            "resources": sum(len(flow.resources) for flow in flows),
            "parameters": sum(len(flow.parameters) for flow in flows),
            "graph_nodes": sum(len(flow.execution_graph.nodes) for flow in flows),
            "graph_edges": sum(len(flow.execution_graph.edges) for flow in flows),
            "disconnected_nodes": sum(
                len(flow.execution_graph.disconnected_node_ids) for flow in flows
            ),
            "unresolved_references": sum(
                len(flow.execution_graph.unresolved_references) for flow in flows
            ),
            "has_cycles": any(flow.execution_graph.has_cycles for flow in flows),
            "has_branches": any(flow.execution_graph.has_branches for flow in flows),
            "warning_count": sum(len(flow.warnings) for flow in flows),
            "has_warnings": any(bool(flow.warnings) for flow in flows),
        }
