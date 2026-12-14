#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#include <windows.h>
#include <shellapi.h>
#include <shlobj.h>
#include <tlhelp32.h>

#include <algorithm>
#include <atomic>
#include <chrono>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <mutex>
#include <set>
#include <sstream>
#include <string>
#include <thread>
#include <unordered_map>
#include <unordered_set>
#include <vector>

#pragma comment(lib, "kernel32.lib")
#pragma comment(lib, "user32.lib")
#pragma comment(lib, "shell32.lib")
#pragma comment(lib, "advapi32.lib")

namespace fs = std::filesystem;

namespace {

constexpr wchar_t kMutexName[] = L"Local\\CutRiteV12_Watcher_Mutex";
constexpr wchar_t kStopEventName[] = L"Local\\CutRiteV12_Stop_Event";
constexpr DWORD kInjectDelayPackedMs = 250;
constexpr DWORD kRemoteTimeoutMs = 4000;
constexpr size_t kExpectedRegBlobSize = 117;
constexpr uintmax_t kMaxLogBytes = 1024 * 1024; // 1 MB log cap before .old rotation

struct UniqueHandle {
    HANDLE h = nullptr;
    UniqueHandle() = default;
    explicit UniqueHandle(HANDLE handle) : h(handle) {}
    ~UniqueHandle() { reset(); }
    UniqueHandle(const UniqueHandle&) = delete;
    UniqueHandle& operator=(const UniqueHandle&) = delete;
    UniqueHandle(UniqueHandle&& other) noexcept : h(other.h) { other.h = nullptr; }
    UniqueHandle& operator=(UniqueHandle&& other) noexcept {
        if (this != &other) {
            reset();
            h = other.h;
            other.h = nullptr;
        }
        return *this;
    }
    void reset(HANDLE nh = nullptr) {
        if (h && h != INVALID_HANDLE_VALUE) {
            CloseHandle(h);
        }
        h = nh;
    }
    explicit operator bool() const { return h != nullptr && h != INVALID_HANDLE_VALUE; }
};

std::mutex g_logMutex;
fs::path g_v12Dir;
std::wstring g_v12DirLower;
fs::path g_logPath;
auto g_startTime = std::chrono::steady_clock::now();

std::wstring ToLower(std::wstring s) {
    for (wchar_t& ch : s) {
        if (ch >= L'A' && ch <= L'Z') {
            ch = static_cast<wchar_t>(ch - L'A' + L'a');
        }
    }
    return s;
}

std::wstring TrimTrailingSlash(std::wstring s) {
    while (s.size() > 3 && (s.back() == L'\\' || s.back() == L'/')) {
        s.pop_back();
    }
    return s;
}

std::string WideToUtf8(const std::wstring& w) {
    if (w.empty()) return {};
    int needed = WideCharToMultiByte(CP_UTF8, 0, w.c_str(), static_cast<int>(w.size()), nullptr, 0, nullptr, nullptr);
    if (needed <= 0) return {};
    std::string out(static_cast<size_t>(needed), '\0');
    WideCharToMultiByte(CP_UTF8, 0, w.c_str(), static_cast<int>(w.size()), out.data(), needed, nullptr, nullptr);
    return out;
}

std::wstring GetKnownDir(int csidl) {
    wchar_t buf[MAX_PATH] = {};
    if (SUCCEEDED(SHGetFolderPathW(nullptr, csidl, nullptr, 0, buf))) {
        return buf;
    }
    return {};
}

bool TryAppendRotatedLog(const fs::path& p, const std::string& line) {
    std::error_code ec;
    if (!p.parent_path().empty()) {
        fs::create_directories(p.parent_path(), ec);
    }
    uintmax_t sz = fs::file_size(p, ec);
    if (!ec && sz >= kMaxLogBytes) {
        fs::path oldPath = p;
        oldPath += L".old";
        MoveFileExW(p.c_str(), oldPath.c_str(), MOVEFILE_REPLACE_EXISTING);
    }
    std::ofstream f(p, std::ios::binary | std::ios::app);
    if (!f.is_open()) return false;
    f.write(line.data(), static_cast<std::streamsize>(line.size()));
    return f.good();
}

void LogLine(const std::wstring& msg) {
    std::lock_guard<std::mutex> lock(g_logMutex);
    auto elapsed = std::chrono::duration<double>(std::chrono::steady_clock::now() - g_startTime).count();
    SYSTEMTIME st{};
    GetLocalTime(&st);

    char prefix[96];
    std::snprintf(prefix, sizeof(prefix), "%04u-%02u-%02u %02u:%02u:%02u [%8.2f] ",
                  st.wYear, st.wMonth, st.wDay, st.wHour, st.wMinute, st.wSecond, elapsed);

    std::string line = std::string(prefix) + WideToUtf8(msg) + "\n";
    if (!g_logPath.empty() && TryAppendRotatedLog(g_logPath, line)) {
        return;
    }
    std::wstring localApp = GetKnownDir(CSIDL_LOCAL_APPDATA);
    if (!localApp.empty()) {
        fs::path fb = fs::path(localApp) / L"CutRite12" / L"v12go.log";
        if (TryAppendRotatedLog(fb, line)) {
            g_logPath = fb;
        }
    }
}

fs::path ResolveSupportFile(const std::wstring& name) {
    fs::path p1 = g_v12Dir / L"v12_lic" / name;
    if (fs::exists(p1)) return p1;
    fs::path p2 = g_v12Dir / name;
    if (fs::exists(p2)) return p2;
    return p1;
}

std::wstring ComputeV12DirTag(const fs::path& dir) {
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

bool WriteIniV12Ctl(const fs::path& dst) {
    std::error_code ec;
    fs::create_directories(dst.parent_path(), ec);
    SetFileAttributesW(dst.c_str(), FILE_ATTRIBUTE_NORMAL);

    // Convert path to ANSI for WritePrivateProfileStringA (CP1251 values must be written as raw CP1251 bytes)
    std::wstring wp = dst.wstring();
    int len = WideCharToMultiByte(CP_ACP, 0, wp.c_str(), static_cast<int>(wp.size()), nullptr, 0, nullptr, nullptr);
    if (len <= 0) return false;
    std::string ap(static_cast<size_t>(len), '\0');
    WideCharToMultiByte(CP_ACP, 0, wp.c_str(), static_cast<int>(wp.size()), ap.data(), len, nullptr, nullptr);

    // Preserve existing [Main]/[MENU] sections; enforce CP1251 Russian, Cloud LicMode=2,
    // and current local date in LastCloudRefresh to prevent the offline cloud refresh prompt [33462].
    const char* kRussianCp1251 = "\xD0\xF3\xF1\xF1\xEA\xE8\xE9";
    SYSTEMTIME st{};
    GetLocalTime(&st);
    char refreshDate[32];
    std::snprintf(refreshDate, sizeof(refreshDate), "%04u,%02u,%02u,1", st.wYear, st.wMonth, st.wDay);

    bool ok = WritePrivateProfileStringA("LANGUAGE", "DEFAULT_LANGUAGE", kRussianCp1251, ap.c_str()) != 0;
    ok &= WritePrivateProfileStringA("LANGUAGE", "DEFAULT_HELPLANGUAGE", "English (EU)", ap.c_str()) != 0;
    ok &= WritePrivateProfileStringA("Cloud", "LicMode", "2", ap.c_str()) != 0;
    ok &= WritePrivateProfileStringA("Cloud", "LastCloudRefresh", refreshDate, ap.c_str()) != 0;
    WritePrivateProfileStringA(nullptr, nullptr, nullptr, ap.c_str()); // flush INI cache
    return ok;
}

bool CopyFileForce(const fs::path& src, const fs::path& dst) {
    std::error_code ec;
    fs::create_directories(dst.parent_path(), ec);
    SetFileAttributesW(dst.c_str(), FILE_ATTRIBUTE_NORMAL);
    return fs::copy_file(src, dst, fs::copy_options::overwrite_existing, ec) && !ec;
}

void ApplyLicenceConfig() {
    std::wstring progDataStr = GetKnownDir(CSIDL_COMMON_APPDATA);
    if (progDataStr.empty()) progDataStr = L"C:\\ProgramData";
    fs::path progData(progDataStr);
    fs::path vh = progData / L"v12hist";

    std::wstring appDataStr = GetKnownDir(CSIDL_APPDATA);
    fs::path appVh = appDataStr.empty() ? fs::path{} : (fs::path(appDataStr) / L"v12hist");

    std::wstring dirTag = ComputeV12DirTag(g_v12Dir);

    // 1. Copy forged licence file (lic_v21.dll -> UpdateInfo.*)
    fs::path licSrc = ResolveSupportFile(L"lic_v21.dll");
    if (fs::exists(licSrc)) {
        for (const wchar_t* fn : { L"UpdateInfo.dll", L"UpdateInfo.old", L"UpdateInfo.txt", L"UpdateInfo.bak" }) {
            CopyFileForce(licSrc, vh / fn);
        }
    } else {
        LogLine(L"warn: lic_v21.dll not found at " + licSrc.wstring());
    }

    // 2. Remove stale HASP store file if present
    fs::path store = progData / L"d0Oxn7f2nypLVtK" / L"License.dat";
    if (fs::exists(store)) {
        SetFileAttributesW(store.c_str(), FILE_ATTRIBUTE_NORMAL);
        std::error_code ec;
        fs::remove(store, ec);
    }

    // 3. Apply 117-byte registry licence blob to HKCU (always) and HKLM WOW6432Node (if permitted)
    fs::path regBlobPath = ResolveSupportFile(L"reg_248A.bin");
    if (fs::exists(regBlobPath)) {
        std::ifstream f(regBlobPath, std::ios::binary);
        std::vector<uint8_t> blob((std::istreambuf_iterator<char>(f)), std::istreambuf_iterator<char>());
        if (blob.size() == kExpectedRegBlobSize) {
            DWORD cloudMode = 0;
            HKEY hKey = nullptr;
            if (RegCreateKeyExW(HKEY_CURRENT_USER, L"Software\\Cut Rite", 0, nullptr, 0,
                                KEY_SET_VALUE, nullptr, &hKey, nullptr) == ERROR_SUCCESS) {
                RegSetValueExW(hKey, L"{248A138B-C1AF-4F2B-876C-2DE3AFB45958}", 0,
                               REG_BINARY, blob.data(), static_cast<DWORD>(blob.size()));
                RegSetValueExW(hKey, L"CloudMode", 0, REG_DWORD,
                               reinterpret_cast<const BYTE*>(&cloudMode), sizeof(cloudMode));
                RegCloseKey(hKey);
            }
            if (RegCreateKeyExW(HKEY_LOCAL_MACHINE, L"SOFTWARE\\Cut Rite", 0, nullptr, 0,
                                KEY_SET_VALUE | KEY_WOW64_32KEY, nullptr, &hKey, nullptr) == ERROR_SUCCESS) {
                RegSetValueExW(hKey, L"{248A138B-C1AF-4F2B-876C-2DE3AFB45958}", 0,
                               REG_BINARY, blob.data(), static_cast<DWORD>(blob.size()));
                RegSetValueExW(hKey, L"CloudMode", 0, REG_DWORD,
                               reinterpret_cast<const BYTE*>(&cloudMode), sizeof(cloudMode));
                RegCloseKey(hKey);
            }
        } else {
            LogLine(L"warn: reg_248A.bin unexpected size=" + std::to_wstring(blob.size()));
        }
    } else {
        LogLine(L"warn: reg_248A.bin not found at " + regBlobPath.wstring());
    }

    // 4. Update v12.ctl with exact CP1251 bytes for "Русский" (\xD0\xF3\xF1\xF1\xEA\xE8\xE9) while preserving [Main]/[MENU]
    WriteIniV12Ctl(vh / L"v12.ctl");
    WriteIniV12Ctl(vh / dirTag / L"v12.ctl");
    if (!appVh.empty()) {
        WriteIniV12Ctl(appVh / L"v12.ctl");
        WriteIniV12Ctl(appVh / dirTag / L"v12.ctl");
    }

    LogLine(L"config applied: lic_v21, reg_248A, CP1251 v12.ctl (" + dirTag + L")");
}

// --- 32-bit WOW64 remote PE inspection and DLL injection (from x64 watcher) ---

bool ReadRemote(HANDLE hProc, uint64_t addr, void* buf, size_t len) {
    SIZE_T rd = 0;
    return ReadProcessMemory(hProc, reinterpret_cast<LPCVOID>(static_cast<uintptr_t>(addr)), buf, len, &rd) && rd == len;
}

uint32_t FindRemoteModule32(DWORD pid, const std::wstring& modNameLower) {
    UniqueHandle snap(CreateToolhelp32Snapshot(TH32CS_SNAPMODULE | TH32CS_SNAPMODULE32, pid));
    if (!snap) return 0;

    MODULEENTRY32W me{};
    me.dwSize = sizeof(me);
    if (!Module32FirstW(snap.h, &me)) return 0;

    do {
        uintptr_t base = reinterpret_cast<uintptr_t>(me.modBaseAddr);
        if (base != 0 && base < 0x100000000ULL) {
            if (ToLower(me.szModule) == modNameLower) {
                return static_cast<uint32_t>(base);
            }
        }
    } while (Module32NextW(snap.h, &me));
    return 0;
}

uint32_t ResolveRemoteExport32(HANDLE hProc, uint32_t modBase, const char* targetName) {
    IMAGE_DOS_HEADER dos{};
    if (!ReadRemote(hProc, modBase, &dos, sizeof(dos))) return 0;
    if (dos.e_magic != IMAGE_DOS_SIGNATURE || dos.e_lfanew <= 0 || dos.e_lfanew > 0x100000) return 0;

    IMAGE_NT_HEADERS32 nt{};
    if (!ReadRemote(hProc, static_cast<uint64_t>(modBase) + static_cast<uint32_t>(dos.e_lfanew), &nt, sizeof(nt))) return 0;
    if (nt.Signature != IMAGE_NT_SIGNATURE || nt.OptionalHeader.Magic != IMAGE_NT_OPTIONAL_HDR32_MAGIC) return 0;

    const IMAGE_DATA_DIRECTORY& expDirInfo = nt.OptionalHeader.DataDirectory[IMAGE_DIRECTORY_ENTRY_EXPORT];
    if (expDirInfo.VirtualAddress == 0 || expDirInfo.Size < sizeof(IMAGE_EXPORT_DIRECTORY)) return 0;

    IMAGE_EXPORT_DIRECTORY expDir{};
    if (!ReadRemote(hProc, static_cast<uint64_t>(modBase) + expDirInfo.VirtualAddress, &expDir, sizeof(expDir))) return 0;
    if (expDir.NumberOfNames == 0 || expDir.NumberOfNames > 65536 || expDir.NumberOfFunctions == 0 || expDir.NumberOfFunctions > 65536) {
        return 0;
    }

    std::vector<uint32_t> nameRvas(expDir.NumberOfNames);
    std::vector<uint16_t> ordinals(expDir.NumberOfNames);
    if (!ReadRemote(hProc, static_cast<uint64_t>(modBase) + expDir.AddressOfNames, nameRvas.data(), nameRvas.size() * sizeof(uint32_t))) {
        return 0;
    }
    if (!ReadRemote(hProc, static_cast<uint64_t>(modBase) + expDir.AddressOfNameOrdinals, ordinals.data(), ordinals.size() * sizeof(uint16_t))) {
        return 0;
    }

    const size_t targetLen = std::strlen(targetName);
    std::vector<char> nameBuf(targetLen + 2, '\0');

    for (uint32_t i = 0; i < expDir.NumberOfNames; ++i) {
        if (!ReadRemote(hProc, static_cast<uint64_t>(modBase) + nameRvas[i], nameBuf.data(), targetLen + 1)) {
            continue;
        }
        nameBuf[targetLen + 1] = '\0';
        if (std::memcmp(nameBuf.data(), targetName, targetLen) == 0 && nameBuf[targetLen] == '\0') {
            uint16_t ord = ordinals[i];
            if (ord >= expDir.NumberOfFunctions) return 0;
            uint32_t funcRva = 0;
            if (!ReadRemote(hProc, static_cast<uint64_t>(modBase) + expDir.AddressOfFunctions + static_cast<uint64_t>(ord) * 4,
                            &funcRva, sizeof(funcRva))) {
                return 0;
            }
            if (funcRva >= expDirInfo.VirtualAddress && funcRva < expDirInfo.VirtualAddress + expDirInfo.Size) {
                return 0; // forwarded export not expected here
            }
            return modBase + funcRva;
        }
    }
    return 0;
}

bool RemoteCall32(HANDLE hProc, uint32_t funcAddr, uint32_t param, DWORD timeoutMs, DWORD& exitCodeOut) {
    UniqueHandle rt(CreateRemoteThread(
        hProc, nullptr, 0,
        reinterpret_cast<LPTHREAD_START_ROUTINE>(static_cast<uintptr_t>(funcAddr)),
        reinterpret_cast<LPVOID>(static_cast<uintptr_t>(param)),
        0, nullptr));
    if (!rt) return false;
    DWORD waitRes = WaitForSingleObject(rt.h, timeoutMs);
    if (waitRes != WAIT_OBJECT_0) {
        return false;
    }
    DWORD ec = 0;
    if (!GetExitCodeThread(rt.h, &ec)) return false;
    exitCodeOut = ec;
    return true;
}

uint32_t InjectDll32(HANDLE hProc, DWORD pid, const std::wstring& dllPath, std::wstring& errOut) {
    uint32_t k32Base = FindRemoteModule32(pid, L"kernel32.dll");
    if (k32Base == 0) {
        errOut = L"no kernel32";
        return 0;
    }
    uint32_t llAddr = ResolveRemoteExport32(hProc, k32Base, "LoadLibraryW");
    if (llAddr == 0) {
        errOut = L"no LoadLibraryW";
        return 0;
    }

    const size_t byteLen = (dllPath.size() + 1) * sizeof(wchar_t);
    LPVOID remoteMem = VirtualAllocEx(hProc, nullptr, byteLen, MEM_COMMIT | MEM_RESERVE, PAGE_READWRITE);
    if (!remoteMem) {
        errOut = L"VirtualAllocEx err=" + std::to_wstring(GetLastError());
        return 0;
    }

    uintptr_t remoteAddrVal = reinterpret_cast<uintptr_t>(remoteMem);
    if (remoteAddrVal >= 0x100000000ULL) {
        VirtualFreeEx(hProc, remoteMem, 0, MEM_RELEASE);
        errOut = L"remote alloc above 4GB";
        return 0;
    }

    SIZE_T written = 0;
    BOOL wOk = WriteProcessMemory(hProc, remoteMem, dllPath.c_str(), byteLen, &written);
    if (!wOk || written != byteLen) {
        DWORD le = GetLastError();
        VirtualFreeEx(hProc, remoteMem, 0, MEM_RELEASE);
        errOut = L"WriteProcessMemory err=" + std::to_wstring(le);
        return 0;
    }

    DWORD exitCode = 0;
    bool callOk = RemoteCall32(hProc, llAddr, static_cast<uint32_t>(remoteAddrVal), kRemoteTimeoutMs, exitCode);
    VirtualFreeEx(hProc, remoteMem, 0, MEM_RELEASE);

    if (!callOk) {
        errOut = L"CreateRemoteThread/Wait failed err=" + std::to_wstring(GetLastError());
        return 0;
    }
    if (exitCode == 0) {
        // Double-check if already mapped
        uint32_t existing = FindRemoteModule32(pid, ToLower(fs::path(dllPath).filename().wstring()));
        if (existing) return existing;
        errOut = L"LoadLibraryW returned 0";
        return 0;
    }
    return exitCode;
}

const std::unordered_set<std::wstring>& PackedExes() {
    static const std::unordered_set<std::wstring> kPacked = {
        L"menu.exe", L"optimise.exe", L"sawlink.exe", L"mchlink.exe",
        L"nettest.exe", L"check.exe", L"checkcloud.exe", L"changecloudmode.exe",
        L"cloudseats.exe", L"reactivatecloudlicence.exe"
    };
    return kPacked;
}

void InjectWorker(DWORD pid, std::wstring exeName, std::wstring helperPath) {
    if (PackedExes().count(ToLower(exeName))) {
        Sleep(kInjectDelayPackedMs);
    }

    constexpr DWORD kAccess = PROCESS_CREATE_THREAD | PROCESS_QUERY_INFORMATION |
                              PROCESS_VM_OPERATION | PROCESS_VM_WRITE | PROCESS_VM_READ;
    UniqueHandle hProc(OpenProcess(kAccess, FALSE, pid));
    if (!hProc) {
        LogLine(L"inject " + exeName + L" " + std::to_wstring(pid) + L": OpenProcess failed err=" + std::to_wstring(GetLastError()));
        return;
    }

    BOOL isWow64 = FALSE;
    if (!IsWow64Process(hProc.h, &isWow64) || !isWow64) {
        LogLine(L"skip non-WOW64 process " + exeName + L" " + std::to_wstring(pid));
        return;
    }

    uint32_t base = 0;
    std::wstring err;
    for (int attempt = 0; attempt < 60; ++attempt) {
        err.clear();
        base = InjectDll32(hProc.h, pid, helperPath, err);
        if (base != 0 || err != L"no kernel32") break;
        Sleep(20);
    }

    if (base == 0) {
        LogLine(L"inject " + exeName + L" " + std::to_wstring(pid) + L": LoadLibrary failed (" + err + L")");
        return;
    }

    uint32_t entryVa = 0;
    for (const char* cand : { "entry", "_entry@4", "entry@4", "_entry" }) {
        entryVa = ResolveRemoteExport32(hProc.h, base, cand);
        if (entryVa != 0) break;
    }
    if (entryVa == 0) {
        LogLine(L"inject " + exeName + L" " + std::to_wstring(pid) + L": entry export not found");
        return;
    }

    DWORD rc = 0;
    if (RemoteCall32(hProc.h, entryVa, 0, kRemoteTimeoutMs, rc)) {
        LogLine(L"helperL injected into " + exeName + L" " + std::to_wstring(pid) + L" (rc=" + std::to_wstring(rc) + L")");
    } else {
        LogLine(L"helperL entry call timeout/error in " + exeName + L" " + std::to_wstring(pid));
    }
}

std::unordered_set<std::wstring> ScanV12ExeNames() {
    std::unordered_set<std::wstring> names;
    std::error_code ec;
    for (const auto& e : fs::directory_iterator(g_v12Dir, ec)) {
        if (!e.is_regular_file(ec)) continue;
        std::wstring fn = ToLower(e.path().filename().wstring());
        if (fn.size() > 4 && fn.substr(fn.size() - 4) == L".exe" && fn != L"cutrite12.exe") {
            names.insert(fn);
        }
    }
    return names;
}

std::unordered_map<DWORD, std::wstring> EnumV12Processes(
    const std::unordered_set<std::wstring>& v12ExeNames,
    std::unordered_map<DWORD, std::wstring>& dirCache) {

    std::unordered_map<DWORD, std::wstring> out;
    UniqueHandle snap(CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0));
    if (!snap) return out;

    PROCESSENTRY32W pe{};
    pe.dwSize = sizeof(pe);
    if (!Process32FirstW(snap.h, &pe)) return out;

    std::unordered_set<DWORD> livePids;
    do {
        livePids.insert(pe.th32ProcessID);
        std::wstring nameLow = ToLower(pe.szExeFile);
        if (!v12ExeNames.count(nameLow)) continue;

        auto it = dirCache.find(pe.th32ProcessID);
        std::wstring procDir;
        if (it != dirCache.end()) {
            procDir = it->second;
        } else {
            UniqueHandle hp(OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, FALSE, pe.th32ProcessID));
            if (hp) {
                wchar_t buf[1024] = {};
                DWORD sz = 1024;
                if (QueryFullProcessImageNameW(hp.h, 0, buf, &sz)) {
                    procDir = ToLower(TrimTrailingSlash(fs::path(buf).parent_path().wstring()));
                }
            }
            if (!procDir.empty()) {
                dirCache[pe.th32ProcessID] = procDir;
            }
        }

        if (procDir == g_v12DirLower) {
            out[pe.th32ProcessID] = pe.szExeFile;
        }
    } while (Process32NextW(snap.h, &pe));

