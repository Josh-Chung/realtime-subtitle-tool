"""Windows Core Audio, read-only (CA5; the M3 devices-untouched check).

The project's own minimal COM definitions. Every GUID, method order, key and
constant here was read from the Windows SDK 10.0.26100.0 headers on
2026-12-10 -- um/mmdeviceapi.h, um/propsys.h, um/endpointvolume.h,
um/functiondiscoverykeys_devpkey.h, um/propidlbase.h, um/combaseapi.h,
um/coml2api.h, shared/wtypes.h, shared/wtypesbase.h, shared/winerror.h,
um/mmeapi.h -- never from memory (B4). A COM method is a slot in a table, so
each interface lists the header's methods in order, up to the last one this
module calls. A slot this module never calls -- every one that would change
a device among them (B3) -- is a nameless placeholder.

COM objects never leave the thread that made them: run_on_com_thread() runs
a function on its own thread in the multithreaded apartment and returns its
plain Python result.
"""

import ctypes
import struct
import threading
from contextlib import contextmanager
from ctypes import POINTER, Structure, Union, byref, c_float, c_int, c_ubyte, c_ulong, c_ushort, c_void_p
from ctypes.wintypes import BOOL, DWORD, UINT
from dataclasses import dataclass

import comtypes
from comtypes import COMMETHOD, GUID, HRESULT, IUnknown

CLSID_MM_DEVICE_ENUMERATOR = GUID("{BCDE0395-E52F-467C-8E3D-C4579291692E}")  # mmdeviceapi.h
E_RENDER, E_CAPTURE, E_ALL = 0, 1, 2  # EDataFlow, mmdeviceapi.h
E_CONSOLE, E_MULTIMEDIA = 0, 1  # ERole, mmdeviceapi.h
DEVICE_STATE_ACTIVE = 0x00000001  # mmdeviceapi.h
E_NOTFOUND = 0x80070490  # mmdeviceapi.h: HRESULT_FROM_WIN32(ERROR_NOT_FOUND), winerror.h: 1168
CLSCTX_ALL = 0x1 | 0x2 | 0x4 | 0x10  # combaseapi.h; INPROC_SERVER, INPROC_HANDLER, LOCAL_SERVER, REMOTE_SERVER from wtypesbase.h
STGM_READ = 0x00000000  # coml2api.h
VT_LPWSTR, VT_BLOB = 31, 65  # wtypes.h


class PROPERTYKEY(Structure):
    _fields_ = [("fmtid", GUID), ("pid", DWORD)]


def _property_key(fmtid: str, pid: int) -> PROPERTYKEY:
    key = PROPERTYKEY()
    key.fmtid, key.pid = GUID(fmtid), pid
    return key


PKEY_DEVICE_FRIENDLY_NAME = _property_key("{A45C254E-DF1C-4EFD-8020-67D146A850E0}", 14)  # functiondiscoverykeys_devpkey.h
PKEY_AUDIO_ENGINE_DEVICE_FORMAT = _property_key("{F19F064D-082C-4E27-BC73-6882A1BB8E4C}", 0)  # mmdeviceapi.h


class BLOB(Structure):  # wtypesbase.h
    _fields_ = [("cbSize", c_ulong), ("pBlobData", POINTER(c_ubyte))]


class _PropVariantValue(Union):  # the arms read here; BLOB is as wide as the widest
    _fields_ = [("pointer", c_void_p), ("blob", BLOB)]


class PROPVARIANT(Structure):  # propidlbase.h, tag_inner_PROPVARIANT
    _fields_ = [("vt", c_ushort), ("wReserved1", c_ushort), ("wReserved2", c_ushort), ("wReserved3", c_ushort),
                ("value", _PropVariantValue)]


def _unused(name: str):
    """A slot this module never calls, declared only to keep the later slots in place."""
    return COMMETHOD([], HRESULT, f"_unused_{name}")


class IPropertyStore(IUnknown):  # propsys.h
    _iid_ = GUID("{886D8EEB-8CF2-4446-8D02-CDBA1DBDCF99}")
    _methods_ = [
        _unused("GetCount"),
        _unused("GetAt"),
        COMMETHOD([], HRESULT, "GetValue", (["in"], POINTER(PROPERTYKEY), "key"), (["in"], POINTER(PROPVARIANT), "pv")),
    ]


