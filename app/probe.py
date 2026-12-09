"""NetPulse probe worker.

Every INTERVAL_SECONDS it checks each target in four layers
(DNS -> TCP 443 -> HTTPS -> TLS certificate), prints one JSON line per
result, and saves it to DynamoDB when TABLE_NAME is set.
"""
import json
import os
import socket
import ssl
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone

# --- Settings come from environment variables (ConfigMap in Kubernetes later) ---
TARGETS = [
    t.strip()
    for t in os.environ.get(
        "TARGETS", "google.com,github.com,aws.amazon.com,netpulse-test-down.invalid"
    ).split(",")
    if t.strip()
]
INTERVAL = int(os.environ.get("INTERVAL_SECONDS", "60"))
TIMEOUT = int(os.environ.get("TIMEOUT_SECONDS", "5"))
TABLE_NAME = os.environ.get("TABLE_NAME")  # not set = print only (local testing)
RUN_ONCE = os.environ.get("RUN_ONCE") == "1"  # 1 = one round, then exit


def ms_since(start):
    """Milliseconds since start (an integer, because DynamoDB rejects floats)."""
    return int((time.perf_counter() - start) * 1000)


# --- The four checks, lowest network layer first ---
def check_dns(host):
    """Layer 7 name resolution: can we turn the name into an IP?"""
    start = time.perf_counter()
    socket.getaddrinfo(host, 443)
    return ms_since(start)


def check_tcp(host, port=443):
    """Layer 4: does the server complete a TCP handshake on 443?
    Used instead of ICMP ping, which needs root rights inside containers
    and is blocked by many firewalls."""
    start = time.perf_counter()
    with socket.create_connection((host, port), timeout=TIMEOUT):
        pass
    return ms_since(start)


def check_http(host):
    """Layer 7: does the web server answer an HTTPS request, and how fast?"""
    start = time.perf_counter()
    req = urllib.request.Request(
        f"https://{host}", headers={"User-Agent": "NetPulse/1.0"}
    )
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
            code = resp.status
    except urllib.error.HTTPError as e:  # 4xx/5xx: the server still answered
        code = e.code
    return code, ms_since(start)


def check_ssl_days(host):
    """TLS: how many days until the certificate expires?"""
    ctx = ssl.create_default_context()
    with socket.create_connection((host, 443), timeout=TIMEOUT) as sock:
        with ctx.wrap_socket(sock, server_hostname=host) as tls:
            cert = tls.getpeercert()
    expires = ssl.cert_time_to_seconds(cert["notAfter"])
    return int((expires - time.time()) // 86400)


def probe(host):
    """Run the checks in order; the first failure says which layer broke."""
    result = {
        "target": host,
        "timestamp": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }
    step = "dns"
    try:
        result["dns_ms"] = check_dns(host)
        step = "tcp"
        result["tcp_ms"] = check_tcp(host)
        step = "http"
        result["http_code"], result["http_ms"] = check_http(host)
        step = "ssl"
        result["ssl_days_left"] = check_ssl_days(host)
        # 5xx = server error = DOWN. 4xx means the server is up but refused us.
        if result["http_code"] >= 500:
            result["status"] = "DOWN"
            result["error"] = f"HTTP {result['http_code']}"
        else:
            result["status"] = "UP"
    except Exception as e:  # any failure = DOWN, with the layer that failed
        result["status"] = "DOWN"
        result["error"] = f"{step} failed: {e.__class__.__name__}: {e}"
    return result


# --- Saving results ---
_table = None


def save(result):
    """Write one result to DynamoDB (skipped when TABLE_NAME is not set)."""
    global _table
    if not TABLE_NAME:
        return
    if _table is None:
        import boto3  # imported only when needed, so local runs need no AWS

        _table = boto3.resource("dynamodb").Table(TABLE_NAME)
    _table.put_item(Item=result)


def log(**fields):
    """One JSON object per line: easy to search later in CloudWatch Logs."""
    print(json.dumps(fields), flush=True)


def main():
    log(msg="NetPulse probe started", version="1.1", targets=TARGETS, interval=INTERVAL,
        table=TABLE_NAME or "none (print only)")
    while True:
        for host in TARGETS:
            result = probe(host)
            log(**result)
            try:
                save(result)
            except Exception as e:
                log(msg="save failed", target=host, error=str(e))
        if RUN_ONCE:
            break
        time.sleep(INTERVAL)


if __name__ == "__main__":
    main()
