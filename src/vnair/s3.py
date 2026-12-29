"""Small read-only client for public S3 buckets (no credentials needed)."""

import threading
import xml.etree.ElementTree as ET
from collections.abc import Iterator
from dataclasses import dataclass

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

_NS = {"s3": "http://s3.amazonaws.com/doc/2006-03-01/"}
_local = threading.local()


@dataclass(frozen=True)
class S3Object:
    key: str
    etag: str
    size: int


def _session() -> requests.Session:
    """One session per thread: requests.Session is not guaranteed to be thread-safe."""
    if not hasattr(_local, "session"):
        retry = Retry(total=5, backoff_factor=0.5, status_forcelist=[500, 502, 503, 504])
        session = requests.Session()
        session.mount("https://", HTTPAdapter(max_retries=retry))
        _local.session = session
    return _local.session


def _get(url: str, params: dict | None = None) -> bytes:
    response = _session().get(url, params=params, timeout=60)
    response.raise_for_status()
    return response.content


def parse_listing(xml: bytes) -> tuple[list[S3Object], str | None]:
    root = ET.fromstring(xml)
    objects = [
        S3Object(
            key=node.findtext("s3:Key", namespaces=_NS),
            etag=node.findtext("s3:ETag", namespaces=_NS).strip('"'),
            size=int(node.findtext("s3:Size", namespaces=_NS)),
        )
        for node in root.findall("s3:Contents", _NS)
    ]
    return objects, root.findtext("s3:NextContinuationToken", namespaces=_NS)


def list_objects(bucket: str, prefix: str) -> Iterator[S3Object]:
    token = None
    while True:
        params = {"list-type": "2", "prefix": prefix}
        if token:
            params["continuation-token"] = token
        objects, token = parse_listing(_get(f"https://{bucket}.s3.amazonaws.com/", params))
        yield from objects
        if not token:
            return


def fetch(bucket: str, key: str) -> bytes:
    return _get(f"https://{bucket}.s3.amazonaws.com/{key}")