class IAudioEndpointVolume(IUnknown):  # endpointvolume.h
    _iid_ = GUID("{5CDF2C82-841E-4546-9722-0CF74078229A}")
    _methods_ = [
        _unused("RegisterControlChangeNotify"),
        _unused("UnregisterControlChangeNotify"),
        _unused("GetChannelCount"),
        _unused("SetMasterVolumeLevel"),
        _unused("SetMasterVolumeLevelScalar"),
        _unused("GetMasterVolumeLevel"),
        COMMETHOD([], HRESULT, "GetMasterVolumeLevelScalar", (["out"], POINTER(c_float), "pfLevel")),
        _unused("SetChannelVolumeLevel"),
        _unused("SetChannelVolumeLevelScalar"),
        _unused("GetChannelVolumeLevel"),
        _unused("GetChannelVolumeLevelScalar"),
        _unused("SetMute"),
        COMMETHOD([], HRESULT, "GetMute", (["out"], POINTER(BOOL), "pbMute")),
    ]


class IMMDevice(IUnknown):  # mmdeviceapi.h
    _iid_ = GUID("{D666063F-1587-4E43-81F1-B948E807363F}")
    _methods_ = [
        COMMETHOD([], HRESULT, "Activate", (["in"], POINTER(GUID), "iid"), (["in"], DWORD, "dwClsCtx"),
                  (["in"], c_void_p, "pActivationParams"), (["out"], POINTER(POINTER(IUnknown)), "ppInterface")),
        COMMETHOD([], HRESULT, "OpenPropertyStore", (["in"], DWORD, "stgmAccess"),
                  (["out"], POINTER(POINTER(IPropertyStore)), "ppProperties")),
        # The string is this module's to free (_free_string); comtypes would leak it
        COMMETHOD([], HRESULT, "GetId", (["in"], POINTER(c_void_p), "ppstrId")),
    ]


class IMMDeviceCollection(IUnknown):  # mmdeviceapi.h
    _iid_ = GUID("{0BD7A1BE-7A1A-44DB-8397-CC5392387B5E}")
    _methods_ = [
        COMMETHOD([], HRESULT, "GetCount", (["out"], POINTER(UINT), "pcDevices")),
        COMMETHOD([], HRESULT, "Item", (["in"], UINT, "nDevice"), (["out"], POINTER(POINTER(IMMDevice)), "ppDevice")),
    ]


class IMMDeviceEnumerator(IUnknown):  # mmdeviceapi.h
    _iid_ = GUID("{A95664D2-9614-4F35-A746-DE8DB63617E6}")
    _methods_ = [
        COMMETHOD([], HRESULT, "EnumAudioEndpoints", (["in"], c_int, "dataFlow"), (["in"], DWORD, "dwStateMask"),
                  (["out"], POINTER(POINTER(IMMDeviceCollection)), "ppDevices")),
        COMMETHOD([], HRESULT, "GetDefaultAudioEndpoint", (["in"], c_int, "dataFlow"), (["in"], c_int, "role"),
                  (["out"], POINTER(POINTER(IMMDevice)), "ppEndpoint")),
    ]


_CoTaskMemFree = ctypes.WinDLL("ole32").CoTaskMemFree
_CoTaskMemFree.argtypes, _CoTaskMemFree.restype = [c_void_p], None
_PropVariantClear = ctypes.OleDLL("ole32").PropVariantClear
_PropVariantClear.argtypes = [POINTER(PROPVARIANT)]


def _free_string(pointer: int) -> None:
    _CoTaskMemFree(pointer)


@dataclass(frozen=True)
class Endpoints:
    """Windows' audio devices now, by endpoint id: the defaults and every active one."""

    defaults: tuple[str, str, str, str]  # output for console and multimedia, then input; "" where there is none
    active: frozenset[str]

    @property
    def default_output(self) -> str:
        return self.defaults[0]

    @property
    def default_input(self) -> str:
        return self.defaults[2]


@dataclass(frozen=True)
class DeviceSettings:
    """What a session must leave as it found it, for one device."""

    endpoint_id: str
    name: str
    flow: str  # "output" or "input"
    format: bytes  # the WAVEFORMATEX(TENSIBLE) Windows mixes this device at
    volume: float | None  # master volume, 0-1; None for a device without one
    muted: bool | None

    def format_summary(self) -> tuple[int, int, int]:
        """Channels, sample rate and bits per sample (WAVEFORMATEX, mmeapi.h)."""
        _tag, channels, rate, _bytes_per_second, _align, bits = struct.unpack_from("<HHIIHH", self.format)
        return channels, rate, bits


