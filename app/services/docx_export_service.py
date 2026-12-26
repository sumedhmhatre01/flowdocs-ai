"""
FlowDocs AI - DOCX Export Service

Generates professional, editable Microsoft Word
documents containing generalized integration
explanations and technical documentation.
"""

import logging
import re

from datetime import (
    datetime,
    timedelta,
    timezone,
)

from io import BytesIO

from typing import Sequence

from docx import Document

from docx.enum.text import (
    WD_ALIGN_PARAGRAPH,
    WD_TAB_ALIGNMENT,
)

from docx.oxml import OxmlElement
from docx.oxml.ns import qn

from docx.shared import (
    Mm,
    Pt,
    RGBColor,
)

from app.services.pdf_export_service import (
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
# DOCX Export Exception
# ==========================================


class DOCXExportError(Exception):
    """Raised when DOCX generation fails."""


# ==========================================
# DOCX Export Service
# ==========================================


class DOCXExportService:
    """Generate professional Word documentation."""

    MAX_SECTIONS = 1000

    MAX_PARAGRAPHS = 5000

    MAX_CONTENT_LENGTH = 500_000

    MAX_DOCX_SIZE_BYTES = 15 * 1024 * 1024

    # ======================================
    # Document Colours
    # ======================================

    PRIMARY_COLOR = "2563EB"

    SECONDARY_COLOR = "7C3AED"

    HEADING_COLOR = "0F172A"

    TEXT_COLOR = "334155"

    MUTED_COLOR = "64748B"

    GENERAL_BACKGROUND = "EFF6FF"

    TECHNICAL_BACKGROUND = "F5F3FF"

    GENERAL_HEADING_COLOR = "1D4ED8"

    TECHNICAL_HEADING_COLOR = "6D28D9"

    # ======================================
    # Constructor
    # ======================================

    def __init__(self):

        logger.info("DOCX export service initialized successfully.")

    # ======================================
    # Sanitize Document Text
    # ======================================

    @staticmethod
    def _sanitize_text(
        value: str,
    ) -> str:
        """Remove characters unsuitable for XML documents."""

        if not isinstance(value, str):

            raise DOCXExportError("Invalid document text.")

        value = re.sub(
            r"[\x00-\x08\x0b\x0c\x0e-\x1f" r"\x7f\ud800-\udfff\ufffe\uffff]",
            "",
            value,
        )

        return value.replace("\r\n", "\n").replace("\r", "\n")

    # ======================================
    # Validate Document Input
    # ======================================

    def _validate_document(
        self,
        title: str,
        sections: Sequence[PDFSection],
    ) -> None:

        if not isinstance(title, str) or not title.strip() or len(title) > 500:

            raise DOCXExportError("Invalid document title.")

        if not isinstance(sections, (list, tuple)) or not sections:

            raise DOCXExportError("Document sections are required.")

        if len(sections) > self.MAX_SECTIONS:

            raise DOCXExportError("Document contains too many sections.")

        total_length = len(title)

        total_paragraphs = 0

        for section in sections:

            if not isinstance(
                section,
                PDFSection,
            ):

                raise DOCXExportError("Invalid document section.")

            if (
                not isinstance(section.title, str)
                or not section.title.strip()
                or len(section.title) > 500
            ):

                raise DOCXExportError("Invalid section title.")

            if not isinstance(
                section.paragraphs,
                tuple,
            ):

                raise DOCXExportError("Invalid section content.")

            total_length += len(section.title)

            for paragraph in section.paragraphs:

                if not isinstance(
                    paragraph,
                    str,
                ):

                    raise DOCXExportError("Invalid document paragraph.")

                total_length += len(paragraph)

                total_paragraphs += 1

                if total_length > self.MAX_CONTENT_LENGTH:

                    raise DOCXExportError(
                        "Document content exceeds " "the permitted size."
                    )

                if total_paragraphs > self.MAX_PARAGRAPHS:

                    raise DOCXExportError("Document contains too many paragraphs.")

            if total_length > self.MAX_CONTENT_LENGTH:

                raise DOCXExportError("Document content exceeds " "the permitted size.")

    # ======================================
    # Configure Document Layout
    # ======================================

    def _configure_document(
        self,
        document,
        title: str,
    ) -> None:
        """Configure A4 document layout and metadata."""

        section = document.sections[0]

        section.page_width = Mm(210)

        section.page_height = Mm(297)

        section.top_margin = Mm(25)

        section.bottom_margin = Mm(24)

        section.left_margin = Mm(20)

        section.right_margin = Mm(20)

        section.header_distance = Mm(12)

        section.footer_distance = Mm(12)

        # ==================================
        # Document Metadata
        # ==================================

        properties = document.core_properties

        properties.title = title

        properties.author = "FlowDocs AI"

        properties.subject = "SAP CPI Integration Documentation"

        properties.keywords = (
            "SAP CPI, SAP Cloud Integration, " "Integration Documentation"
        )

        properties.comments = ""

        # ==================================
        # Default Paragraph Style
        # ==================================

        normal = document.styles["Normal"]

        normal.font.name = "Calibri"

        normal.font.size = Pt(11)

        normal.font.color.rgb = RGBColor.from_string(self.TEXT_COLOR)

        normal.paragraph_format.line_spacing = 1.35

        normal.paragraph_format.space_after = Pt(8)

        normal.paragraph_format.widow_control = True

        # ==================================
        # Standard Heading Styles
        # ==================================

        for level, size in (
            (1, 18),
            (2, 15),
            (3, 13),
        ):

            heading = document.styles[f"Heading {level}"]

            heading.font.name = "Calibri"

            heading.font.size = Pt(size)

            heading.font.bold = True

            heading.font.color.rgb = RGBColor.from_string(self.HEADING_COLOR)

            heading.paragraph_format.space_before = Pt(14)

            heading.paragraph_format.space_after = Pt(8)

            heading.paragraph_format.keep_with_next = True

            heading.paragraph_format.widow_control = True

    # ======================================
    # Apply Paragraph Shading
    # ======================================

    @staticmethod
    def _apply_shading(
        paragraph,
        colour: str,
    ) -> None:

        paragraph_properties = paragraph._p.get_or_add_pPr()

        shading = OxmlElement("w:shd")

        shading.set(
            qn("w:val"),
            "clear",
        )

        shading.set(
            qn("w:fill"),
            colour,
        )

        paragraph_properties.append(shading)

    # ======================================
    # Insert Automatic Page Number
    # ======================================

    @staticmethod
    def _insert_page_number(
        paragraph,
    ) -> None:

        field = OxmlElement("w:fldSimple")

        field.set(
            qn("w:instr"),
            "PAGE",
        )

        paragraph._p.append(field)

    # ======================================
    # Configure Header and Footer
    # ======================================

    def _configure_header_footer(
        self,
        document,
    ) -> None:

        section = document.sections[0]

        # ==================================
        # Header
        # ==================================

        header = section.header.paragraphs[0]

        header.paragraph_format.tab_stops.add_tab_stop(
            Mm(170),
            WD_TAB_ALIGNMENT.RIGHT,
        )

        brand = header.add_run("FlowDocs AI")

        brand.bold = True

        brand.font.name = "Calibri"

        brand.font.size = Pt(11)

        brand.font.color.rgb = RGBColor.from_string(self.PRIMARY_COLOR)

        subtitle = header.add_run("\tSAP CPI Integration Documentation")

        subtitle.font.name = "Calibri"

        subtitle.font.size = Pt(8)

        subtitle.font.color.rgb = RGBColor.from_string(self.MUTED_COLOR)

        # ==================================
        # Footer
        # ==================================

        footer = section.footer.paragraphs[0]

        footer.paragraph_format.tab_stops.add_tab_stop(
            Mm(170),
            WD_TAB_ALIGNMENT.RIGHT,
        )

        current_year = datetime.now(IST).year

        footer_text = footer.add_run(f"© {current_year} FlowDocs AI\tPage ")

        footer_text.font.name = "Calibri"

        footer_text.font.size = Pt(9)

        footer_text.font.color.rgb = RGBColor.from_string(self.MUTED_COLOR)

        self._insert_page_number(footer)

    # ======================================
    # Add Document Title
    # ======================================

    def _add_document_title(
        self,
        document,
        title: str,
    ) -> None:

        paragraph = document.add_paragraph()

        paragraph.alignment = WD_ALIGN_PARAGRAPH.LEFT

        paragraph.paragraph_format.space_after = Pt(12)

        paragraph.paragraph_format.keep_with_next = True

        run = paragraph.add_run(self._sanitize_text(title))

        run.font.name = "Calibri"

        run.font.size = Pt(27)

        run.font.bold = True

        run.font.color.rgb = RGBColor.from_string(self.HEADING_COLOR)

        # ==================================
        # Document Subtitle
        # ==================================

        subtitle = document.add_paragraph()

        subtitle_run = subtitle.add_run(
            "Generalized Integration Explanation " "and Technical Documentation"
        )

        subtitle_run.font.name = "Calibri"

        subtitle_run.font.size = Pt(13)

        subtitle_run.font.color.rgb = RGBColor.from_string(self.MUTED_COLOR)

        subtitle.paragraph_format.keep_with_next = True

        # ==================================
        # Export Timestamp
        # ==================================

        exported_at = datetime.now(IST).strftime("%d %B %Y, %I:%M %p IST")

        metadata = document.add_paragraph()

        metadata_run = metadata.add_run(f"Exported on: {exported_at}")

        metadata_run.font.size = Pt(10)

        metadata_run.font.color.rgb = RGBColor.from_string(self.MUTED_COLOR)

    # ======================================
    # Add Section Heading
    # ======================================

    def _add_section_heading(
        self,
        document,
        title: str,
        level: int,
        colour: str,
        background: str | None = None,
        new_page: bool = False,
    ) -> None:

        paragraph = document.add_heading(
            self._sanitize_text(title),
            level=level,
        )

        paragraph.paragraph_format.keep_with_next = True

        paragraph.paragraph_format.page_break_before = new_page

        for run in paragraph.runs:

            run.font.color.rgb = RGBColor.from_string(colour)

        if background:

            self._apply_shading(
                paragraph,
                background,
            )

    # ======================================
    # Add Documentation Paragraph
    # ======================================

    def _add_statement(
        self,
        document,
        value: str,
    ) -> None:

        value = self._sanitize_text(value)

        paragraph = document.add_paragraph()

        classifications = {
            "[Observed]": "047857",
            "[Inferred]": "B45309",
            "[Unavailable]": "64748B",
        }

        for label, colour in classifications.items():

            if value.startswith(label):

                label_run = paragraph.add_run(label)

                label_run.bold = True

                label_run.font.color.rgb = RGBColor.from_string(colour)

                paragraph.add_run(value[len(label) :])

                return

        paragraph.add_run(value)

    # ======================================
    # Generate Combined DOCX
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

            document = Document()

            self._configure_document(
                document,
                title,
            )

            self._configure_header_footer(document)

            self._add_document_title(
                document,
                title,
            )

            current_part = None

            flow_count = 0

            # ==================================
            # Render Documentation Sections
            # ==================================

            for section in sections:

                level = 2

                colour = self.PRIMARY_COLOR

                background = None

                new_page = False

                # ==============================
                # Integration Flow Heading
                # ==============================

                if re.fullmatch(
                    r"Integration Flow \d+",
                    section.title,
                ):

                    new_page = flow_count > 0

                    flow_count += 1

                    current_part = None

                    level = 1

                    colour = self.HEADING_COLOR

                    background = "F8FAFC"

                # ==============================
                # Part A
                # ==============================

                elif section.title.startswith("Part A -"):

                    current_part = "general"

                    level = 2

                    colour = self.GENERAL_HEADING_COLOR

                    background = self.GENERAL_BACKGROUND

                # ==============================
                # Part B
                # ==============================

                elif section.title.startswith("Part B -"):

                    current_part = "technical"

                    level = 2

                    colour = self.TECHNICAL_HEADING_COLOR

                    background = self.TECHNICAL_BACKGROUND

                # ==============================
                # Generalized Explanation
                # ==============================

                elif current_part == "general":

                    level = 3

                    colour = self.GENERAL_HEADING_COLOR

                # ==============================
                # Technical Documentation
                # ==============================

                elif current_part == "technical":

                    level = 3

                    colour = self.TECHNICAL_HEADING_COLOR

                # ==============================
                # Add Heading
                # ==============================

                self._add_section_heading(
                    document=document,
                    title=section.title,
                    level=level,
                    colour=colour,
                    background=background,
                    new_page=new_page,
                )

                # ==============================
                # Add Section Content
                # ==============================

                paragraphs = [
                    paragraph for paragraph in section.paragraphs if paragraph.strip()
                ]

                if not paragraphs:

                    self._add_statement(
                        document,
                        "No information available.",
                    )

                    continue

                for paragraph in paragraphs:

                    self._add_statement(
                        document,
                        paragraph,
                    )

            # ==================================
            # Save Document in Memory
            # ==================================

            with BytesIO() as buffer:

                document.save(buffer)

                docx_content = buffer.getvalue()

            # ==================================
            # Validate Generated Document
            # ==================================

            if not docx_content.startswith(b"PK\x03\x04"):

                raise DOCXExportError("Invalid DOCX document generated.")

            if len(docx_content) > self.MAX_DOCX_SIZE_BYTES:

                raise DOCXExportError("Generated DOCX exceeds " "the permitted size.")

            logger.info(
                "Combined DOCX generated successfully. " "Size: %d bytes.",
                len(docx_content),
            )

            return docx_content

        except DOCXExportError:

            raise

        except Exception as exc:

            logger.error(
                "DOCX generation failed. " "Error type: %s.",
                type(exc).__name__,
            )

            raise DOCXExportError("Unable to generate DOCX documentation.") from exc