    // Prune exited PIDs from cache
    for (auto it = dirCache.begin(); it != dirCache.end(); ) {
        if (!livePids.count(it->first)) it = dirCache.erase(it);
        else ++it;
    }

    return out;
}

// --- Auto-dismiss informational V12 dialogs ---

struct DialogPassCtx {
    const std::unordered_map<DWORD, std::wstring>* pids;
    std::unordered_set<HWND>* handled;
    std::vector<std::wstring> actions;
};

static BOOL CALLBACK CollectChildIds(HWND child, LPARAM lp) {
    auto* ids = reinterpret_cast<std::vector<int>*>(lp);
    ids->push_back(GetDlgCtrlID(child));
    return TRUE;
}

static BOOL CALLBACK DismissDialogCb(HWND hwnd, LPARAM lp) {
    auto* ctx = reinterpret_cast<DialogPassCtx*>(lp);
    if (ctx->handled->count(hwnd) || !IsWindowVisible(hwnd)) return TRUE;

    DWORD pid = 0;
    GetWindowThreadProcessId(hwnd, &pid);
    if (!ctx->pids->count(pid)) return TRUE;

    wchar_t cls[64] = {};
    GetClassNameW(hwnd, cls, 63);
    if (wcscmp(cls, L"#32770") != 0) return TRUE;

    wchar_t titleBuf[256] = {};
    GetWindowTextW(hwnd, titleBuf, 255);
    std::wstring t(titleBuf);

    if (t == L"Параметры системы") {
        std::vector<int> ids;
        EnumChildWindows(hwnd, CollectChildIds, reinterpret_cast<LPARAM>(&ids));
        auto has = [&](int id) { return std::find(ids.begin(), ids.end(), id) != ids.end(); };
        if (has(6) && has(7) && !has(1)) {
            ctx->handled->insert(hwnd);
            PostMessageW(hwnd, WM_COMMAND, 6, 0); // IDYES
            ctx->actions.push_back(t + L" (save changes: Yes)");
        }
        return TRUE;
    }

    if (t.find(L"Currently using internal server") != std::wstring::npos) {
        ctx->handled->insert(hwnd);
        PostMessageW(hwnd, WM_CLOSE, 0, 0);
        ctx->actions.push_back(t);
    } else if (t == L"Magi-Cut Online") {
        HWND hChk = GetDlgItem(hwnd, 1093);
        if (hChk) {
            SendMessageW(hChk, BM_SETCHECK, BST_UNCHECKED, 0);
        }
        ctx->handled->insert(hwnd);
        PostMessageW(hwnd, WM_COMMAND, 1, 0); // Close Magi-Cut Online startup splash
        ctx->actions.push_back(t + L" (startup suppressed)");
    } else if (t.rfind(L"Войти в систему для лицензированного", 0) == 0 ||
               t.rfind(L"Log in to cloud licencing", 0) == 0) {
        ctx->handled->insert(hwnd);
        PostMessageW(hwnd, WM_COMMAND, 2, 0); // OK button ID 2 on cloud notice
        ctx->actions.push_back(t);
    }
    return TRUE;
}

