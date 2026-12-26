"""
FlowDocs AI - Resource and Parameter Parser

Discovers supporting SAP CPI integration resources,
reads bounded metadata, identifies externalized
parameters and resolves component resource references.

Scripts and supporting archives are never executed.
"""

from __future__ import annotations

import hashlib
import logging
import os
import re
import stat

from collections import defaultdict
from pathlib import Path

from defusedxml import ElementTree as SafeET
from defusedxml.common import DefusedXmlException
from xml.etree.ElementTree import ParseError

from app.parsers.models import (
    ExternalizedParameter,
    IntegrationResource,
    ParsedIntegrationFlow,
    ParserWarning,
    ResourceType,
)

logger = logging.getLogger(__name__)


# ==========================================
# Resource Parser Exception
# ==========================================


class ResourceParserError(Exception):
    """Raised when resource discovery fails."""


# ==========================================
# Resource Parser
# ==========================================


class ResourceParser:
    """Discover and classify SAP CPI resources."""

    MAX_METADATA_SIZE = 1024 * 1024

    MAX_RESOURCE_ENTRIES = 2000

    MAX_PARAMETERS = 2000

    MAX_METADATA_TOTAL = 4 * 1024 * 1024

    MAX_PARAMETER_REFERENCES = 10000

    RESOURCE_TYPES = {
        ".groovy": ResourceType.GROOVY,
        ".js": ResourceType.JAVASCRIPT,
        ".mmap": ResourceType.MESSAGE_MAPPING,
        ".xslt": ResourceType.XSLT,
        ".xsl": ResourceType.XSLT,
        ".xsd": ResourceType.XSD,
        ".wsdl": ResourceType.WSDL,
        ".edmx": ResourceType.EDMX,
        ".prop": ResourceType.PROPERTIES,
        ".properties": ResourceType.PROPERTIES,
        ".propdef": ResourceType.PROPERTY_DEFINITION,
        ".xml": ResourceType.XML,
        ".json": ResourceType.JSON,
        ".jar": ResourceType.ARCHIVE,
        ".zip": ResourceType.ARCHIVE,
    }

    BINARY_EXTENSIONS = frozenset(
        {
            ".jar",
            ".zip",
            ".class",
            ".png",
            ".jpg",
            ".jpeg",
            ".gif",
            ".pdf",
            ".p12",
            ".pfx",
            ".jks",
            ".der",
            ".bin",
        }
    )

    SENSITIVE_PARAMETER_PATTERN = re.compile(
        r"password|passwd|secret|token|"
        r"apikey|accesskey|privatekey|"
        r"credential|authorization|"
        r"clientsecret|bearer|signature|"
        r"securitymaterial|connectionstring",
        re.IGNORECASE,
    )

    EXTERNALIZED_PATTERN = re.compile(r"\{\{([^{}]{1,256})\}\}")

    PARAMETER_NAME_PATTERN = re.compile(r"^[^\x00-\x1f\x7f]{1,256}$")

    # ======================================
    # Main Resource Parser
    # ======================================

    def parse(
        self,
        flow: ParsedIntegrationFlow,
        *,
        source_root: Path,
    ) -> ParsedIntegrationFlow:

        if not isinstance(flow, ParsedIntegrationFlow):

            raise ResourceParserError("A parsed integration flow is required.")

        if not isinstance(source_root, Path):

            raise ResourceParserError("A validated artifact directory is required.")

        warnings = list(flow.warnings)

        resources = []

        configured_parameters = {}

        parameter_definitions = {}

        manifest = {}

        metadata_total = 0

        try:

            root = self._validate_root(source_root)

            files = self._discover_files(root)

            for path in files:

                relative_path = path.relative_to(root).as_posix()

                # Integration definitions were already
                # processed by the BPMN parser.

                if path.suffix.casefold() == ".iflw":

                    continue

                # Eclipse project metadata is not
                # an integration supporting resource.

                if relative_path == ".project":

                    continue

                resource_type = self._resource_type(path)

                file_stat = path.lstat()

                resource_id = self._resource_id(
                    flow.flow_id,
                    relative_path,
                )

                resource = IntegrationResource(
                    resource_id=resource_id,
                    file_name=path.name,
                    relative_path=relative_path,
                    resource_type=resource_type,
                    size_bytes=file_stat.st_size,
                    is_binary=(path.suffix.casefold() in self.BINARY_EXTENSIONS),
                )

                resources.append(resource)

                normalized_path = relative_path.casefold()

                # Only read recognized integration
                # metadata files.

                metadata_kind = None

                if normalized_path == "meta-inf/manifest.mf":

                    metadata_kind = "manifest"

                elif normalized_path in {
                    "src/main/resources/parameters.prop",
                    "parameters.prop",
                }:

                    metadata_kind = "properties"

                elif normalized_path in {
                    "src/main/resources/parameters.propdef",
                    "parameters.propdef",
                }:

                    metadata_kind = "definitions"

                if metadata_kind is None:

                    continue

                if (
                    file_stat.st_size > self.MAX_METADATA_SIZE
                    or metadata_total + file_stat.st_size > self.MAX_METADATA_TOTAL
                ):

                    warnings.append(
                        ParserWarning(
                            code="METADATA_SIZE_LIMIT",
                            message=(
                                "A metadata resource exceeded "
                                "the permitted reading limit."
                            ),
                            element_id=resource_id,
                        )
                    )

                    continue

                metadata_total += file_stat.st_size

                try:

                    payload = self._read_metadata(
                        path,
                        root,
                    )

                    if metadata_kind == "manifest":

                        manifest.update(self._parse_manifest(payload))

                    elif metadata_kind == "properties":

                        configured_parameters.update(self._parse_properties(payload))

                    elif metadata_kind == "definitions":

                        definitions = self._parse_parameter_definitions(payload)

                        parameter_definitions.update(definitions)

                        if not definitions:

                            definition_root = SafeET.fromstring(
                                payload,
                                forbid_dtd=True,
                                forbid_entities=True,
                                forbid_external=True,
                            )

                            if any(
                                self._local_name(item.tag)
                                not in {
                                    "parameters",
                                    "param_references",
                                }
                                for item in definition_root.iter()
                            ):

                                warnings.append(
                                    ParserWarning(
                                        code=("UNRECOGNIZED_PARAMETER_SCHEMA"),
                                        message=(
                                            "A parameter definition "
                                            "format was not recognized."
                                        ),
                                        element_id=resource_id,
                                    )
                                )

                except (
                    UnicodeError,
                    ParseError,
                    DefusedXmlException,
                    ValueError,
                ):

                    warnings.append(
                        ParserWarning(
                            code="INVALID_RESOURCE_METADATA",
                            message=(
                                "A supporting metadata file "
                                "could not be interpreted safely."
                            ),
                            element_id=resource_id,
                        )
                    )

            resources = self._resolve_resource_references(
                flow,
                resources,
                warnings,
            )

            parameters = self._build_parameters(
                flow,
                configured_parameters,
                parameter_definitions,
            )

            result = flow.model_copy(
                update={
                    "name": (flow.name or manifest.get("bundle-name")),
                    "version": (flow.version or manifest.get("bundle-version")),
                    "resources": tuple(resources),
                    "parameters": tuple(parameters),
                    "warnings": tuple(dict.fromkeys(warnings)),
                }
            )

            logger.info(
                "Resource parsing completed. "
                "Resources: %d, Parameters: %d, "
                "Warnings: %d.",
                len(result.resources),
                len(result.parameters),
                len(result.warnings),
            )

            return result

        except ResourceParserError:

            raise

        except (OSError, RuntimeError) as exc:

            raise ResourceParserError(
                "Unable to inspect integration resources."
            ) from exc

    # ======================================
    # Root Directory Validation
    # ======================================

    def _validate_root(
        self,
        root: Path,
    ) -> Path:

        if not root.is_absolute():

            raise ResourceParserError("Artifact directory must be absolute.")

        if self._is_unsafe_path(root):

            raise ResourceParserError("Unsafe artifact directory.")

        if not root.is_dir():

            raise ResourceParserError("Artifact directory does not exist.")

        resolved = root.resolve(strict=True)

        if resolved != root:

            raise ResourceParserError("Unexpected artifact directory resolution.")

        return resolved

    # ======================================
    # Resource Discovery
    # ======================================

    def _discover_files(
        self,
        root: Path,
    ) -> list[Path]:

        files = []

        directories = [root]

        entry_count = 0

        while directories:

            current = directories.pop()

            if self._is_unsafe_path(current):

                raise ResourceParserError("Unsafe resource directory detected.")

            for path in current.iterdir():

                entry_count += 1

                if entry_count > self.MAX_RESOURCE_ENTRIES:

                    raise ResourceParserError("Resource discovery limit exceeded.")

                if self._is_unsafe_path(path):

                    raise ResourceParserError("Unsafe resource path detected.")

                resolved = path.resolve(strict=True)

                if resolved != path or not resolved.is_relative_to(root):

                    raise ResourceParserError(
                        "Resource path escapes artifact directory."
                    )

                file_stat = path.lstat()

                if stat.S_ISDIR(file_stat.st_mode):

                    directories.append(path)

                    continue

                if not stat.S_ISREG(file_stat.st_mode):

                    raise ResourceParserError("Unsupported filesystem resource.")

                if file_stat.st_nlink != 1:

                    raise ResourceParserError(
                        "Linked resource files are not permitted."
                    )

                files.append(path)

        return sorted(
            files,
            key=lambda item: item.relative_to(root).as_posix(),
        )

    # ======================================
    # Unsafe Path Detection
    # ======================================

    @staticmethod
    def _is_unsafe_path(
        path: Path,
    ) -> bool:

        if path.is_symlink():

            return True

        is_junction = getattr(
            path,
            "is_junction",
            None,
        )

        if is_junction and is_junction():

            return True

        file_stat = path.lstat()

        attributes = getattr(
            file_stat,
            "st_file_attributes",
            0,
        )

        reparse_flag = getattr(
            stat,
            "FILE_ATTRIBUTE_REPARSE_POINT",
            0,
        )

        return bool(attributes & reparse_flag)

    # ======================================
    # Resource Classification
    # ======================================

    def _resource_type(
        self,
        path: Path,
    ) -> ResourceType:

        if path.name.casefold() == "manifest.mf":

            return ResourceType.MANIFEST

        return self.RESOURCE_TYPES.get(
            path.suffix.casefold(),
            ResourceType.OTHER,
        )

    # ======================================
    # Resource Identifier
    # ======================================

    @staticmethod
    def _resource_id(
        flow_id: str,
        relative_path: str,
    ) -> str:

        identity = f"{flow_id}\x00{relative_path}"

        digest = hashlib.sha256(identity.encode("utf-8")).hexdigest()

        return f"resource:{digest}"

    # ======================================
    # Bounded Metadata Reading
    # ======================================

    def _read_metadata(
        self,
        path: Path,
        root: Path,
    ) -> bytes:

        if self._is_unsafe_path(path):

            raise ResourceParserError("Unsafe metadata resource.")

        resolved = path.resolve(strict=True)

        if resolved != path or not resolved.is_relative_to(root):

            raise ResourceParserError("Invalid metadata resource location.")

        previous_stat = path.lstat()

        if not stat.S_ISREG(previous_stat.st_mode) or previous_stat.st_nlink != 1:

            raise ResourceParserError("Invalid metadata resource type.")

        flags = (
            os.O_RDONLY
            | getattr(os, "O_NOFOLLOW", 0)
            | getattr(os, "O_BINARY", 0)
            | getattr(os, "O_NONBLOCK", 0)
        )

        descriptor = os.open(path, flags)

        with os.fdopen(descriptor, "rb") as file:

            current_stat = os.fstat(file.fileno())

            if (
                not stat.S_ISREG(current_stat.st_mode)
                or current_stat.st_nlink != 1
                or not os.path.samestat(
                    previous_stat,
                    current_stat,
                )
            ):

                raise ResourceParserError("Metadata resource changed unexpectedly.")

            payload = file.read(self.MAX_METADATA_SIZE + 1)

        if len(payload) > self.MAX_METADATA_SIZE:

            raise ResourceParserError("Metadata reading limit exceeded.")

        return payload

    # ======================================
    # Manifest Parsing
    # ======================================

    @staticmethod
    def _parse_manifest(
        payload: bytes,
    ) -> dict[str, str]:

        text = payload.decode("utf-8-sig")

        logical_lines = []

        for line in text.splitlines():

            # The main manifest section ends
            # at the first empty line.

            if not line:

                break

            if line.startswith(" ") and logical_lines:

                logical_lines[-1] += line[1:]

            else:

                logical_lines.append(line)

        permitted_keys = {
            "bundle-name",
            "bundle-version",
            "bundle-symbolicname",
            "manifest-version",
            "sap-bundletype",
            "sap-nodetype",
            "sap-runtimeprofile",
        }

        metadata = {}

        for line in logical_lines:

            key, separator, value = line.partition(":")

            if not separator:

                continue

            key = key.strip().casefold()

            value = value.strip()

            if key not in permitted_keys:

                continue

            if not value or len(value) > 256:

                continue

            if any(ord(character) < 32 for character in value):

                continue

            metadata[key] = value

        return metadata

    # ======================================
    # Properties Parsing
    # ======================================

    def _parse_properties(
        self,
        payload: bytes,
    ) -> dict[str, bool]:

        try:

            text = payload.decode("utf-8-sig")

        except UnicodeDecodeError:

            text = payload.decode("iso-8859-1")

        parameters = {}

        pending = []

        for line in text.splitlines():

            line = line.lstrip(" \t\f")

            if not pending and (
                not line or line.startswith("#") or line.startswith("!")
            ):

                continue

            slash_count = len(line) - len(line.rstrip("\\"))

            if slash_count % 2 == 1:

                pending.append(line[:-1])

                continue

            pending.append(line)

            logical_line = "".join(pending)

            pending.clear()

            key, has_value = self._split_property(logical_line)

            if not key:

                continue

            if not self._valid_parameter_name(key):

                continue

            parameters[key] = has_value

            if len(parameters) > self.MAX_PARAMETERS:

                raise ResourceParserError("Parameter discovery limit exceeded.")

        if pending:

            raise ValueError("Incomplete property continuation.")

        return parameters

    # ======================================
    # Individual Property Processing
    # ======================================

    @staticmethod
    def _split_property(
        line: str,
    ) -> tuple[str, bool]:

        key_characters = []

        escaped = False

        position = 0

        while position < len(line):

            character = line[position]

            if escaped:

                if character == "u":

                    digits = line[position + 1 : position + 5]

                    if not re.fullmatch(
                        r"[0-9a-fA-F]{4}",
                        digits,
                    ):

                        raise ValueError("Invalid Unicode property escape.")

                    key_characters.append(chr(int(digits, 16)))

                    position += 5

                    escaped = False

                    continue

                escaped_characters = {
                    "t": "\t",
                    "n": "\n",
                    "r": "\r",
                    "f": "\f",
                }

                key_characters.append(
                    escaped_characters.get(
                        character,
                        character,
                    )
                )

                escaped = False

            elif character == "\\":

                escaped = True

            elif character in "=:\t\f ":

                break

            else:

                key_characters.append(character)

            position += 1

        remainder = line[position:].lstrip(" \t\f")

        if remainder.startswith(("=", ":")):

            remainder = remainder[1:].lstrip(" \t\f")

        key = "".join(key_characters).strip()

        # Only retain whether a value exists.
        # Never retain the actual parameter value.

        return key, bool(remainder)

    # ======================================
    # Parameter Definition Parsing
    # ======================================

    def _parse_parameter_definitions(
        self,
        payload: bytes,
    ) -> dict[str, dict]:

        root = SafeET.fromstring(
            payload,
            forbid_dtd=True,
            forbid_entities=True,
            forbid_external=True,
        )

        definitions = {}

        element_count = 0

        for element in root.iter():

            element_count += 1

            if element_count > 20000:

                raise ResourceParserError("Parameter XML element limit exceeded.")

            element_name = self._local_name(element.tag)

            if element_name not in {
                "parameter",
                "param",
                "param_reference",
                "parameter_reference",
            }:

                continue

            fields = {}

            for key, value in element.attrib.items():

                fields[self._local_name(key)] = value

            for child in element:

                child_name = self._local_name(child.tag)

                if child.text is not None:

                    fields[child_name] = child.text.strip()

            name = (
                fields.get("name")
                or fields.get("key")
                or fields.get("param_name")
                or fields.get("parameter_name")
                or fields.get("ref")
            )

            if not name:

                continue

            name = name.strip()

            if not self._valid_parameter_name(name):

                continue

            data_type = (
                fields.get("type") or fields.get("datatype") or fields.get("data_type")
            )

            if data_type and (
                len(data_type) > 64
                or not re.fullmatch(
                    r"[A-Za-z0-9_.:-]+",
                    data_type,
                )
            ):

                data_type = None

            has_default = any(
                bool(fields.get(key))
                for key in (
                    "default",
                    "defaultvalue",
                    "default_value",
                )
            )

            sensitive = any(
                str(fields.get(key, "")).casefold() in {"true", "1", "yes"}
                for key in (
                    "sensitive",
                    "secure",
                    "issensitive",
                    "is_sensitive",
                )
            )

            definitions[name] = {
                "data_type": data_type,
                "has_default_value": has_default,
                "is_sensitive": sensitive,
            }

            if len(definitions) > self.MAX_PARAMETERS:

                raise ResourceParserError("Parameter definition limit exceeded.")

        return definitions

    # ======================================
    # Externalized Parameter Construction
    # ======================================

    def _build_parameters(
        self,
        flow: ParsedIntegrationFlow,
        configured: dict[str, bool],
        definitions: dict[str, dict],
    ) -> list[ExternalizedParameter]:

        references = defaultdict(set)

        reference_count = 0

        for owner_id, properties in self._property_groups(flow):

            for property_item in properties:

                if property_item.is_sensitive or not property_item.value:

                    continue

                for match in self.EXTERNALIZED_PATTERN.finditer(property_item.value):

                    name = match.group(1).strip()

                    if not self._valid_parameter_name(name):

                        continue

                    reference_count += 1

                    if reference_count > self.MAX_PARAMETER_REFERENCES:

                        raise ResourceParserError("Parameter reference limit exceeded.")

                    references[name].add(owner_id)

        names = set(configured) | set(definitions) | set(references)

        if len(names) > self.MAX_PARAMETERS:

            raise ResourceParserError("Combined parameter limit exceeded.")

        parameters = []

        for name in sorted(names):

            definition = definitions.get(name, {})

            normalized_name = re.sub(
                r"[^a-zA-Z0-9]",
                "",
                name,
            )

            sensitive = bool(
                definition.get("is_sensitive")
                or self.SENSITIVE_PARAMETER_PATTERN.search(normalized_name)
            )

            parameters.append(
                ExternalizedParameter(
                    name=name,
                    data_type=definition.get("data_type"),
                    has_configured_value=configured.get(
                        name,
                        False,
                    ),
                    has_default_value=definition.get(
                        "has_default_value",
                        False,
                    ),
                    is_sensitive=(True if sensitive else None),
                    referenced_by=tuple(sorted(references.get(name, set()))),
                )
            )

        return parameters

    # ======================================
    # SAP Property Groups
    # ======================================

    @staticmethod
    def _property_groups(
        flow: ParsedIntegrationFlow,
    ):

        yield flow.flow_id, flow.properties

        for participant in flow.participants:

            yield (
                participant.participant_id,
                participant.properties,
            )

        for message in flow.message_flows:

            yield message.flow_id, message.properties

        for process in flow.processes:

            yield process.process_id, process.properties

            for component in process.components:

                yield (
                    component.component_id,
                    component.properties,
                )

            for sequence in process.sequence_flows:

                yield (
                    sequence.flow_id,
                    sequence.properties,
                )

    # ======================================
    # Resource Reference Resolution
    # ======================================

    def _resolve_resource_references(
        self,
        flow: ParsedIntegrationFlow,
        resources: list[IntegrationResource],
        warnings: list[ParserWarning],
    ) -> list[IntegrationResource]:

        path_index = {}

        filename_index = defaultdict(list)

        references = defaultdict(set)

        for resource in resources:

            path_index[resource.relative_path] = resource

            filename_index[resource.file_name].append(resource)

        for process in flow.processes:

            for component in process.components:

                for reference in component.resource_references:

                    candidates = {}

                    expected_paths = (
                        reference,
                        f"src/main/resources/{reference}",
                    )

                    for expected_path in expected_paths:

                        resource = path_index.get(expected_path)

                        if resource is not None:

                            candidates[resource.resource_id] = resource

                    # A bare filename may only be
                    # matched when it is unique.

                    if not candidates and "/" not in reference:

                        for resource in filename_index.get(
                            reference,
                            [],
                        ):

                            candidates[resource.resource_id] = resource

                    if len(candidates) == 1:

                        resource = next(iter(candidates.values()))

                        references[resource.resource_id].add(component.component_id)

                    elif len(candidates) > 1:

                        warnings.append(
                            ParserWarning(
                                code="AMBIGUOUS_RESOURCE_REFERENCE",
                                message=(
                                    "Multiple supporting resources "
                                    "match a component reference."
                                ),
                                element_id=component.component_id,
                            )
                        )

                    else:

                        warnings.append(
                            ParserWarning(
                                code="UNRESOLVED_RESOURCE_REFERENCE",
                                message=(
                                    "A referenced supporting " "resource was not found."
                                ),
                                element_id=component.component_id,
                            )
                        )

        return [
            resource.model_copy(
                update={
                    "referenced_by": tuple(
                        sorted(
                            references.get(
                                resource.resource_id,
                                set(),
                            )
                        )
                    )
                }
            )
            for resource in resources
        ]

    # ======================================
    # Parameter Name Validation
    # ======================================

    def _valid_parameter_name(
        self,
        name: str,
    ) -> bool:

        return bool(self.PARAMETER_NAME_PATTERN.fullmatch(name)) and not any(
            0xD800 <= ord(character) <= 0xDFFF for character in name
        )

    # ======================================
    # XML Local Name
    # ======================================

    @staticmethod
    def _local_name(
        tag: str,
    ) -> str:

        if not isinstance(tag, str):

            return ""

        return tag.rsplit("}", 1)[-1].casefold()
