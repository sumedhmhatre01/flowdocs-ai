"""
FlowDocs AI - File Validator Tests
"""

from io import BytesIO
from zipfile import ZipFile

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
        max_size_bytes=10 * 1024 * 1024, allowed_extensions=frozenset({"zip"})
    )


# ==========================================
# Test Helper Functions
# ==========================================


def create_zip_file(filename="integration.zip"):

    buffer = BytesIO()

    with ZipFile(buffer, "w") as archive:

        archive.writestr("sample.txt", "FlowDocs AI validation test")

    buffer.seek(0)

    return FileStorage(stream=buffer, filename=filename, content_type="application/zip")


def create_file(filename, content=b"sample content"):

    return FileStorage(stream=BytesIO(content), filename=filename)


# ==========================================
# 1. Valid ZIP File
# ==========================================


def test_valid_zip_file(validator):

    uploaded_file = create_zip_file()

    result = validator.validate(uploaded_file)

    assert isinstance(result, ValidatedFile)

    assert result.filename == "integration.zip"

    assert result.extension == "zip"

    assert result.size_bytes > 0


# ==========================================
# 2. Valid ZIP Extensions
# ==========================================


@pytest.mark.parametrize(
    "filename",
    ["integration.zip", "integration.ZIP", "integration.Zip", "integration.zIp"],
)
def test_valid_extensions(validator, filename):

    uploaded_file = create_zip_file(filename)

    result = validator.validate(uploaded_file)

    assert result.extension == "zip"


# ==========================================
# 3. Invalid File Extensions
# ==========================================


@pytest.mark.parametrize(
    "filename",
    [
        "integration.pdf",
        "integration.exe",
        "integration.xml",
        "integration.json",
        "integration.txt",
        "integration.rar",
        "integration.7z",
        "integration.zip.exe",
        "integration.py",
        "integration",
    ],
)
def test_invalid_extensions(validator, filename):

    uploaded_file = create_zip_file(filename)

    with pytest.raises(FileValidationError, match="Only ZIP files are allowed"):

        validator.validate(uploaded_file)


# ==========================================
# 4. Missing Uploaded File
# ==========================================


def test_missing_file(validator):

    with pytest.raises(FileValidationError, match="No file was uploaded"):

        validator.validate(None)


# ==========================================
# 5. Invalid Uploaded File Object
# ==========================================


def test_invalid_file_object(validator):

    with pytest.raises(FileValidationError, match="Invalid uploaded file"):

        validator.validate("invalid-file")


# ==========================================
# 6. Empty Filename
# ==========================================


@pytest.mark.parametrize("filename", ["", "   "])
def test_empty_filename(validator, filename):

    uploaded_file = create_file(filename)

    with pytest.raises(FileValidationError, match="No file selected"):

        validator.validate(uploaded_file)


# ==========================================
# 7. Path Traversal Filenames
# ==========================================


@pytest.mark.parametrize(
    "filename",
    [
        "../integration.zip",
        "../../integration.zip",
        r"..\integration.zip",
        r"C:\temp\integration.zip",
        "/tmp/integration.zip",
        "folder/integration.zip",
        r"folder\integration.zip",
    ],
)
def test_path_traversal(validator, filename):

    uploaded_file = create_zip_file(filename)

    with pytest.raises(FileValidationError, match="File paths are not allowed"):

        validator.validate(uploaded_file)


# ==========================================
# 8. Invalid Filename Characters
# ==========================================


@pytest.mark.parametrize(
    "filename",
    [
        "test<file.zip",
        "test>file.zip",
        "test:file.zip",
        'test"file.zip',
        "test|file.zip",
        "test?file.zip",
        "test*file.zip",
        "test\x00file.zip",
        "test\nfile.zip",
    ],
)
def test_invalid_characters(validator, filename):

    uploaded_file = create_file(filename)

    with pytest.raises(FileValidationError, match="invalid characters"):

        validator.validate(uploaded_file)


# ==========================================
# 9. Hidden Files
# ==========================================


@pytest.mark.parametrize("filename", [".integration.zip", ".hidden.zip", ".zip"])
def test_hidden_files(validator, filename):

    uploaded_file = create_zip_file(filename)

    with pytest.raises(FileValidationError, match="Hidden files are not allowed"):

        validator.validate(uploaded_file)


# ==========================================
# 10. Reserved Windows Filenames
# ==========================================


@pytest.mark.parametrize(
    "filename", ["CON.zip", "PRN.zip", "AUX.zip", "NUL.zip", "COM1.zip", "LPT1.zip"]
)
def test_reserved_filenames(validator, filename):

    uploaded_file = create_zip_file(filename)

    with pytest.raises(FileValidationError, match="Reserved filenames"):

        validator.validate(uploaded_file)


# ==========================================
# 11. Excessive Filename Length
# ==========================================


def test_long_filename(validator):

    filename = "a" * 256 + ".zip"

    uploaded_file = create_file(filename)

    with pytest.raises(FileValidationError, match="Filename is too long"):

        validator.validate(uploaded_file)


