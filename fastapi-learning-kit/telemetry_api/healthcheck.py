"""Container HEALTHCHECK: probe the running server's /health/ready over HTTP.

Exit 0 only for HTTP 200 within the timeout; anything else exits 1.
(Docker reserves exit code 2, so it is never used here.)
"""
import os
import sys
import urllib.error
import urllib.request


def probe(url: str, timeout: float = 2.0) -> int:
    # Ignore *_PROXY variables: the probe must reach this container's loopback.
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(url, timeout=timeout) as response:
            return 0 if response.status == 200 else 1
    except (urllib.error.URLError, OSError):
        # HTTPError (e.g. 503), connection refused and timeouts all land here.
        return 1


def main() -> int:
    port = os.environ.get("PORT", "8000")
    return probe(f"http://127.0.0.1:{port}/health/ready")


if __name__ == "__main__":
    sys.exit(main())