void DismissDialogsPass(const std::unordered_map<DWORD, std::wstring>& pids, std::unordered_set<HWND>& handled) {
    for (auto it = handled.begin(); it != handled.end(); ) {
        if (!IsWindow(*it)) it = handled.erase(it);
        else ++it;
    }
    DialogPassCtx ctx{ &pids, &handled, {} };
    EnumWindows(DismissDialogCb, reinterpret_cast<LPARAM>(&ctx));
    for (size_t i = 0; i < ctx.actions.size() && i < 3; ++i) {
        LogLine(L"dialog handled: " + ctx.actions[i]);
    }
}

int RunDaemon(bool applyConfig, bool dismissDialogs) {
    fs::path helperPath = ResolveSupportFile(L"helperL.dll");
    if (!fs::exists(helperPath)) {
        LogLine(L"fatal: helperL.dll missing at " + helperPath.wstring());
        return 1;
    }

    // Remove stale stop marker before arming
    fs::path stopPath = g_v12Dir / L"v12go.stop";
    std::error_code ec;
    fs::remove(stopPath, ec);
    UniqueHandle hStopEvent(CreateEventW(nullptr, TRUE, FALSE, kStopEventName));
    if (hStopEvent) {
        ResetEvent(hStopEvent.h);
    }

    if (applyConfig) {
        ApplyLicenceConfig();
    }

    // Create mutex AFTER config is applied so launcher knows daemon is fully armed
    UniqueHandle hMutex(CreateMutexW(nullptr, FALSE, kMutexName));
    if (!hMutex) {
        LogLine(L"fatal: CreateMutexW failed err=" + std::to_wstring(GetLastError()));
        return 1;
    }
    if (GetLastError() == ERROR_ALREADY_EXISTS) {
        LogLine(L"daemon already active in another process");
        return 0;
    }

    auto v12Exes = ScanV12ExeNames();
    std::unordered_map<DWORD, std::wstring> dirCache;
    auto known = EnumV12Processes(v12Exes, dirCache);
    if (!known.empty()) {
        std::wstring s = L"already running:";
        for (const auto& kv : known) {
            s += L" " + kv.second + L"(" + std::to_wstring(kv.first) + L")";
        }
        LogLine(s);
    }
    LogLine(L"native daemon ready (" + std::to_wstring(v12Exes.size()) + L" exe targets in " + g_v12Dir.wstring() + L")");

    std::unordered_set<HWND> handledDialogs;
    auto lastDlg = std::chrono::steady_clock::now();

    while (!fs::exists(stopPath) && (!hStopEvent || WaitForSingleObject(hStopEvent.h, 0) != WAIT_OBJECT_0)) {
        auto cur = EnumV12Processes(v12Exes, dirCache);
        for (const auto& kv : cur) {
            if (known.count(kv.first)) continue;
            known[kv.first] = kv.second;
            LogLine(L"new " + kv.second + L" " + std::to_wstring(kv.first));
            std::thread(InjectWorker, kv.first, kv.second, helperPath.wstring()).detach();
        }
        for (auto it = known.begin(); it != known.end(); ) {
            if (!cur.count(it->first)) {
                LogLine(L"exit " + it->second + L" " + std::to_wstring(it->first));
                it = known.erase(it);
            } else {
                ++it;
            }
        }
        if (dismissDialogs) {
            auto now = std::chrono::steady_clock::now();
            if (std::chrono::duration_cast<std::chrono::milliseconds>(now - lastDlg).count() > 400) {
                lastDlg = now;
                DismissDialogsPass(known, handledDialogs);
            }
        }
        Sleep(20);
    }

    LogLine(L"daemon stopped by stop file");
    return 0;
}

