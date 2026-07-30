from __future__ import annotations

import asyncio
import ipaddress
import re
import socket
from dataclasses import dataclass
from pathlib import PurePosixPath
from typing import Iterable
from urllib.parse import unquote, urlparse

import httpx

URL_RE = re.compile(r"https?://[^\s<>\]\[\)\(\}\{\"']+", re.IGNORECASE)
DATA_EXTENSIONS = {
    ".csv", ".tsv", ".json", ".jsonl", ".xlsx", ".xls", ".ods",
    ".parquet", ".pdf", ".txt", ".zip", ".gz",
}


@dataclass(frozen=True)
class DownloadedFile:
    url: str
    filename: str
    content_type: str
    content: bytes


def extract_urls(texts: Iterable[str]) -> list[str]:
    seen: set[str] = set()
    urls: list[str] = []
    for text in texts:
        for match in URL_RE.findall(text):
            url = match.rstrip(".,;:!?")
            if url not in seen:
                seen.add(url)
                urls.append(url)
    return urls


def looks_like_dataset_url(url: str) -> bool:
    suffix = PurePosixPath(urlparse(url).path.lower()).suffix
    return suffix in DATA_EXTENSIONS


def _is_public_ip(address: str) -> bool:
    ip = ipaddress.ip_address(address)
    return not (
        ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_multicast
        or ip.is_reserved
        or ip.is_unspecified
    )


async def _assert_public_host(hostname: str) -> None:
    loop = asyncio.get_running_loop()
    infos = await loop.run_in_executor(None, socket.getaddrinfo, hostname, None)
    addresses = {info[4][0] for info in infos}
    if not addresses or any(not _is_public_ip(address) for address in addresses):
        raise ValueError("URL resolves to a non-public address")


def _filename_from_response(url: str, response: httpx.Response) -> str:
    disposition = response.headers.get("content-disposition", "")
    filename_match = re.search(r"filename\*?=(?:UTF-8''|\")?([^\";]+)", disposition, re.I)
    if filename_match:
        candidate = unquote(filename_match.group(1)).strip().strip('"')
    else:
        candidate = PurePosixPath(urlparse(str(response.url)).path).name or "dataset.bin"
    return re.sub(r"[^A-Za-z0-9._-]+", "_", candidate)[:180] or "dataset.bin"


async def download_public_file(url: str, *, max_bytes: int) -> DownloadedFile:
    parsed = urlparse(url)
    if (
        parsed.scheme not in {"http", "https"}
        or not parsed.hostname
        or parsed.username is not None
        or parsed.password is not None
    ):
        raise ValueError("unsupported URL")
    await _assert_public_host(parsed.hostname)

    timeout = httpx.Timeout(30.0, connect=10.0)
    async with httpx.AsyncClient(timeout=timeout, follow_redirects=False) as client:
        current = url
        for _ in range(5):
            parsed_current = urlparse(current)
            if (
                parsed_current.scheme not in {"http", "https"}
                or not parsed_current.hostname
                or parsed_current.username is not None
                or parsed_current.password is not None
            ):
                raise ValueError("unsupported redirect URL")
            await _assert_public_host(parsed_current.hostname)
            headers = {"User-Agent": "DataAnalystTelegramBot/1.0"}
            async with client.stream("GET", current, headers=headers) as response:
                if response.status_code in {301, 302, 303, 307, 308}:
                    location = response.headers.get("location")
                    if not location:
                        raise ValueError("redirect without location")
                    current = str(response.url.join(location))
                    continue
                response.raise_for_status()
                declared = response.headers.get("content-length")
                if declared and int(declared) > max_bytes:
                    raise ValueError("download exceeds MAX_DOWNLOAD_BYTES")
                chunks: list[bytes] = []
                total = 0
                async for chunk in response.aiter_bytes():
                    total += len(chunk)
                    if total > max_bytes:
                        raise ValueError("download exceeds MAX_DOWNLOAD_BYTES")
                    chunks.append(chunk)
                content_type = response.headers.get(
                    "content-type",
                    "application/octet-stream",
                ).split(";", 1)[0]
                return DownloadedFile(
                    url=url,
                    filename=_filename_from_response(url, response),
                    content_type=content_type,
                    content=b"".join(chunks),
                )
        raise ValueError("too many redirects")
