"""Read and write standalone GNU MathProg data sections (GLPK)."""

from dataclasses import dataclass, field
from functools import partial
import math
from pathlib import Path
import re
from typing import Dict, List, Tuple, Union

__all__ = ["Data", "DataError", "load", "loads", "dump", "dumps"]

Atom = Union[int, float, str]
Key = Tuple[Atom, ...]
SetKey = Tuple[str, Key]


class DataError(ValueError):
    """Invalid data syntax, ambiguous dimensions, or an invalid Data object."""


class _MissingDimension(Exception):
    """A block that can be decoded once its dimension is known."""


@dataclass
class Data:
    """Sets use (name, subscripts) keys; parameter entries use tuple subscripts."""

    sets: Dict[SetKey, List[Key]] = field(default_factory=dict)
    params: Dict[str, Dict[Key, Atom]] = field(default_factory=dict)
    defaults: Dict[str, Atom] = field(default_factory=dict)

    def scalar(self, name: str) -> Atom:
        """Return the explicit scalar value, or raise KeyError if it is absent."""
        return self.params[name][()]

    def members(self, name: str, *index: Atom) -> List[Union[Atom, Key]]:
        """Return a new list, unwrapping singleton member tuples."""
        return [
            member[0] if len(member) == 1 else member
            for member in self.sets[name, index]
        ]


_NAME = re.compile(r"[A-Za-z_][A-Za-z_0-9]*")
_NUMBER = re.compile(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[Ee][+-]?[0-9]+)?")
_LEXER = re.compile(
    r"""(?P<skip>[ \t\r\n\f\v]+|\#[^\n]*|/\*[\s\S]*?\*/)"""
    r"""|(?P<quoted>'(?:[^'\r\n]|'')*'|"(?:[^"\r\n]|"")*")"""
    r"""|(?P<word>[A-Za-z0-9_.+-]+)|(?P<punct>:=|[\[\]():,;*])"""
)


@dataclass(frozen=True)
class _Token:
    kind: str
    text: str
    offset: int


