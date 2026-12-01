"""Container healthcheck command.

Docker runs this as a separate process inside the container, so it must ask
the running server over HTTP. Building a fresh RuntimeState here would only
prove that the configuration loads, not that the service process still answers.
"""

from __future__ import annotations

from urllib.error import URLError
from urllib.request import urlopen

from .config import ConfigError, load_config

# Docker HEALTHCHECK exit codes: 0 healthy, 1 unhealthy; 2 is reserved.
HEALTHY = 0
UNHEALTHY = 1
PROBE_TIMEOUT_SECONDS = 2.0  # shorter than HEALTHCHECK --timeout=3s
WILDCARD_HOSTS = {"0.0.0.0", "::", ""}


def probe_url(host: str, port: int) -> str:
    # A server bound to every interface is reached through loopback.
    target = "127.0.0.1" if host in WILDCARD_HOSTS else host
    if ":" in target:
        target = f"[{target}]"
    return f"http://{target}:{port}/healthz"


def probe(url: str, timeout: float = PROBE_TIMEOUT_SECONDS) -> int:
    try:
        with urlopen(url, timeout=timeout) as response:
            return HEALTHY if response.status == 200 else UNHEALTHY
    except (URLError, OSError):
        # Refused, timed out, reset or an HTTP error status: not healthy.
        return UNHEALTHY


def main() -> int:
    try:
        config = load_config()
    except ConfigError:
        return UNHEALTHY
    return probe(probe_url(config.host, config.port))


if __name__ == "__main__":
    raise SystemExit(main())
