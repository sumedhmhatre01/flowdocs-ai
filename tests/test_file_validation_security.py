"""
FlowDocs AI - File Validation Security Tests

Regression tests for filename security,
Unicode controls, extension validation,
stream handling and configuration validation.
"""

from io import BytesIO
from zipfile import ZipFile, ZIP_DEFLATED

import pytest

from werkzeug.datastructures import FileStorage

from app.security.file_validator import (
    FileValidator,
    FileValidationError,
    ValidatedFile,
)

# ==========================================
# Test Fixtures
# ==========================================


@pytest.fixture
def validator():

    return FileValidator(
        max_size_bytes=10 * 1024 * 1024,
        allowed_extensions=frozenset({"zip"}),
    )


@pytest.fixture
def valid_zip_bytes():

    buffer = BytesIO()

    with ZipFile(
        buffer,
        mode="w",
        compression=ZIP_DEFLATED,
    ) as archive:

        archive.writestr(
            "integration.iflw",
            "<definitions/>",
        )

    return buffer.getvalue()


# ==========================================
# Test Helper
# ==========================================


def create_upload(
    filename: str,
    content: bytes,
) -> FileStorage:

    return FileStorage(
        stream=BytesIO(content),
        filename=filename,
        content_type="application/zip",
    )


# ==========================================
# Valid SAP CPI Export Filenames
# ==========================================


@pytest.mark.parametrize(
    "filename",
    [
        "StudentIntegration.zip",
        "EmployeeIntegration.ZIP",
        "PurchaseOrder.Zip",
        "Employee.v1.2.zip",
        "META-INF(1).zip",
        "META-INF.zip",
        "Purchase Order Integration.zip",
        "HTTPS_TO_SOAP_DYNAMIC.zip",
        "Employee_Exception_Handling.zip",
        "Integration-2026-01.zip",
        "SAP.CPI.Integration.v2.zip",
        "Integration_123.zip",
    ],
)
def test_valid_integration_filenames(
    validator,
    valid_zip_bytes,
    filename,
):

    uploaded_file = create_upload(
        filename,
        valid_zip_bytes,
    )

    result = validator.validate(uploaded_file)

    assert isinstance(result, ValidatedFile)

    assert result.extension == "zip"

    assert result.size_bytes == len(valid_zip_bytes)

    assert result.filename.lower().endswith(".zip")


# ==========================================
# Original Extension Validation
# ==========================================


@pytest.mark.parametrize(
    "filename",
    [
        "Integration.zip!",
        "Integration.zip@",
        "Integration.zip#",
        "Integration.zip$",
        "Integration.zip%",
        "Integration.zip&",
        "Integration.zip.",
        "Integration.zip.exe",
        "Integration.zip.txt",
        "Integration.zip.pdf",
        "Integration.zip.html",
        "Integration.zip.js",
        "Integration.zip_",
        "Integration.z!ip",
        "Integration.zi!p",
        "Integration.z@ip",
    ],
)
def test_invalid_original_extensions(
    validator,
    valid_zip_bytes,
    filename,
):

    uploaded_file = create_upload(
        filename,
        valid_zip_bytes,
    )

    with pytest.raises(FileValidationError):

        validator.validate(uploaded_file)


# ==========================================
# Unicode Security Validation
# ==========================================


@pytest.mark.parametrize(
    "filename",
    [
        "Integration\u200b.zip",
        "Integration\u200c.zip",
        "Integration\u200d.zip",
        "Integration\u200e.zip",
        "Integration\u200f.zip",
        "Integration\u202a.zip",
        "Integration\u202b.zip",
        "Integration\u202c.zip",
        "Integration\u202d.zip",
        "Integration\u202e.zip",
        "Integration\u2066.zip",
        "Integration\u2067.zip",
        "Integration\u2068.zip",
        "Integration\u2069.zip",
        "Integration\ufeff.zip",
        "Integration\u0085.zip",
    ],
)
def test_unsafe_unicode_characters(
    validator,
    valid_zip_bytes,
    filename,
):

    uploaded_file = create_upload(
        filename,
        valid_zip_bytes,
    )

    with pytest.raises(
        FileValidationError,
        match="invalid characters",
    ):

        validator.validate(uploaded_file)


# ==========================================
# Windows Reserved Filenames
# ==========================================


