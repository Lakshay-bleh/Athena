"""Which cameras Windows knows."""

import cv2

# the first opens in a moment, the second also knows cameras that the first doesn't
WAYS = (
    cv2.CAP_DSHOW,
    cv2.CAP_MSMF,
)


def names():
    """All cameras, in the order of their numbers."""
    from comtypes import CoInitialize, COMMETHOD, GUID, HRESULT, IPersist, IUnknown, POINTER
    from comtypes import client
    from comtypes.persist import IPropertyBag
    from ctypes import c_ulong, c_void_p, byref

    class Moniker(IUnknown):
        _iid_ = GUID("{0000000f-0000-0000-C000-000000000046}")
        _methods_ = [
            COMMETHOD([], HRESULT, n)
            for n in ("GetClassID", "IsDirty", "Load", "Save", "GetSizeMax", "BindToObject")
        ] + [
            COMMETHOD(
                [],
                HRESULT,
                "BindToStorage",
                (["in"], c_void_p),
                (["in"], c_void_p),
                (["in"], POINTER(GUID)),
                (["out"], POINTER(POINTER(IPropertyBag))),
            )
        ]

    class All(IUnknown):
        _iid_ = GUID("{00000102-0000-0000-C000-000000000046}")
        _methods_ = [
            COMMETHOD(
                [],
                HRESULT,
                "Next",
                (["in"], c_ulong),
                (["in"], POINTER(POINTER(Moniker))),
                (["in"], POINTER(c_ulong)),
            )
        ]

    class Devices(IUnknown):
        _iid_ = GUID("{29840822-5B84-11D0-BD3B-00A0C911CE86}")
        _methods_ = [
            COMMETHOD(
                [],
                HRESULT,
                "CreateClassEnumerator",
                (["in"], POINTER(GUID)),
                (["in"], POINTER(POINTER(All))),
                (["in"], c_ulong),
            )
        ]

    CoInitialize()
    out, all = [], POINTER(All)()
    try:
        client.CreateObject(
            GUID("{62BE5D10-60EB-11d0-BD3B-00A0C911CE86}"), interface=Devices
        ).CreateClassEnumerator(
            byref(GUID("{860BB310-5D01-11d0-BD3B-00A0C911CE86}")), byref(all), 0
        )
        while all:
            one, n = POINTER(Moniker)(), c_ulong()
            all.Next(1, byref(one), byref(n))
            if not n.value:
                break
            out.append(
                one.BindToStorage(None, None, byref(IPropertyBag._iid_)).Read(
                    "FriendlyName", pErrorLog=None
                )
            )
    except Exception as e:
        print("no list of cameras", repr(e), flush=True)
    return [str(n) for n in out]
