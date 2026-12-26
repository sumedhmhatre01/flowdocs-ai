"""
FlowDocs AI - Documentation DOCX Service

Converts generalized integration explanations
and validated technical documentation into
a single editable Microsoft Word document.
"""

import logging

from typing import Sequence

from app.parsers.models import (
    ParsedIntegrationFlow,
)

from app.services.documentation_storage_service import (
    StoredDocumentation,
)

from app.services.documentation_pdf_service import (
    DocumentationPDFService,
    DocumentationPDFError,
)

from app.services.docx_export_service import (
    DOCXExportService,
    DOCXExportError,
)

logger = logging.getLogger(__name__)


# ==========================================
# Documentation DOCX Exception
# ==========================================


class DocumentationDOCXError(Exception):
    """Raised when documentation DOCX conversion fails."""


# ==========================================
# Documentation DOCX Service
# ==========================================


class DocumentationDOCXService:
    """Generate combined integration documentation DOCX."""

    # ======================================
    # Constructor
    # ======================================

    def __init__(self):

        self.documentation_service = DocumentationPDFService()

        self.docx_export_service = DOCXExportService()

        logger.info("Documentation DOCX service " "initialized successfully.")

    # ======================================
    # Generate Combined Documentation DOCX
    # ======================================

    def generate(
        self,
        stored: StoredDocumentation,
        flows: Sequence[ParsedIntegrationFlow],
    ) -> bytes:
        """
        Generate a single editable Word document
        containing generalized explanations and
        detailed technical documentation.
        """

        try:

            # ==================================
            # Prepare Validated Documentation
            # ==================================

            sections = self.documentation_service.prepare_sections(
                stored=stored,
                flows=flows,
            )

            # ==================================
            # Generate DOCX
            # ==================================

            docx_content = self.docx_export_service.generate(
                title=("SAP CPI Integration Documentation"),
                sections=sections,
            )

            logger.info(
                "Combined documentation DOCX "
                "generated successfully. "
                "Integration flows: %d, "
                "Size: %d bytes.",
                len(stored.documentation.integration_flows),
                len(docx_content),
            )

            return docx_content

        except DocumentationPDFError as exc:

            logger.error("Documentation preparation " "for DOCX export failed.")

            raise DocumentationDOCXError(
                "Unable to prepare integration " "documentation for DOCX export."
            ) from exc

        except DOCXExportError as exc:

            logger.error("Documentation DOCX rendering failed.")

            raise DocumentationDOCXError(
                "Unable to generate integration " "documentation DOCX."
            ) from exc
