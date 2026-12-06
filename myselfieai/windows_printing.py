"""État et nombre de travaux à partir du spouleur Windows."""
import ctypes as C
from ctypes import wintypes as W
from dataclasses import dataclass


class PrinterInfo2(C.Structure):
    _fields_ = [(name, C.c_void_p) for name in (
        'server', 'printer', 'share', 'port', 'driver', 'comment', 'location', 'devmode',
        'separator', 'processor', 'datatype', 'parameters', 'security',
    )] + [(name, W.DWORD) for name in (
        'attributes', 'priority', 'default_priority', 'start', 'until', 'status', 'jobs', 'ppm',
    )]


@dataclass(frozen=True)
class QueueInfo:
    driver: str
    status: int
    jobs: int


def queue_info(name):
    spooler = C.WinDLL('winspool.drv', use_last_error=True)
    spooler.OpenPrinterW.argtypes = [W.LPWSTR, C.POINTER(W.HANDLE), C.c_void_p]
    spooler.ClosePrinter.argtypes = [W.HANDLE]
    spooler.GetPrinterW.argtypes = [W.HANDLE, W.DWORD, C.c_void_p, W.DWORD, C.POINTER(W.DWORD)]
    handle, needed = W.HANDLE(), W.DWORD()
    if not spooler.OpenPrinterW(name, C.byref(handle), None):
        return None
    try:
        spooler.GetPrinterW(handle, 2, None, 0, C.byref(needed))
        if not C.sizeof(PrinterInfo2) <= needed.value <= 16 * 1024 * 1024:
            return None
        data = C.create_string_buffer(needed.value)
        if not spooler.GetPrinterW(handle, 2, data, len(data), C.byref(needed)):
            return None
        info = PrinterInfo2.from_buffer(data)
        driver = C.wstring_at(info.driver) if info.driver else ''
        return QueueInfo(driver, info.status, info.jobs)
    finally:
        spooler.ClosePrinter(handle)


def queue_summary(name):
    info = queue_info(name)
    if info is None:
        return 'File Windows indisponible. Consommable restant non communiqué.'
    flags = {0x1: 'en pause', 0x2: 'erreur', 0x8: 'bourrage', 0x10: 'papier épuisé',
             0x40: 'problème papier', 0x80: 'hors connexion', 0x400: 'impression en cours',
             0x100000: 'intervention requise', 0x400000: 'capot ouvert'}
    status = ', '.join(label for mask, label in flags.items() if info.status & mask)
    if not status:
        status = f'état 0x{info.status:X}' if info.status else 'aucune alerte transmise'
    return f'File Windows : {info.jobs} travail(aux), {status}. Consommable restant non communiqué.'
