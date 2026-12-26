"""
FlowDocs AI - Cumulative Compression Security Tests

Tests dynamic extraction limits, cumulative compression
ratios, budget boundaries and independent extraction
budget initialization.
"""

from io import BytesIO
from zipfile import ZipFile, ZIP_STORED, ZIP_DEFLATED

import pytest

from app.security.zip_validator import ZipValidator

from app.security.extraction_budget import (
    ExtractionBudget,
    ExtractionBudgetError,
)

from app.services.nested_extraction_service import (
    NestedExtractionService,
    NestedExtractionError,
)

# ==========================================
# Test Constants
# ==========================================


KB = 1024

MB = 1024 * 1024

MAX_ENTRIES = 500

MAX_EXTRACTED_SIZE = 50 * MB

MAX_SINGLE_FILE_SIZE = 10 * MB

MAX_COMPRESSION_RATIO = 100


# ==========================================
# Test Fixtures
# ==========================================


@pytest.fixture
def zip_validator():

    return ZipValidator(
        max_entries=MAX_ENTRIES,
        max_extracted_size_bytes=MAX_EXTRACTED_SIZE,
        max_single_file_size_bytes=MAX_SINGLE_FILE_SIZE,
        max_compression_ratio=MAX_COMPRESSION_RATIO,
    )


@pytest.fixture
def service(zip_validator):

    return NestedExtractionService(zip_validator)


# ==========================================
# ZIP Creation Helper
# ==========================================


def create_zip_bytes(
    files,
    compression=ZIP_STORED,
):

    buffer = BytesIO()

    with ZipFile(
        buffer,
        mode="w",
        compression=compression,
    ) as archive:

        for filename, content in files.items():

            archive.writestr(
                filename,
                content,
            )

    return buffer.getvalue()


# ==========================================
# Dynamic Extraction Limit Calculation
# ==========================================


@pytest.mark.parametrize(
    "archive_size, expected_limit",
    [
        (1, 100),
        (10, 1000),
        (100, 10000),
        (1 * KB, 100 * KB),
        (5 * KB, 500 * KB),
        (10 * KB, 1000 * KB),
        (50 * KB, 5000 * KB),
        (100 * KB, 10000 * KB),
        (250 * KB, 25000 * KB),
        (500 * KB, 50000 * KB),
        (512 * KB, 50 * MB),
        (1 * MB, 50 * MB),
        (2 * MB, 50 * MB),
        (5 * MB, 50 * MB),
        (10 * MB, 50 * MB),
    ],
)
def test_dynamic_extraction_limit(
    service,
    archive_size,
    expected_limit,
):

    result = service._calculate_effective_extraction_limit(archive_size)

    assert result == expected_limit


# ==========================================
# Invalid Original Archive Sizes
# ==========================================


@pytest.mark.parametrize(
    "archive_size",
    [
        0,
        -1,
        -100,
        -1024,
        True,
        False,
        None,
        "1024",
        1024.5,
        [],
        {},
    ],
)
def test_invalid_original_archive_size(
    service,
    archive_size,
):

    with pytest.raises(
        NestedExtractionError,
        match="Original archive size is invalid",
    ):

        service._calculate_effective_extraction_limit(archive_size)


# ==========================================
# Maximum Configured Limit Protection
# ==========================================


@pytest.mark.parametrize(
    "archive_size",
    [
        512 * KB,
        1 * MB,
        5 * MB,
        10 * MB,
        100 * MB,
        1000 * MB,
    ],
)
def test_effective_limit_never_exceeds_maximum(
    service,
    archive_size,
):

    effective_limit = service._calculate_effective_extraction_limit(archive_size)

    assert effective_limit <= MAX_EXTRACTED_SIZE


def test_exact_limit_transition(service):

    archive_size = MAX_EXTRACTED_SIZE // 100

    result = service._calculate_effective_extraction_limit(archive_size)

    assert result == MAX_EXTRACTED_SIZE


