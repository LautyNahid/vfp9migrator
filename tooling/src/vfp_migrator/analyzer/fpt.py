"""Lector binario de archivos memo Visual FoxPro (.FPT y .DCT)."""

from __future__ import annotations

import struct
from dataclasses import dataclass
from pathlib import Path

FPT_HEADER_SIZE = 512
FPT_BLOCK_HEADER_SIZE = 8
FPT_BLOCK_TYPE_TEXT = 1


class FptFormatError(Exception):
    """Error estructural al abrir o leer un archivo memo FPT/DCT."""


@dataclass(frozen=True)
class FptMemo:
    """Bloque memo leído desde un archivo FPT/DCT."""

    block_number: int
    block_type: int
    is_binary: bool
    data: bytes
    declared_length: int
    truncated: bool = False


COMPANION_MEMO_EXTENSIONS: dict[str, str] = {
    ".dbf": ".fpt",
    ".dbc": ".dct",
    ".pjx": ".pjt",
    ".scx": ".sct",
    ".vcx": ".vct",
    ".frx": ".frt",
    ".mnx": ".mnt",
    ".lbx": ".lbt",
}


def find_companion_memo_file(table_path: Path) -> Path | None:
    """Busca el archivo memo asociado (.fpt, .dct, .pjt, .sct, etc.) sin distinguir mayúsculas."""
    suffix = table_path.suffix.lower()
    target_ext = COMPANION_MEMO_EXTENSIONS.get(suffix)
    if target_ext is None:
        return None

    expected_name = f"{table_path.stem}{target_ext}".lower()
    parent = table_path.parent
    if not parent.is_dir():
        return None

    for candidate in sorted(parent.iterdir(), key=lambda p: p.name.lower()):
        if candidate.is_file() and candidate.name.lower() == expected_name:
            return candidate
    return None


class FptReader:
    """Lector de solo lectura para archivos memo VFP (.FPT / .DCT)."""

    def __init__(self, path: Path) -> None:
        self.path = path
        if not path.is_file():
            raise FptFormatError(
                f"No se encontró el archivo memo '{path}'. "
                "Verifique que el archivo .FPT/.DCT acompañe a la tabla."
            )

        self._raw = path.read_bytes()
        self.file_size = len(self._raw)
        if self.file_size < FPT_HEADER_SIZE:
            raise FptFormatError(
                f"El archivo memo '{path}' está truncado ({self.file_size} bytes; "
                f"se esperaban al menos {FPT_HEADER_SIZE} bytes de cabecera)."
            )

        self.next_block: int = struct.unpack_from(">I", self._raw, 0)[0]
        raw_block_size: int = struct.unpack_from(">H", self._raw, 6)[0]
        if raw_block_size == 0:
            self.block_size = 512
        elif raw_block_size < 33:
            # En formatos FoxPro antiguos un valor 1..32 indica múltiplos de 512 bytes.
            self.block_size = raw_block_size * 512
        else:
            self.block_size = raw_block_size

    def read_block(self, block_number: int) -> FptMemo:
        """Lee un bloque memo por su índice de bloque (1-based en DBF/FPT)."""
        if block_number <= 0:
            raise FptFormatError(
                f"Número de bloque memo inválido ({block_number}) en '{self.path}'."
            )

        offset = block_number * self.block_size
        if offset < FPT_HEADER_SIZE or offset + FPT_BLOCK_HEADER_SIZE > self.file_size:
            raise FptFormatError(
                f"Bloque memo {block_number} fuera de rango en '{self.path}' "
                f"(offset {offset}, tamaño archivo {self.file_size})."
            )

        block_type, declared_length = struct.unpack_from(">II", self._raw, offset)
        data_start = offset + FPT_BLOCK_HEADER_SIZE
        data_end = data_start + declared_length

        truncated = data_end > self.file_size
        actual_end = min(data_end, self.file_size)
        data = self._raw[data_start:actual_end]

        return FptMemo(
            block_number=block_number,
            block_type=block_type,
            is_binary=(block_type != FPT_BLOCK_TYPE_TEXT),
            data=data,
            declared_length=declared_length,
            truncated=truncated,
        )
