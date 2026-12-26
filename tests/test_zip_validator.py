"""
FlowDocs AI - ZIP Archive Security Validator Tests
"""

import stat
import pytest

from zipfile import ZipFile, ZipInfo, ZIP_STORED, ZIP_DEFLATED

from app.security.zip_validator import (
    ZipValidator,
    ZipValidationError,
    ValidatedArchive,
)

# ==========================================
# Test Fixtures
# ==========================================


@pytest.fixture
def validator():

    return ZipValidator(
        max_entries=500,
        max_extracted_size_bytes=50 * 1024 * 1024,
        max_single_file_size_bytes=10 * 1024 * 1024,
        max_compression_ratio=100,
    )


# ==========================================
# Test Helper Functions
# ==========================================


def create_archive(tmp_path, entries, compression=ZIP_STORED):

    archive_path = tmp_path / "integration.zip"

    with ZipFile(archive_path, "w", compression=compression) as archive:

        for name, content in entries:

            archive.writestr(name, content)

    return archive_path


# ==========================================
# 1. Valid ZIP Archive
# ==========================================


def test_valid_archive(validator, tmp_path):

    archive_path = create_archive(
        tmp_path,
        [
            ("META-INF/MANIFEST.MF", "Manifest"),
            ("src/main/resources/flow.iflw", "<flow/>"),
            ("script/script1.groovy", "// Test"),
        ],
    )

    result = validator.validate(archive_path)

    assert isinstance(result, ValidatedArchive)

    assert result.total_entries == 3

    assert result.total_files == 3

    assert result.total_directories == 0

    assert result.total_extracted_bytes > 0


# ==========================================
# 2. Valid Compression Methods
# ==========================================


@pytest.mark.parametrize("compression", [ZIP_STORED, ZIP_DEFLATED])
def test_valid_compression(validator, tmp_path, compression):

    archive_path = create_archive(
        tmp_path, [("flow.iflw", "<flow/>")], compression=compression
    )

    result = validator.validate(archive_path)

    assert result.total_files == 1


# ==========================================
# 3. Missing ZIP Archive
# ==========================================


def test_missing_archive(validator, tmp_path):

    archive_path = tmp_path / "missing.zip"

    with pytest.raises(ZipValidationError, match="unavailable"):

        validator.validate(archive_path)


# ==========================================
# 4. Corrupted ZIP Archive
# ==========================================


def test_corrupted_archive(validator, tmp_path):

    archive_path = tmp_path / "invalid.zip"

    archive_path.write_bytes(b"Invalid ZIP archive content")

    with pytest.raises(ZipValidationError, match="Invalid or unsupported"):

        validator.validate(archive_path)


# ==========================================
# 5. Empty ZIP Archive
# ==========================================


def test_empty_archive(validator, tmp_path):

    archive_path = create_archive(tmp_path, [])

    with pytest.raises(ZipValidationError, match="empty"):

        validator.validate(archive_path)


# ==========================================
# 6. Directory Only Archive
# ==========================================


def test_directory_only_archive(validator, tmp_path):

    archive_path = create_archive(tmp_path, [("src/", ""), ("src/main/", "")])

    with pytest.raises(ZipValidationError, match="contains no files"):

        validator.validate(archive_path)


# ==========================================
# 7. Archive Entry Limit
# ==========================================


def test_archive_entry_limit(validator, tmp_path):

    entries = [(f"file_{index}.txt", "Test") for index in range(501)]

    archive_path = create_archive(tmp_path, entries)

    with pytest.raises(ZipValidationError, match="entry limit"):

        validator.validate(archive_path)


# ==========================================
# 8. Exact Archive Entry Limit
# ==========================================


def test_exact_entry_limit(validator, tmp_path):

    entries = [(f"file_{index}.txt", "Test") for index in range(500)]

    archive_path = create_archive(tmp_path, entries)

    result = validator.validate(archive_path)

    assert result.total_files == 500