def test_one_byte_below_limit_transition(service):

    archive_size = (MAX_EXTRACTED_SIZE // 100) - 1

    result = service._calculate_effective_extraction_limit(archive_size)

    assert result == MAX_EXTRACTED_SIZE - 100


def test_one_byte_above_limit_transition(service):

    archive_size = (MAX_EXTRACTED_SIZE // 100) + 1

    result = service._calculate_effective_extraction_limit(archive_size)

    assert result == MAX_EXTRACTED_SIZE


# ==========================================
# Integer Arithmetic Protection
# ==========================================


def test_effective_limit_is_integer(service):

    result = service._calculate_effective_extraction_limit(12345)

    assert type(result) is int


def test_large_integer_does_not_overflow(service):

    result = service._calculate_effective_extraction_limit(10**100)

    assert result == MAX_EXTRACTED_SIZE


def test_calculation_is_deterministic(service):

    first = service._calculate_effective_extraction_limit(123456)

    second = service._calculate_effective_extraction_limit(123456)

    assert first == second


# ==========================================
# Configurable Compression Ratios
# ==========================================


@pytest.mark.parametrize(
    "ratio",
    [
        1,
        5,
        10,
        25,
        50,
        100,
        200,
        500,
    ],
)
def test_configurable_compression_ratio(
    ratio,
):

    validator = ZipValidator(
        max_entries=500,
        max_extracted_size_bytes=50 * MB,
        max_single_file_size_bytes=10 * MB,
        max_compression_ratio=ratio,
    )

    service = NestedExtractionService(validator)

    archive_size = 10 * KB

    result = service._calculate_effective_extraction_limit(archive_size)

    expected_limit = min(
        50 * MB,
        archive_size * ratio,
    )

    assert result == expected_limit


# ==========================================
# Budget Initialization Using Real ZIP Files
# ==========================================


def test_budget_initialization(
    service,
    tmp_path,
):

    archive_path = tmp_path / "integration.zip"

    archive_path.write_bytes(
        create_zip_bytes(
            {
                "integration.iflw": b"<definitions/>",
            }
        )
    )

    budget = service._initialize_budget(archive_path)

    assert isinstance(
        budget,
        ExtractionBudget,
    )

    assert budget.max_entries == MAX_ENTRIES

    assert budget.used_entries == 1

    assert budget.used_extracted_bytes == len(b"<definitions/>")


def test_budget_uses_actual_archive_size(
    service,
    tmp_path,
):

    archive_path = tmp_path / "integration.zip"

    archive_path.write_bytes(
        create_zip_bytes(
            {
                "flow.iflw": b"Integration contents",
            }
        )
    )

    actual_size = archive_path.stat().st_size

    budget = service._initialize_budget(archive_path)

    expected_limit = min(
        MAX_EXTRACTED_SIZE,
        actual_size * MAX_COMPRESSION_RATIO,
    )

    assert budget.max_extracted_size_bytes == expected_limit


def test_original_archive_entries_are_consumed(
    service,
    tmp_path,
):

    archive_path = tmp_path / "package.zip"

    archive_path.write_bytes(
        create_zip_bytes(
            {
                "first.iflw": b"First",
                "second.iflw": b"Second",
                "parameters.prop": b"Properties",
            }
        )
    )

    budget = service._initialize_budget(archive_path)

    assert budget.used_entries == 3

    assert budget.remaining_entries == 497


def test_original_extracted_bytes_are_consumed(
    service,
    tmp_path,
):

    archive_path = tmp_path / "package.zip"

    files = {
        "first.iflw": b"First integration",
        "second.iflw": b"Second integration",
        "parameters.prop": b"Properties",
    }

    archive_path.write_bytes(create_zip_bytes(files))

    budget = service._initialize_budget(archive_path)

    expected_bytes = sum(len(content) for content in files.values())

    assert budget.used_extracted_bytes == expected_bytes


def test_remaining_bytes_are_calculated_correctly(
    service,
    tmp_path,
):

    archive_path = tmp_path / "integration.zip"

    archive_path.write_bytes(
        create_zip_bytes(
            {
                "flow.iflw": b"Integration",
            }
        )
    )

    budget = service._initialize_budget(archive_path)

    assert budget.remaining_bytes == (
        budget.max_extracted_size_bytes - budget.used_extracted_bytes
    )


def test_deflated_archive_budget(
    service,
    tmp_path,
):

    archive_path = tmp_path / "compressed.zip"

    content = bytes(range(256)) * 4

    archive_path.write_bytes(
        create_zip_bytes(
            {
                "integration.iflw": content,
            },
            compression=ZIP_DEFLATED,
        )
    )

    budget = service._initialize_budget(archive_path)

    assert budget.used_extracted_bytes == len(content)

    assert budget.max_extracted_size_bytes == min(
        MAX_EXTRACTED_SIZE,
        archive_path.stat().st_size * MAX_COMPRESSION_RATIO,
    )


# ==========================================
# Cumulative Budget Boundary Protection
# ==========================================


def test_exact_remaining_budget_is_allowed(
    service,
    tmp_path,
):

    archive_path = tmp_path / "integration.zip"

    archive_path.write_bytes(
        create_zip_bytes(
            {
                "flow.iflw": b"Integration",
            }
        )
    )

    budget = service._initialize_budget(archive_path)

    remaining = budget.remaining_bytes

    budget.consume(
        entries=1,
        extracted_bytes=remaining,
    )

    assert budget.remaining_bytes == 0


def test_one_byte_above_budget_is_rejected(
    service,
    tmp_path,
):

    archive_path = tmp_path / "integration.zip"

    archive_path.write_bytes(
        create_zip_bytes(
            {
                "flow.iflw": b"Integration",
            }
        )
    )

    budget = service._initialize_budget(archive_path)

    with pytest.raises(
        ExtractionBudgetError,
    ):

        budget.consume(
            entries=1,
            extracted_bytes=budget.remaining_bytes + 1,
        )


def test_rejected_consumption_preserves_budget(
    service,
    tmp_path,
):

    archive_path = tmp_path / "integration.zip"

    archive_path.write_bytes(
        create_zip_bytes(
            {
                "flow.iflw": b"Integration",
            }
        )
    )

    budget = service._initialize_budget(archive_path)

    original_state = budget.snapshot()

    with pytest.raises(
        ExtractionBudgetError,
    ):

        budget.consume(
            entries=1,
            extracted_bytes=budget.remaining_bytes + 1,
        )

    assert budget.snapshot() == original_state


def test_multiple_artifacts_share_budget(
    service,
    tmp_path,
):

    archive_path = tmp_path / "package.zip"

    archive_path.write_bytes(
        create_zip_bytes(
            {
                "flow.iflw": b"Integration",
            }
        )
    )

    budget = service._initialize_budget(archive_path)

    initial_bytes = budget.used_extracted_bytes

    initial_entries = budget.used_entries

    budget.consume(
        entries=2,
        extracted_bytes=1000,
    )

    budget.consume(
        entries=3,
        extracted_bytes=2000,
    )

    budget.consume(
        entries=4,
        extracted_bytes=3000,
    )

    assert budget.used_entries == (initial_entries + 9)

    assert budget.used_extracted_bytes == (initial_bytes + 6000)


def test_multiple_artifacts_exceeding_budget(
    service,
    tmp_path,
):

    archive_path = tmp_path / "package.zip"

    archive_path.write_bytes(
        create_zip_bytes(
            {
                "flow.iflw": b"Integration",
            }
        )
    )

    budget = service._initialize_budget(archive_path)

    available = budget.remaining_bytes

    first_artifact = available // 2

    second_artifact = available - first_artifact

    budget.consume(
        entries=1,
        extracted_bytes=first_artifact,
    )

    budget.consume(
        entries=1,
        extracted_bytes=second_artifact,
    )

    with pytest.raises(
        ExtractionBudgetError,
    ):

        budget.consume(
            entries=1,
            extracted_bytes=1,
        )


# ==========================================
# Archive Entry Limit Protection
# ==========================================


def test_exact_entry_limit_is_allowed(
    service,
    tmp_path,
):

    archive_path = tmp_path / "integration.zip"

    archive_path.write_bytes(
        create_zip_bytes(
            {
                "flow.iflw": b"Integration",
            }
        )
    )

    budget = service._initialize_budget(archive_path)

    budget.consume(
        entries=budget.remaining_entries,
        extracted_bytes=0,
    )

    assert budget.remaining_entries == 0


def test_entry_limit_exceeded_is_rejected(
    service,
    tmp_path,
):

    archive_path = tmp_path / "integration.zip"

    archive_path.write_bytes(
        create_zip_bytes(
            {
                "flow.iflw": b"Integration",
            }
        )
    )

    budget = service._initialize_budget(archive_path)

    with pytest.raises(
        ExtractionBudgetError,
    ):

        budget.consume(
            entries=budget.remaining_entries + 1,
            extracted_bytes=0,
        )


# ==========================================
# Independent Upload Budgets
# ==========================================


def test_independent_upload_budgets(
    service,
    tmp_path,
):

    first_archive = tmp_path / "first.zip"

    second_archive = tmp_path / "second.zip"

    first_archive.write_bytes(
        create_zip_bytes(
            {
                "first.iflw": b"First integration",
            }
        )
    )

    second_archive.write_bytes(
        create_zip_bytes(
            {
                "second.iflw": b"Second integration",
            }
        )
    )

    first_budget = service._initialize_budget(first_archive)

    second_budget = service._initialize_budget(second_archive)

    assert first_budget is not second_budget

    second_initial_state = second_budget.snapshot()

    first_budget.consume(
        entries=5,
        extracted_bytes=1000,
    )

    assert second_budget.snapshot() == second_initial_state


def test_reinitialization_creates_fresh_budget(
    service,
    tmp_path,
):

    archive_path = tmp_path / "integration.zip"

    archive_path.write_bytes(
        create_zip_bytes(
            {
                "flow.iflw": b"Integration",
            }
        )
    )

    first_budget = service._initialize_budget(archive_path)

    initial_state = first_budget.snapshot()

    first_budget.consume(
        entries=5,
        extracted_bytes=1000,
    )

    second_budget = service._initialize_budget(archive_path)

    assert first_budget is not second_budget

    assert second_budget.snapshot() == initial_state


def test_different_archive_sizes_create_different_limits(
    service,
    tmp_path,
):

    small_archive = tmp_path / "small.zip"

    large_archive = tmp_path / "large.zip"

    small_archive.write_bytes(
        create_zip_bytes(
            {
                "small.iflw": b"A" * 100,
            }
        )
    )

    large_archive.write_bytes(
        create_zip_bytes(
            {
                "large.iflw": b"B" * 10000,
            }
        )
    )

    small_budget = service._initialize_budget(small_archive)

    large_budget = service._initialize_budget(large_archive)

    assert small_budget.max_extracted_size_bytes < large_budget.max_extracted_size_bytes
