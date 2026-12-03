import re
from urllib.parse import urlsplit


class NormalizationError(ValueError):
    pass


def normalize_text(value: str | None) -> str | None:
    if value is None:
        return None
    normalized = " ".join(value.split())
    return normalized or None


def normalize_domain(value: str | None, *, strip_www: bool = True) -> str | None:
    normalized = normalize_text(value)
    if normalized is None:
        return None

    candidate = normalized
    if "://" in candidate:
        parsed = urlsplit(candidate)
        if parsed.scheme.lower() not in {"http", "https"}:
            raise NormalizationError("Domain must be a hostname or HTTP(S) URL.")
    else:
        parsed = urlsplit(f"//{candidate}")

    if parsed.username or parsed.password or not parsed.hostname:
        raise NormalizationError("Domain must contain a valid hostname.")

    hostname = parsed.hostname.rstrip(".").lower()
    if strip_www and hostname.startswith("www."):
        hostname = hostname[4:]
    try:
        hostname = hostname.encode("idna").decode("ascii")
    except UnicodeError as exc:
        raise NormalizationError("Domain contains an invalid internationalized hostname.") from exc

    labels = hostname.split(".")
    if (
        len(hostname) > 253
        or len(labels) < 2
        or any(
            not label
            or len(label) > 63
            or re.fullmatch(r"[a-z0-9](?:[a-z0-9-]*[a-z0-9])?", label) is None
            for label in labels
        )
    ):
        raise NormalizationError("Domain must be a valid fully-qualified hostname.")
    return hostname


def normalize_url(value: str | None) -> str | None:
    normalized = normalize_text(value)
    if normalized is None:
        return None
    if any(character.isspace() for character in normalized):
        raise NormalizationError("URL must not contain embedded whitespace.")
    candidate = normalized if "://" in normalized else f"https://{normalized}"
    parsed = urlsplit(candidate)
    if (
        parsed.scheme.lower() not in {"http", "https"}
        or parsed.hostname is None
        or parsed.username is not None
        or parsed.password is not None
    ):
        raise NormalizationError("URL must be an HTTP(S) URL with a hostname.")
    try:
        normalize_domain(parsed.hostname)
        port = parsed.port
    except (NormalizationError, ValueError) as exc:
        raise NormalizationError("URL must contain a valid hostname and port.") from exc
    if port is not None and not 1 <= port <= 65535:
        raise NormalizationError("URL port must be between 1 and 65535.")
    return normalized


def normalize_email(value: str | None) -> str | None:
    normalized = normalize_text(value)
    if normalized is None:
        return None
    if normalized.count("@") != 1 or any(character.isspace() for character in normalized):
        raise NormalizationError("Email address must contain one @ and no whitespace.")
    local_part, domain = normalized.rsplit("@", 1)
    if not local_part or len(local_part) > 64 or len(normalized) > 320:
        raise NormalizationError("Email address has an invalid length.")
    normalized_domain = normalize_domain(domain, strip_www=False)
    if normalized_domain is None:
        raise NormalizationError("Email address must contain a valid domain.")
    return f"{local_part.lower()}@{normalized_domain}"


def normalize_phone(value: str | None) -> str | None:
    normalized = normalize_text(value)
    if normalized is None:
        return None
    match = re.fullmatch(
        r"(?P<number>\+?[\d\s().-]+?)(?:\s*(?:ext\.?|x)\s*(?P<extension>\d+))?",
        normalized,
        flags=re.IGNORECASE,
    )
    if match is None:
        raise NormalizationError("Phone number contains unsupported characters.")

    number = match.group("number").strip()
    digits = re.sub(r"\D", "", number)
    if not 7 <= len(digits) <= 15 or number.count("+") > 1:
        raise NormalizationError("Phone number must contain between 7 and 15 digits.")
    if "+" in number and not number.startswith("+"):
        raise NormalizationError("Phone number may only start with +.")
    compact = re.sub(r"[\s().-]", "", number)
    extension = match.group("extension")
    if extension:
        compact = f"{compact} ext {extension}"
    if len(compact) > 50:
        raise NormalizationError("Phone number is too long.")
    return compact