# ==========================================
# 9. Path Traversal Protection
# ==========================================


@pytest.mark.parametrize(
    "filename",
    [
        "../config.py",
        "../../settings.py",
        "src/../secret.txt",
        "src/../../file.txt",
        "./integration.iflw",
        "src//integration.iflw",
        "src/./flow.iflw",
    ],
)
def test_path_traversal(validator, tmp_path, filename):

    archive_path = create_archive(tmp_path, [(filename, "Test")])

    with pytest.raises(ZipValidationError, match="Unsafe archive path"):

        validator.validate(archive_path)


# ==========================================
# 10. Absolute Path Protection
# ==========================================


@pytest.mark.parametrize(
    "filename",
    ["/etc/passwd", "/tmp/test.txt", "C:/Windows/file.txt", "D:/Documents/test.xml"],
)
def test_absolute_paths(validator, tmp_path, filename):

    archive_path = create_archive(tmp_path, [(filename, "Test")])

    with pytest.raises(ZipValidationError, match="Absolute archive paths"):

        validator.validate(archive_path)


# ==========================================
# 11. Backslash Protection
# ==========================================


@pytest.mark.parametrize(
    "filename", [r"..\config.py", r"src\main\flow.iflw", r"C:\Windows\file.txt"]
)
def test_backslash_paths(validator, filename):

    entry = ZipInfo("test.txt")

    entry.orig_filename = filename

    with pytest.raises(ZipValidationError, match="Backslashes"):

        validator._validate_entry_path(entry)


# ==========================================
# 12. Invalid Path Characters
# ==========================================


@pytest.mark.parametrize(
    "filename",
    [
        "file<name.txt",
        "file>name.txt",
        'file"name.txt',
        "file|name.txt",
        "file?name.txt",
        "file*name.txt",
        "file:name.txt",
    ],
)
def test_invalid_path_characters(validator, tmp_path, filename):

    archive_path = create_archive(tmp_path, [(filename, "Test")])

    with pytest.raises(ZipValidationError, match="Invalid archive path characters"):

        validator.validate(archive_path)


# ==========================================
# 13. Reserved Windows Filenames
# ==========================================


@pytest.mark.parametrize(
    "filename",
    [
        "CON.txt",
        "AUX.xml",
        "NUL.txt",
        "PRN.txt",
        "COM1.txt",
        "LPT1.txt",
        "src/CON.xml",
        "resources/AUX.txt",
    ],
)
def test_reserved_names(validator, tmp_path, filename):

    archive_path = create_archive(tmp_path, [(filename, "Test")])

    with pytest.raises(ZipValidationError, match="Reserved archive filename"):

        validator.validate(archive_path)


# ==========================================
# 14. Unsafe Filename Endings
# ==========================================


@pytest.mark.parametrize(
    "filename", ["file.txt ", "file.txt.", "src./flow.iflw", "resources /test.xml"]
)
def test_unsafe_filename_endings(validator, tmp_path, filename):

    archive_path = create_archive(tmp_path, [(filename, "Test")])

    with pytest.raises(ZipValidationError, match="Unsafe filename ending"):

        validator.validate(archive_path)


# ==========================================
# 15. Excessive Directory Depth
# ==========================================


def test_directory_depth(validator, tmp_path):

    filename = "folder/" * 31 + "integration.iflw"

    archive_path = create_archive(tmp_path, [(filename, "Test")])

    with pytest.raises(ZipValidationError, match="directory depth"):

        validator.validate(archive_path)


# ==========================================
# 16. Excessive Filename Length
# ==========================================


def test_component_length(validator, tmp_path):

    filename = "a" * 256 + ".txt"

    archive_path = create_archive(tmp_path, [(filename, "Test")])

    with pytest.raises(ZipValidationError, match="filename is too long"):

        validator.validate(archive_path)


# ==========================================
# 17. Excessive Path Length
# ==========================================


