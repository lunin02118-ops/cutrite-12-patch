#pragma once

#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#ifndef NOMINMAX
#define NOMINMAX
#endif
#ifndef UNICODE
#define UNICODE
#endif
#ifndef _UNICODE
#define _UNICODE
#endif

#include <windows.h>
#include <aclapi.h>
#include <objbase.h>
#include <shellapi.h>
#include <shlobj.h>
#include <shobjidl.h>
#include <exdisp.h>
#include <shlwapi.h>

#include <algorithm>
#include <cstdint>
#include <cstdio>
#include <filesystem>
#include <fstream>
#include <functional>
#include <string>
#include <vector>

#pragma comment(lib, "advapi32.lib")
#pragma comment(lib, "oleaut32.lib")
#pragma comment(lib, "shell32.lib")
#pragma comment(lib, "ole32.lib")

namespace setup {

namespace fs = std::filesystem;

inline constexpr wchar_t kMutexName[] = L"Local\\CutRiteV12_Watcher_Mutex";
inline constexpr size_t kExpectedRegBlobSize = 117;
inline constexpr uintmax_t kMinHelperDllSize = 16384;

struct ComInitGuard {
    HRESULT hr = E_FAIL;
    ComInitGuard() { hr = CoInitializeEx(nullptr, COINIT_APARTMENTTHREADED); }
    ~ComInitGuard() {
        if (SUCCEEDED(hr)) CoUninitialize();
    }
    ComInitGuard(const ComInitGuard&) = delete;
    ComInitGuard& operator=(const ComInitGuard&) = delete;
};

struct InstallOptions {
    fs::path targetDir = L"C:\\V12";
    fs::path sourceDir;
    fs::path sawPath = L"C:\\SawTransfer\\B200";
    bool sawPathExplicit = false;
    bool doProfile = true;
    bool forceProfile = false;
    bool doLicence = true;
    bool doDiskPatch = true;
    bool doWorkflow = true;
    bool doShortcuts = true;
    bool doStartDaemon = true;
};

struct ProgressSink {
    std::function<void(const std::wstring&)> log;
    std::function<void(int, const std::wstring&)> progress;