bool IsDaemonRunning() {
    UniqueHandle h(OpenMutexW(SYNCHRONIZE, FALSE, kMutexName));
    return static_cast<bool>(h);
}

int StopDaemon() {
    if (HANDLE hEv = OpenEventW(EVENT_MODIFY_STATE, FALSE, kStopEventName)) {
        SetEvent(hEv);
        CloseHandle(hEv);
    }
    fs::path stopPath = g_v12Dir / L"v12go.stop";
    {
        std::ofstream f(stopPath, std::ios::binary | std::ios::trunc);
        if (f.is_open()) {
            f << "stop\n";
        }
    }
    for (int i = 0; i < 125; ++i) {
        if (!IsDaemonRunning()) break;
        Sleep(20);
    }
    std::error_code ec;
    fs::remove(stopPath, ec);
    return IsDaemonRunning() ? 1 : 0;
}

bool EnsureDaemonRunning(const std::wstring& selfExe) {
    if (IsDaemonRunning()) return true;

    std::wstring cmd = L"\"" + selfExe + L"\" --daemon";
    std::vector<wchar_t> cmdVec(cmd.begin(), cmd.end());
    cmdVec.push_back(L'\0');

    STARTUPINFOW si{};
    si.cb = sizeof(si);
    si.dwFlags = STARTF_USESHOWWINDOW;
    si.wShowWindow = SW_HIDE;
    PROCESS_INFORMATION pi{};

    BOOL ok = CreateProcessW(
        nullptr, cmdVec.data(), nullptr, nullptr, FALSE,
        CREATE_NO_WINDOW | DETACHED_PROCESS, nullptr,
        g_v12Dir.c_str(), &si, &pi);
    if (!ok) return false;

    CloseHandle(pi.hThread);
    CloseHandle(pi.hProcess);

    for (int i = 0; i < 150; ++i) {
        Sleep(20);
        if (IsDaemonRunning()) return true;
    }
    return false;
}