def test_path_length(validator, tmp_path):

    filename = ("a" * 200 + "/") * 6 + "file.txt"

    archive_path = create_archive(tmp_path, [(filename, "Test")])

    with pytest.raises(ZipValidationError, match="path is too long"):

        validator.validate(archive_path)


# ==========================================
# 18. Duplicate Archive Entries
# ==========================================


def test_duplicate_entries(validator, tmp_path):

    with pytest.warns(UserWarning, match="Duplicate"):

        archive_path = create_archive(
            tmp_path, [("flow.iflw", "First"), ("flow.iflw", "Second")]
        )

    with pytest.raises(ZipValidationError, match="Duplicate archive entry"):

        validator.validate(archive_path)


# ==========================================
# 19. Case Insensitive Duplicates
# ==========================================


def test_case_insensitive_duplicates(validator, tmp_path):

    archive_path = create_archive(
        tmp_path, [("Integration.iflw", "First"), ("integration.iflw", "Second")]
    )

    with pytest.raises(ZipValidationError, match="Duplicate archive entry"):

        validator.validate(archive_path)


# ==========================================
# 20. Unicode Duplicate Paths
# ==========================================


def test_unicode_duplicates(validator, tmp_path):

    archive_path = create_archive(
        tmp_path, [("caf\u00e9.txt", "First"), ("cafe\u0301.txt", "Second")]
    )

    with pytest.raises(ZipValidationError, match="Duplicate archive entry"):

        validator.validate(archive_path)


# ==========================================
# 21. File and Directory Conflicts
# ==========================================


@pytest.mark.parametrize(
    "entries",
    [
        [("src", "File"), ("src/flow.iflw", "Flow")],
        [("src/flow.iflw", "Flow"), ("src", "File")],
    ],
)
def test_path_conflicts(validator, tmp_path, entries):

    archive_path = create_archive(tmp_path, entries)

    with pytest.raises(ZipValidationError, match="path conflict"):

        validator.validate(archive_path)


# ==========================================
# 22. Symbolic Link Protection
# ==========================================


def test_symbolic_link(validator, tmp_path):

    archive_path = tmp_path / "integration.zip"

    entry = ZipInfo("link.txt")

    entry.create_system = 3

    entry.external_attr = (stat.S_IFLNK | 0o777) << 16

    with ZipFile(archive_path, "w") as archive:

        archive.writestr(entry, "target.txt")

    with pytest.raises(ZipValidationError, match="Symbolic links"):

        validator.validate(archive_path)


# ==========================================
# 23. Special File Protection
# ==========================================


@pytest.mark.parametrize(
    "file_type", [stat.S_IFIFO, stat.S_IFCHR, stat.S_IFBLK, stat.S_IFSOCK]
)
def test_special_files(validator, file_type):

    entry = ZipInfo("special.txt")

    entry.external_attr = (file_type | 0o600) << 16

    with pytest.raises(ZipValidationError, match="Special files"):

        validator._validate_entry_type(entry)


# ==========================================
# 24. Encrypted Entry Protection
# ==========================================


@pytest.mark.parametrize("flag", [0x01, 0x40, 0x41])
def test_encrypted_entries(validator, flag):

    entry = ZipInfo("encrypted.txt")

    entry.flag_bits = flag

    with pytest.raises(ZipValidationError, match="Encrypted ZIP files"):

        validator._validate_encryption(entry)


# ==========================================
# 25. Unsupported Compression
# ==========================================


@pytest.mark.parametrize("compression", [12, 14, 99])
def test_unsupported_compression(validator, compression):

    entry = ZipInfo("file.txt")

    entry.compress_type = compression

    with pytest.raises(ZipValidationError, match="Unsupported ZIP compression"):

        validator._validate_compression(entry)


# ==========================================
# 26. Individual File Size Limit
# ==========================================


def test_individual_file_size(validator):

    entry = ZipInfo("large.txt")

    entry.file_size = 10 * 1024 * 1024 + 1

    entry.compress_size = 1024

    with pytest.raises(ZipValidationError, match="Individual file size"):

        validator._validate_file_size(entry)


