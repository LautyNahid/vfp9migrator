"""Parser léxico tolerante para programas Visual FoxPro (.PRG)."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

# Palabras reservadas y funciones integradas comunes de VFP que no se reportan como llamadas UDF.
VFP_BUILTIN_FUNCTIONS: frozenset[str] = frozenset(
    {
        "abs",
        "acos",
        "addbs",
        "adir",
        "aerror",
        "afields",
        "ainstance",
        "alen",
        "alias",
        "alltrim",
        "amembers",
        "ascan",
        "asc",
        "asin",
        "asort",
        "at",
        "atc",
        "atan",
        "between",
        "bof",
        "cast",
        "cdow",
        "ceiling",
        "chr",
        "chrtran",
        "cmonth",
        "ctod",
        "ctot",
        "curdir",
        "date",
        "datetime",
        "day",
        "dbf",
        "deleted",
        "directory",
        "dodefault",
        "dow",
        "dtoc",
        "dtos",
        "dtot",
        "empty",
        "eof",
        "error",
        "evl",
        "evaluate",
        "execscript",
        "fcount",
        "field",
        "file",
        "floor",
        "forceext",
        "forcepath",
        "found",
        "fullpath",
        "getfile",
        "getobject",
        "getwordcount",
        "getwordnum",
        "gomonth",
        "hour",
        "icase",
        "if",
        "iif",
        "inlist",
        "int",
        "isalpha",
        "isdigit",
        "isnull",
        "isreadonly",
        "justext",
        "justfname",
        "justpath",
        "juststem",
        "left",
        "len",
        "like",
        "lineno",
        "locate",
        "log",
        "lookup",
        "lower",
        "ltrim",
        "max",
        "mcol",
        "mdown",
        "message",
        "messagebox",
        "min",
        "minute",
        "mod",
        "month",
        "mrow",
        "newobject",
        "nvl",
        "occurs",
        "order",
        "os",
        "padc",
        "padl",
        "padr",
        "parameters",
        "pcount",
        "pemstatus",
        "program",
        "proper",
        "rat",
        "reccount",
        "recno",
        "recsize",
        "replicate",
        "rgb",
        "right",
        "rlock",
        "round",
        "rtrim",
        "sec",
        "seconds",
        "seek",
        "select",
        "set",
        "sign",
        "sin",
        "space",
        "sqlcancel",
        "sqlcommit",
        "sqlconnect",
        "sqldisconnect",
        "sqlexec",
        "sqlgetprop",
        "sqlmoreresults",
        "sqlprepare",
        "sqlrollback",
        "sqlsetprop",
        "sqlstringconnect",
        "sqrt",
        "str",
        "strconv",
        "strtofile",
        "strtran",
        "stuff",
        "substr",
        "sys",
        "tableupdate",
        "tablerevert",
        "tag",
        "time",
        "transform",
        "trim",
        "ttoc",
        "ttod",
        "type",
        "upper",
        "used",
        "val",
        "vartype",
        "version",
        "while",
        "year",
        "createobject",
        "createobjectex",
        "not",
        "and",
        "or",
        "in",
        "for",
        "case",
        "with",
        "return",
    }
)

# Regex estructurales de VFP 9
_INCLUDE_RE = re.compile(
    r"""^\s*#INCLUDE\s+(?:"([^"]+)"|'([^']+)'|\[([^\]]+)\]|(\S+))""",
    re.IGNORECASE,
)
_DEFINE_CLASS_RE = re.compile(
    r"^\s*DEFINE\s+CLASS\s+([A-Za-z_][A-Za-z0-9_]*)\s+AS\s+([A-Za-z_][A-Za-z0-9_]*)"
    r"(?:\s+OF\s+(?:\"([^\"]+)\"|'([^']+)'|(\S+)))?",
    re.IGNORECASE,
)
_ENDDEFINE_RE = re.compile(r"^\s*ENDDEFINE\b", re.IGNORECASE)
_PROC_FUNC_RE = re.compile(
    r"^\s*(?:(?:HIDDEN|PROTECTED)\s+)?(PROCEDURE|PROC|FUNCTION|FUNC)\s+([A-Za-z_][A-Za-z0-9_]*)",
    re.IGNORECASE,
)
_END_PROC_FUNC_RE = re.compile(r"^\s*(?:ENDPROC|ENDFUNC)\b", re.IGNORECASE)

