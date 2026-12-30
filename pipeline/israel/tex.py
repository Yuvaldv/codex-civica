"""TeX formulas of the source, written as one line of plain text: (a + b) ÷ c, x<sup>2</sup>, ∑.

Strict, like the parser that uses it: a command that is not listed here raises ValueError."""
from __future__ import annotations

import re

_TOKEN = re.compile(r"\\[a-zA-Z]+|\\.|[{}^_]|\s+|[^\\{}^_\s]+", re.S)
_SYMBOLS = {
    "times": " × ", "cdot": " · ", "div": " ÷ ", "pm": " ± ", "le": " ≤ ", "leq": " ≤ ", "ge": " ≥ ", "geq": " ≥ ",
    "neq": " ≠ ", "ne": " ≠ ", "approx": " ≈ ", "cdots": " ⋯ ", "ldots": "…", "dots": "…", "infty": "∞", "downarrow": " → ",
    "sum": "∑", "prod": "∏", "int": "∫", "Delta": "Δ", "Psi": "Ψ", "Sigma": "Σ", "Phi": "Φ", "Omega": "Ω",
    "alpha": "α", "beta": "β", "gamma": "γ", "delta": "δ", "epsilon": "ε", "eta": "η", "theta": "θ",
    "lambda": "λ", "mu": "μ", "pi": "π", "rho": "ρ", "sigma": "σ", "tau": "τ", "phi": "φ", "omega": "ω",
    "ln": "ln ", "log": "log ", "exp": "exp ", "max": "max", "min": "min", "sin": "sin ", "cos": "cos ", "tan": "tan ",
    "quad": " ", "qquad": " ", ",": " ", ";": " ", ":": " ", " ": " ", "!": "",
    "%": "%", "_": "_", "{": "{", "}": "}", "$": "$", "&": "&", "#": "#",
}
_FONTS = {"mathrm", "mathit", "mathbf", "mathsf", "text", "textrm", "textit", "textbf", "mbox", "operatorname"}
_LAYOUT = {"left", "right", "bigl", "bigr", "Bigl", "Bigr", "biggl", "biggr", "big", "Big",
           "displaystyle", "textstyle", "scriptstyle", "limits", "nolimits"}


def linear(tex: str) -> str:
    if re.search(r"(?<![א-ת])[םןךףץ][א-ת]", tex):  # Hebrew typed from its end, for a program that writes from the left
        tex = re.sub(r"\{([^{}\\]*[א-ת][^{}\\]*)\}", lambda m: "{" + m[1][::-1] + "}", tex)
    tex = re.sub(r"\\begin\{cases\}(.*?)\\end\{cases\}", _cases, tex, flags=re.S)
    tex = re.sub(r"\\(?:begin|end)\{(?:align(?:at)?\*?|array)\}(?:\{[\dc]\})?|(?<!\\)&", " ", tex)
    tex = _NEW_LINE.sub(lambda m: " " if _goes_on(tex[:m.start()], tex[m.end():]) else " ; ", tex)
    tokens = _TOKEN.findall(tex)
    text, end = _sequence(tokens, 0)
    if end != len(tokens):
        raise ValueError("unbalanced braces")
    return _outer(re.sub(r"\s+", " ", re.sub(r"(?<=[(\[])\s+|\s+(?=[)\]])|(?<=[\w)\]}])\s+(?=\^|<su[bp]>)", "", text)).strip())


_NEW_LINE = re.compile(r"\s*\\\\(?:\s|\\;)*")


def _goes_on(before: str, after: str) -> bool:
    """Whether a line break falls inside an expression and not between two of them."""
    return (not after or bool(re.search(r"(?:[-+=*,(\[{<>]|\\times|\\cdot|\\downarrow|\\[{])$", before))
            or bool(re.match(r"[-+=*,)\]}<>]|\\(?:times|cdot|right|[bB]igg?r|downarrow|big(?=\s*\\downarrow))\b|\\\}", after)))


def _cases(m: re.Match) -> str:
    """The branches of a brace, one after the other."""
    return r"\{ " + " ; ".join(row.strip() for row in m[1].replace("&", " ").split(r"\\") if row.strip()) + r" \}"