    void Log(const std::wstring& msg) const {
        if (log) log(msg);
    }
    void Progress(int pct, const std::wstring& status = {}) const {
        if (progress) progress(pct, status);
    }
};

inline std::string WideToUtf8(const std::wstring& w) {
    if (w.empty()) return {};
    int needed = WideCharToMultiByte(CP_UTF8, 0, w.c_str(), static_cast<int>(w.size()), nullptr, 0, nullptr, nullptr);
    if (needed <= 0) return {};
    std::string out(static_cast<size_t>(needed), '\0');
    WideCharToMultiByte(CP_UTF8, 0, w.c_str(), static_cast<int>(w.size()), out.data(), needed, nullptr, nullptr);
    return out;
}

inline std::string WideToCp1251(const std::wstring& w) {
    if (w.empty()) return {};
    int needed = WideCharToMultiByte(1251, 0, w.c_str(), static_cast<int>(w.size()), nullptr, 0, nullptr, nullptr);
    if (needed <= 0) return {};
    std::string out(static_cast<size_t>(needed), '\0');
    WideCharToMultiByte(1251, 0, w.c_str(), static_cast<int>(w.size()), out.data(), needed, nullptr, nullptr);
    return out;
}

inline std::wstring ToLower(std::wstring s) {
    for (wchar_t& c : s) {
        if (c >= L'A' && c <= L'Z') c = static_cast<wchar_t>(c - L'A' + L'a');
    }
    return s;
}

inline std::wstring TrimWhitespace(std::wstring s) {
    while (!s.empty() && (s.front() == L' ' || s.front() == L'\t' || s.front() == L'\r' || s.front() == L'\n')) {
        s.erase(s.begin());
    }
    while (!s.empty() && (s.back() == L' ' || s.back() == L'\t' || s.back() == L'\r' || s.back() == L'\n')) {
        s.pop_back();
    }
    return s;
}

inline std::wstring TrimTrailingSlash(std::wstring s) {
    s = TrimWhitespace(std::move(s));
    while (s.size() > 3 && (s.back() == L'\\' || s.back() == L'/')) {
        s.pop_back();
    }
    return s;
}

inline std::wstring GetKnownDir(int csidl) {
    wchar_t path[MAX_PATH] = {};
    if (SUCCEEDED(SHGetFolderPathW(nullptr, csidl, nullptr, 0, path))) {
        return path;
    }
    return {};
}

inline std::wstring ComputeV12DirTag(const fs::path& dir) {
    std::wstring s = TrimTrailingSlash(dir.wstring());
    if (s.size() >= 2 && s[1] == L':') {
        wchar_t drv = s[0];
        if (drv >= L'a' && drv <= L'z') drv = static_cast<wchar_t>(drv - L'a' + L'A');
        std::wstring rest = (s.size() > 2) ? s.substr(2) : L"";
        for (wchar_t& c : rest) {
            if (c == L'\\' || c == L'/') c = L'_';
        }
        if (rest.empty() || rest.front() != L'_') rest.insert(rest.begin(), L'_');
        if (rest.back() != L'_') rest.push_back(L'_');
        return std::wstring(L"[") + drv + L"]" + rest;
    }
    return L"[C]_V12_";
}

inline bool ReadAllBytes(const fs::path& p, std::vector<uint8_t>& out) {
    std::ifstream f(p, std::ios::binary);
    if (!f.is_open()) return false;
    out.assign((std::istreambuf_iterator<char>(f)), std::istreambuf_iterator<char>());
    return true;
}

inline bool FilesIdentical(const fs::path& a, const fs::path& b) {
    std::error_code ec;
    if (!fs::exists(a, ec) || !fs::exists(b, ec)) return false;
    if (fs::file_size(a, ec) != fs::file_size(b, ec) || ec) return false;
    std::vector<uint8_t> ba, bb;
    return ReadAllBytes(a, ba) && ReadAllBytes(b, bb) && ba == bb;
}

inline bool CopyFileChecked(const fs::path& src, const fs::path& dst, std::wstring& errOut) {
    std::error_code ec;
    if (!fs::exists(src, ec)) {
        errOut = L"Не найден исходный файл: " + src.wstring();
        return false;
    }
    fs::create_directories(dst.parent_path(), ec);
    if (ec) {
        errOut = L"Не удалось создать каталог " + dst.parent_path().wstring() + L" (" + std::to_wstring(ec.value()) + L")";
        return false;
    }
    if (FilesIdentical(src, dst)) {
        return true;
    }
    SetFileAttributesW(dst.c_str(), FILE_ATTRIBUTE_NORMAL);
    DWORD lastErr = 0;
    for (int attempt = 0; attempt < 5; ++attempt) {
        if (CopyFileW(src.c_str(), dst.c_str(), FALSE)) {
            return true;
        }
        lastErr = GetLastError();
        Sleep(100);
    }
    errOut = L"Не удалось скопировать в " + dst.wstring() + L" (Win32=" + std::to_wstring(lastErr) + L")";
    return false;
}

inline bool WriteBytesAtomic(const fs::path& dst, const void* data, size_t size, std::wstring& errOut) {
    std::error_code ec;
    fs::create_directories(dst.parent_path(), ec);
    SetFileAttributesW(dst.c_str(), FILE_ATTRIBUTE_NORMAL);

    fs::path tmp = dst;
    tmp += L".tmp_setup";
    {
        std::ofstream f(tmp, std::ios::binary | std::ios::trunc);
        if (!f.is_open()) {
            errOut = L"Не удалось открыть временный файл: " + tmp.wstring();
            return false;
        }
        f.write(static_cast<const char*>(data), static_cast<std::streamsize>(size));
        if (!f.good()) {
            errOut = L"Ошибка записи временного файла: " + tmp.wstring();
            return false;
        }
    }

    for (int attempt = 0; attempt < 15; ++attempt) {
        if (MoveFileExW(tmp.c_str(), dst.c_str(), MOVEFILE_REPLACE_EXISTING | MOVEFILE_WRITE_THROUGH)) {
            return true;
        }
        Sleep(150);
    }
    DWORD le = GetLastError();
    fs::remove(tmp, ec);
    errOut = L"Не удалось заменить файл " + dst.wstring() + L" (код Win32=" + std::to_wstring(le) + L")";
    return false;
}

inline bool CopyDirChecked(const fs::path& src, const fs::path& dst, std::wstring& errOut, bool skipDevClutter = false) {
    std::error_code ec;
    if (!fs::exists(src, ec) || !fs::is_directory(src, ec)) {
        errOut = L"Каталог-источник не найден: " + src.wstring();
        return false;
    }
    fs::create_directories(dst, ec);
    if (ec) {
        errOut = L"Не удалось создать каталог: " + dst.wstring();
        return false;
    }

    for (const auto& entry : fs::directory_iterator(src, ec)) {
        if (ec) {
            errOut = L"Ошибка чтения каталога: " + src.wstring();
            return false;
        }
        const fs::path p = entry.path();
        std::wstring nameLow = ToLower(p.filename().wstring());

        if (skipDevClutter) {
            if (entry.is_directory(ec)) {
                if (nameLow == L"bak_v12orig" || nameLow == L"dumps" || nameLow.find(L"_ghidra") != std::wstring::npos) {
                    continue;
                }
            } else {
                if (nameLow.ends_with(L".log") || nameLow.ends_with(L".bak") || nameLow.find(L".bak_") != std::wstring::npos ||
                    nameLow.ends_with(L".obj") || nameLow.ends_with(L".res") || nameLow.ends_with(L".cpp") ||
                    nameLow.ends_with(L".rc") || nameLow.ends_with(L".def") || nameLow.ends_with(L".tmp_setup") ||
                    nameLow.starts_with(L"helperl_") || (nameLow.starts_with(L"helper") && nameLow != L"helperl.dll")) {
                    continue;
                }
            }
        }

        fs::path target = dst / p.filename();
        if (entry.is_directory(ec)) {
            if (!CopyDirChecked(p, target, errOut, skipDevClutter)) return false;
        } else if (entry.is_regular_file(ec)) {
            if (!CopyFileChecked(p, target, errOut)) return false;
        }
    }
    return true;
}

inline bool CreateShortcut(const fs::path& shortcutPath, const fs::path& targetPath,
                           const std::wstring& args, const fs::path& workDir,
                           const fs::path& iconPath, int iconIndex, const std::wstring& desc) {
    ComInitGuard com;
    if (FAILED(com.hr) && com.hr != RPC_E_CHANGED_MODE) return false;

    IShellLinkW* psl = nullptr;
    HRESULT hr = CoCreateInstance(CLSID_ShellLink, nullptr, CLSCTX_INPROC_SERVER, IID_IShellLinkW, reinterpret_cast<LPVOID*>(&psl));
    if (FAILED(hr) || !psl) return false;

    psl->SetPath(targetPath.c_str());
    if (!args.empty()) psl->SetArguments(args.c_str());
    if (!workDir.empty()) psl->SetWorkingDirectory(workDir.c_str());
    if (!iconPath.empty()) psl->SetIconLocation(iconPath.c_str(), iconIndex);
    if (!desc.empty()) psl->SetDescription(desc.c_str());

    IPersistFile* ppf = nullptr;
    hr = psl->QueryInterface(IID_IPersistFile, reinterpret_cast<LPVOID*>(&ppf));
    if (SUCCEEDED(hr) && ppf) {
        hr = ppf->Save(shortcutPath.c_str(), TRUE);
        ppf->Release();
    }
    psl->Release();
    return SUCCEEDED(hr);
}

inline bool ReplaceBytesInString(std::string& text, const std::string& from, const std::string& to) {
    if (from.empty() || from == to) return false;
    bool changed = false;
    size_t pos = 0;
    while ((pos = text.find(from, pos)) != std::string::npos) {
        text.replace(pos, from.size(), to);
        pos += to.size();
        changed = true;
    }
    return changed;
}

inline bool UpdateV12CtlIni(const fs::path& ctlPath, std::wstring& errOut) {
    std::error_code ec;
    fs::create_directories(ctlPath.parent_path(), ec);
    SetFileAttributesW(ctlPath.c_str(), FILE_ATTRIBUTE_NORMAL);

    std::string ap = WideToCp1251(ctlPath.wstring());
    if (ap.empty()) {
        errOut = L"Не удалось преобразовать путь для v12.ctl: " + ctlPath.wstring();
        return false;
    }

    const char* kRussianCp1251 = "\xD0\xF3\xF1\xF1\xEA\xE8\xE9";
    SYSTEMTIME st{};
    GetLocalTime(&st);
    char refreshDate[32];
    std::snprintf(refreshDate, sizeof(refreshDate), "%04u,%02u,%02u,1", st.wYear, st.wMonth, st.wDay);

    bool ok = WritePrivateProfileStringA("LANGUAGE", "DEFAULT_LANGUAGE", kRussianCp1251, ap.c_str()) != 0;
    ok &= WritePrivateProfileStringA("LANGUAGE", "DEFAULT_HELPLANGUAGE", "English (EU)", ap.c_str()) != 0;
    ok &= WritePrivateProfileStringA("Cloud", "LicMode", "2", ap.c_str()) != 0;
    ok &= WritePrivateProfileStringA("Cloud", "LastCloudRefresh", refreshDate, ap.c_str()) != 0;
    WritePrivateProfileStringA(nullptr, nullptr, nullptr, ap.c_str());
    if (!ok) {
        errOut = L"Не удалось обновить параметры v12.ctl: " + ctlPath.wstring();
    }
    return ok;
}

inline bool FixRootSystemLang(const fs::path& rootSysCtl, std::wstring& errOut) {
    std::error_code ec;
    if (!fs::exists(rootSysCtl, ec)) return true;
    std::vector<uint8_t> raw;
    if (!ReadAllBytes(rootSysCtl, raw)) return true;
    std::string txt(raw.begin(), raw.end());
    size_t pos = txt.find("SYSLANGNAME,");
    if (pos == std::string::npos) return true;
    size_t eol = txt.find('\n', pos);
    size_t lineEnd = (eol == std::string::npos) ? txt.size() : eol;
    bool hasCr = (lineEnd > pos && txt[lineEnd - 1] == '\r');
    size_t valEnd = hasCr ? (lineEnd - 1) : lineEnd;
    std::string desired = "SYSLANGNAME,\xD0\xF3\xF1\xF1\xEA\xE8\xE9";
    if (txt.compare(pos, valEnd - pos, desired) == 0) return true;
    txt.replace(pos, valEnd - pos, desired);
    return WriteBytesAtomic(rootSysCtl, txt.data(), txt.size(), errOut);
}

// Seeds v12hist\<dirTag>\history.ctl with RECENT,14,<workDir>,<workDir>\ when no RECENT,14,
// entry exists yet, so even the very first GUI launch opens straight into the Sawteq B-200 profile.
inline bool SeedHistoryProfileCtl(const fs::path& histCtlPath, const fs::path& workDir, bool& seededOut, std::wstring& errOut) {
    seededOut = false;
    std::string workCp = WideToCp1251(TrimTrailingSlash(workDir.wstring()));
    if (workCp.empty()) {
        errOut = L"Не удалось преобразовать путь профиля для history.ctl: " + workDir.wstring();
        return false;
    }
    const std::string entry = "RECENT,14," + workCp + "," + workCp + "\\\r\n";

    std::error_code ec;
    if (!fs::exists(histCtlPath, ec)) {
        std::string fresh = "VER,V12.02.4.0,1.00\r\n" + entry;
        if (!WriteBytesAtomic(histCtlPath, fresh.data(), fresh.size(), errOut)) {
            return false;
        }
        seededOut = true;
        return true;
    }

    std::vector<uint8_t> raw;
    if (!ReadAllBytes(histCtlPath, raw)) {
        errOut = L"Не удалось прочитать history.ctl: " + histCtlPath.wstring();
        return false;
    }
    std::string txt(raw.begin(), raw.end());
    if (txt.find("RECENT,14,") != std::string::npos) {
        return true;
    }
    if (!txt.empty() && txt.back() != '\n') {
        txt += "\r\n";
    }
    if (txt.empty()) {
        txt = "VER,V12.02.4.0,1.00\r\n";
    }
    txt += entry;
    if (!WriteBytesAtomic(histCtlPath, txt.data(), txt.size(), errOut)) {
        return false;
    }
    seededOut = true;
    return true;
}

inline std::wstring MakeTimestampTag() {
    SYSTEMTIME st{};
    GetLocalTime(&st);
    wchar_t buf[32];
    std::swprintf(buf, 32, L"%04u%02u%02u_%02u%02u%02u",
                  st.wYear, st.wMonth, st.wDay, st.wHour, st.wMinute, st.wSecond);
    return buf;
}

inline bool LaunchUnelevated(const fs::path& exePath, const std::wstring& args, const fs::path& workDir,
                             bool hidden, DWORD& errOut) {
    errOut = 0;
    ComInitGuard com;

    auto tryShellDispatch = [&]() -> bool {
        if (FAILED(com.hr) && com.hr != RPC_E_CHANGED_MODE) return false;
        IShellWindows* psw = nullptr;
        if (FAILED(CoCreateInstance(CLSID_ShellWindows, nullptr, CLSCTX_LOCAL_SERVER, IID_PPV_ARGS(&psw))) || !psw) {
            return false;
        }
        bool launched = false;
        VARIANT vEmpty{};
        VariantInit(&vEmpty);
        long hwnd = 0;
        IDispatch* pDisp = nullptr;
        if (SUCCEEDED(psw->FindWindowSW(&vEmpty, &vEmpty, SWC_DESKTOP, &hwnd, SWFO_NEEDDISPATCH, &pDisp)) && pDisp) {
            IServiceProvider* psp = nullptr;
            if (SUCCEEDED(pDisp->QueryInterface(IID_PPV_ARGS(&psp))) && psp) {
                IShellBrowser* psb = nullptr;
                if (SUCCEEDED(psp->QueryService(SID_STopLevelBrowser, IID_PPV_ARGS(&psb))) && psb) {
                    IShellView* psv = nullptr;
                    if (SUCCEEDED(psb->QueryActiveShellView(&psv)) && psv) {
                        IDispatch* pBgDisp = nullptr;
                        if (SUCCEEDED(psv->GetItemObject(SVGIO_BACKGROUND, IID_PPV_ARGS(&pBgDisp))) && pBgDisp) {
                            IShellFolderViewDual* psfv = nullptr;
                            if (SUCCEEDED(pBgDisp->QueryInterface(IID_PPV_ARGS(&psfv))) && psfv) {
                                IDispatch* pAppDisp = nullptr;
                                if (SUCCEEDED(psfv->get_Application(&pAppDisp)) && pAppDisp) {
                                    IShellDispatch2* psd = nullptr;
                                    if (SUCCEEDED(pAppDisp->QueryInterface(IID_PPV_ARGS(&psd))) && psd) {
                                        BSTR bFile = SysAllocString(exePath.c_str());
                                        VARIANT vArgs{}, vDir{}, vOp{}, vShow{};
                                        VariantInit(&vArgs); VariantInit(&vDir); VariantInit(&vOp); VariantInit(&vShow);
                                        vArgs.vt = VT_BSTR; vArgs.bstrVal = SysAllocString(args.c_str());
                                        vDir.vt = VT_BSTR;  vDir.bstrVal  = SysAllocString(workDir.c_str());
                                        vOp.vt = VT_BSTR;   vOp.bstrVal   = SysAllocString(L"open");
                                        vShow.vt = VT_I4;   vShow.lVal    = hidden ? SW_HIDE : SW_SHOWNORMAL;
                                        HRESULT hrExec = psd->ShellExecute(bFile, vArgs, vDir, vOp, vShow);
                                        launched = SUCCEEDED(hrExec);
                                        SysFreeString(bFile);
                                        VariantClear(&vArgs);
                                        VariantClear(&vDir);
                                        VariantClear(&vOp);
                                        psd->Release();
                                    }
                                    pAppDisp->Release();
                                }
                                psfv->Release();
                            }
                            pBgDisp->Release();
                        }
                        psv->Release();
                    }
                    psb->Release();
                }
                psp->Release();
            }
            pDisp->Release();
        }
        psw->Release();
        return launched;
    };

    if (tryShellDispatch()) {
        return true;
    }

    SHELLEXECUTEINFOW sei{};
    sei.cbSize = sizeof(sei);
    sei.lpVerb = L"open";
    sei.lpFile = exePath.c_str();
    sei.lpParameters = args.empty() ? nullptr : args.c_str();
    sei.lpDirectory = workDir.empty() ? nullptr : workDir.c_str();
    sei.nShow = hidden ? SW_HIDE : SW_SHOWNORMAL;
    if (ShellExecuteExW(&sei)) {
        return true;
    }
    errOut = GetLastError();
    return false;
}

inline bool HasBaseCutRiteFiles(const fs::path& dir) {
    if (dir.empty()) return false;
    std::error_code ec;
    return fs::exists(dir / L"V12.exe", ec) && fs::exists(dir / L"MENU.EXE", ec);
}

inline fs::path DetectCleanV12TargetDir() {
    if (HasBaseCutRiteFiles(L"C:\\V12")) {
        return L"C:\\V12";
    }

    auto readRegStr = [](HKEY k, const wchar_t* valName) -> std::wstring {
        DWORD type = 0, cb = 0;
        if (RegQueryValueExW(k, valName, nullptr, &type, nullptr, &cb) != ERROR_SUCCESS ||
            (type != REG_SZ && type != REG_EXPAND_SZ) || cb < sizeof(wchar_t)) {
            return {};
        }
        std::wstring out(cb / sizeof(wchar_t), L'\0');
        if (RegQueryValueExW(k, valName, nullptr, &type, reinterpret_cast<LPBYTE>(out.data()), &cb) != ERROR_SUCCESS) {
            return {};
        }
        while (!out.empty() && out.back() == L'\0') out.pop_back();
        return out;
    };

    const struct { HKEY hive; REGSAM sam; } roots[] = {
        { HKEY_LOCAL_MACHINE, KEY_READ | KEY_WOW64_32KEY },
        { HKEY_LOCAL_MACHINE, KEY_READ | KEY_WOW64_64KEY },
        { HKEY_CURRENT_USER,  KEY_READ }
    };
    const wchar_t* kUninst = L"SOFTWARE\\Microsoft\\Windows\\CurrentVersion\\Uninstall";
    for (const auto& r : roots) {
        HKEY hUninst = nullptr;
        if (RegOpenKeyExW(r.hive, kUninst, 0, r.sam, &hUninst) != ERROR_SUCCESS) continue;
        for (DWORD idx = 0; ; ++idx) {
            wchar_t subName[256] = {};
            DWORD subLen = 256;
            if (RegEnumKeyExW(hUninst, idx, subName, &subLen, nullptr, nullptr, nullptr, nullptr) != ERROR_SUCCESS) break;
            HKEY hItem = nullptr;
            if (RegOpenKeyExW(hUninst, subName, 0, r.sam, &hItem) != ERROR_SUCCESS) continue;
            std::wstring disp = ToLower(readRegStr(hItem, L"DisplayName"));
            std::wstring guid = ToLower(readRegStr(hItem, L"ProductGuid"));
            std::wstring loc = TrimTrailingSlash(readRegStr(hItem, L"InstallLocation"));
            RegCloseKey(hItem);
            if ((disp.find(L"cut rite modular v12") != std::wstring::npos ||
                 guid == L"{25f671b4-cd92-446c-b463-af5861fbdc3d}") &&
                !loc.empty() && HasBaseCutRiteFiles(loc)) {
                RegCloseKey(hUninst);
                return fs::path(loc);
            }
        }
        RegCloseKey(hUninst);
    }

    for (const wchar_t* cand : {
             L"C:\\CutRite12",
             L"C:\\Program Files (x86)\\Cut Rite V12",
             L"C:\\Program Files (x86)\\HOMAG\\Cut Rite V12",
             L"C:\\Program Files\\Cut Rite V12" }) {
        if (HasBaseCutRiteFiles(cand)) return fs::path(cand);
    }
    return L"C:\\V12";
}

inline bool IsUnderProgramFiles(const fs::path& dir) {
    std::wstring low = ToLower(TrimTrailingSlash(dir.wstring()));
    for (int csidl : { CSIDL_PROGRAM_FILES, CSIDL_PROGRAM_FILESX86 }) {
        std::wstring pf = ToLower(TrimTrailingSlash(GetKnownDir(csidl)));
        if (!pf.empty() && (low == pf || low.rfind(pf + L"\\", 0) == 0)) {
            return true;
        }
    }
    return false;
}

inline bool GrantUsersModifyAccess(const fs::path& dirPath, std::wstring& errOut) {
    std::error_code ec;
    if (!fs::exists(dirPath, ec)) {
        fs::create_directories(dirPath, ec);
    }

    BYTE sidBuf[SECURITY_MAX_SID_SIZE] = {};
    DWORD sidSz = sizeof(sidBuf);
    if (!CreateWellKnownSid(WinBuiltinUsersSid, nullptr, sidBuf, &sidSz)) {
        errOut = L"CreateWellKnownSid failed (Win32=" + std::to_wstring(GetLastError()) + L")";
        return false;
    }

    PACL oldDacl = nullptr;
    PSECURITY_DESCRIPTOR sd = nullptr;
    DWORD st = GetNamedSecurityInfoW(const_cast<LPWSTR>(dirPath.c_str()), SE_FILE_OBJECT,
                                     DACL_SECURITY_INFORMATION, nullptr, nullptr, &oldDacl, nullptr, &sd);
    if (st != ERROR_SUCCESS) {
        errOut = L"GetNamedSecurityInfoW failed (Win32=" + std::to_wstring(st) + L")";
        return false;
    }

    EXPLICIT_ACCESSW ea{};
    ea.grfAccessPermissions = FILE_GENERIC_READ | FILE_GENERIC_WRITE | FILE_GENERIC_EXECUTE | DELETE;
    ea.grfAccessMode = GRANT_ACCESS;
    ea.grfInheritance = SUB_CONTAINERS_AND_OBJECTS_INHERIT;
    ea.Trustee.TrusteeForm = TRUSTEE_IS_SID;
    ea.Trustee.TrusteeType = TRUSTEE_IS_WELL_KNOWN_GROUP;
    ea.Trustee.ptstrName = reinterpret_cast<LPWSTR>(sidBuf);

    PACL newDacl = nullptr;
    st = SetEntriesInAclW(1, &ea, oldDacl, &newDacl);
    if (st == ERROR_SUCCESS) {
        st = SetNamedSecurityInfoW(const_cast<LPWSTR>(dirPath.c_str()), SE_FILE_OBJECT,
                                   DACL_SECURITY_INFORMATION, nullptr, nullptr, newDacl, nullptr);
        LocalFree(newDacl);
    }
    if (sd) LocalFree(sd);

    if (st != ERROR_SUCCESS) {
        errOut = L"SetNamedSecurityInfoW failed (Win32=" + std::to_wstring(st) + L")";
        return false;
    }
    return true;
}

} // namespace setup