class _Parser:
    def __init__(self, source, set_dims, param_dims):
        self.source = source
        self.set_dims = dict(set_dims or {})
        self.param_dims = dict(param_dims or {})
        for dims, minimum in ((self.set_dims, 1), (self.param_dims, 0)):
            for name, dim in dims.items():
                if type(dim) is not int or dim < minimum:
                    raise DataError(f"invalid dimension for {name!r}: {dim!r}")
        self.tokens = []
        offset = 0
        while offset < len(source):
            match = _LEXER.match(source, offset)
            if match is None:
                self.fail("invalid token or unterminated comment/string", offset)
            if match.lastgroup != "skip":
                self.tokens.append(_Token(match.lastgroup, match[0], offset))
            offset = match.end()
        self.tokens.append(_Token("eof", "", offset))
        self.pos = 0
        self.data = Data()

    @property
    def token(self):
        return self.tokens[self.pos]

    def fail(self, message, offset=None):
        if offset is None:
            offset = self.token.offset
        line = self.source.count("\n", 0, offset) + 1
        column = offset - self.source.rfind("\n", 0, offset)
        raise DataError(f"{line}:{column}: {message}")

    def take(self, text):
        if self.token.kind not in {"quoted", "eof"} and self.token.text == text:
            self.pos += 1
            return True
        return False

    def expect(self, text):
        if not self.take(text):
            self.fail(f"expected {text!r}")

    def atom(self):
        token = self.token
        if token.kind == "quoted":
            value = token.text[1:-1].replace(token.text[0] * 2, token.text[0])
        elif token.kind == "word" and _NUMBER.fullmatch(token.text):
            try:
                number = float(token.text)
                if not math.isfinite(number):
                    self.fail("number outside GLPK's finite range", token.offset)
                value = int(number) if number.is_integer() else number
            except OverflowError:
                self.fail("number outside GLPK's finite range", token.offset)
        elif token.kind == "word":
            value = token.text
        else:
            self.fail("expected a number or symbol")
        self.pos += 1
        return value

    def name(self):
        token = self.token
        if token.kind != "word" or not _NAME.fullmatch(token.text):
            self.fail("expected a MathProg name")
        self.pos += 1
        return token.text

    def values(self, missing=False):
        values = []
        while self.token.kind in {"word", "quoted"}:
            value = self.atom()
            values.append(None if missing and value == "." else value)
            self.take(",")
        return values

    def subscripts(self, close, wildcards):
        parts = []
        while True:
            parts.append(None if wildcards and self.take("*") else self.atom())
            if not self.take(","):
                break
        self.expect(close)
        return tuple(parts)

    def records(self, is_set):
        opening, closing = ("(", ")") if is_set else ("[", "]")
        records = []
        shape = None
        transposed = False
        while not self.take(";"):
            if self.take(",") or self.take(":="):
                continue
            if self.take(opening):
                if is_set and self.token.text in {"tr", "'tr'", '"tr"'}:
                    self.pos += 1
                    self.expect(closing)
                    transposed = True
                    self.take(":")
                    records.append(("table", shape, transposed, self.table()))
                    continue
                shape = self.subscripts(closing, True)
                transposed = False
                records.append(("shape", shape, False, ()))
                if is_set and None not in shape:
                    records.append(("tuple", shape, False, ()))
                continue
            if not is_set and self.take("("):
                self.expect("tr")
                self.expect(")")
                transposed = True
                self.take(":")
                records.append(("table", shape, transposed, self.table()))
            elif self.take(":"):
                records.append(("table", shape, transposed, self.table()))
            else:
                values = self.values()
                if not values:
                    self.fail("expected a data record or ';'")
                records.append(("flat", shape, False, values))
        return records

    def table(self):
        columns = self.values()
        self.expect(":=")
        return columns, self.values(missing=True)

    def dimension(self, name, known, candidates, minimum):
        if known is not None:
            candidates.add(known)
        if len(candidates) > 1 or any(dim < minimum for dim in candidates):
            self.fail(f"inconsistent dimensions for {name!r}")
        return next(iter(candidates), None)

    def decode(self, name, records, is_set):
        dimensions = self.set_dims if is_set else self.param_dims
        candidates = {len(shape) for _, shape, _, _ in records if shape is not None}
        if any(kind == "table" and shape is None for kind, shape, _, _ in records):
            candidates.add(2)
        extra = 0 if is_set else 1
        minimum = 1 if is_set else 0
        dim = self.dimension(name, dimensions.get(name), candidates, minimum)
        flat = [len(values) for kind, shape, _, values in records
                if kind == "flat" and shape is None]
        if dim is None and flat:
            common = math.gcd(*flat)
            if common != 1:
                mapping = "set_dims" if is_set else "param_dims"
                raise _MissingDimension(f"{mapping}[{name!r}]")
            dim = 1 - extra
        if dim is not None:
            dimensions[name] = dim

        result = {}
        for kind, shape, transposed, values in records:
            if kind == "tuple":
                self.add(result, shape, None, name)
                continue
            if kind == "shape":
                continue
            free = dim if shape is None else shape.count(None)
            if kind == "flat":
                if is_set and free == 0:
                    self.fail("expected a new set slice")
                for row in self.rows(values, free + extra):
                    key = row if is_set else row[:-1]
                    self.add(result, self.expand(shape, key), None if is_set else row[-1], name)
                continue
            if free != 2:
                self.fail("a matrix requires two free dimensions")
            columns, body = values
            for row, *cells in self.rows(body, len(columns) + 1):
                if row is None:
                    self.fail("missing matrix row label")
                for column, cell in zip(columns, cells):
                    if is_set and cell not in {"+", "-"}:
                        self.fail("set matrix cells must be '+' or '-'")
                    if (is_set and cell == "+") or (not is_set and cell is not None):
                        key = (column, row) if transposed else (row, column)
                        self.add(result, self.expand(shape, key), cell, name)
        return result

    def rows(self, values, width):
        if width == 0 or len(values) % width != 0:
            self.fail(f"incomplete data row (expected groups of {width})")
        for start in range(0, len(values), width):
            yield tuple(values[start:start + width])

    @staticmethod
    def expand(shape, key):
        if shape is None:
            return key
        free = iter(key)
        return tuple(next(free) if part is None else part for part in shape)

    def add(self, target, key, value, name):
        if key in target:
            self.fail(f"duplicate entry {key!r} for {name!r}")
        target[key] = value

    def parameter(self, name, values, default):
        self.add(self.data.params, name, values, "parameters")
        if default is not None:
            self.data.defaults[name] = default

    def read_tabbing(self):
        self.take(",")
        first = self.name()
        set_name = first if self.take(":") else None
        names = [] if set_name else [first]
        if names:
            self.take(",")
        while not self.take(":="):
            names.append(self.name())
            self.take(",")
        if not names:
            self.fail("expected at least one parameter")
        self.take(",")
        body = self.values(missing=True)
        self.expect(";")
        return set_name, names, body

    def tabbing(self, set_name, names, body, default):
        candidates = {self.param_dims[name] for name in names if name in self.param_dims}
        if set_name in self.set_dims:
            candidates.add(self.set_dims[set_name])
        dim = self.dimension("tabbing block", None, candidates, 1)
        if dim is None and body:
            # The omitted dimension comes from model declarations, not line breaks.
            minimum = 1
            widths = set()
            for factor in range(1, math.isqrt(len(body)) + 1):
                if len(body) % factor == 0:
                    widths.update((factor, len(body) // factor))
            widths = {width for width in widths if width >= len(names) + minimum}
            if not widths:
                self.fail("incomplete tabbing block")
            if len(widths) > 1:
                choices = [f"param_dims[{name!r}]" for name in names]
                if set_name:
                    choices.insert(0, f"set_dims[{set_name!r}]")
                raise _MissingDimension("one of " + ", ".join(choices))
            dim = widths.pop() - len(names)
        members = {}
        columns = [{} for _ in names]
        if body:
            for row in self.rows(body, dim + len(names)):
                key = row[:dim]
                if None in key:
                    self.fail("missing tabbing row subscript")
                if set_name:
                    self.add(members, key, None, set_name)
                for name, column, value in zip(names, columns, row[dim:]):
                    if value is not None:
                        self.add(column, key, value, name)
        if set_name:
            self.add(self.data.sets, (set_name, ()), list(members), "sets")
            if dim is not None:
                self.set_dims[set_name] = dim
        for name, column in zip(names, columns):
            self.parameter(name, column, default)
            if dim is not None:
                self.param_dims[name] = dim

    def store_set(self, name, index, records):
        values = self.decode(name, records, True)
        self.add(self.data.sets, (name, index), list(values), "sets")

    def store_param(self, name, records, default):
        self.parameter(name, self.decode(name, records, False), default)

    def resolve_pending(self, pending):
        while pending:
            unresolved = []
            missing = set()
            for offset, decode in pending:
                try:
                    decode()
                except _MissingDimension as error:
                    unresolved.append((offset, decode))
                    missing.add(str(error))
            if len(unresolved) == len(pending):
                offset = pending[0][0]
                details = "\n  ".join(sorted(missing))
                self.fail(f"missing dimensions; specify:\n  {details}", offset)
            pending = unresolved

    def parse(self):
        pending = []
        if self.take("data"):
            self.expect(";")
        while self.token.kind != "eof":
            if self.take("end"):
                self.expect(";")
                if self.token.kind != "eof":
                    self.fail("unexpected content after 'end;'")
                break
            offset = self.token.offset
            if self.take("set"):
                name = self.name()
                index = self.subscripts("]", False) if self.take("[") else ()
                decode = partial(self.store_set, name, index, self.records(True))
            elif self.take("param"):
                name = None if self.token.text in {":", "default"} else self.name()
                default = self.atom() if self.take("default") else None
                if name is None:
                    self.expect(":")
                    decode = partial(self.tabbing, *self.read_tabbing(), default)
                else:
                    decode = partial(self.store_param, name, self.records(False), default)
            else:
                self.fail("expected 'set', 'param', or 'end'")
            try:
                decode()
            except _MissingDimension:
                pending.append((offset, decode))
        self.resolve_pending(pending)
        return self.data


def loads(source: str, *, set_dims=None, param_dims=None) -> Data:
    """Parse a GMPL data section. Dimensions are member arity and index arity."""
    return _Parser(source, set_dims, param_dims).parse()


def load(file, *, set_dims=None, param_dims=None, encoding="utf-8") -> Data:
    """Read from a filesystem path or text stream."""
    source = file.read() if hasattr(file, "read") else Path(file).read_text(encoding=encoding)
    return loads(source, set_dims=set_dims, param_dims=param_dims)


def _format(value):
    if isinstance(value, str):
        if any(ord(char) < 32 or ord(char) == 127 for char in value):
            raise DataError("control characters are invalid in symbols")
        return "'" + value.replace("'", "''") + "'"
    if type(value) in {int, float}:
        try:
            number = float(value)
        except OverflowError:
            raise DataError(f"number outside GLPK's finite range: {value!r}") from None
        if math.isfinite(number) and number == value:
            return repr(value)
    raise DataError(f"not a finite GLPK number or string: {value!r}")


def _name(name):
    if not isinstance(name, str) or not _NAME.fullmatch(name) or name in {
        "set", "param", "default", "data", "end"
    }:
        raise DataError(f"invalid name: {name!r}")
    return name


def _key(parts):
    if not isinstance(parts, tuple):
        raise DataError(f"expected a tuple: {parts!r}")
    return ",".join(map(_format, parts))


def dumps(data: Data) -> str:
    """Write canonical tuple/slice syntax accepted by GLPK."""
    if data.defaults.keys() - data.params.keys():
        raise DataError("defaults must refer to entries in params")
    lines = ["data;", ""]
    set_shapes = {}
    for (name, index), members in data.sets.items():
        header = _name(name)
        if index:
            header += f"[{_key(index)}]"
        member_dims = {len(member) for member in members}
        if len(member_dims) > 1 or 0 in member_dims or len(set(members)) != len(members):
            raise DataError(f"inconsistent or duplicate members for {name!r}")
        dims = set_shapes.setdefault(name, (len(index), set()))
        dims[1].update(member_dims)
        if dims[0] != len(index) or len(dims[1]) > 1:
            raise DataError(f"inconsistent set dimensions for {name!r}")
        lines.append(f"set {header} :=")
        if member_dims == {1}:
            lines.append("  (*)")
            lines.extend(f"  {_key(member)}" for member in members)
        else:
            lines.extend(f"  ({_key(member)})" for member in members)
        lines.extend((";", ""))

    for name, entries in data.params.items():
        header = _name(name)
        if name in data.defaults:
            header += f" default {_format(data.defaults[name])}"
        if len({len(key) for key in entries}) > 1:
            raise DataError(f"inconsistent parameter dimensions for {name!r}")
        lines.append(f"param {header} :=")
        for key, value in entries.items():
            subscript = f"[{_key(key)}] " if key else ""
            lines.append(f"  {subscript}{_format(value)}")
        lines.extend((";", ""))
    return "\n".join(lines) + "end;\n"


def dump(data: Data, file, *, encoding="utf-8") -> None:
    """Write a GMPL data section to a filesystem path or text stream."""
    output = dumps(data)
    if hasattr(file, "write"):
        file.write(output)
    else:
        Path(file).write_text(output, encoding=encoding)
