import ipaddress
import socket
from urllib.parse import urljoin, urlparse
from typing import Callable, Any
import requests
from requests.adapters import HTTPAdapter
from urllib3.connection import HTTPConnection, HTTPSConnection
from urllib3.connectionpool import HTTPConnectionPool, HTTPSConnectionPool
from urllib3.exceptions import NewConnectionError


def _is_blocked_ip(address: str) -> bool:
    ip = ipaddress.ip_address(address.split("%", 1)[0])  # IPv6 kapsam son eki (fe80::1%3) ayiklanir
    return ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast


def is_blocked_host(url: str) -> bool:
    """Ic ag / loopback / link-local adreslere istek atilmasini engeller (SSRF)."""
    hostname = urlparse(url).hostname
    if not hostname:
        return True
    try:
        addresses = {info[4][0] for info in socket.getaddrinfo(hostname, None)}
    except socket.gaierror:
        return True
    return any(_is_blocked_ip(address) for address in addresses)


class _PeerCheckMixin:
    """DNS rebinding (TOCTOU) korumasi: `is_blocked_host` ile baglanti ayri cozumler; baglanti kurulduktan sonra
    gercek karsi IP yeniden denetlenir. TLS ana bilgisayar dogrulamasi degismez."""

    def _new_conn(self):
        sock = super()._new_conn()
        peer = sock.getpeername()[0]
        if _is_blocked_ip(peer):
            sock.close()
            raise NewConnectionError(self, f"Ic aga baglanti engellendi: {peer}")
        return sock


class _PeerCheckedHTTPConnection(_PeerCheckMixin, HTTPConnection):
    pass


class _PeerCheckedHTTPSConnection(_PeerCheckMixin, HTTPSConnection):
    pass


class _PeerCheckedHTTPPool(HTTPConnectionPool):
    ConnectionCls = _PeerCheckedHTTPConnection


class _PeerCheckedHTTPSPool(HTTPSConnectionPool):
    ConnectionCls = _PeerCheckedHTTPSConnection


class _PeerCheckedAdapter(HTTPAdapter):
    # Vekil (proxy) yolu varsayilan havuzlari kullanir: karsi taraf vekildir, hedef IP'yi o cozer.
    def init_poolmanager(self, *args, **kwargs):
        super().init_poolmanager(*args, **kwargs)
        self.poolmanager.pool_classes_by_scheme = {"http": _PeerCheckedHTTPPool, "https": _PeerCheckedHTTPSPool}


def guarded_get(url: str, **kwargs) -> requests.Response:
    """`requests.get` gibi; ic aga cozulen baglantiyi `requests.ConnectionError` ile reddeder."""
    with requests.Session() as session:
        adapter = _PeerCheckedAdapter()
        session.mount("http://", adapter)
        session.mount("https://", adapter)
        return session.get(url, **kwargs)


def safe_http_get(
    url: str,
    *,
    timeout: int = 5,
    max_redirects: int = 5,
    headers: dict | None = None,
    stream: bool = False,
    requester: Callable[..., Any] | None = None,
) -> requests.Response | None:
    """Her yönlendirme adımında hedefi is_blocked_host ile doğrular; bağlantı anında da karşı IP denetlenir (SSRF)."""
    if requester is None:
        requester = guarded_get

    current_url = url
    for _ in range(max_redirects + 1):
        # Sema her adimda (yonlendirme sonrasi da) denetlenir: ftp/file/gopher gibi hedeflere gidilmez.
        if urlparse(current_url).scheme.lower() not in ("http", "https") or is_blocked_host(current_url):
            return None
        response = requester(
            current_url,
            headers=headers,
            timeout=timeout,
            allow_redirects=False,
            stream=stream,
        )
        if response.is_redirect:
            location = response.headers.get("Location")
            if not location:
                return None
            current_url = urljoin(current_url, location)
            continue
        response.raise_for_status()
        return response
    return None