# ==========================================
# 12. Invalid Filename Spacing
# ==========================================


@pytest.mark.parametrize(
    "filename", [" integration.zip", "integration.zip ", " integration.zip "]
)
def test_invalid_spacing(validator, filename):

    uploaded_file = create_file(filename)

    with pytest.raises(FileValidationError, match="invalid spacing"):

        validator.validate(uploaded_file)


# ==========================================
# 13. Unsafe Double Dots
# ==========================================


def test_double_dots(validator):

    uploaded_file = create_file("integration..zip")

    with pytest.raises(FileValidationError, match="Unsafe filename detected"):

        validator.validate(uploaded_file)


# ==========================================
# 14. Filename Sanitization
# ==========================================


def test_filename_sanitization(validator):

    uploaded_file = create_zip_file("Employee Integration Flow.zip")

    result = validator.validate(uploaded_file)

    assert result.filename == ("Employee_Integration_Flow.zip")


# ==========================================
# 15. Empty File
# ==========================================


def test_empty_file(validator):

    uploaded_file = create_file("integration.zip", b"")

    with pytest.raises(FileValidationError, match="Uploaded file is empty"):

        validator.validate(uploaded_file)


# ==========================================
# 16. Oversized File
# ==========================================


def test_oversized_file(validator):

    content = b"A" * (10 * 1024 * 1024 + 1)

    uploaded_file = create_file("integration.zip", content)

    with pytest.raises(FileValidationError, match="File size exceeds"):

        validator.validate(uploaded_file)


# ==========================================
# 17. Exact File Size Limit
# ==========================================


def test_exact_size_limit():

    uploaded_file = create_zip_file()

    actual_size = len(uploaded_file.stream.getvalue())

    validator = FileValidator(
        max_size_bytes=actual_size, allowed_extensions=frozenset({"zip"})
    )

    result = validator.validate(uploaded_file)

    assert result.size_bytes == actual_size


# ==========================================
# 18. Invalid ZIP Signature
# ==========================================


@pytest.mark.parametrize(
    "content",
    [
        b"Plain text file",
        b"%PDF-1.7",
        b"<?xml version='1.0'?>",
        b'{"name":"test"}',
        b"PK",
    ],
)
def test_invalid_zip_signature(validator, content):

    uploaded_file = create_file("integration.zip", content)

    with pytest.raises(FileValidationError, match="Invalid ZIP file signature"):

        validator.validate(uploaded_file)


# ==========================================
# 19. Stream Position Reset
# ==========================================


def test_stream_position_reset(validator):

    uploaded_file = create_zip_file()

    uploaded_file.stream.seek(5)

    validator.validate(uploaded_file)

    assert uploaded_file.stream.tell() == 0


# ==========================================
# 20. Invalid Maximum Size Configuration
# ==========================================


@pytest.mark.parametrize("max_size", [0, -1, True, False, None, "100", 1.5])
def test_invalid_max_size(max_size):

    with pytest.raises(ValueError):

        FileValidator(max_size_bytes=max_size, allowed_extensions=frozenset({"zip"}))


# ==========================================
# 21. Invalid Allowed Extensions
# ==========================================


@pytest.mark.parametrize(
    "extensions",
    [
        frozenset(),
        frozenset({"pdf"}),
        frozenset({"exe"}),
        frozenset({"zip", "pdf"}),
        frozenset({"rar", "7z"}),
    ],
)
def test_invalid_allowed_extensions(extensions):

    with pytest.raises(ValueError):

        FileValidator(max_size_bytes=10 * 1024 * 1024, allowed_extensions=extensions)


# ==========================================
# 22. Empty ZIP Archive
# ==========================================


def test_empty_zip_archive(validator):

    buffer = BytesIO()

    with ZipFile(buffer, "w"):
        pass

    buffer.seek(0)

    uploaded_file = FileStorage(stream=buffer, filename="empty.zip")

    with pytest.raises(FileValidationError, match="Invalid ZIP file signature"):

        validator.validate(uploaded_file)


# ==========================================
# 23. Closed File Stream
# ==========================================


def test_closed_file_stream(validator):

    uploaded_file = create_zip_file()

    uploaded_file.stream.close()

    with pytest.raises(FileValidationError, match="Unable to determine file size"):

        validator.validate(uploaded_file)


# ==========================================
# 24. Valid SAP Integration Filenames
# ==========================================


@pytest.mark.parametrize(
    "filename",
    [
        "Employee_OData_Integration.zip",
        "JDBC_Connectivity.zip",
        "SAP_MM_Integration.zip",
        "Purchase_Order_V1.0.zip",
        "HTTP-to-OData.zip",
    ],
)
def test_sap_integration_filenames(validator, filename):

    uploaded_file = create_zip_file(filename)

    result = validator.validate(uploaded_file)

    assert result.extension == "zip"

    assert result.size_bytes > 0
