"""Bounded static text lexing. Never evaluates literals, templates or scripts."""
from __future__ import annotations

import re

_JS_WORD = re.compile(r"[A-Za-z_$][\w$]*|\d+(?:\.\d+)?|=>")


class LexicalError(ValueError):
    def __init__(self,code,offset=None):
        super().__init__(code)
        self.offset=offset


def encode_source(text, encoding="utf-8", *, fragment=False):
    """Reconstruct original wire bytes, or a token without a file BOM."""
    codecs = {"utf-8": (b"", "utf-8"), "cp949": (b"", "cp949"),
              "utf-16-le-bom": (b"\xff\xfe", "utf-16-le"),
              "utf-16-be-bom": (b"\xfe\xff", "utf-16-be")}
    if encoding not in codecs or not isinstance(text, str):
        raise LexicalError("unsupported_source_encoding")
    marker, codec = codecs[encoding]
    try:
        return (b"" if fragment else marker) + text.encode(codec, errors="strict")
    except UnicodeError:
        raise LexicalError("source_encoding_not_lossless") from None


def decode_source(raw, *, allow_legacy=False):
    """Return text and its lossless wire encoding; raw bytes remain the digest input.

    Legacy support is for selected structural source only. No replacement
    decoding, charset guessing, newline normalization or file rewriting occurs.
    """
    if not isinstance(raw, bytes):
        raise LexicalError("source_bytes_required")
    candidates = [("utf-8", "utf-8")]
    if raw.startswith(b"\xff\xfe"):
        candidates = [("utf-16", "utf-16-le-bom")]
    elif raw.startswith(b"\xfe\xff"):
        candidates = [("utf-16", "utf-16-be-bom")]
    elif allow_legacy:
        candidates.append(("cp949", "cp949"))
    for codec, label in candidates:
        try:
            text = raw.decode(codec, errors="strict")
            if codec == "utf-16":
                endian = "utf-16-le" if raw[:2] == b"\xff\xfe" else "utf-16-be"
                roundtrip = raw[:2] + text.encode(endian)
            else:
                roundtrip = text.encode(codec)
            if roundtrip != raw:
                continue
            # Text source may contain literal protocol control characters in
            # comments/strings. Preserve them; NUL still rejects binary input.
            if '\x00' in text:
                raise LexicalError("source_binary_control_character")
            return text, label
        except UnicodeError:
            continue
    raise LexicalError("unsupported_source_encoding")


def javascript_mask(source, *, max_tokens=2000000, max_depth=120):
    """Mask comments and literals while preserving every character/line offset.

    Regex literals and template interpolation are deliberately opaque. The
    result supports declaration candidates, not full ECMAScript semantics.
    Contextually ambiguous slashes are treated conservatively as division;
    consumers must retain their declared subset boundary.
    """
    result = list(source)
    i, tokens, previous, control_close = 0, 0, "", False
    parens = []
    prefix_words = {"return", "throw", "case", "delete", "void", "typeof",
                    "instanceof", "in", "of", "yield", "await", "else", "do"}
    controls = {"if", "while", "for", "with", "switch", "catch"}

    def blank(start, end):
        for n in range(start, end):
            if result[n] not in "\r\n":
                result[n] = " "

    def quoted(pos, quote, depth=0):
        opening=pos
        if depth > max_depth:
            raise LexicalError("javascript_depth_budget")
        pos += 1
        while pos < len(source):
            char = source[pos]
            if char == "\\":
                pos += 2
            elif char == quote:
                return pos + 1
            elif char in "\r\n" and quote != "`":
                raise LexicalError("unterminated_literal",opening)
            elif quote == "`" and source.startswith("${", pos):
                # Ignore the whole template; recursively balance interpolation
                # so a nested quoted template cannot expose fake declarations.
                pos = interpolation(pos + 2, depth + 1)
            else:
                pos += 1
        raise LexicalError("unterminated_literal",opening)

    def interpolation(pos, depth):
        if depth > max_depth:
            raise LexicalError("javascript_depth_budget")
        braces = 1
        while pos < len(source):
            if source[pos] in "\"'`":
                pos = quoted(pos, source[pos], depth + 1)
            elif source.startswith("/*", pos):
                end = source.find("*/", pos + 2)
                if end < 0:
                    raise LexicalError("unterminated_comment")
                pos = end + 2
            elif source.startswith("//", pos):
                end = source.find("\n", pos + 2)
                pos = len(source) if end < 0 else end
            elif source[pos] == "{":
                braces += 1
                if braces + depth > max_depth:
                    raise LexicalError("javascript_depth_budget")
                pos += 1
            elif source[pos] == "}":
                braces -= 1
                pos += 1
                if braces == 0:
                    return pos
            else:
                pos += 1
        raise LexicalError("unterminated_template_interpolation")

    while i < len(source):
        tokens += 1
        if tokens > max_tokens:
            raise LexicalError("javascript_token_budget")
        start, char = i, source[i]
        if char.isspace():
            i += 1
            continue
        if source.startswith("//", i) or i == 0 and source.startswith("#!", i):
            end = source.find("\n", i)
            i = len(source) if end < 0 else end
            blank(start, i)
            continue
        if source.startswith("/*", i):
            end = source.find("*/", i + 2)
            if end < 0:
                raise LexicalError("unterminated_comment")
            i = end + 2
            blank(start, i)
            continue
        if char in "\"'`":
            i = quoted(i, char)
            blank(start, i)
            previous, control_close = "literal", False
            continue
        if char == "/" and (not previous or previous in prefix_words or
                previous in {"(", "[", "{", "=", ":", ",", ";", "!", "?", "&", "|", "=>", "+", "-", "*", "%", "^", "~", "<", ">"} or control_close):
            i += 1
            in_class = False
            while i < len(source):
                if source[i] == "\\":
                    i += 2
                elif source[i] in "\r\n":
                    raise LexicalError("unterminated_regex_literal",start)
                elif source[i] == "[":
                    in_class = True
                    i += 1
                elif source[i] == "]":
                    in_class = False
                    i += 1
                elif source[i] == "/" and not in_class:
                    i += 1
                    while i < len(source) and source[i].isalpha():
                        i += 1
                    break
                else:
                    i += 1
            else:
                raise LexicalError("unterminated_regex_literal",start)
            blank(start, min(i, len(source)))
            previous, control_close = "literal", False
            continue
        word = _JS_WORD.match(source, i)
        if word:
            previous = word.group()
            i += len(previous)
            control_close = False
            continue
        if char == "(":
            parens.append(previous in controls)
            if len(parens) > max_depth:
                raise LexicalError("javascript_depth_budget")
        control_close = bool(parens.pop()) if char == ")" and parens else False
        previous = char
        i += 1
    return "".join(result)
