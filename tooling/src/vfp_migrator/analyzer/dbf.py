"""Lector binario propio para tablas Visual FoxPro (.DBF) y dBASE."""

from __future__ import annotations

import datetime
import struct
from collections.abc import Iterator
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

from vfp_migrator.analyzer.codepages import (
    CodepageInfo,
    decode_vfp_bytes,
    resolve_codepage,
)
from vfp_migrator.analyzer.fpt import FptFormatError, FptReader, find_companion_memo_file

DBF_HEADER_SIZE = 32
FIELD_DESC_SIZE = 32
VFP_BACKLINK_SIZE = 263
VFP_VERSIONS_WITH_BACKLINK = frozenset({0x30, 0x31, 0x32})

FIELD_FLAG_SYSTEM = 0x01
FIELD_FLAG_NULLABLE = 0x02
FIELD_FLAG_BINARY = 0x04

TABLE_FLAG_HAS_CDX = 0x01
TABLE_FLAG_HAS_MEMO = 0x02
TABLE_FLAG_IS_DBC = 0x04

BINARY_FIELD_TYPES = frozenset({"G", "P", "W"})
MEMO_FIELD_TYPES = frozenset({"M", "G", "P", "W"})


class DbfFormatError(Exception):
    """Error estructural al abrir o interpretar un archivo DBF."""


@dataclass(frozen=True)
class DbfField:
    """Descriptor de un campo en la cabecera DBF."""

    name: str
    field_type: str
    offset: int
    length: int
    decimals: int
    flags: int

    @property
    def is_system(self) -> bool:
        return bool(self.flags & FIELD_FLAG_SYSTEM) or self.field_type == "0"

    @property
    def is_nullable(self) -> bool:
        return bool(self.flags & FIELD_FLAG_NULLABLE)

    @property
    def is_binary(self) -> bool:
        return bool(self.flags & FIELD_FLAG_BINARY) or self.field_type in BINARY_FIELD_TYPES


@dataclass(frozen=True)
class DbfHeader:
    """Cabecera decodificada de una tabla DBF."""

    version: int
    last_update: datetime.date | None
    declared_record_count: int
    header_length: int
    record_length: int
    table_flags: int
    codepage: CodepageInfo
    fields: tuple[DbfField, ...]
    backlink_dbc: str | None

    @property
    def has_memo_flag(self) -> bool:
        return bool(self.table_flags & TABLE_FLAG_HAS_MEMO) or any(
            f.field_type in MEMO_FIELD_TYPES for f in self.fields
        )

    @property
    def has_null_flags(self) -> bool:
        return any(f.field_type == "0" or f.name.lower() == "_nullflags" for f in self.fields)


@dataclass(frozen=True)
class DbfRecord:
    """Registro individual decodificado de una tabla DBF."""

    recno: int
    deleted: bool
    values: dict[str, Any]


@dataclass
class DbfReadStats:
    """Estadísticas y diagnósticos acumulados durante la lectura de un DBF."""

    records_total: int = 0
    records_readable: int = 0
    records_active: int = 0
    records_deleted: int = 0
    encoding_replacements: int = 0
    trailing_spaces_fields: dict[str, int] = field(default_factory=dict)
    binary_memos_by_field: dict[str, int] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)

    def add_warning(self, message: str) -> None:
        if message not in self.warnings:
            self.warnings.append(message)


