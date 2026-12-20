"""The app's name in the Mac menu bar. Run from Python, a Mac app is called "Python" there; this gives it
its own name. Call before making the QApplication. A packaged app won't need it."""
import ctypes
import ctypes.util
import sys


def set_app_name(name):
    if sys.platform != "darwin":
        return False
    try:
        objc = ctypes.cdll.LoadLibrary(ctypes.util.find_library("objc"))
        ctypes.cdll.LoadLibrary(ctypes.util.find_library("Foundation"))
        P = ctypes.c_void_p
        objc.objc_getClass.restype = objc.sel_registerName.restype = P
        objc.objc_getClass.argtypes = objc.sel_registerName.argtypes = [ctypes.c_char_p]

        def send(obj, selector, *args, types=()):
            fn = ctypes.CFUNCTYPE(P, P, P, *types)(("objc_msgSend", objc))
            return fn(obj, objc.sel_registerName(selector), *args)

        def string(text):
            return send(objc.objc_getClass(b"NSString"), b"stringWithUTF8String:", text.encode(), types=(ctypes.c_char_p,))

        info = send(send(objc.objc_getClass(b"NSBundle"), b"mainBundle"), b"infoDictionary")
        if not info:
            return False
        for key in ("CFBundleName", "CFBundleDisplayName"):
            send(info, b"setObject:forKey:", string(name), string(key), types=(P, P))
        return True
    except (OSError, AttributeError, TypeError):   # only the name is lost
        return False
