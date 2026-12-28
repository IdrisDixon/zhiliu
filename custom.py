"""Fetch a user-supplied public HTTPS feed without following redirects into local networks."""
import http.client
import ipaddress
import socket
import ssl
from urllib.parse import urlsplit, urljoin, quote, urlunsplit

from news import parse


def address(url):
    if not isinstance(url,str) or len(url)>2048 or '\\' in url or any(ord(c)<32 for c in url):
        raise ValueError('订阅地址无效')
    try:
        p = urlsplit(url.strip())
        if p.scheme!='https' or p.port not in (443,None) or not p.hostname or p.username is not None:
            raise ValueError
        host=p.hostname.encode('idna').decode('ascii')
        if '%' in host or host.rstrip('.').lower().endswith(('.local','.localhost','localhost')):
            raise ValueError
        path=quote(p.path or '/',safe="/%&=+;,@:~-_.!$'()*")
        query=quote(p.query,safe="/?%&=+;,@:~-_.!$'()*")
        return host,urlunsplit(('', '', path,query,''))
    except (ValueError,UnicodeError):
        raise ValueError('请使用公开的 HTTPS 订阅地址') from None


def public_ip(host):
    ips=[r[4][0] for r in socket.getaddrinfo(host,443,type=socket.SOCK_STREAM)]
    for ip in ips:
        addr=ipaddress.ip_address(ip)
        if not addr.is_global or addr.is_multicast or addr.is_reserved or addr.is_loopback or addr.is_link_local:
            raise ValueError('请使用公网地址')
    return next((i for i in ips if ':' not in i),ips[0])


def download(url, *, metadata=False):
    for _ in range(4):
        host,path=address(url)
        addr=public_ip(host)
        con=http.client.HTTPSConnection(host,timeout=5 if metadata else 9,context=ssl.create_default_context())
        # Use exactly the vetted address while keeping Host and certificate verification on the DNS name.
        con._create_connection=lambda unused,timeout,*args: socket.create_connection((addr,443),timeout)
        try:
            con.request('GET',path,headers={'User-Agent':'Zhiliu/1.0 (Personal RSS Reader)','Accept-Encoding':'identity'})
            r=con.getresponse()
            if r.status in (301,302,303,307,308) and r.getheader('Location'):
                url=urljoin(url,r.getheader('Location'))
                continue
            if r.status!=200:
                raise ValueError(f'来源返回 HTTP {r.status}')
            if metadata:
                if r.getheader('Content-Type','').lower().split(';')[0].strip()!='text/html':
                    return b''
                return r.read(150_000)
            data=r.read(5_000_001)
            if len(data)>5_000_000:
                raise ValueError('订阅源超过 5 MB')
            return data
        finally:
            con.close()
    raise ValueError('重定向次数过多')


def fetch(key,section,url,kind='rss'):
    rows=parse(download(url),key,section)
    for item in rows:
        # A custom feed cannot cause the browser to contact arbitrary image hosts.
        item['image']=''
    return rows