# Llamadas y dependencias
_DO_FORM_RE = re.compile(
    r"""^\s*DO\s+FORM\s+(?:"([^"]+)"|'([^']+)'|([A-Za-z0-9_./\\:-]+))""",
    re.IGNORECASE,
)
_DO_PROC_RE = re.compile(
    r"""^\s*DO\s+([A-Za-z0-9_./\\:-]+)(?:\s+IN\s+(?:"([^"]+)"|'([^']+)'|([A-Za-z0-9_./\\:-]+)))?""",
    re.IGNORECASE,
)
_REPORT_FORM_RE = re.compile(
    r"""^\s*REPORT\s+FORM\s+(?:"([^"]+)"|'([^']+)'|([A-Za-z0-9_./\\:-]+))""",
    re.IGNORECASE,
)
_SET_PROC_CLASS_RE = re.compile(
    r"^\s*SET\s+(PROCEDURE|CLASSLIB)\s+TO\s+(.+)",
    re.IGNORECASE,
)
_USE_TABLE_RE = re.compile(
    r"""^\s*USE\s+(?:"([^"]+)"|'([^']+)'|([A-Za-z_][A-Za-z0-9_!./\\-]*))""",
    re.IGNORECASE,
)
_CREATEOBJECT_RE = re.compile(
    r"""\b(CREATEOBJECT|CREATEOBJECTEX|NEWOBJECT|GETOBJECT)\s*\(\s*(?:"([^"]+)"|'([^']+)'|([^,)\s]+))""",
    re.IGNORECASE,
)
_FUNC_CALL_RE = re.compile(r"(?<![.\w])([A-Za-z_][A-Za-z0-9_]*)\s*\(")

# Features riesgosas (§6.1)
_SQLEXEC_RE = re.compile(
    r"\b(SQLEXEC|SQLCONNECT|SQLSTRINGCONNECT|SQLDISCONNECT|SQLPREPARE)\b",
    re.IGNORECASE,
)
_DECLARE_DLL_RE = re.compile(
    r"^\s*DECLARE\b.+\bIN\s+([A-Za-z0-9_.\"'\\/-]+)",
    re.IGNORECASE,
)
_MACRO_RE = re.compile(r"(?<!&)&(?!&)([A-Za-z_][A-Za-z0-9_]*\.?)")
_EVAL_RE = re.compile(r"\b(EVALUATE|EXECSCRIPT)\s*\(", re.IGNORECASE)

