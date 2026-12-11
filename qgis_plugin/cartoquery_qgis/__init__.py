from __future__ import annotations


def classFactory(iface):
    from .plugin import CartoQueryPlugin

    return CartoQueryPlugin(iface)
