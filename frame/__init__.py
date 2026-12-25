import socket

VERSION = "2026.12.08"  # year.month.number; the number goes up with every change in that month

# Try IPv4 first and IPv6 after it. When IPv6 is set up on a network but does
# not work, every request would otherwise wait for a timeout first.
_lookup = socket.getaddrinfo


def _ipv4_first(*args, **kwargs):
    return sorted(_lookup(*args, **kwargs), key=lambda a: a[0] != socket.AF_INET)


socket.getaddrinfo = _ipv4_first