def _julian_to_date(julian_day: int) -> datetime.date:
    """Convierte un número de día juliano astronómico (VFP tipo T) a datetime.date."""
    # Algoritmo estándar de Richards / Fliegel-Van Flandern para calendario gregoriano.
    a = julian_day + 32044
    b = (4 * a + 3) // 146097
    c = a - (146097 * b) // 4
    d = (4 * c + 3) // 1461
    e = c - (1461 * d) // 4
    m = (5 * e + 2) // 153
    day = e - (153 * m + 2) // 5 + 1
    month = m + 3 - 12 * (m // 10)
    year = 100 * b + d - 4800 + (m // 10)
    return datetime.date(year, month, day)


class DbfReader:
    """Lector binario de solo lectura para tablas Visual FoxPro (.DBF)."""

    def __init__(
        self,
        path: Path,
        *,
        default_encoding: str = "cp850",
        override_encoding: str | None = None,
    ) -> None:
        self.path = path
        if not path.is_file():
            raise DbfFormatError(
                f"No se encontró el archivo DBF '{path}'. Verifique la ruta de entrada."
            )

        self._raw = path.read_bytes()
        self.file_size = len(self._raw)
        if self.file_size < DBF_HEADER_SIZE:
            raise DbfFormatError(
                f"El archivo DBF '{path}' está truncado ({self.file_size} bytes; "
                f"se esperaban al menos {DBF_HEADER_SIZE} bytes de cabecera)."
            )

        self.header = self._parse_header(
            default_encoding=default_encoding,
            override_encoding=override_encoding,
        )
        self._null_bit_map, self._varlen_bit_map, self._null_flags_field = (
            self._build_null_bit_maps()
        )
        self._fpt_reader: FptReader | None = None
        self._fpt_error: str | None = None
        self._init_memo_reader()

    def _parse_header(
        self,
        *,
        default_encoding: str,
        override_encoding: str | None,
    ) -> DbfHeader:
        version = self._raw[0]
        yy, mm, dd = self._raw[1], self._raw[2], self._raw[3]
        last_update: datetime.date | None = None
        if 1 <= mm <= 12 and 1 <= dd <= 31:
            try:
                last_update = datetime.date(1900 + yy, mm, dd)
            except ValueError:
                last_update = None

        declared_record_count = struct.unpack_from("<I", self._raw, 4)[0]
        header_length = struct.unpack_from("<H", self._raw, 8)[0]
        record_length = struct.unpack_from("<H", self._raw, 10)[0]
        table_flags = self._raw[28]
        codepage_byte = self._raw[29]

        if header_length < DBF_HEADER_SIZE + 1 or header_length > self.file_size:
            raise DbfFormatError(
                f"Cabecera inválida en '{self.path}': header_length={header_length}, "
                f"tamaño del archivo={self.file_size}."
            )
        if record_length < 1:
            raise DbfFormatError(
                f"Longitud de registro inválida ({record_length}) en '{self.path}'."
            )

        codepage = resolve_codepage(
            codepage_byte,
            default_encoding=default_encoding,
            override_encoding=override_encoding,
        )

        fields: list[DbfField] = []
        pos = DBF_HEADER_SIZE
        running_offset = 1  # Byte 0 del registro es la marca de borrado.
        terminator_pos = header_length

        while pos < header_length:
            if self._raw[pos] == 0x0D:
                terminator_pos = pos
                break
            if pos + FIELD_DESC_SIZE > header_length:
                raise DbfFormatError(
                    f"Descriptor de campo truncado en offset {pos} de '{self.path}'."
                )
            desc = self._raw[pos : pos + FIELD_DESC_SIZE]
            raw_name = desc[0:11].split(b"\x00", 1)[0]
            name = raw_name.decode("ascii", errors="replace").strip()
            field_type = chr(desc[11])
            length = desc[16]
            decimals = desc[17]
            flags = desc[18]
            if field_type == "C" and decimals > 0 and length + decimals * 256 > 255:
                # Extensión dBASE para campos Character > 255 bytes.
                length = length + decimals * 256
                decimals = 0

            fields.append(
                DbfField(
                    name=name,
                    field_type=field_type,
                    offset=running_offset,
                    length=length,
                    decimals=decimals,
                    flags=flags,
                )
            )
            running_offset += length
            pos += FIELD_DESC_SIZE

        if not fields:
            raise DbfFormatError(f"La tabla '{self.path}' no define ningún campo en su cabecera.")

        backlink_dbc: str | None = None
        if version in VFP_VERSIONS_WITH_BACKLINK:
            backlink_start = terminator_pos + 1
            backlink_end = min(backlink_start + VFP_BACKLINK_SIZE, header_length)
            if backlink_end > backlink_start:
                raw_backlink = self._raw[backlink_start:backlink_end].split(b"\x00", 1)[0]
                decoded_backlink = raw_backlink.decode(codepage.encoding, errors="replace").strip()
                if decoded_backlink:
                    backlink_dbc = decoded_backlink

        return DbfHeader(
            version=version,
            last_update=last_update,
            declared_record_count=declared_record_count,
            header_length=header_length,
            record_length=record_length,
            table_flags=table_flags,
            codepage=codepage,
            fields=tuple(fields),
            backlink_dbc=backlink_dbc,
        )

    def _build_null_bit_maps(
        self,
    ) -> tuple[dict[str, int], dict[str, int], DbfField | None]:
        """Calcula los índices de bit en _NullFlags para campos V/Q y nullables."""
        null_flags_field: DbfField | None = None
        for fld in self.header.fields:
            if fld.field_type == "0" or fld.name.lower() == "_nullflags":
                null_flags_field = fld
                break

        if null_flags_field is None:
            return {}, {}, None

        null_bits: dict[str, int] = {}
        varlen_bits: dict[str, int] = {}
        bit_index = 0
        for fld in self.header.fields:
            if fld is null_flags_field:
                continue
            if fld.field_type in {"V", "Q"}:
                varlen_bits[fld.name] = bit_index
                bit_index += 1
            if fld.is_nullable:
                null_bits[fld.name] = bit_index
                bit_index += 1

        return null_bits, varlen_bits, null_flags_field

    def _init_memo_reader(self) -> None:
        if not self.header.has_memo_flag:
            return
        memo_path = find_companion_memo_file(self.path)
        if memo_path is None:
            self._fpt_error = (
                f"memo_ilegible: falta archivo memo asociado (.fpt/.dct) para '{self.path.name}'."
            )
            return
        try:
            self._fpt_reader = FptReader(memo_path)
        except FptFormatError as exc:
            self._fpt_error = f"memo_ilegible: {exc}"

    @staticmethod
    def _is_bit_set(flags_bytes: bytes, bit_index: int) -> bool:
        byte_index = bit_index // 8
        if byte_index >= len(flags_bytes):
            return False
        return bool(flags_bytes[byte_index] & (1 << (bit_index % 8)))

    def _decode_field(
        self,
        fld: DbfField,
        raw: bytes,
        null_flags_bytes: bytes,
        stats: DbfReadStats,
    ) -> Any:
        encoding = self.header.codepage.encoding

        null_bit = self._null_bit_map.get(fld.name)
        if null_bit is not None and self._is_bit_set(null_flags_bytes, null_bit):
            return None

        ftype = fld.field_type

        if ftype == "0":
            return raw

        if ftype == "C":
            if fld.is_binary:
                return raw
            decoded = decode_vfp_bytes(raw, encoding)
            stats.encoding_replacements += decoded.replacements
            if decoded.trailing_spaces > 0:
                stats.trailing_spaces_fields[fld.name] = (
                    stats.trailing_spaces_fields.get(fld.name, 0) + 1
                )
            return decoded.text

        if ftype == "V":
            varlen_bit = self._varlen_bit_map.get(fld.name)
            actual_raw = raw
            if varlen_bit is not None and self._is_bit_set(null_flags_bytes, varlen_bit):
                actual_len = raw[-1] if raw else 0
                actual_raw = raw[: min(actual_len, len(raw))]
            if fld.is_binary:
                return actual_raw
            decoded = decode_vfp_bytes(actual_raw, encoding)
            stats.encoding_replacements += decoded.replacements
            return decoded.text

        if ftype == "Q":
            varlen_bit = self._varlen_bit_map.get(fld.name)
            if varlen_bit is not None and self._is_bit_set(null_flags_bytes, varlen_bit):
                actual_len = raw[-1] if raw else 0
                return raw[: min(actual_len, len(raw))]
            return raw

        if ftype == "I":
            return struct.unpack("<i", raw)[0] if len(raw) == 4 else None

        if ftype == "Y":
            if len(raw) != 8:
                return None
            raw_int = struct.unpack("<q", raw)[0]
            return Decimal(raw_int) / Decimal(10000)

        if ftype == "B":
            return struct.unpack("<d", raw)[0] if len(raw) == 8 else None

        if ftype in {"N", "F"}:
            text = raw.decode("ascii", errors="replace").strip()
            if not text or set(text) <= {"*", "-"}:
                if "*" in text:
                    stats.add_warning(
                        f"Desbordamiento numérico ('*') en campo '{fld.name}' "
                        f"de '{self.path.name}'."
                    )
                return None
            try:
                if fld.decimals == 0 and "." not in text:
                    return int(text)
                return Decimal(text)
            except (ValueError, InvalidOperation):
                stats.add_warning(
                    f"Valor numérico inválido {text!r} en campo '{fld.name}' de '{self.path.name}'."
                )
                return None

        if ftype == "D":
            text = raw.decode("ascii", errors="replace").strip()
            if not text or text == "00000000" or len(text) != 8 or not text.isdigit():
                return None
            try:
                return datetime.date(int(text[0:4]), int(text[4:6]), int(text[6:8]))
            except ValueError:
                stats.add_warning(
                    f"Fecha inválida {text!r} en campo '{fld.name}' de '{self.path.name}'."
                )
                return None

        if ftype == "T":
            if len(raw) != 8:
                return None
            julian_day, millis = struct.unpack("<II", raw)
            if julian_day == 0 and millis == 0:
                return None
            try:
                base_date = _julian_to_date(julian_day)
                return datetime.datetime(
                    base_date.year,
                    base_date.month,
                    base_date.day,
                ) + datetime.timedelta(milliseconds=millis)
            except (ValueError, OverflowError):
                stats.add_warning(
                    f"DateTime inválido ({julian_day}, {millis}) en campo '{fld.name}'."
                )
                return None

        if ftype == "L":
            ch = raw.decode("ascii", errors="replace").strip().upper()
            if ch in {"T", "Y"}:
                return True
            if ch in {"F", "N"}:
                return False
            return None

        if ftype in MEMO_FIELD_TYPES:
            return self._decode_memo_field(fld, raw, stats)

        return raw

    def _decode_memo_field(
        self,
        fld: DbfField,
        raw: bytes,
        stats: DbfReadStats,
    ) -> str | bytes | None:
        block_number = 0
        if len(raw) == 4:
            block_number = struct.unpack("<I", raw)[0]
        else:
            text_num = raw.decode("ascii", errors="replace").strip()
            if text_num.isdigit():
                block_number = int(text_num)

        if block_number == 0:
            return b"" if fld.is_binary else ""

        if self._fpt_reader is None:
            if self._fpt_error:
                stats.add_warning(self._fpt_error)
            return b"" if fld.is_binary else ""

        try:
            memo = self._fpt_reader.read_block(block_number)
        except FptFormatError as exc:
            stats.add_warning(f"memo_ilegible: {exc}")
            return b"" if fld.is_binary else ""

        if memo.truncated:
            stats.add_warning(
                f"memo_ilegible: bloque memo {block_number} truncado en campo '{fld.name}'."
            )

        if fld.is_binary or memo.is_binary:
            stats.binary_memos_by_field[fld.name] = (
                stats.binary_memos_by_field.get(fld.name, 0) + 1
            )
            return memo.data

        decoded = decode_vfp_bytes(memo.data, self.header.codepage.encoding)
        stats.encoding_replacements += decoded.replacements
        return decoded.text

    def iter_records(self, stats: DbfReadStats | None = None) -> Iterator[DbfRecord]:
        """Itera los registros del DBF desde disco (solo lectura) actualizando ``stats``."""
        active_stats = stats if stats is not None else DbfReadStats()
        if self.header.codepage.assumed:
            active_stats.add_warning(
                f"encoding_asumido: codepage {self.header.codepage.byte_hex} no reconocido; "
                f"se asumió {self.header.codepage.encoding}."
            )
        if self._fpt_error:
            active_stats.add_warning(self._fpt_error)

        pos = self.header.header_length
        rec_len = self.header.record_length
        recno = 0

        while pos < self.file_size:
            first_byte = self._raw[pos]
            if first_byte == 0x1A:
                break
            if pos + rec_len > self.file_size:
                active_stats.add_warning(
                    f"Registro truncado al final de '{self.path.name}' en offset {pos}."
                )
                break

            rec_bytes = self._raw[pos : pos + rec_len]
            pos += rec_len
            recno += 1

            if first_byte == 0x2A:
                deleted = True
            elif first_byte == 0x20:
                deleted = False
            else:
                deleted = False
                active_stats.add_warning(
                    f"Marca de borrado inesperada 0x{first_byte:02x} en registro {recno}."
                )

            null_flags_bytes = b""
            if self._null_flags_field is not None:
                nf_start = self._null_flags_field.offset
                nf_end = nf_start + self._null_flags_field.length
                null_flags_bytes = rec_bytes[nf_start:nf_end]

            values: dict[str, Any] = {}
            for fld in self.header.fields:
                f_start = fld.offset
                f_end = f_start + fld.length
                values[fld.name] = self._decode_field(
                    fld,
                    rec_bytes[f_start:f_end],
                    null_flags_bytes,
                    active_stats,
                )

            active_stats.records_total += 1
            active_stats.records_readable += 1
            if deleted:
                active_stats.records_deleted += 1
            else:
                active_stats.records_active += 1

            yield DbfRecord(recno=recno, deleted=deleted, values=values)

        if active_stats.records_total != self.header.declared_record_count:
            active_stats.add_warning(
                f"Discrepancia de registros en '{self.path.name}': "
                f"header declara {self.header.declared_record_count}, "
                f"leídos {active_stats.records_total}."
            )

    def read_all(self) -> tuple[list[DbfRecord], DbfReadStats]:
        """Lee todos los registros del DBF y retorna ``(registros, estadisticas)``."""
        stats = DbfReadStats()
        records = list(self.iter_records(stats))
        return records, stats
