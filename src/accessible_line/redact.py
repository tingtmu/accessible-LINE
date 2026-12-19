"""Redaction: replace likely secrets in message text before it leaves `line_ui.py` (plan/016).

Best effort, gitleaks-style: a small ordered list of compiled rules. Each match becomes
`[REDACTED:<kind>]`; a rule's `check` can veto a candidate (Luhn, ID checksum). Rules are
tuned against false positives on ordinary chat text (times, dates, phone numbers, amounts).
Pure and stdlib-only: never logs, never raises on input text.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass

PLACEHOLDER = "[REDACTED:{}]"

# Token boundaries: \b breaks on tokens that end in "-" or "_".
_L = r"(?<![A-Za-z0-9_-])"
_R = r"(?![A-Za-z0-9_-])"


@dataclass(frozen=True)
class Rule:
    kind: str
    pattern: re.Pattern[str]
    check: Callable[[str], bool] | None = None
    value_only: bool = False  # replace only the last matched group (keyword rules keep the keyword)


def _luhn(candidate: str) -> bool:
    digits = [int(c) for c in candidate if c.isdigit()]
    if not 13 <= len(digits) <= 19:
        return False
    total = 0
    for i, d in enumerate(reversed(digits)):
        if i % 2:
            d *= 2
            if d > 9:
                d -= 9
        total += d
    return total % 10 == 0


# Letter values of the Taiwan national ID / resident certificate (A=10 ... Z=33).
_TW_LETTERS = dict(zip("ABCDEFGHJKLMNPQRSTUVXYWZIO", range(10, 36), strict=True))


def _tw_id(candidate: str) -> bool:
    letter = _TW_LETTERS[candidate[0].upper()]
    nums = [letter // 10, letter % 10, *(int(c) for c in candidate[1:])]
    weights = (1, 9, 8, 7, 6, 5, 4, 3, 2, 1, 1)
    return sum(n * w for n, w in zip(nums, weights, strict=True)) % 10 == 0


_VALUE = r"[^\s\"'，。；、！？」』）]"  # a bare value runs up to a space, quote or CJK punctuation
_INFIX = r"(?:碼|码|\([^)\s]{0,8}\)|（[^）\s]{0,8}）)?"  # "PIN碼", "一次性密碼(OTP)"
_NEW = r"(?!\[REDACTED:)"  # never re-label an earlier placeholder


def _keyword_rule(kind: str, english: str, cjk: str, digits: bool = False) -> Rule:
    """`<keyword> <sep> <value>`: only the value is replaced (always the last matched group).
    English keywords need word boundaries (case-insensitive). Separators: `:` `=` `：`
    (quoted values may hold spaces); for CJK keywords also 是/為/为 with an ASCII value
    (`密碼是什麼` stays); for English ones ` is ` with a value holding a digit (`the password
    is wrong` stays). A bare value needs a letter or digit (`密碼是?` stays). `digits`: a 4-8
    digit value may follow with no separator (`驗證碼482913`, `verification code is 482913`),
    but not a year or a date (`驗證碼 2024年`)."""
    en = rf"(?i:(?<![A-Za-z])(?:{english})(?![A-Za-z]))"
    bare = rf"{_NEW}(?={_VALUE}*\w)({_VALUE}+)"
    quoted = rf"\"{_NEW}([^\"\n]{{1,64}})\"|'{_NEW}([^'\n]{{1,64}})'"
    ascii_value = rf"{_NEW}(?=[!-~]*[A-Za-z0-9])([!-~]+)"
    alts = [
        rf"(?:{en}|{cjk}){_INFIX}[\"']?\s*[:=：]\s*(?:{quoted}|{bare})",
        rf"(?:{cjk}){_INFIX}\s*(?:是|為|为)\s*{ascii_value}",
        rf"{en}\s+(?i:is)\s+{_NEW}(?=[!-~]*\d)([!-~]+?)(?=[.,;:!?)]*(?:\s|$))",
    ]
    if digits:
        alts.append(
            rf"(?:(?:{cjk}){_INFIX}\s*|{en}\s+(?i:is\s+)?)"
            r"(?!(?:19|20)\d\d(?!\d))(\d{4,8})(?!\d|[年月日號号/:-]|\.\d)"
        )
    return Rule(kind, re.compile("|".join(alts)), value_only=True)


RULES: tuple[Rule, ...] = (
    Rule(
        "private_key",
        re.compile(
            r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY(?: BLOCK)?-----"
            r".*?(?:-----END [A-Z0-9 ]*PRIVATE KEY(?: BLOCK)?-----|\Z)",
            re.DOTALL,
        ),
    ),
    Rule("aws_key", re.compile(rf"{_L}(?:AKIA|ASIA|ABIA|ACCA)[0-9A-Z]{{16}}{_R}")),
    Rule(
        "github_token",
        re.compile(
            rf"{_L}(?:gh[pousr]_[A-Za-z0-9]{{36,255}}|github_pat_[A-Za-z0-9_]{{22,255}}){_R}"
        ),
    ),
    Rule(
        "slack_token",
        re.compile(
            rf"{_L}xox[abposr]-[A-Za-z0-9-]{{10,}}{_R}"
            r"|https://hooks\.slack\.com/services/[A-Za-z0-9/_-]+"
        ),
    ),
    Rule("google_api_key", re.compile(rf"{_L}AIza[0-9A-Za-z_-]{{35}}{_R}")),
    Rule("api_key", re.compile(rf"{_L}sk-[A-Za-z0-9_-]{{20,}}{_R}")),
    Rule(
        "jwt",
        re.compile(rf"{_L}eyJ[A-Za-z0-9_-]{{8,}}\.eyJ[A-Za-z0-9_-]{{8,}}\.[A-Za-z0-9_-]+{_R}"),
    ),
    Rule(
        "card_number",  # real issuer prefixes and lengths, so most reference numbers pass
        re.compile(
            r"(?<!\d)(?:4\d{12}(?:\d{3}){0,2}|(?:5[1-5]|2[2-7]|35|6[025])\d{14}(?:\d{3})?"
            r"|3[47]\d{13}"
            r"|(?:4\d|5[1-5]|2[2-7]|35|6[025])\d{2}([ -])\d{4}\1\d{4}\1\d{4}"
            r"|3[47]\d{2}([ -])\d{6}\2\d{5})(?!\d)"
        ),
        _luhn,
    ),
    Rule(
        "tw_national_id", re.compile(r"(?<![A-Za-z0-9])[A-Za-z][1289]\d{8}(?![A-Za-z0-9])"), _tw_id
    ),
    _keyword_rule("password", "password|passwd|pwd", "密碼|密码"),
    _keyword_rule(
        "code",
        "pin|otp|cvv|cvc|passcode|(?:verification|security|login|one-time) code",
        "驗證碼|验证码|認證碼|认证码|安全碼|安全码",
        digits=True,
    ),
)


def _apply(rule: Rule, text: str) -> str:
    placeholder = PLACEHOLDER.format(rule.kind)

    def replace(m: re.Match[str]) -> str:
        whole = m.group(0)
        if rule.value_only and m.lastindex:
            start, end = m.start(m.lastindex) - m.start(), m.end(m.lastindex) - m.start()
            return whole[:start] + placeholder + whole[end:]
        if rule.check is not None and not rule.check(whole):
            return whole
        return placeholder

    return rule.pattern.sub(replace, text)


def redact(text: str) -> str:
    """`text` with every likely secret replaced by `[REDACTED:<kind>]`."""
    for rule in RULES:
        text = _apply(rule, text)
    return text