@pytest.mark.parametrize(
    "filename",
    [
        "CON.zip",
        "PRN.zip",
        "AUX.zip",
        "NUL.zip",
        "COM1.zip",
        "COM9.zip",
        "LPT1.zip",
        "LPT9.zip",
        "con.zip",
        "aux.ZIP",
        "nul.zip",
        "prn.zip",
    ],
)
def test_windows_reserved_filenames(
    validator,
    valid_zip_bytes,
    filename,
):

    uploaded_file = create_upload(
        filename,
        valid_zip_bytes,
    )

    with pytest.raises(
        FileValidationError,
        match="Reserved filenames",
    ):

        validator.validate(uploaded_file)


# ==========================================
# Filename Sanitization
# ==========================================


def test_filename_spaces_are_sanitized(
    validator,
    valid_zip_bytes,
):

    uploaded_file = create_upload(
        "Purchase Order Integration.zip",
        valid_zip_bytes,
    )

    result = validator.validate(uploaded_file)

    assert result.filename == ("Purchase_Order_Integration.zip")


def test_filename_parentheses_are_sanitized(
    validator,
    valid_zip_bytes,
):

    uploaded_file = create_upload(
        "META-INF(1).zip",
        valid_zip_bytes,
    )

    result = validator.validate(uploaded_file)

    assert result.filename == "META-INF1.zip"


def test_multiple_dots_are_preserved(
    validator,
    valid_zip_bytes,
):

    uploaded_file = create_upload(
        "Integration.v1.2.3.zip",
        valid_zip_bytes,
    )

    result = validator.validate(uploaded_file)

    assert result.filename == ("Integration.v1.2.3.zip")


def test_original_filename_is_not_modified(
    validator,
    valid_zip_bytes,
):

    original_filename = "Employee Integration.zip"

    uploaded_file = create_upload(
        original_filename,
        valid_zip_bytes,
    )

    validator.validate(uploaded_file)

    assert uploaded_file.filename == original_filename


# ==========================================
# Filename Length Boundaries
# ==========================================


def test_exact_maximum_filename_length(
    validator,
    valid_zip_bytes,
):

    filename = ("a" * 251) + ".zip"

    assert len(filename) == 255

    uploaded_file = create_upload(
        filename,
        valid_zip_bytes,
    )

    result = validator.validate(uploaded_file)

    assert len(result.filename) == 255


def test_excessive_filename_length(
    validator,
    valid_zip_bytes,
):

    filename = ("a" * 252) + ".zip"

    uploaded_file = create_upload(
        filename,
        valid_zip_bytes,
    )

    with pytest.raises(
        FileValidationError,
        match="Filename is too long",
    ):

        validator.validate(uploaded_file)


# ==========================================
# Stream Position Security
# ==========================================


def test_stream_position_reset_after_validation(
    validator,
    valid_zip_bytes,
):

    uploaded_file = create_upload(
        "Integration.zip",
        valid_zip_bytes,
    )

    uploaded_file.stream.seek(10)

    validator.validate(uploaded_file)

    assert uploaded_file.stream.tell() == 0


def test_stream_position_reset_after_invalid_signature(
    validator,
):

    uploaded_file = create_upload(
        "Integration.zip",
        b"Invalid ZIP contents",
    )

    with pytest.raises(FileValidationError):

        validator.validate(uploaded_file)

    assert uploaded_file.stream.tell() == 0


def test_uploaded_content_remains_unchanged(
    validator,
    valid_zip_bytes,
):

    uploaded_file = create_upload(
        "Integration.zip",
        valid_zip_bytes,
    )

    validator.validate(uploaded_file)

    assert uploaded_file.stream.read() == valid_zip_bytes


def test_repeated_validation_is_supported(
    validator,
    valid_zip_bytes,
):

    uploaded_file = create_upload(
        "Integration.zip",
        valid_zip_bytes,
    )

    first_result = validator.validate(uploaded_file)

    second_result = validator.validate(uploaded_file)

    assert first_result == second_result

    assert uploaded_file.stream.tell() == 0


def test_closed_stream_is_rejected(
    validator,
    valid_zip_bytes,
):

    uploaded_file = create_upload(
        "Integration.zip",
        valid_zip_bytes,
    )

    uploaded_file.stream.close()

    with pytest.raises(
        FileValidationError,
        match="Unable to determine file size",
    ):

        validator.validate(uploaded_file)


def test_missing_stream_is_rejected(
    validator,
    valid_zip_bytes,
):

    uploaded_file = create_upload(
        "Integration.zip",
        valid_zip_bytes,
    )

    uploaded_file.stream = None

    with pytest.raises(
        FileValidationError,
        match="Invalid uploaded file stream",
    ):

        validator.validate(uploaded_file)


# ==========================================
# Invalid Stream Behaviour
# ==========================================


class FailingReadStream(BytesIO):

    def read(self, size=-1):

        raise OSError("Simulated read failure")