# Decisiones para complejidad ciclomática simple
_COMPLEXITY_RE = re.compile(
    r"\b(IF|ELSEIF|CASE|FOR|SCAN|CATCH|AND|OR|IIF)\b|\bDO\s+WHILE\b",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class PrgRoutine:
    """Procedimiento o función de nivel superior detectado en un .PRG."""

    kind: str  # "procedure" | "function"
    name: str
    start_line: int
    loc: int


@dataclass(frozen=True)
class PrgClass:
    """Clase definida mediante DEFINE CLASS en un .PRG."""

    name: str
    parent_class: str
    classlib: str | None
    start_line: int
    methods_count: int
    loc: int


@dataclass(frozen=True)
class PrgInclude:
    """Directiva #INCLUDE encontrada en un .PRG."""

    include_path: str
    line: int


@dataclass(frozen=True)
class PrgCall:
    """Llamada o referencia saliente desde un .PRG."""

    origin: str
    target: str
    line: int
    call_type: str


@dataclass(frozen=True)
class PrgRiskHit:
    """Ocurrencia de una feature riesgosa de VFP (§6.1) en un .PRG."""

    category: str
    severity: str  # "alta" | "media" | "baja"
    line: int
    detail: str
    recommendation: str


@dataclass
class PrgParseResult:
    """Resultado completo del parseo de un archivo .PRG."""

    name: str
    rel_path: str
    loc: int
    cyclomatic_complexity: int
    encoding_used: str
    encoding_replacements: int
    procedures: list[PrgRoutine] = field(default_factory=list)
    functions: list[PrgRoutine] = field(default_factory=list)
    classes: list[PrgClass] = field(default_factory=list)
    includes: list[PrgInclude] = field(default_factory=list)
    calls: list[PrgCall] = field(default_factory=list)
    risks: list[PrgRiskHit] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class _LogicalLine:
    start_line: int
    physical_lines: int
    code: str  # sin comentarios, conserva literales
    masked: str  # sin comentarios, literales reemplazados por ""


def _strip_comment_and_mask(line: str) -> tuple[str, str]:
    """Elimina comentarios && inline y produce (código limpio, código con strings enmascarados)."""
    code_chars: list[str] = []
    masked_chars: list[str] = []
    in_quote: str | None = None
    i = 0
    n = len(line)

    while i < n:
        ch = line[i]
        if in_quote is not None:
            code_chars.append(ch)
            if ch == in_quote:
                in_quote = None
                masked_chars.append('"')
            i += 1
            continue

        if ch == "&" and i + 1 < n and line[i + 1] == "&":
            # Comentario inline de VFP (&&)
            break

        if ch in ('"', "'"):
            in_quote = ch
            code_chars.append(ch)
            masked_chars.append('"')
            i += 1
            continue

        if ch == "[":
            # En VFP [...] puede ser delimitador de string o índice de array.
            # Lo tratamos como literal solo si no sigue inmediatamente a un identificador o ).
            prev_non_space = "".join(code_chars).rstrip()
            is_array_index = bool(
                prev_non_space
                and (prev_non_space[-1].isalnum() or prev_non_space[-1] in ("_", ")"))
            )
            if not is_array_index:
                in_quote = "]"
                code_chars.append(ch)
                masked_chars.append('"')
                i += 1
                continue

        code_chars.append(ch)
        masked_chars.append(ch)
        i += 1

    return "".join(code_chars).strip(), "".join(masked_chars).strip()


def _is_full_line_comment(stripped: str) -> bool:
    if not stripped:
        return True
    if stripped.startswith("*") or stripped.startswith("&&"):
        return True
    upper = stripped.upper()
    if upper == "NOTE" or upper.startswith("NOTE ") or upper.startswith("NOTE\t"):
        return True
    return False


def _preprocess_lines(text: str) -> tuple[list[_LogicalLine], int]:
    """Agrupa continuaciones ';' y calcula LOC efectivas."""
    raw_lines = text.splitlines()
    logical_lines: list[_LogicalLine] = []
    effective_loc = 0

    acc_code: list[str] = []
    acc_masked: list[str] = []
    acc_start = 0
    acc_phys = 0

    for lineno, raw in enumerate(raw_lines, start=1):
        stripped = raw.strip()
        if _is_full_line_comment(stripped):
            continue

        code_part, masked_part = _strip_comment_and_mask(raw)
        if not code_part:
            continue

        effective_loc += 1

        continues = code_part.endswith(";")
        if continues:
            code_part = code_part[:-1].rstrip()
            masked_part = masked_part[:-1].rstrip()

        if not acc_code:
            acc_start = lineno
        acc_code.append(code_part)
        acc_masked.append(masked_part)
        acc_phys += 1

        if not continues:
            logical_lines.append(
                _LogicalLine(
                    start_line=acc_start,
                    physical_lines=acc_phys,
                    code=" ".join(acc_code).strip(),
                    masked=" ".join(acc_masked).strip(),
                )
            )
            acc_code = []
            acc_masked = []
            acc_phys = 0

    if acc_code:
        logical_lines.append(
            _LogicalLine(
                start_line=acc_start,
                physical_lines=acc_phys,
                code=" ".join(acc_code).strip(),
                masked=" ".join(acc_masked).strip(),
            )
        )

    return logical_lines, effective_loc


def _decode_prg_bytes(
    raw: bytes,
    *,
    override_encoding: str | None = None,
) -> tuple[str, str, int]:
    """Decodifica un archivo .PRG con cascada determinista UTF-8 -> cp1252."""
    if override_encoding:
        text = raw.decode(override_encoding, errors="replace")
        return text, override_encoding, text.count("\ufffd")

    try:
        text = raw.decode("utf-8-sig", errors="strict")
        return text, "utf-8", 0
    except UnicodeDecodeError:
        text = raw.decode("cp1252", errors="replace")
        return text, "cp1252", text.count("\ufffd")


def _clean_ref(token: str) -> str:
    return token.strip().strip("\"'[]").replace("\\", "/")


def _is_activex_progid(class_name: str, func_name: str) -> bool:
    if func_name.lower() == "getobject":
        return True
    # En VFP/Windows los ProgID COM/ActiveX llevan punto (ej. Excel.Application, WScript.Shell)
    return "." in class_name and not class_name.lower().endswith(".vcx")


def parse_prg(
    prg_path: Path,
    rel_path: str,
    *,
    override_encoding: str | None = None,
) -> PrgParseResult:
    """Parsea un archivo .PRG extrayendo estructura, llamadas, complejidad y riesgos."""
    raw = prg_path.read_bytes()
    text, encoding_used, replacements = _decode_prg_bytes(
        raw, override_encoding=override_encoding
    )
    logical_lines, total_loc = _preprocess_lines(text)

    procedures: list[PrgRoutine] = []
    functions: list[PrgRoutine] = []
    classes: list[PrgClass] = []
    includes: list[PrgInclude] = []
    calls: list[PrgCall] = []
    risks: list[PrgRiskHit] = []
    warnings: list[str] = []

    if replacements > 0:
        warnings.append(
            f"Se reemplazaron {replacements} caracteres inválidos "
            f"al decodificar con {encoding_used}."
        )

    # Estado de contexto durante el barrido
    current_routine: dict[str, object] | None = None
    current_class: dict[str, object] | None = None
    current_method: str | None = None
    cyclomatic = 1

    def _close_routine() -> None:
        nonlocal current_routine
        if current_routine is None:
            return
        routine = PrgRoutine(
            kind=str(current_routine["kind"]),
            name=str(current_routine["name"]),
            start_line=int(current_routine["start_line"]),  # type: ignore[arg-type]
            loc=int(current_routine["loc"]),  # type: ignore[arg-type]
        )
        if routine.kind == "procedure":
            procedures.append(routine)
        else:
            functions.append(routine)
        current_routine = None

    def _close_class() -> None:
        nonlocal current_class, current_method
        if current_class is None:
            return
        classes.append(
            PrgClass(
                name=str(current_class["name"]),
                parent_class=str(current_class["parent"]),
                classlib=(
                    str(current_class["classlib"])
                    if current_class["classlib"] is not None
                    else None
                ),
                start_line=int(current_class["start_line"]),  # type: ignore[arg-type]
                methods_count=int(current_class["methods"]),  # type: ignore[arg-type]
                loc=int(current_class["loc"]),  # type: ignore[arg-type]
            )
        )
        current_class = None
        current_method = None

    def _current_scope() -> str:
        if current_class is not None:
            cls_name = str(current_class["name"])
            if current_method:
                return f"{cls_name}.{current_method}"
            return cls_name
        if current_routine is not None:
            return str(current_routine["name"])
        return prg_path.stem.lower()

    for ll in logical_lines:
        code = ll.code
        masked = ll.masked
        line_no = ll.start_line

        # 1. Complejidad ciclomática simple
        cyclomatic += len(_COMPLEXITY_RE.findall(masked))

        # 2. Directivas #INCLUDE
        inc_match = _INCLUDE_RE.match(code)
        if inc_match:
            raw_inc = next(g for g in inc_match.groups() if g is not None)
            includes.append(PrgInclude(include_path=_clean_ref(raw_inc), line=line_no))
            if current_class is not None:
                current_class["loc"] = int(current_class["loc"]) + ll.physical_lines  # type: ignore[arg-type]
            elif current_routine is not None:
                current_routine["loc"] = int(current_routine["loc"]) + ll.physical_lines  # type: ignore[arg-type]
            continue

        # 3. Estructura: DEFINE CLASS / ENDDEFINE / PROCEDURE / FUNCTION
        cls_match = _DEFINE_CLASS_RE.match(code)
        if cls_match:
            _close_routine()
            _close_class()
            classlib_raw = cls_match.group(3) or cls_match.group(4) or cls_match.group(5)
            current_class = {
                "name": cls_match.group(1),
                "parent": cls_match.group(2),
                "classlib": _clean_ref(classlib_raw) if classlib_raw else None,
                "start_line": line_no,
                "methods": 0,
                "loc": ll.physical_lines,
            }
            current_method = None
            continue

        if _ENDDEFINE_RE.match(masked):
            if current_class is not None:
                current_class["loc"] = int(current_class["loc"]) + ll.physical_lines  # type: ignore[arg-type]
                _close_class()
            continue

        pf_match = _PROC_FUNC_RE.match(masked)
        if pf_match:
            kw = pf_match.group(1).upper()
            name = pf_match.group(2)
            if current_class is not None:
                current_class["methods"] = int(current_class["methods"]) + 1  # type: ignore[arg-type]
                current_class["loc"] = int(current_class["loc"]) + ll.physical_lines  # type: ignore[arg-type]
                current_method = name
            else:
                _close_routine()
                kind = "procedure" if kw.startswith("PROC") else "function"
                current_routine = {
                    "kind": kind,
                    "name": name,
                    "start_line": line_no,
                    "loc": ll.physical_lines,
                }
            continue

        if _END_PROC_FUNC_RE.match(masked):
            if current_class is not None:
                current_class["loc"] = int(current_class["loc"]) + ll.physical_lines  # type: ignore[arg-type]
                current_method = None
            elif current_routine is not None:
                current_routine["loc"] = int(current_routine["loc"]) + ll.physical_lines  # type: ignore[arg-type]
                _close_routine()
            continue

        # Acumular LOC dentro del bloque activo
        if current_class is not None:
            current_class["loc"] = int(current_class["loc"]) + ll.physical_lines  # type: ignore[arg-type]
        elif current_routine is not None:
            current_routine["loc"] = int(current_routine["loc"]) + ll.physical_lines  # type: ignore[arg-type]

        scope = _current_scope()

        # 4. Detección de llamadas y referencias
        do_form_match = _DO_FORM_RE.match(code)
        if do_form_match:
            target = next(g for g in do_form_match.groups() if g is not None)
            calls.append(
                PrgCall(
                    origin=scope,
                    target=_clean_ref(target),
                    line=line_no,
                    call_type="do_form",
                )
            )
        else:
            do_match = _DO_PROC_RE.match(code)
            if do_match:
                target_raw = do_match.group(1)
                if target_raw.upper() not in {"CASE", "WHILE"}:
                    in_file = do_match.group(2) or do_match.group(3) or do_match.group(4)
                    if in_file:
                        calls.append(
                            PrgCall(
                                origin=scope,
                                target=f"{_clean_ref(in_file)}#{target_raw}",
                                line=line_no,
                                call_type="do_proc",
                            )
                        )
                    else:
                        calls.append(
                            PrgCall(
                                origin=scope,
                                target=_clean_ref(target_raw),
                                line=line_no,
                                call_type="do_prg",
                            )
                        )

        rpt_match = _REPORT_FORM_RE.match(code)
        if rpt_match:
            target = next(g for g in rpt_match.groups() if g is not None)
            calls.append(
                PrgCall(
                    origin=scope,
                    target=_clean_ref(target),
                    line=line_no,
                    call_type="report_form",
                )
            )

        set_match = _SET_PROC_CLASS_RE.match(code)
        if set_match:
            set_kind = set_match.group(1).lower()
            rhs = re.sub(r"\bADDITIVE\b", "", set_match.group(2), flags=re.IGNORECASE)
            for item in rhs.split(","):
                cleaned_item = _clean_ref(item)
                if cleaned_item:
                    calls.append(
                        PrgCall(
                            origin=scope,
                            target=cleaned_item,
                            line=line_no,
                            call_type=f"set_{set_kind}",
                        )
                    )

        use_match = _USE_TABLE_RE.match(code)
        if use_match:
            tbl_raw = next(g for g in use_match.groups() if g is not None)
            if tbl_raw.upper() not in {"IN", "AGAIN", "SHARED", "EXCLUSIVE", "NOUPDATE"}:
                calls.append(
                    PrgCall(
                        origin=scope,
                        target=_clean_ref(tbl_raw),
                        line=line_no,
                        call_type="usa_tabla",
                    )
                )

        for co_match in _CREATEOBJECT_RE.finditer(code):
            fn_name = co_match.group(1)
            cls_target = co_match.group(2) or co_match.group(3) or co_match.group(4) or ""
            cleaned_cls = _clean_ref(cls_target)
            if cleaned_cls:
                calls.append(
                    PrgCall(
                        origin=scope,
                        target=cleaned_cls,
                        line=line_no,
                        call_type=fn_name.lower(),
                    )
                )
            if _is_activex_progid(cleaned_cls, fn_name):
                risks.append(
                    PrgRiskHit(
                        category="activex_com",
                        severity="alta",
                        line=line_no,
                        detail=f"{fn_name}('{cleaned_cls}')",
                        recommendation="Dependencia Windows/terceros: reemplazo manual",
                    )
                )

        # Llamadas a funciones definidas por usuario (filtrando built-ins)
        for fn_match in _FUNC_CALL_RE.finditer(masked):
            fn_name = fn_match.group(1)
            if fn_name.lower() in VFP_BUILTIN_FUNCTIONS:
                continue
            calls.append(
                PrgCall(
                    origin=scope,
                    target=fn_name,
                    line=line_no,
                    call_type="funcion",
                )
            )

        # 5. Detección de features riesgosas (§6.1)
        sql_match = _SQLEXEC_RE.search(masked)
        if sql_match:
            risks.append(
                PrgRiskHit(
                    category="sqlexec_odbc",
                    severity="alta",
                    line=line_no,
                    detail=sql_match.group(1).upper(),
                    recommendation="Lógica acoplada a base externa: revisar antes de migrar",
                )
            )

        dll_match = _DECLARE_DLL_RE.match(code)
        if dll_match:
            risks.append(
                PrgRiskHit(
                    category="declare_dll",
                    severity="alta",
                    line=line_no,
                    detail=f"DECLARE ... IN {_clean_ref(dll_match.group(1))}",
                    recommendation="Llamada nativa: no portable",
                )
            )

        macro_match = _MACRO_RE.search(masked)
        if macro_match:
            risks.append(
                PrgRiskHit(
                    category="macro_substitution",
                    severity="media",
                    line=line_no,
                    detail=f"&{macro_match.group(1)}",
                    recommendation="Evaluación dinámica: requiere revisión manual",
                )
            )

        eval_match = _EVAL_RE.search(masked)
        if eval_match:
            risks.append(
                PrgRiskHit(
                    category="dynamic_eval",
                    severity="media",
                    line=line_no,
                    detail=eval_match.group(1).upper(),
                    recommendation="Código dinámico: no traducible automáticamente",
                )
            )

    _close_routine()
    _close_class()

    return PrgParseResult(
        name=prg_path.stem.lower(),
        rel_path=rel_path,
        loc=total_loc,
        cyclomatic_complexity=cyclomatic,
        encoding_used=encoding_used,
        encoding_replacements=replacements,
        procedures=procedures,
        functions=functions,
        classes=classes,
        includes=includes,
        calls=calls,
        risks=risks,
        warnings=warnings,
    )