@dataclass(frozen=True)
class AudioState:
    defaults: tuple[str, str, str, str]
    devices: tuple[DeviceSettings, ...]


@contextmanager
def com_apartment():
    """Join this thread to the multithreaded apartment while inside; every COM object made inside must die inside."""
    comtypes.CoInitializeEx(comtypes.COINIT_MULTITHREADED)
    try:
        yield
    finally:
        comtypes.CoUninitialize()


def run_on_com_thread(function, *args):
    """Run function on a new thread in the multithreaded apartment; return its result."""
    result, failure = [], []

    def run():
        with com_apartment():
            try:
                result.append(function(*args))
            except Exception as error:  # dropping the traceback releases its frames' COM objects here
                failure.append(error.with_traceback(None))

    thread = threading.Thread(target=run, name="core-audio")
    thread.start()
    thread.join()
    if failure:
        raise failure[0]
    return result[0]


def _enumerator():
    return comtypes.CoCreateInstance(CLSID_MM_DEVICE_ENUMERATOR, IMMDeviceEnumerator, CLSCTX_ALL)


def _endpoint_id(device) -> str:
    pointer = c_void_p()
    device.GetId(byref(pointer))
    try:
        return ctypes.wstring_at(pointer.value)
    finally:
        _free_string(pointer.value)


def _default_id(enumerator, flow: int, role: int) -> str:
    try:
        return _endpoint_id(enumerator.GetDefaultAudioEndpoint(flow, role))
    except comtypes.COMError as error:
        if error.hresult & 0xFFFFFFFF == E_NOTFOUND:  # no device of that kind at all
            return ""
        raise


def _defaults(enumerator) -> tuple[str, str, str, str]:
    return tuple(_default_id(enumerator, flow, role) for flow in (E_RENDER, E_CAPTURE) for role in (E_CONSOLE, E_MULTIMEDIA))


def _active_devices(enumerator, flow: int) -> list:
    collection = enumerator.EnumAudioEndpoints(flow, DEVICE_STATE_ACTIVE)
    return [collection.Item(position) for position in range(collection.GetCount())]


def _read_property(store, key: PROPERTYKEY):
    value = PROPVARIANT()
    store.GetValue(byref(key), byref(value))
    try:
        if value.vt == VT_LPWSTR:
            return ctypes.wstring_at(value.value.pointer)
        if value.vt == VT_BLOB:
            return ctypes.string_at(ctypes.cast(value.value.blob.pBlobData, c_void_p).value, value.value.blob.cbSize)
        return None
    finally:
        _PropVariantClear(byref(value))


def _volume(device) -> tuple[float | None, bool | None]:
    try:
        control = device.Activate(byref(IAudioEndpointVolume._iid_), CLSCTX_ALL, None).QueryInterface(IAudioEndpointVolume)
    except comtypes.COMError:  # a device with no volume control
        return None, None
    return float(control.GetMasterVolumeLevelScalar()), bool(control.GetMute())


def endpoints() -> Endpoints:
    """The defaults and the active devices now; call on a COM thread."""
    enumerator = _enumerator()
    return Endpoints(_defaults(enumerator), frozenset(_endpoint_id(device) for device in _active_devices(enumerator, E_ALL)))


def audio_state() -> AudioState:
    """Every active device's name, format, volume and mute, and the defaults; call on a COM thread."""
    enumerator = _enumerator()
    devices = []
    for flow_name, flow in (("output", E_RENDER), ("input", E_CAPTURE)):
        for device in _active_devices(enumerator, flow):
            store = device.OpenPropertyStore(STGM_READ)
            name = _read_property(store, PKEY_DEVICE_FRIENDLY_NAME) or ""
            device_format = _read_property(store, PKEY_AUDIO_ENGINE_DEVICE_FORMAT) or b""
            devices.append(DeviceSettings(_endpoint_id(device), name, flow_name, device_format, *_volume(device)))
    return AudioState(_defaults(enumerator), tuple(sorted(devices, key=lambda device: device.endpoint_id)))