class InvalidSignatureStream(BytesIO):

    def read(self, size=-1):

        return "PK"


class InvalidSizeStream(BytesIO):

    def tell(self):

        return "invalid-size"


class BooleanSizeStream(BytesIO):

    def tell(self):

        return True


def test_stream_read_failure(
    validator,
    valid_zip_bytes,
):

    uploaded_file = FileStorage(
        stream=FailingReadStream(valid_zip_bytes),
        filename="Integration.zip",
    )

    with pytest.raises(
        FileValidationError,
        match="Unable to read uploaded file",
    ):

        validator.validate(uploaded_file)

    assert uploaded_file.stream.tell() == 0


def test_non_binary_signature_is_rejected(
    validator,
    valid_zip_bytes,
):

    uploaded_file = FileStorage(
        stream=InvalidSignatureStream(valid_zip_bytes),
        filename="Integration.zip",
    )

    with pytest.raises(
        FileValidationError,
        match="Invalid ZIP file signature",
    ):

        validator.validate(uploaded_file)


def test_invalid_stream_size_type(
    validator,
    valid_zip_bytes,
):

    uploaded_file = FileStorage(
        stream=InvalidSizeStream(valid_zip_bytes),
        filename="Integration.zip",
    )

    with pytest.raises(
        FileValidationError,
        match="Unable to determine file size",
    ):

        validator.validate(uploaded_file)


def test_boolean_stream_size_is_rejected(
    validator,
    valid_zip_bytes,
):

    uploaded_file = FileStorage(
        stream=BooleanSizeStream(valid_zip_bytes),
        filename="Integration.zip",
    )

    with pytest.raises(
        FileValidationError,
        match="Unable to determine file size",
    ):

        validator.validate(uploaded_file)


# ==========================================
# Actual File Size Enforcement
# ==========================================


def test_exact_file_size_limit(
    valid_zip_bytes,
):

    validator = FileValidator(
        max_size_bytes=len(valid_zip_bytes),
        allowed_extensions=frozenset({"zip"}),
    )

    uploaded_file = create_upload(
        "Integration.zip",
        valid_zip_bytes,
    )

    result = validator.validate(uploaded_file)

    assert result.size_bytes == len(valid_zip_bytes)


def test_file_exceeds_limit_by_one_byte(
    valid_zip_bytes,
):

    validator = FileValidator(
        max_size_bytes=len(valid_zip_bytes) - 1,
        allowed_extensions=frozenset({"zip"}),
    )

    uploaded_file = create_upload(
        "Integration.zip",
        valid_zip_bytes,
    )

    with pytest.raises(
        FileValidationError,
        match="File size exceeds",
    ):

        validator.validate(uploaded_file)


def test_fake_content_length_is_ignored(
    validator,
    valid_zip_bytes,
):

    uploaded_file = FileStorage(
        stream=BytesIO(valid_zip_bytes),
        filename="Integration.zip",
        content_length=1,
    )

    result = validator.validate(uploaded_file)

    assert result.size_bytes == len(valid_zip_bytes)

    assert result.size_bytes != 1


# ==========================================
# Configuration Security
# ==========================================


@pytest.mark.parametrize(
    "extensions",
    [
        "zip",
        123,
        True,
        {"zip": True},
        [123],
        [None],
        ["zip", 123],
        ["zip", None],
        ["zip", "exe"],
        ["pdf"],
    ],
)
def test_invalid_extension_configuration(
    extensions,
):

    with pytest.raises(ValueError):

        FileValidator(
            max_size_bytes=1024,
            allowed_extensions=extensions,
        )


@pytest.mark.parametrize(
    "extensions",
    [
        {"zip"},
        frozenset({"zip"}),
        ["ZIP"],
        [".zip"],
        ("Zip",),
    ],
)
def test_valid_extension_configuration(
    extensions,
):

    validator = FileValidator(
        max_size_bytes=1024,
        allowed_extensions=extensions,
    )

    assert validator.allowed_extensions == frozenset({"zip"})


# ==========================================
# Validated Result Immutability
# ==========================================


def test_validated_file_is_immutable(
    validator,
    valid_zip_bytes,
):

    uploaded_file = create_upload(
        "Integration.zip",
        valid_zip_bytes,
    )

    result = validator.validate(uploaded_file)

    with pytest.raises(AttributeError):

        result.filename = "Modified.zip"


def test_validated_file_size_is_immutable(
    validator,
    valid_zip_bytes,
):

    uploaded_file = create_upload(
        "Integration.zip",
        valid_zip_bytes,
    )

    result = validator.validate(uploaded_file)

    with pytest.raises(AttributeError):

        result.size_bytes = 1
