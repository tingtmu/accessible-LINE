"""Redaction rules (plan/016). Synthetic strings only: secret-looking values are built at run
time so no key-shaped literal sits in the repo."""

import pytest

from accessible_line.redact import redact

GH = "ghp_" + "a1B2" * 9  # 36 chars after the prefix
AWS = "AKIA" + "ABCDEFGH23456789"
SLACK = "xoxb-" + "1234567890-abcdefghij"
GOOGLE = "AIza" + "Sy" + "A1b2C3d4" * 4 + "x"  # 35 chars after the prefix
OPENAI = "sk-proj-" + "Ab3" * 10
ANTHROPIC = "sk-ant-api03-" + "Zx9_" * 8
JWT = "eyJ" + "hbGciOiJIUzI1NiJ9" + ".eyJ" + "zdWIiOiIxMjMifQ" + "." + "s1gnature_x"
VISA = "4111" + "1111" + "1111" + "1111"  # the standard Luhn-valid test number
AMEX = "3782" + "822463" + "10005"
TW_ID = "A1" + "23456789"  # the textbook valid checksum example
PEM_BODY = "MIIEv" + "QIBADANBgkq" * 3


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        (f"token {GH} here", "token [REDACTED:github_token] here"),
        (f"key={AWS}", "key=[REDACTED:aws_key]"),
        (f"{SLACK}", "[REDACTED:slack_token]"),
        (f"maps {GOOGLE}.", "maps [REDACTED:google_api_key]."),
        (f"{OPENAI} and {ANTHROPIC}", "[REDACTED:api_key] and [REDACTED:api_key]"),
        (f"bearer {JWT}", "bearer [REDACTED:jwt]"),
        (f"卡號{VISA}謝謝", "卡號[REDACTED:card_number]謝謝"),
        ("card 4111 1111 1111 1111 12/28", "card [REDACTED:card_number] 12/28"),
        ("card 4111-1111-1111-1111", "card [REDACTED:card_number]"),
        (f"amex {AMEX[:4]} {AMEX[4:10]} {AMEX[10:]}", "amex [REDACTED:card_number]"),
        (f"身分證 {TW_ID}", "身分證 [REDACTED:tw_national_id]"),
        (f"id {TW_ID.lower()}", "id [REDACTED:tw_national_id]"),
        ("password: hunter2", "password: [REDACTED:password]"),
        ("PWD=Abc!23 ok", "PWD=[REDACTED:password] ok"),
        ('{"password":"x9y"}', '{"password":"[REDACTED:password]"}'),
        ("密碼：abc123，記得改", "密碼：[REDACTED:password]，記得改"),
        ("wifi密碼:秘密花園88", "wifi密碼:[REDACTED:password]"),
        ("你的驗證碼為 482913", "你的驗證碼為 [REDACTED:code]"),
        ("驗證碼是482913。", "驗證碼是[REDACTED:code]。"),
        ("PIN: 1234", "PIN: [REDACTED:code]"),
        ("您的驗證碼482913，請勿告訴他人", "您的驗證碼[REDACTED:code]，請勿告訴他人"),
        ("認證碼：123456", "認證碼：[REDACTED:code]"),
        ("一次性密碼(OTP)：123456", "一次性密碼(OTP)：[REDACTED:password]"),
        ("PIN碼：1234", "PIN碼：[REDACTED:code]"),
        ("安全碼：123 / CVV: 456", "安全碼：[REDACTED:code] / CVV: [REDACTED:code]"),
        ("密码：abc123 验证码：654321", "密码：[REDACTED:password] 验证码：[REDACTED:code]"),
        ("Your verification code is 482913.", "Your verification code is [REDACTED:code]."),
        ("OTP: 482913", "OTP: [REDACTED:code]"),
        ("my password is hunter2.", "my password is [REDACTED:password]."),
        ('password: "correct horse 9"', 'password: "[REDACTED:password]"'),
        ("pwd = 'hunter 2'!", "pwd = '[REDACTED:password]'!"),
    ],
)
def test_redacts(text: str, expected: str) -> None:
    assert redact(text) == expected


def test_private_key_block_and_cut_off_block() -> None:
    block = f"-----BEGIN RSA PRIVATE KEY-----\n{PEM_BODY}\n-----END RSA PRIVATE KEY-----"
    assert redact(f"here:\n{block}\nthanks") == "here:\n[REDACTED:private_key]\nthanks"
    assert redact(f"-----BEGIN PRIVATE KEY-----\n{PEM_BODY}") == "[REDACTED:private_key]"


def test_specific_kind_wins_over_keyword() -> None:
    assert redact(f"password: {OPENAI}") == "password: [REDACTED:api_key]"


def test_several_matches_and_idempotence() -> None:
    text = f"pwd: a1 and {GH} and {VISA}"
    once = redact(text)
    assert once == "pwd: [REDACTED:password] and [REDACTED:github_token] and [REDACTED:card_number]"
    assert redact(once) == once
    for text in ("pwd = 'x'", f"password: '{OPENAI}'", 'password: "a b"', "密碼是 x1"):
        once = redact(text)
        assert redact(once) == once
    assert redact(f"password: '{OPENAI}'") == "password: '[REDACTED:api_key]'"


@pytest.mark.parametrize(
    "text",
    [
        "meet at 10:30 on 2026-12-19, or 12/19 晚上7:00",
        "call 0912-345-678 or 0912345678 or +886 912 345 678",
        "總共 NT$1,234,567 元",
        "timestamp 1734567890123",
        "order 4111111111111112",  # fails Luhn
        "transfer ref 20261219000000008",  # passes Luhn, but no card issuer starts with 20
        "ref 9" + "1" * 14 + "0",  # Luhn-valid length, not an issuer prefix
        "A123456788",  # bad checksum
        "pinned: the agenda; spinach=good; task-runner-configuration-value",
        "the pwdx: thing, mypassword lookup",
        "密碼是什麼？驗證碼呢",
        "wifi密碼是? 密碼:( pin 12",
        "驗證碼 6 位數",
        "OTP 2026 roadmap; 驗證碼 2024年改版; 驗證碼2024年12月; pin 2026 to the board",
        "the password is wrong; the PIN is wrong",
        "https://example.com/path?q=1&r=2",
        "sk-short",
        "",
    ],
)
def test_leaves_ordinary_text_alone(text: str) -> None:
    assert redact(text) == text
