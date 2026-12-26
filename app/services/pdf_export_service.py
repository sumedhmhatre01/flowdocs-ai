"""
FlowDocs AI - PDF Export Service

Generates professionally formatted PDF documents
containing generalized integration explanations
and detailed technical documentation.
"""

import logging
import re

from dataclasses import dataclass

from datetime import (
    datetime,
    timedelta,
    timezone,
)

from io import BytesIO

from typing import Sequence

from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm

from reportlab.platypus import (
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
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
# PDF Export Exception
# ==========================================


class PDFExportError(Exception):
    """Raised when PDF generation fails."""


# ==========================================
# PDF Section Model
# ==========================================


@dataclass(frozen=True, slots=True)
class PDFSection:
    """Represents a section of the PDF document."""

    title: str

    paragraphs: tuple[str, ...]


# ==========================================
# PDF Export Service
# ==========================================


class PDFExportService:
    """Generate professional integration PDF documents."""

    MAX_SECTIONS = 1000

    MAX_PARAGRAPHS = 5000

    MAX_CONTENT_LENGTH = 500_000

    MAX_PDF_SIZE_BYTES = 15 * 1024 * 1024

    # ======================================
    # Document Colours
    # ======================================

    PRIMARY_COLOR = colors.HexColor("#2563EB")

    SECONDARY_COLOR = colors.HexColor("#7C3AED")

    HEADING_COLOR = colors.HexColor("#0F172A")

    TEXT_COLOR = colors.HexColor("#334155")

    MUTED_COLOR = colors.HexColor("#64748B")

    BORDER_COLOR = colors.HexColor("#E2E8F0")

    BACKGROUND_COLOR = colors.HexColor("#F8FAFC")

    GENERAL_BACKGROUND = colors.HexColor("#EFF6FF")

    TECHNICAL_BACKGROUND = colors.HexColor("#F5F3FF")

    GENERAL_HEADING_COLOR = colors.HexColor("#1D4ED8")

    TECHNICAL_HEADING_COLOR = colors.HexColor("#6D28D9")

    # ======================================
    # Service Initialization
    # ======================================

    def __init__(self):

        self.styles = self._create_styles()

        logger.info("PDF export service initialized successfully.")

    # ======================================
    # Create PDF Styles
    # ======================================

    def _create_styles(
        self,
    ) -> dict[str, ParagraphStyle]:

        return {
            # ==============================
            # Document Title
            # ==============================
            "title": ParagraphStyle(
                name="DocumentTitle",
                fontName="Helvetica-Bold",
                fontSize=26,
                leading=32,
                textColor=self.HEADING_COLOR,
                alignment=TA_LEFT,
                spaceAfter=12,
                splitLongWords=True,
            ),
            # ==============================
            # Document Subtitle
            # ==============================
            "subtitle": ParagraphStyle(
                name="DocumentSubtitle",
                fontName="Helvetica",
                fontSize=12,
                leading=18,
                textColor=self.MUTED_COLOR,
                spaceAfter=12,
                splitLongWords=True,
            ),
            # ==============================
            # Document Metadata
            # ==============================
            "metadata": ParagraphStyle(
                name="DocumentMetadata",
                fontName="Helvetica",
                fontSize=9,
                leading=14,
                textColor=self.MUTED_COLOR,
                spaceAfter=8,
                splitLongWords=True,
            ),
            # ==============================
            # Integration Flow Heading
            # ==============================
            "flow_heading": ParagraphStyle(
                name="IntegrationFlowHeading",
                fontName="Helvetica-Bold",
                fontSize=18,
                leading=24,
                textColor=self.HEADING_COLOR,
                backColor=self.BACKGROUND_COLOR,
                borderColor=self.BORDER_COLOR,
                borderWidth=0.7,
                borderPadding=9,
                spaceBefore=20,
                spaceAfter=14,
                keepWithNext=True,
                splitLongWords=True,
            ),
            # ==============================
            # Part A Heading
            # ==============================
            "general_part": ParagraphStyle(
                name="GeneralExplanationHeading",
                fontName="Helvetica-Bold",
                fontSize=16,
                leading=23,
                textColor=self.GENERAL_HEADING_COLOR,
                backColor=self.GENERAL_BACKGROUND,
                borderPadding=9,
                spaceBefore=18,
                spaceAfter=14,
                keepWithNext=True,
                splitLongWords=True,
            ),
            # ==============================
            # Part B Heading
            # ==============================
            "technical_part": ParagraphStyle(
                name="TechnicalDocumentationHeading",
                fontName="Helvetica-Bold",
                fontSize=16,
                leading=23,
                textColor=self.TECHNICAL_HEADING_COLOR,
                backColor=self.TECHNICAL_BACKGROUND,
                borderPadding=9,
                spaceBefore=18,
                spaceAfter=14,
                keepWithNext=True,
                splitLongWords=True,
            ),
            # ==============================
            # Standard Section Heading
            # ==============================
            "heading": ParagraphStyle(
                name="SectionHeading",
                fontName="Helvetica-Bold",
                fontSize=14,
                leading=20,
                textColor=self.PRIMARY_COLOR,
                spaceBefore=14,
                spaceAfter=9,
                keepWithNext=True,
                splitLongWords=True,
            ),
            # ==============================
            # Generalized Section Heading
            # ==============================
            "general_heading": ParagraphStyle(
                name="GeneralSectionHeading",
                fontName="Helvetica-Bold",
                fontSize=13,
                leading=19,
                textColor=self.GENERAL_HEADING_COLOR,
                spaceBefore=14,
                spaceAfter=9,
                keepWithNext=True,
                splitLongWords=True,
            ),
            # ==============================
            # Technical Section Heading
            # ==============================
            "technical_heading": ParagraphStyle(
                name="TechnicalSectionHeading",
                fontName="Helvetica-Bold",
                fontSize=13,
                leading=19,
                textColor=self.TECHNICAL_HEADING_COLOR,
                spaceBefore=14,
                spaceAfter=9,
                keepWithNext=True,
                splitLongWords=True,
            ),
            # ==============================
            # Document Body
            # ==============================
            "body": ParagraphStyle(
                name="SectionBody",
                fontName="Helvetica",
                fontSize=10,
                leading=16,
                textColor=self.TEXT_COLOR,
                spaceAfter=8,
                splitLongWords=True,
                allowWidows=0,
                allowOrphans=0,
            ),
        }

    # ======================================
    # Sanitize PDF Text
    # ======================================

    @staticmethod
    def _sanitize_text(
        value: str,
    ) -> str:
        """Escape untrusted text before rendering."""

        if not isinstance(value, str):

            raise PDFExportError("Invalid document text.")

        value = re.sub(
            r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]",
            "",
            value,
        )

        value = value.replace("\r\n", "\n").replace("\r", "\n")

        return escape(value).replace(
            "\n",
            "<br/>",
        )

    # ======================================
    # Format Documentation Statement
    # ======================================

    def _format_statement(
        self,
        value: str,
    ) -> str:
        """Apply predefined classification colours."""

        sanitized = self._sanitize_text(value)

        classification_styles = {
            "[Observed]": "#047857",
            "[Inferred]": "#B45309",
            "[Unavailable]": "#64748B",
        }

        for label, colour in classification_styles.items():

            if sanitized.startswith(label):

                remaining = sanitized[len(label) :]

                return (
                    f'<font color="{colour}">'
                    f"<b>{label}</b>"
                    "</font>"
                    f"{remaining}"
                )

        return sanitized

    # ======================================
    # Validate Document Input
    # ======================================

    def _validate_document(
        self,
        title: str,
        sections: Sequence[PDFSection],
    ) -> None:

        if not isinstance(title, str) or not title.strip():

            raise PDFExportError("Document title is required.")

        if len(title) > 500:

            raise PDFExportError("Document title is too long.")

        if not isinstance(sections, (list, tuple)) or not sections:

            raise PDFExportError("Document sections are required.")

        if len(sections) > self.MAX_SECTIONS:

            raise PDFExportError("Document contains too many sections.")

        total_length = len(title)

        total_paragraphs = 0

        for section in sections:

            if not isinstance(
                section,
                PDFSection,
            ):

                raise PDFExportError("Invalid PDF section.")

            if (
                not isinstance(section.title, str)
                or not section.title.strip()
                or len(section.title) > 500
            ):

                raise PDFExportError("Invalid section title.")

            if not isinstance(
                section.paragraphs,
                tuple,
            ):

                raise PDFExportError("Invalid section content.")

            total_length += len(section.title)

            for paragraph in section.paragraphs:

                if not isinstance(
                    paragraph,
                    str,
                ):

                    raise PDFExportError("Invalid document paragraph.")

                total_length += len(paragraph)

                total_paragraphs += 1

                if total_length > self.MAX_CONTENT_LENGTH:

                    raise PDFExportError(
                        "Document content exceeds " "the permitted size."
                    )

                if total_paragraphs > self.MAX_PARAGRAPHS:

                    raise PDFExportError("Document contains too many " "paragraphs.")

            if total_length > self.MAX_CONTENT_LENGTH:

                raise PDFExportError("Document content exceeds " "the permitted size.")

    # ======================================
    # Page Header and Footer
    # ======================================

    def _draw_page(
        self,
        canvas,
        document,
    ) -> None:

        canvas.saveState()

        page_width, page_height = A4

        left_margin = 20 * mm

        right_margin = page_width - 20 * mm

        # ==================================
        # Header Branding
        # ==================================

        canvas.setFont(
            "Helvetica-Bold",
            12,
        )

        canvas.setFillColor(self.PRIMARY_COLOR)

        canvas.drawString(
            left_margin,
            page_height - 14 * mm,
            "FlowDocs AI",
        )

        canvas.setFont(
            "Helvetica",
            8,
        )

        canvas.setFillColor(self.MUTED_COLOR)

        canvas.drawRightString(
            right_margin,
            page_height - 14 * mm,
            "SAP CPI Integration Documentation",
        )

        # ==================================
        # Header Divider
        # ==================================

        canvas.setStrokeColor(self.BORDER_COLOR)

        canvas.setLineWidth(0.7)

        canvas.line(
            left_margin,
            page_height - 18 * mm,
            right_margin,
            page_height - 18 * mm,
        )

        # ==================================
        # Footer Divider
        # ==================================

        canvas.line(
            left_margin,
            17 * mm,
            right_margin,
            17 * mm,
        )

        # ==================================
        # Dynamic Copyright Year
        # ==================================

        current_year = datetime.now(IST).year

        canvas.setFont(
            "Helvetica",
            8,
        )

        canvas.setFillColor(self.MUTED_COLOR)

        canvas.drawString(
            left_margin,
            12 * mm,
            f"© {current_year} FlowDocs AI",
        )

        # ==================================
        # Automatic Page Number
        # ==================================

        canvas.drawRightString(
            right_margin,
            12 * mm,
            f"Page {document.page}",
        )

        canvas.restoreState()

    # ======================================
    # Generate Combined PDF
    # ======================================

    def generate(
        self,
        title: str,
        sections: Sequence[PDFSection],
    ) -> bytes:

        self._validate_document(
            title=title,
            sections=sections,
        )

        try:

            with BytesIO() as buffer:

                # ==============================
                # Document Configuration
                # ==============================

                document = SimpleDocTemplate(
                    buffer,
                    pagesize=A4,
                    rightMargin=20 * mm,
                    leftMargin=20 * mm,
                    topMargin=25 * mm,
                    bottomMargin=24 * mm,
                    title=title,
                    author="FlowDocs AI",
                    subject=("SAP CPI Integration Documentation"),
                    pageCompression=1,
                )

                story = []

                # ==============================
                # Document Title
                # ==============================

                story.append(
                    Paragraph(
                        self._sanitize_text(title),
                        self.styles["title"],
                    )
                )

                # ==============================
                # Document Subtitle
                # ==============================

                story.append(
                    Paragraph(
                        (
                            "Generalized Integration Explanation "
                            "and Technical Documentation"
                        ),
                        self.styles["subtitle"],
                    )
                )

                # ==============================
                # Export Timestamp in IST
                # ==============================

                exported_at = datetime.now(IST).strftime("%d %B %Y, %I:%M %p IST")

                story.append(
                    Paragraph(
                        f"Exported on: {exported_at}",
                        self.styles["metadata"],
                    )
                )

                story.append(Spacer(1, 6 * mm))

                # ==============================
                # Section Rendering State
                # ==============================

                current_part = None

                flow_count = 0

                # ==============================
                # Generate Document Sections
                # ==============================

                for section in sections:

                    heading_style = "heading"

                    # ==========================
                    # Integration Flow Heading
                    # ==========================

                    if re.fullmatch(
                        r"Integration Flow \d+",
                        section.title,
                    ):

                        if flow_count > 0:

                            story.append(PageBreak())

                        flow_count += 1

                        current_part = None

                        heading_style = "flow_heading"

                    # ==========================
                    # Generalized Explanation
                    # ==========================

                    elif section.title.startswith("Part A -"):

                        current_part = "general"

                        heading_style = "general_part"

                    # ==========================
                    # Technical Documentation
                    # ==========================

                    elif section.title.startswith("Part B -"):

                        current_part = "technical"

                        heading_style = "technical_part"

                    # ==========================
                    # Individual Section Heading
                    # ==========================

                    elif current_part == "general":

                        heading_style = "general_heading"

                    elif current_part == "technical":

                        heading_style = "technical_heading"

                    # ==========================
                    # Render Section Heading
                    # ==========================

                    story.append(
                        Paragraph(
                            self._sanitize_text(section.title),
                            self.styles[heading_style],
                        )
                    )

                    # ==========================
                    # Render Section Statements
                    # ==========================

                    valid_paragraphs = [
                        paragraph
                        for paragraph in section.paragraphs
                        if paragraph.strip()
                    ]

                    if not valid_paragraphs:

                        story.append(
                            Paragraph(
                                "No information available.",
                                self.styles["body"],
                            )
                        )

                        continue

                    for paragraph in valid_paragraphs:

                        story.append(
                            Paragraph(
                                self._format_statement(paragraph),
                                self.styles["body"],
                            )
                        )

                # ==============================
                # Build Final PDF
                # ==============================

                document.build(
                    story,
                    onFirstPage=self._draw_page,
                    onLaterPages=self._draw_page,
                )

                pdf_content = buffer.getvalue()

            # ==================================
            # Validate Generated PDF
            # ==================================

            if not pdf_content.startswith(b"%PDF-"):

                raise PDFExportError("Invalid PDF document generated.")

            if len(pdf_content) > self.MAX_PDF_SIZE_BYTES:

                raise PDFExportError("Generated PDF exceeds " "the permitted size.")

            logger.info(
                "Combined PDF generated successfully. " "Size: %d bytes.",
                len(pdf_content),
            )

            return pdf_content

        except PDFExportError:

            raise

        except Exception as exc:

            logger.error(
                "PDF generation failed. " "Error type: %s.",
                type(exc).__name__,
            )

            raise PDFExportError("Unable to generate PDF documentation.") from exc