struct FindWndCtx {
    HWND found = nullptr;
};

static BOOL CALLBACK FindCutRiteWindowCb(HWND hwnd, LPARAM lp) {
    if (!IsWindowVisible(hwnd)) return TRUE;
    wchar_t title[256] = {};
    GetWindowTextW(hwnd, title, 255);
    if (!wcsstr(title, L"Cut Rite") && !wcsstr(title, L"Катрайт") && !wcsstr(title, L"Schnitt Profit")) return TRUE;

    DWORD pid = 0;
    GetWindowThreadProcessId(hwnd, &pid);
    UniqueHandle hp(OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, FALSE, pid));
    if (!hp) return TRUE;

    wchar_t img[1024] = {};
    DWORD sz = 1024;
    if (QueryFullProcessImageNameW(hp.h, 0, img, &sz)) {
        std::wstring dirLow = ToLower(TrimTrailingSlash(fs::path(img).parent_path().wstring()));
        if (dirLow == g_v12DirLower) {
            reinterpret_cast<FindWndCtx*>(lp)->found = hwnd;
            return FALSE;
        }
    }
    return TRUE;
}

} // namespace

int WINAPI wWinMain(HINSTANCE, HINSTANCE, PWSTR pCmdLine, int) {
    wchar_t selfBuf[1024] = {};
    GetModuleFileNameW(nullptr, selfBuf, 1024);
    std::wstring selfExe(selfBuf);
    g_v12Dir = fs::path(selfExe).parent_path();
    g_v12DirLower = ToLower(TrimTrailingSlash(g_v12Dir.wstring()));
    g_logPath = g_v12Dir / L"v12go.log";

    std::wstring cmdLine = pCmdLine ? std::wstring(pCmdLine) : std::wstring{};
    std::wstring cmdLow = ToLower(cmdLine);

    if (cmdLow.find(L"--stop") != std::wstring::npos) {
        return StopDaemon();
    }

    if (cmdLow.find(L"--ensure-daemon") != std::wstring::npos) {
        return EnsureDaemonRunning(selfExe) ? 0 : 1;
    }

    if (cmdLow.find(L"--daemon") != std::wstring::npos || cmdLow.find(L"--no-launch") != std::wstring::npos) {
        // Release any inherited console/stdout/stderr pipe handles so batch/Python callers
        // using capture_output never block waiting for the background daemon to exit.
        for (DWORD stdId : { STD_INPUT_HANDLE, STD_OUTPUT_HANDLE, STD_ERROR_HANDLE }) {
            HANDLE h = GetStdHandle(stdId);
            if (h && h != INVALID_HANDLE_VALUE) {
                CloseHandle(h);
                SetStdHandle(stdId, nullptr);
            }
        }
        FreeConsole();
        bool applyCfg = cmdLow.find(L"--no-config") == std::wstring::npos;
        bool dialogs = cmdLow.find(L"--no-dialogs") == std::wstring::npos;
        return RunDaemon(applyCfg, dialogs);
    }

    // Normal launcher mode
    if (!EnsureDaemonRunning(selfExe)) {
        MessageBoxW(
            nullptr,
            L"Не удалось запустить службу лицензирования Cut Rite V12.\n"
            L"Проверьте наличие v12_lic\\helperL.dll в папке установки.",
            L"Cut Rite V12",
            MB_ICONERROR | MB_OK);
        return 1;
    }

    // Focus already open Cut Rite window if launched with no extra arguments
    if (cmdLine.empty()) {
        FindWndCtx ctx{};
        EnumWindows(FindCutRiteWindowCb, reinterpret_cast<LPARAM>(&ctx));
        if (ctx.found) {
            ShowWindow(ctx.found, SW_RESTORE);
            SetForegroundWindow(ctx.found);
            return 0;
        }
    }

    fs::path v12Exe = g_v12Dir / L"V12.exe";
    if (!fs::exists(v12Exe)) {
        std::wstring msg = L"Не найден основной исполняемый файл:\n" + v12Exe.wstring();
        MessageBoxW(nullptr, msg.c_str(), L"Cut Rite V12", MB_ICONERROR | MB_OK);
        return 1;
    }

    // Clear cloud debug env vars before spawning V12.exe
    SetEnvironmentVariableW(L"MC_HTTPVERSIONSTAGING", nullptr);
    SetEnvironmentVariableW(L"MC_HTTPLOGGING", nullptr);
    SetEnvironmentVariableW(L"MC_CLOUDEXCEPTIONLOGGING", nullptr);

    std::wstring launchCmd = L"\"" + v12Exe.wstring() + L"\"";
    if (!cmdLine.empty()) {
        launchCmd += L" " + cmdLine;
    }
    std::vector<wchar_t> launchVec(launchCmd.begin(), launchCmd.end());
    launchVec.push_back(L'\0');

    STARTUPINFOW si{};
    si.cb = sizeof(si);
    PROCESS_INFORMATION pi{};
    if (!CreateProcessW(nullptr, launchVec.data(), nullptr, nullptr, FALSE, 0, nullptr,
                        g_v12Dir.c_str(), &si, &pi)) {
        std::wstring msg = L"Не удалось запустить V12.exe (код ошибки " + std::to_wstring(GetLastError()) + L").";
        MessageBoxW(nullptr, msg.c_str(), L"Cut Rite V12", MB_ICONERROR | MB_OK);
        return 1;
    }

    CloseHandle(pi.hThread);
    CloseHandle(pi.hProcess);
    return 0;
}