# ==========================================
# 27. Total Extracted Size Limit
# ==========================================


def test_total_extracted_size(tmp_path):

    validator = ZipValidator(
        max_entries=500,
        max_extracted_size_bytes=100,
        max_single_file_size_bytes=80,
        max_compression_ratio=100,
    )

    archive_path = create_archive(
        tmp_path, [("file1.txt", b"A" * 60), ("file2.txt", b"B" * 60)]
    )

    with pytest.raises(ZipValidationError, match="Total extracted size"):

        validator.validate(archive_path)


# ==========================================
# 28. Compression Ratio Protection
# ==========================================


def test_compression_ratio(validator):

    entry = ZipInfo("compressed.txt")

    entry.file_size = 10001

    entry.compress_size = 100

    with pytest.raises(ZipValidationError, match="compression ratio exceeded"):

        validator._validate_compression_ratio(entry)


# ==========================================
# 29. Exact Compression Ratio Limit
# ==========================================


def test_exact_compression_ratio(validator):

    entry = ZipInfo("compressed.txt")

    entry.file_size = 10000

    entry.compress_size = 100

    validator._validate_compression_ratio(entry)


# ==========================================
# 30. Invalid Compressed Size
# ==========================================


def test_zero_compressed_size(validator):

    entry = ZipInfo("invalid.txt")

    entry.file_size = 100

    entry.compress_size = 0

    with pytest.raises(ZipValidationError, match="Invalid compressed file size"):

        validator._validate_compression_ratio(entry)


# ==========================================
# 31. Null Byte Protection
# ==========================================


def test_null_byte_path(validator):

    entry = ZipInfo("sample.txt")

    entry.orig_filename = "sample\x00.txt"

    with pytest.raises(ZipValidationError, match="Null bytes"):

        validator._validate_entry_path(entry)


# ==========================================
# 32. Invalid Security Configuration
# ==========================================


@pytest.mark.parametrize("limit", [0, -1, True, False, None, "100", 1.5])
def test_invalid_configuration(limit):

    with pytest.raises(ValueError, match="positive integers"):

        ZipValidator(
            max_entries=limit,
            max_extracted_size_bytes=52428800,
            max_single_file_size_bytes=10485760,
            max_compression_ratio=100,
        )


# ==========================================
# 33. Valid Directory Structure
# ==========================================


def test_valid_directory_structure(validator, tmp_path):

    archive_path = create_archive(
        tmp_path,
        [
            ("src/", ""),
            ("src/main/", ""),
            ("src/main/resources/", ""),
            ("src/main/resources/flow.iflw", "<flow/>"),
        ],
    )

    result = validator.validate(archive_path)

    assert result.total_entries == 4

    assert result.total_directories == 3

    assert result.total_files == 1


# ==========================================
# 34. Valid SAP CPI Resource Paths
# ==========================================


@pytest.mark.parametrize(
    "filename",
    [
        "META-INF/MANIFEST.MF",
        "src/main/resources/scenarioflows/integrationflow/Flow.iflw",
        "src/main/resources/script/script1.groovy",
        "src/main/resources/mapping/Employee.mmap",
        "src/main/resources/xsd/Employee.xsd",
        "src/main/resources/wsdl/Employee.wsdl",
        "src/main/resources/parameters.prop",
        ".project",
    ],
)
def test_valid_sap_resource_paths(validator, tmp_path, filename):

    archive_path = create_archive(tmp_path, [(filename, "Test content")])

    result = validator.validate(archive_path)

    assert result.total_files == 1


# ==========================================
# 35. Validation Without Extraction
# ==========================================


def test_no_extraction(validator, tmp_path):

    archive_path = create_archive(
        tmp_path,
        [("resources/flow.iflw", "<flow/>"), ("resources/script.groovy", "// Test")],
    )

    validator.validate(archive_path)

    assert not (tmp_path / "resources").exists()

    assert archive_path.exists()
