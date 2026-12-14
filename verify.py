import argparse
import ctypes
import os
import sys
import winreg
from ctypes import wintypes as wt

REG_VALUE_NAME = "{248A138B-C1AF-4F2B-876C-2DE3AFB45958}"
CP1251_RUSSIAN = b"DEFAULT_LANGUAGE=\xd0\xf3\xf1\xf1\xea\xe8\xe9"


def main():
    parser = argparse.ArgumentParser(description="Verify Cut Rite V12 installation")
    parser.add_argument("--target", default=r"C:\V12", help="Cut Rite V12 installation directory")
    parser.add_argument("--sawpath", default=r"C:\SawTransfer\B200", help="SawLink output directory")
    parser.add_argument("--no-shortcuts", action="store_true")
    parser.add_argument("--no-daemon", action="store_true")
    parser.add_argument("--workflow", action="store_true")
    args = parser.parse_args()

    target = os.path.abspath(args.target)
    sawpath = os.path.abspath(args.sawpath)
    errs = []
    ok_count = 0

    def check(name, cond, details=""):
        nonlocal ok_count
        if cond:
            ok_count += 1
            print(f"  [OK]   {name} {details}".rstrip())
        else:
            errs.append(name)
            print(f"  [FAIL] {name} {details}".rstrip())

    # 1. Core binaries
    for fn in ("CutRite12.exe", "V12.exe", "MENU.EXE", "BATCH.EXE", "IMPORT.EXE", "SAWLINK.EXE"):
        check(fn, os.path.exists(os.path.join(target, fn)))

    # 2. Native licence files inside <target>\v12_lic
    lic_dir = os.path.join(target, "v12_lic")
    helper = os.path.join(lic_dir, "helperL.dll")
    lic_dll = os.path.join(lic_dir, "lic_v21.dll")
    reg_bin = os.path.join(lic_dir, "reg_248A.bin")
    check(
        "v12_lic (helperL.dll, lic_v21.dll, reg_248A.bin)",
        os.path.exists(helper) and os.path.getsize(helper) >= 16384
        and os.path.exists(lic_dll)
        and os.path.exists(reg_bin) and os.path.getsize(reg_bin) == 117,
    )

    # 3. ProgramData\v12hist + CP1251 v12.ctl
    vh = os.path.join(os.environ.get("PROGRAMDATA", r"C:\ProgramData"), "v12hist")
    hist_ok = all(
        os.path.exists(os.path.join(vh, f))
        for f in ("UpdateInfo.dll", "UpdateInfo.old", "UpdateInfo.txt", "UpdateInfo.bak", "v12.ctl")
    )
    ctl_ok = False
    if hist_ok:
        try:
            ctl_ok = CP1251_RUSSIAN in open(os.path.join(vh, "v12.ctl"), "rb").read()
        except OSError:
            pass
    check("v12hist (UpdateInfo.* + CP1251 v12.ctl)", hist_ok and ctl_ok)

    # 4. Registry blob (117 bytes in HKCU & HKLM WOW6432Node)
    def reg_check(hive, sub, access):
        try:
            k = winreg.OpenKey(hive, sub, 0, access)
            val, rtype = winreg.QueryValueEx(k, REG_VALUE_NAME)
            winreg.CloseKey(k)
            return rtype == winreg.REG_BINARY and len(val) == 117
        except OSError:
            return False

    hkcu_ok = reg_check(winreg.HKEY_CURRENT_USER, r"Software\Cut Rite", winreg.KEY_READ)
    hklm_ok = reg_check(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Cut Rite", winreg.KEY_READ | winreg.KEY_WOW64_32KEY)
    check("Registry license blob (HKCU+HKLM)", hkcu_ok and hklm_ok)

    # 5. Work profile paths
    profile_ok = False
    try:
        saw_txt = open(os.path.join(target, "Work", "sawlist.ctl"), "r", encoding="cp1251", errors="ignore").read()
        sys_txt = open(os.path.join(target, "Work", "systemv12.ctl"), "r", encoding="cp1251", errors="ignore").read()
        profile_ok = (sawpath.lower() in saw_txt.lower()) and (target.lower() in sys_txt.lower())
    except OSError:
        pass
    check("Work profile (sawlist.ctl + systemv12.ctl)", profile_ok)

    # 6. ptdefv12.lb3 barcode length 25
    lb3_ok = False
    try:
        b = open(os.path.join(target, "Work", "DB", "ptdefv12.lb3"), "rb").read()
        idx = b.find(b"INFOBOX12")
        if idx >= 0:
            lb3_ok = b",25," in b[idx:idx + 60]
    except OSError:
        pass
    check("Barcode field (25 chars)", lb3_ok)

    # 7. Watcher Daemon Mutex
    if not args.no_daemon:
        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        k32.OpenMutexW.argtypes = [wt.DWORD, wt.BOOL, wt.LPCWSTR]
        k32.OpenMutexW.restype = wt.HANDLE
        hm = k32.OpenMutexW(0x00100000, False, "Local\\CutRiteV12_Watcher_Mutex")
        check("Watcher Daemon Mutex", bool(hm))
        if hm:
            k32.CloseHandle(hm)

    # 8. Desktop & Startup Shortcuts
    if not args.no_shortcuts:
        desk = os.path.join(os.path.expanduser("~"), "Desktop")
        startup = os.path.join(os.environ.get("APPDATA", ""), r"Microsoft\Windows\Start Menu\Programs\Startup")
        check("Desktop Cut Rite V12.lnk", os.path.exists(os.path.join(desk, "Cut Rite V12.lnk")))
        if args.workflow or os.path.exists(os.path.join(sawpath, "Раскрой_заказа_в_CutRite_V12.bat")):
            check("Desktop Раскрой заказа (Cut Rite V12).lnk", os.path.exists(os.path.join(desk, "Раскрой заказа (Cut Rite V12).lnk")))
        check("Startup CutRite12_Licence_Service.lnk", os.path.exists(os.path.join(startup, "CutRite12_Licence_Service.lnk")))

    total = ok_count + len(errs)
    print()
    if not errs:
        print("=" * 76)
        print(f"  ВСЕ ПРОВЕРКИ ПРОЙДЕНЫ УСПЕШНО ({ok_count}/{total})! СИСТЕМА ГОТОВА К РАБОТЕ.")
        print("=" * 76)
        return 0
    print("=" * 76)
    print(f"  ОБНАРУЖЕНО ОШИБОК: {len(errs)} ({errs})")
    print("=" * 76)
    return 1


if __name__ == "__main__":
    sys.exit(main())