def _outer(text: str) -> str:
    """A formula that is one fraction needs no brackets around the whole."""
    return text[1:-1] if _in_brackets(text) and " ÷ " in text else text


def _is_simple(text: str) -> bool:
    """One term, which needs no brackets around it."""
    text = re.sub(r"<(su[bp])>[^<>]*</\1>", "", text.strip())
    return bool(re.fullmatch(r"-?[\w.,%…]+", text)) or _in_brackets(text)


def _in_brackets(text: str) -> bool:
    if not (text.startswith("(") and text.endswith(")")):
        return False
    depth = 0
    for i, c in enumerate(text):
        depth += (c == "(") - (c == ")")
        if not depth:
            return i == len(text) - 1
    return False


def _bracketed(text: str) -> str:
    text = text.strip()
    return text if _is_simple(text) else f"({text})"


def _script(mark: str, text: str) -> str:
    text = _outer(re.sub(r"\s+", " ", text).strip())
    if text and "<" not in text and len(text) < 40:
        return f"<{'sup' if mark == '^' else 'sub'}>{text}</{'sup' if mark == '^' else 'sub'}>"
    return f"{mark}({text})"


def _argument(tokens: list[str], i: int) -> tuple[str, int]:
    while i < len(tokens) and tokens[i].isspace():
        i += 1
    if i == len(tokens):
        raise ValueError("missing argument")
    if tokens[i] == "{":
        text, i = _sequence(tokens, i + 1)
        if i == len(tokens):
            raise ValueError("unbalanced braces")
        return text, i + 1
    if tokens[i].startswith("\\"):
        return _command(tokens, i)
    first, rest = tokens[i][0], tokens[i][1:]
    if rest:  # x^23 is x² followed by 3
        tokens[i] = rest
        return first, i
    return first, i + 1


def _command(tokens: list[str], i: int) -> tuple[str, int]:
    name = tokens[i][1:]
    i += 1
    if name in ("frac", "tfrac", "dfrac"):
        top, i = _argument(tokens, i)
        bottom, i = _argument(tokens, i)
        return f"({_bracketed(top)} ÷ {_bracketed(bottom)})", i
    if name == "sqrt":
        degree = ""
        if i < len(tokens) and tokens[i].startswith("["):
            end = next((j for j in range(i, len(tokens)) if tokens[j].endswith("]")), None)
            if end is None:
                raise ValueError("root of an unclear degree")
            degree, i = _script("^", linear("".join(tokens[i:end + 1])[1:-1])), end + 1
        inner, i = _argument(tokens, i)
        return f"{degree}√{_bracketed(inner)}", i
    if name in ("overline", "bar"):
        inner, i = _argument(tokens, i)
        if not re.fullmatch(r"\w", inner.strip()):
            raise ValueError("line over several terms")
        return inner.strip() + "\u0305", i
    if name in _FONTS:
        if i < len(tokens) and tokens[i].isspace():  # {\mathit lim}: words, not a braced argument
            return "", i + 1
        return _argument(tokens, i)
    if name in _LAYOUT:
        if name in ("left", "right") and i < len(tokens) and tokens[i].startswith("."):
            tokens[i] = tokens[i][1:]
        while i < len(tokens) and tokens[i].isspace():
            i += 1
        return "", i
    if name in _SYMBOLS:
        return _SYMBOLS[name], i
    raise ValueError(f"unknown command {tokens[i - 1]}")


def _sequence(tokens: list[str], i: int) -> tuple[str, int]:
    out: list[str] = []
    while i < len(tokens) and tokens[i] != "}":
        token = tokens[i]
        if token == "{":
            text, i = _argument(tokens, i)
            out.append(text)
        elif token in "^_":
            text, i = _argument(tokens, i + 1)
            out.append(_script(token, text))
        elif token.startswith("\\"):
            text, i = _command(tokens, i)
            out.append(text)
        else:
            out.append(token.replace("~", " ").replace("-", "−") if token.strip() else " ")
            i += 1
    return "".join(out), i
