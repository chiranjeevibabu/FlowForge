from __future__ import annotations

import ipaddress
import socket
from urllib.parse import urljoin, urlparse

import httpx

from app.core.config import get_settings

BLOCKED_HOSTNAMES = {
    "localhost",
    "localhost.localdomain",
    "metadata.google.internal",
    "metadata.goog",
    "metadata",
    "kubernetes.default",
    "kubernetes.default.svc",
}


class SSRFBlockedError(ValueError):
    """Raised when an HTTP target resolves to a disallowed internal/private destination."""


class ResponseTooLargeError(ValueError):
    """Raised when an outbound HTTP response exceeds the configured size cap."""


MAX_HTTP_RESPONSE_BYTES = 2 * 1024 * 1024  # 2 MiB


def _is_disallowed_ip(ip: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped:
        return _is_disallowed_ip(ip.ipv4_mapped)
    return (
        ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_multicast
        or ip.is_reserved
        or ip.is_unspecified
    )


def validate_outbound_url(url: str, *, allow_private_override: bool | None = None) -> str:
    """Validate that an outbound URL uses HTTP(S) and does not target internal networks."""
    parsed = urlparse(url.strip())
    if parsed.scheme not in ("http", "https"):
        raise SSRFBlockedError(f"Unsupported URL scheme '{parsed.scheme}'. Only http and https are allowed.")
    hostname = parsed.hostname
    if not hostname:
        raise SSRFBlockedError("URL must include a valid hostname.")

    settings = get_settings()
    allow_private = (
        allow_private_override if allow_private_override is not None else settings.allow_private_http_targets
    )
    if allow_private:
        return url

    lowered = hostname.lower().rstrip(".")
    if lowered in BLOCKED_HOSTNAMES or lowered.endswith(".localhost") or lowered.endswith(".local"):
        raise SSRFBlockedError(f"Requests to restricted host '{hostname}' are blocked.")

    # Direct IP check
    try:
        ip = ipaddress.ip_address(lowered)
        if _is_disallowed_ip(ip):
            raise SSRFBlockedError(f"Requests to private or restricted IP '{hostname}' are blocked.")
        return url
    except ValueError:
        pass

    # DNS resolution check
    try:
        infos = socket.getaddrinfo(lowered, parsed.port or (443 if parsed.scheme == "https" else 80), proto=socket.IPPROTO_TCP)
    except socket.gaierror as exc:
        raise SSRFBlockedError(f"Unable to resolve hostname '{hostname}'.") from exc

    if not infos:
        raise SSRFBlockedError(f"No IP addresses resolved for hostname '{hostname}'.")

    for info in infos:
        addr = info[4][0]
        try:
            ip = ipaddress.ip_address(addr)
        except ValueError as exc:
            raise SSRFBlockedError(f"Invalid resolved IP address '{addr}'.") from exc
        if _is_disallowed_ip(ip):
            raise SSRFBlockedError(
                f"Hostname '{hostname}' resolves to restricted IP '{addr}', which is blocked for SSRF protection."
            )

    return url


async def safe_http_request(
    *,
    method: str,
    url: str,
    headers: dict[str, str],
    params: dict[str, str] | None = None,
    json_body: object | None = None,
    content_body: str | None = None,
    timeout_seconds: float = 15.0,
    max_redirects: int = 5,
    client: httpx.AsyncClient | None = None,
) -> httpx.Response:
    """Perform an outbound HTTP request with SSRF validation on every redirect hop."""
    current_url = validate_outbound_url(url)
    owns_client = client is None
    if owns_client:
        client = httpx.AsyncClient(follow_redirects=False, timeout=timeout_seconds)

    assert client is not None
    try:
        current_method = method.upper()
        for _ in range(max_redirects + 1):
            request_kwargs: dict[str, object] = {
                "method": current_method,
                "url": current_url,
                "headers": headers,
                "params": params,
            }
            if json_body is not None and current_method not in ("GET", "HEAD"):
                request_kwargs["json"] = json_body
            elif content_body is not None and current_method not in ("GET", "HEAD"):
                request_kwargs["content"] = content_body

            response = await client.request(**request_kwargs)  # type: ignore[arg-type]
            if response.is_redirect and "location" in response.headers:
                next_url = urljoin(str(response.url), response.headers["location"])
                current_url = validate_outbound_url(next_url)
                params = None
                if response.status_code in (301, 302, 303):
                    current_method = "GET"
                    json_body = None
                    content_body = None
                continue
            content_length = response.headers.get("content-length")
            if content_length and content_length.isdigit() and int(content_length) > MAX_HTTP_RESPONSE_BYTES:
                raise ResponseTooLargeError(
                    f"HTTP response exceeds maximum allowed size ({MAX_HTTP_RESPONSE_BYTES} bytes)."
                )
            if len(response.content) > MAX_HTTP_RESPONSE_BYTES:
                raise ResponseTooLargeError(
                    f"HTTP response exceeds maximum allowed size ({MAX_HTTP_RESPONSE_BYTES} bytes)."
                )
            return response
        raise SSRFBlockedError(f"Exceeded maximum redirect limit ({max_redirects}).")
    finally:
        if owns_client:
            await client.aclose()
