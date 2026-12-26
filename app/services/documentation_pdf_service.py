"""
FlowDocs AI - Documentation PDF Service

Converts generalized integration explanations
and validated technical documentation into
a single professional PDF document.
"""

import logging

from datetime import timedelta, timezone

from typing import Sequence

from app.parsers.models import (
    ParsedIntegrationFlow,
)

from app.services.documentation_storage_service import (
    StoredDocumentation,
)

from app.services.pdf_export_service import (
    PDFExportError,
    PDFExportService,
    PDFSection,
)

logger = logging.getLogger(__name__)


# ==========================================
# Indian Standard Time
# ==========================================


IST = timezone(
    timedelta(hours=5, minutes=30),
    name="IST",
)


# ==========================================
# Documentation PDF Exception
# ==========================================


class DocumentationPDFError(Exception):
    """Raised when documentation PDF conversion fails."""


# ==========================================
# Documentation PDF Service
# ==========================================


class DocumentationPDFService:
    """Generate combined integration documentation PDF."""

    # ======================================
    # Generalized Explanation Section Order
    # ======================================

    GENERAL_SECTION_ORDER = (
        "introduction",
        "purpose",
        "systems_involved",
        "working_principle",
        "step_by_step_workflow",
        "data_handling",
        "decision_making",
        "data_transformation",
        "error_handling",
        "business_use_cases",
        "overall_summary",
    )

    # ======================================
    # Generalized Explanation Section Titles
    # ======================================

    GENERAL_SECTION_TITLES = {
        "introduction": "Integration Introduction",
        "purpose": "Integration Purpose",
        "systems_involved": "Systems Involved",
        "working_principle": "Working Principle",
        "step_by_step_workflow": "Step-by-Step Workflow",
        "data_handling": "Data Handling",
        "decision_making": "Decision Making",
        "data_transformation": "Data Transformation",
        "error_handling": "Error Handling",
        "business_use_cases": "Potential Business Use Cases",
        "overall_summary": "Overall Summary",
    }

    # ======================================
    # Technical Documentation Section Order
    # ======================================

    SECTION_ORDER = (
        "overview",
        "architecture",
        "connectivity",
        "message_processing",
        "routing",
        "transformations",
        "exception_handling",
        "resources",
        "configuration",
        "security",
        "limitations",
    )

    # ======================================
    # Technical Documentation Section Titles
    # ======================================

    SECTION_TITLES = {
        "overview": "Integration Overview",
        "architecture": "Integration Architecture",
        "connectivity": "Connectivity and Adapters",
        "message_processing": "Message Processing",
        "routing": "Routing and Decision Logic",
        "transformations": "Data Transformations",
        "exception_handling": "Exception Handling",
        "resources": "Supporting Resources",
        "configuration": "Integration Configuration",
        "security": "Security Considerations",
        "limitations": "Limitations and Unknown Information",
    }

    # ======================================
    # Statement Classification Labels
    # ======================================

    CLASSIFICATION_LABELS = {
        "observed": "Observed",
        "inferred": "Inferred",
        "unavailable": "Unavailable",
    }

    # ======================================
    # Constructor
    # ======================================

    def __init__(self):

        self.pdf_export_service = PDFExportService()

        logger.info("Combined documentation PDF " "service initialized.")

    # ======================================
    # Generate Combined Documentation PDF
    # ======================================

    def generate(
        self,
        stored: StoredDocumentation,
        flows: Sequence[ParsedIntegrationFlow],
    ) -> bytes:
        """
        Generate a single PDF containing both
        generalized and technical documentation.
        """

        self._validate_inputs(
            stored=stored,
            flows=flows,
        )

        try:

            sections = self._build_sections(
                stored=stored,
                flows=flows,
            )

            pdf_content = self.pdf_export_service.generate(
                title="SAP CPI Integration Documentation",
                sections=sections,
            )

            logger.info(
                "Combined documentation PDF "
                "generated successfully. "
                "Integration flows: %d, Size: %d bytes.",
                len(stored.documentation.integration_flows),
                len(pdf_content),
            )

            return pdf_content

        except PDFExportError as exc:

            logger.error("Combined documentation PDF " "rendering failed.")

            raise DocumentationPDFError(
                "Unable to generate integration " "documentation PDF."
            ) from exc

        # ======================================

    # Prepare Shared Documentation Sections
    # ======================================

    def prepare_sections(
        self,
        stored: StoredDocumentation,
        flows: Sequence[ParsedIntegrationFlow],
    ) -> list[PDFSection]:
        """
        Prepare validated combined documentation
        sections for PDF and DOCX exports.
        """

        self._validate_inputs(
            stored=stored,
            flows=flows,
        )

        return self._build_sections(
            stored=stored,
            flows=flows,
        )

    # ======================================
    # Validate Input
    # ======================================

    @staticmethod
    def _validate_inputs(
        stored: StoredDocumentation,
        flows: Sequence[ParsedIntegrationFlow],
    ) -> None:

        if not isinstance(
            stored,
            StoredDocumentation,
        ):

            raise DocumentationPDFError("Invalid stored documentation.")

        if not isinstance(flows, (list, tuple)) or not flows:

            raise DocumentationPDFError("Integration analysis is unavailable.")

        for flow in flows:

            if not isinstance(
                flow,
                ParsedIntegrationFlow,
            ):

                raise DocumentationPDFError("Invalid integration analysis model.")

        flow_ids = {flow.flow_id for flow in flows}

        if len(flow_ids) != len(flows):

            raise DocumentationPDFError("Duplicate integration flow identifiers.")

        matched_flow_ids = set()

        # ==================================
        # Validate Documentation References
        # ==================================

        for flow_documentation in stored.documentation.integration_flows:

            mapping = stored.private_alias_mapping.get(flow_documentation.flow_id)

            if not mapping:

                raise DocumentationPDFError(
                    "Documentation source mapping " "is missing."
                )

            original_flow_id = mapping.get("original_flow_id")

            if original_flow_id not in flow_ids:

                raise DocumentationPDFError(
                    "Documentation does not match " "the current integration analysis."
                )

            if original_flow_id in matched_flow_ids:

                raise DocumentationPDFError(
                    "Duplicate documentation " "source reference."
                )

            matched_flow_ids.add(original_flow_id)

        if matched_flow_ids != flow_ids:

            raise DocumentationPDFError(
                "Documentation does not cover " "all integration flows."
            )

    # ======================================
    # Build Combined PDF Sections
    # ======================================

    def _build_sections(
        self,
        stored: StoredDocumentation,
        flows: Sequence[ParsedIntegrationFlow],
    ) -> list[PDFSection]:

        sections: list[PDFSection] = []

        source_flows = {flow.flow_id: flow for flow in flows}

        # ==================================
        # Document Summary
        # ==================================

        sections.append(
            self._build_document_summary(
                stored=stored,
            )
        )

        # ==================================
        # Documentation Classification Guide
        # ==================================

        sections.append(self._build_classification_guide())

        # ==================================
        # Individual Integration Flows
        # ==================================

        for index, flow_documentation in enumerate(
            stored.documentation.integration_flows,
            start=1,
        ):

            mapping = stored.private_alias_mapping[flow_documentation.flow_id]

            original_flow_id = mapping["original_flow_id"]

            original_flow = source_flows[original_flow_id]

            flow_name = original_flow.name or original_flow.file_name

            flow_version = original_flow.version or "Not available"

            # ==================================
            # Integration Flow Information
            # ==================================

            sections.append(
                PDFSection(
                    title=f"Integration Flow {index}",
                    paragraphs=(
                        f"Name: {flow_name}",
                        f"Version: {flow_version}",
                    ),
                )
            )

            # ==================================
            # Part A - Generalized Explanation
            # ==================================

            sections.append(
                PDFSection(
                    title=("Part A - Generalized " "iFlow Explanation"),
                    paragraphs=(
                        (
                            "An understandable explanation "
                            "of the integration flow, its "
                            "purpose and identified behavior."
                        ),
                    ),
                )
            )

            sections.extend(self._build_general_sections(flow_documentation))

            # ==================================
            # Part B - Technical Documentation
            # ==================================

            sections.append(
                PDFSection(
                    title=("Part B - Technical Documentation"),
                    paragraphs=(
                        (
                            "Detailed technical information "
                            "derived from the available "
                            "integration analysis."
                        ),
                    ),
                )
            )

            sections.extend(self._build_technical_sections(flow_documentation))

        return sections

    # ======================================
    # Build Generalized Explanation Sections
    # ======================================

    def _build_general_sections(
        self,
        flow_documentation,
    ) -> list[PDFSection]:
        """Build simple integration explanation sections."""

        sections: list[PDFSection] = []

        section_lookup = {
            section.section_type: section
            for section in flow_documentation.general_explanation
        }

        for section_type in self.GENERAL_SECTION_ORDER:

            if section_type not in section_lookup:

                raise DocumentationPDFError(
                    "Required generalized explanation " "section is missing."
                )

            explanation_section = section_lookup[section_type]

            paragraphs = []

            for statement in explanation_section.statements:

                classification = self.CLASSIFICATION_LABELS[statement.classification]

                paragraph = f"[{classification}] " f"{statement.text}"

                paragraphs.append(paragraph)

            sections.append(
                PDFSection(
                    title=(self.GENERAL_SECTION_TITLES[section_type]),
                    paragraphs=tuple(paragraphs),
                )
            )

        return sections

    # ======================================
    # Build Technical Documentation Sections
    # ======================================

    def _build_technical_sections(
        self,
        flow_documentation,
    ) -> list[PDFSection]:
        """Build detailed technical documentation sections."""

        sections: list[PDFSection] = []

        section_lookup = {
            section.section_type: section for section in flow_documentation.sections
        }

        for section_type in self.SECTION_ORDER:

            if section_type not in section_lookup:

                raise DocumentationPDFError(
                    "Required technical documentation " "section is missing."
                )

            documentation_section = section_lookup[section_type]

            paragraphs = []

            for statement in documentation_section.statements:

                classification = self.CLASSIFICATION_LABELS[statement.classification]

                paragraph = f"[{classification}] " f"{statement.text}"

                # ==============================
                # Include Technical Evidence
                # ==============================

                if statement.evidence_ids:

                    evidence = ", ".join(statement.evidence_ids)

                    paragraph += f"\nEvidence references: {evidence}"

                paragraphs.append(paragraph)

            sections.append(
                PDFSection(
                    title=(self.SECTION_TITLES[section_type]),
                    paragraphs=tuple(paragraphs),
                )
            )

        return sections

    # ======================================
    # Document Summary
    # ======================================

    @staticmethod
    def _build_document_summary(
        stored: StoredDocumentation,
    ) -> PDFSection:
        """Create document summary using IST."""

        generated_at = stored.generated_at.astimezone(IST).strftime(
            "%d %B %Y, %I:%M %p IST"
        )

        total_flows = len(stored.documentation.integration_flows)

        return PDFSection(
            title="Document Summary",
            paragraphs=(
                "Platform: SAP Cloud Integration",
                "Document Type: Integration Documentation",
                f"Total Integration Flows: {total_flows}",
                f"Documentation Generated: {generated_at}",
                (
                    "This document contains generalized "
                    "integration explanations and "
                    "AI-assisted technical documentation "
                    "generated from structured "
                    "integration analysis."
                ),
                (
                    "The documentation should be "
                    "reviewed before being used for "
                    "implementation, production deployment "
                    "or operational decisions."
                ),
            ),
        )

    # ======================================
    # Classification Guide
    # ======================================

    @staticmethod
    def _build_classification_guide() -> PDFSection:

        return PDFSection(
            title="Documentation Classification",
            paragraphs=(
                (
                    "Observed: Information directly "
                    "supported by integration analysis."
                ),
                (
                    "Inferred: Information derived from "
                    "available evidence that requires "
                    "further verification."
                ),
                (
                    "Unavailable: Information that "
                    "cannot be established from the "
                    "supplied integration artifacts."
                ),
                (
                    "Technical evidence references "
                    "are sanitized identifiers used "
                    "during documentation generation."
                ),
            ),
        )
