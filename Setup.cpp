#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#define UNICODE
#define _UNICODE

#include "src/setup_engine.hpp"

#include <commctrl.h>
#include <shellapi.h>

#include <atomic>
#include <thread>

#pragma comment(lib, "comctl32.lib")
#pragma comment(lib, "shell32.lib")
#pragma comment(lib, "ole32.lib")
#pragma comment(lib, "advapi32.lib")
#pragma comment(lib, "user32.lib")
#pragma comment(lib, "gdi32.lib")
#pragma comment(lib, "cabinet.lib")

namespace {

using namespace setup;

constexpr int IDI_APPICON = 101;

constexpr INT_PTR IDC_TARGET_EDIT    = 1001;
constexpr INT_PTR IDC_BTN_BROWSE_DST = 1002;
constexpr INT_PTR IDC_SAW_EDIT       = 1003;
constexpr INT_PTR IDC_BTN_BROWSE_SAW = 1004;
constexpr INT_PTR IDC_SRC_EDIT       = 1005;
constexpr INT_PTR IDC_BTN_BROWSE_SRC = 1006;
constexpr INT_PTR IDC_CHK_PROFILE    = 1007;
constexpr INT_PTR IDC_CHK_FORCE_PROF = 1008;
constexpr INT_PTR IDC_CHK_LICENCE    = 1009;
constexpr INT_PTR IDC_CHK_WORKFLOW   = 1010;
constexpr INT_PTR IDC_CHK_SHORTCUTS  = 1011;
constexpr INT_PTR IDC_STATUS_LABEL   = 1012;
constexpr INT_PTR IDC_PROGRESS       = 1013;
constexpr INT_PTR IDC_LOG_EDIT       = 1014;
constexpr INT_PTR IDC_BTN_INSTALL    = 1015;
constexpr INT_PTR IDC_BTN_VERIFY     = 1016;
constexpr INT_PTR IDC_BTN_LAUNCH     = 1017;
constexpr INT_PTR IDC_BTN_CLOSE      = 1018;

constexpr UINT WM_APP_LOG      = WM_APP + 1;
constexpr UINT WM_APP_PROGRESS = WM_APP + 2;
constexpr UINT WM_APP_DONE     = WM_APP + 3;

constexpr int kClientBaseW = 660;
constexpr int kClientBaseH = 646;
constexpr int kBannerBaseH = 72;

HINSTANCE g_hInst = nullptr;
UINT g_dpi = 96;
fs::path g_setupRoot;
InstallOptions g_initOpt;

HWND g_hWnd = nullptr;
HWND g_hBannerIcon = nullptr;
HWND g_hBannerTitle = nullptr;
HWND g_hBannerSub = nullptr;
HWND g_hTargetEdit = nullptr;
HWND g_hSawEdit = nullptr;
HWND g_hSrcLabel = nullptr;
HWND g_hSrcEdit = nullptr;
HWND g_hBtnBrowseDst = nullptr;
HWND g_hBtnBrowseSaw = nullptr;
HWND g_hBtnBrowseSrc = nullptr;
HWND g_hChkProfile = nullptr;
HWND g_hChkForceProfile = nullptr;
HWND g_hChkLicence = nullptr;
HWND g_hChkWorkflow = nullptr;
HWND g_hChkShortcuts = nullptr;
HWND g_hStatusLabel = nullptr;
HWND g_hProgress = nullptr;
HWND g_hLogEdit = nullptr;
HWND g_hBtnInstall = nullptr;
HWND g_hBtnVerify = nullptr;
HWND g_hBtnLaunch = nullptr;
HWND g_hBtnClose = nullptr;

HFONT g_hFontTitle = nullptr;
HFONT g_hFontBody = nullptr;
HFONT g_hFontSemibold = nullptr;
HFONT g_hFontMono = nullptr;
HBRUSH g_hBrushWhite = nullptr;
HPEN g_hPenDivider = nullptr;
HICON g_hBannerIconImg = nullptr;

std::atomic<bool> g_busy{ false };
HANDLE g_stdout = INVALID_HANDLE_VALUE;
bool g_stdoutIsConsole = false;

int S(int px) {
    return MulDiv(px, static_cast<int>(g_dpi), 96);
}

UINT QuerySystemDpi() {
    HMODULE user32 = GetModuleHandleW(L"user32.dll");
    if (user32) {
        using FnGetDpiForSystem = UINT(WINAPI*)();
        auto fn = reinterpret_cast<FnGetDpiForSystem>(GetProcAddress(user32, "GetDpiForSystem"));
        if (fn) {
            UINT d = fn();
            if (d >= 96) return d;
        }
    }
    HDC hdc = GetDC(nullptr);
    UINT d = hdc ? static_cast<UINT>(GetDeviceCaps(hdc, LOGPIXELSY)) : 96;
    if (hdc) ReleaseDC(nullptr, hdc);
    return (d >= 96) ? d : 96;
}

HFONT CreateUiFont(int ptTenths, int weight, const wchar_t* face) {
    int height = -MulDiv(ptTenths, static_cast<int>(g_dpi), 720);
    return CreateFontW(height, 0, 0, 0, weight, FALSE, FALSE, FALSE,
                       DEFAULT_CHARSET, OUT_DEFAULT_PRECIS, CLIP_DEFAULT_PRECIS,
                       CLEARTYPE_QUALITY, DEFAULT_PITCH | FF_DONTCARE, face);
}

void InitCliConsole() {
    g_stdout = GetStdHandle(STD_OUTPUT_HANDLE);
    DWORD fileType = (g_stdout && g_stdout != INVALID_HANDLE_VALUE) ? GetFileType(g_stdout) : FILE_TYPE_UNKNOWN;
    if (fileType == FILE_TYPE_UNKNOWN) {
        if (AttachConsole(ATTACH_PARENT_PROCESS)) {
            g_stdout = GetStdHandle(STD_OUTPUT_HANDLE);
        }
    }
    DWORD mode = 0;
    g_stdoutIsConsole = (g_stdout && g_stdout != INVALID_HANDLE_VALUE && GetConsoleMode(g_stdout, &mode) != 0);
}

void EmitCliLine(const std::wstring& msg) {
    if (!g_stdout || g_stdout == INVALID_HANDLE_VALUE) return;
    std::wstring line = msg + L"\r\n";
    if (g_stdoutIsConsole) {
        DWORD written = 0;
        WriteConsoleW(g_stdout, line.c_str(), static_cast<DWORD>(line.size()), &written, nullptr);
    } else {
        std::string utf8 = WideToUtf8(line);
        DWORD written = 0;
        WriteFile(g_stdout, utf8.data(), static_cast<DWORD>(utf8.size()), &written, nullptr);
    }
}

ProgressSink MakeCliSink() {
    return ProgressSink{
        [](const std::wstring& msg) { EmitCliLine(msg); },
        [](int, const std::wstring&) {}
    };
}

ProgressSink MakeGuiSink() {
    return ProgressSink{
        [](const std::wstring& msg) {
            HWND hwnd = g_hWnd;
            if (hwnd) {
                auto* copy = new std::wstring(msg);
                if (!PostMessageW(hwnd, WM_APP_LOG, 0, reinterpret_cast<LPARAM>(copy))) {
                    delete copy;
                }
            }
        },
        [](int pct, const std::wstring& status) {
            HWND hwnd = g_hWnd;
            if (hwnd) {
                std::wstring* copy = status.empty() ? nullptr : new std::wstring(status);
                if (!PostMessageW(hwnd, WM_APP_PROGRESS, static_cast<WPARAM>(pct), reinterpret_cast<LPARAM>(copy))) {
                    delete copy;
                }
            }
        }
    };
}

void AppendLogUi(const std::wstring& msg) {
    if (!g_hLogEdit) return;
    int len = GetWindowTextLengthW(g_hLogEdit);
    SendMessageW(g_hLogEdit, EM_SETSEL, static_cast<WPARAM>(len), static_cast<LPARAM>(len));
    std::wstring line = msg + L"\r\n";
    SendMessageW(g_hLogEdit, EM_REPLACESEL, 0, reinterpret_cast<LPARAM>(line.c_str()));
}

void UpdateUiForTargetPath() {
    if (!g_hTargetEdit || !g_hSrcEdit || !g_hBtnBrowseSrc) return;
    wchar_t buf[1024] = {};
    GetWindowTextW(g_hTargetEdit, buf, 1024);
    fs::path targetDir(TrimTrailingSlash(buf));
    bool hasBase = HasBaseCutRiteFiles(targetDir);
    bool busy = g_busy.load();

    EnableWindow(g_hSrcEdit, (!busy && !hasBase) ? TRUE : FALSE);
    EnableWindow(g_hBtnBrowseSrc, (!busy && !hasBase) ? TRUE : FALSE);
    if (g_hSrcLabel) {
        SetWindowTextW(g_hSrcLabel,
                       hasBase
                           ? L"Базовая сборка V12 найдена в целевой папке (дополнительный путь не требуется):"
                           : L"Базовая полная сборка V12 (в целевой папке пока нет V12.exe):");
    }

    if (g_hChkProfile && g_hChkForceProfile) {
        bool profOn = (SendMessageW(g_hChkProfile, BM_GETCHECK, 0, 0) == BST_CHECKED);
        std::error_code ec;
        fs::path workDir = targetDir / L"Work";
        bool hasB200 = hasBase && (fs::exists(workDir / L"systemv12.ctl", ec) || fs::exists(workDir / L"$id12.ctl", ec)) &&
                       IsSawteqB200Profile(workDir);
        if (!hasB200) {
            SendMessageW(g_hChkForceProfile, BM_SETCHECK, BST_UNCHECKED, 0);
        }
        EnableWindow(g_hChkForceProfile, (!busy && profOn && hasB200) ? TRUE : FALSE);
    }
}

void SetControlsEnabled(bool enabled) {
    BOOL en = enabled ? TRUE : FALSE;
    HWND ctrls[] = {
        g_hTargetEdit, g_hSawEdit, g_hSrcEdit,
        g_hBtnBrowseDst, g_hBtnBrowseSaw, g_hBtnBrowseSrc,
        g_hChkProfile, g_hChkForceProfile, g_hChkLicence, g_hChkWorkflow, g_hChkShortcuts,
        g_hBtnInstall, g_hBtnVerify, g_hBtnLaunch, g_hBtnClose
    };
    for (HWND h : ctrls) {
        if (h) EnableWindow(h, en);
    }
    if (enabled) {
        UpdateUiForTargetPath();
    }
}

bool BrowseFolder(HWND owner, std::wstring& pathInOut, const wchar_t* title) {
    ComInitGuard com;
    IFileOpenDialog* pfd = nullptr;
    if (FAILED(CoCreateInstance(CLSID_FileOpenDialog, nullptr, CLSCTX_INPROC_SERVER, IID_PPV_ARGS(&pfd))) || !pfd) {
        return false;
    }
    DWORD opts = 0;
    pfd->GetOptions(&opts);
    pfd->SetOptions(opts | FOS_PICKFOLDERS | FOS_FORCEFILESYSTEM);
    pfd->SetTitle(title);

    bool ok = false;
    if (SUCCEEDED(pfd->Show(owner))) {
        IShellItem* psi = nullptr;
        if (SUCCEEDED(pfd->GetResult(&psi)) && psi) {
            PWSTR pszPath = nullptr;
            if (SUCCEEDED(psi->GetDisplayName(SIGDN_FILESYSPATH, &pszPath)) && pszPath) {
                pathInOut = pszPath;
                CoTaskMemFree(pszPath);
                ok = true;
            }
            psi->Release();
        }
    }
    pfd->Release();
    return ok;
}

InstallOptions ReadUiOptions() {
    InstallOptions opt = g_initOpt;
    wchar_t buf[1024] = {};

    GetWindowTextW(g_hTargetEdit, buf, 1024);
    std::wstring dst = TrimTrailingSlash(buf);
    if (!dst.empty()) opt.targetDir = dst;

    buf[0] = L'\0';
    GetWindowTextW(g_hSawEdit, buf, 1024);
    std::wstring saw = TrimTrailingSlash(buf);
    if (!saw.empty()) {
        if (ToLower(saw) != ToLower(g_initOpt.sawPath.wstring())) {
            opt.sawPathExplicit = true;
        }
        opt.sawPath = saw;
    }

    buf[0] = L'\0';
    GetWindowTextW(g_hSrcEdit, buf, 1024);
    std::wstring src = TrimTrailingSlash(buf);
    opt.sourceDir = src.empty() ? fs::path{} : fs::path(src);

    opt.doProfile    = (SendMessageW(g_hChkProfile, BM_GETCHECK, 0, 0) == BST_CHECKED);
    opt.forceProfile = (SendMessageW(g_hChkForceProfile, BM_GETCHECK, 0, 0) == BST_CHECKED);
    opt.doLicence    = (SendMessageW(g_hChkLicence, BM_GETCHECK, 0, 0) == BST_CHECKED);
    opt.doWorkflow   = (SendMessageW(g_hChkWorkflow, BM_GETCHECK, 0, 0) == BST_CHECKED);
    opt.doShortcuts  = (SendMessageW(g_hChkShortcuts, BM_GETCHECK, 0, 0) == BST_CHECKED);
    return opt;
}

LRESULT CALLBACK WndProc(HWND hwnd, UINT msg, WPARAM wParam, LPARAM lParam) {
    switch (msg) {
    case WM_CREATE: {
        g_hFontTitle    = CreateUiFont(130, FW_SEMIBOLD, L"Segoe UI");
        g_hFontBody     = CreateUiFont(90,  FW_NORMAL,   L"Segoe UI");
        g_hFontSemibold = CreateUiFont(90,  FW_SEMIBOLD, L"Segoe UI");
        g_hFontMono     = CreateUiFont(85,  FW_NORMAL,   L"Consolas");
        g_hBrushWhite   = CreateSolidBrush(RGB(255, 255, 255));
        g_hPenDivider   = CreatePen(PS_SOLID, 1, RGB(208, 215, 222));

        // Top branded header banner (painted white in WM_PAINT)
        const int icoSz = S(32);
        g_hBannerIconImg = static_cast<HICON>(LoadImageW(g_hInst, MAKEINTRESOURCEW(IDI_APPICON), IMAGE_ICON, icoSz, icoSz, LR_DEFAULTCOLOR));
        g_hBannerIcon = CreateWindowW(L"STATIC", nullptr, WS_CHILD | WS_VISIBLE | SS_ICON | SS_REALSIZECONTROL,
                                      S(18), S(20), icoSz, icoSz, hwnd, nullptr, g_hInst, nullptr);
        if (g_hBannerIconImg) {
            SendMessageW(g_hBannerIcon, STM_SETICON, reinterpret_cast<WPARAM>(g_hBannerIconImg), 0);
        }

        g_hBannerTitle = CreateWindowW(L"STATIC", L"Cut Rite Modular V12 — Sawteq B-200 Edition",
                                       WS_CHILD | WS_VISIBLE, S(62), S(14), S(586), S(26),
                                       hwnd, nullptr, g_hInst, nullptr);
        g_hBannerSub = CreateWindowW(L"STATIC", L"Нативный установщик, служба лицензирования, профиль B-200 и конвейер Базис -> HOMAG",
                                     WS_CHILD | WS_VISIBLE, S(62), S(42), S(586), S(20),
                                     hwnd, nullptr, g_hInst, nullptr);

        // Group 1: Paths
        CreateWindowW(L"BUTTON", L"Пути установки и обмена со станком", WS_CHILD | WS_VISIBLE | BS_GROUPBOX,
                      S(16), S(84), S(628), S(178), hwnd, nullptr, g_hInst, nullptr);

        CreateWindowW(L"STATIC", L"Папка установки Cut Rite V12:", WS_CHILD | WS_VISIBLE,
                      S(28), S(104), S(500), S(18), hwnd, nullptr, g_hInst, nullptr);
        g_hTargetEdit = CreateWindowExW(WS_EX_CLIENTEDGE, L"EDIT", g_initOpt.targetDir.c_str(),
                                        WS_CHILD | WS_VISIBLE | WS_TABSTOP | ES_AUTOHSCROLL,
                                        S(28), S(123), S(500), S(24),
                                        hwnd, reinterpret_cast<HMENU>(IDC_TARGET_EDIT), g_hInst, nullptr);
        g_hBtnBrowseDst = CreateWindowW(L"BUTTON", L"Обзор...", WS_CHILD | WS_VISIBLE | WS_TABSTOP | BS_PUSHBUTTON,
                                        S(536), S(122), S(94), S(26),
                                        hwnd, reinterpret_cast<HMENU>(IDC_BTN_BROWSE_DST), g_hInst, nullptr);

        CreateWindowW(L"STATIC", L"Папка выгрузки на пилу Sawteq B-200 (локально или \\\\IP_ПИЛЫ\\Share):", WS_CHILD | WS_VISIBLE,
                      S(28), S(154), S(590), S(18), hwnd, nullptr, g_hInst, nullptr);
        g_hSawEdit = CreateWindowExW(WS_EX_CLIENTEDGE, L"EDIT", g_initOpt.sawPath.c_str(),
                                     WS_CHILD | WS_VISIBLE | WS_TABSTOP | ES_AUTOHSCROLL,
                                     S(28), S(173), S(500), S(24),
                                     hwnd, reinterpret_cast<HMENU>(IDC_SAW_EDIT), g_hInst, nullptr);
        g_hBtnBrowseSaw = CreateWindowW(L"BUTTON", L"Обзор...", WS_CHILD | WS_VISIBLE | WS_TABSTOP | BS_PUSHBUTTON,
                                        S(536), S(172), S(94), S(26),
                                        hwnd, reinterpret_cast<HMENU>(IDC_BTN_BROWSE_SAW), g_hInst, nullptr);

        g_hSrcLabel = CreateWindowW(L"STATIC", L"Базовая полная сборка V12 (если в целевой папке ещё нет V12.exe):", WS_CHILD | WS_VISIBLE,
                                    S(28), S(204), S(590), S(18), hwnd, nullptr, g_hInst, nullptr);
        g_hSrcEdit = CreateWindowExW(WS_EX_CLIENTEDGE, L"EDIT", g_initOpt.sourceDir.c_str(),
                                     WS_CHILD | WS_VISIBLE | WS_TABSTOP | ES_AUTOHSCROLL,
                                     S(28), S(223), S(500), S(24),
                                     hwnd, reinterpret_cast<HMENU>(IDC_SRC_EDIT), g_hInst, nullptr);
        SendMessageW(g_hSrcEdit, EM_SETCUEBANNER, FALSE,
                     reinterpret_cast<LPARAM>(L"Не требуется, если V12.exe уже установлен в целевой папке"));
        g_hBtnBrowseSrc = CreateWindowW(L"BUTTON", L"Обзор...", WS_CHILD | WS_VISIBLE | WS_TABSTOP | BS_PUSHBUTTON,
                                        S(536), S(222), S(94), S(26),
                                        hwnd, reinterpret_cast<HMENU>(IDC_BTN_BROWSE_SRC), g_hInst, nullptr);

        // Group 2: Components
        CreateWindowW(L"BUTTON", L"Компоненты установки", WS_CHILD | WS_VISIBLE | BS_GROUPBOX,
                      S(16), S(272), S(628), S(136), hwnd, nullptr, g_hInst, nullptr);

        g_hChkProfile = CreateWindowW(L"BUTTON", L"Профиль Sawteq B-200 (при обновлении сохраняет существующие базы и параметры)",
                                      WS_CHILD | WS_VISIBLE | WS_TABSTOP | BS_AUTOCHECKBOX,
                                      S(28), S(294), S(604), S(20),
                                      hwnd, reinterpret_cast<HMENU>(IDC_CHK_PROFILE), g_hInst, nullptr);
        SendMessageW(g_hChkProfile, BM_SETCHECK, g_initOpt.doProfile ? BST_CHECKED : BST_UNCHECKED, 0);

        g_hChkForceProfile = CreateWindowW(L"BUTTON", L"Перезаписать существующий профиль Work эталоном из пакета (с бэкапом в Work\\BACKUP)",
                                           WS_CHILD | WS_VISIBLE | WS_TABSTOP | BS_AUTOCHECKBOX,
                                           S(46), S(316), S(586), S(20),
                                           hwnd, reinterpret_cast<HMENU>(IDC_CHK_FORCE_PROF), g_hInst, nullptr);
        SendMessageW(g_hChkForceProfile, BM_SETCHECK, g_initOpt.forceProfile ? BST_CHECKED : BST_UNCHECKED, 0);
        EnableWindow(g_hChkForceProfile, g_initOpt.doProfile ? TRUE : FALSE);

        g_hChkLicence = CreateWindowW(L"BUTTON", L"Нативный лаунчер CutRite12.exe, служба лицензирования, helperL и дисковые патчи",
                                      WS_CHILD | WS_VISIBLE | WS_TABSTOP | BS_AUTOCHECKBOX,
                                      S(28), S(338), S(604), S(20),
                                      hwnd, reinterpret_cast<HMENU>(IDC_CHK_LICENCE), g_hInst, nullptr);
        SendMessageW(g_hChkLicence, BM_SETCHECK, g_initOpt.doLicence ? BST_CHECKED : BST_UNCHECKED, 0);

        g_hChkWorkflow = CreateWindowW(L"BUTTON", L"Конвейер Базис-Мебельщик -> HOMAG (model_chain_v12.bat и скрипты раскроя)",
                                       WS_CHILD | WS_VISIBLE | WS_TABSTOP | BS_AUTOCHECKBOX,
                                       S(28), S(360), S(604), S(20),
                                       hwnd, reinterpret_cast<HMENU>(IDC_CHK_WORKFLOW), g_hInst, nullptr);
        SendMessageW(g_hChkWorkflow, BM_SETCHECK, g_initOpt.doWorkflow ? BST_CHECKED : BST_UNCHECKED, 0);

        g_hChkShortcuts = CreateWindowW(L"BUTTON", L"Ярлыки на Рабочем столе и автозапуск нативной службы лицензирования",
                                        WS_CHILD | WS_VISIBLE | WS_TABSTOP | BS_AUTOCHECKBOX,
                                        S(28), S(382), S(604), S(20),
                                        hwnd, reinterpret_cast<HMENU>(IDC_CHK_SHORTCUTS), g_hInst, nullptr);
        SendMessageW(g_hChkShortcuts, BM_SETCHECK, g_initOpt.doShortcuts ? BST_CHECKED : BST_UNCHECKED, 0);

        // Status & Progress
        g_hStatusLabel = CreateWindowW(L"STATIC", L"Готов к установке или диагностике",
                                       WS_CHILD | WS_VISIBLE, S(18), S(418), S(624), S(18),
                                       hwnd, reinterpret_cast<HMENU>(IDC_STATUS_LABEL), g_hInst, nullptr);

        g_hProgress = CreateWindowExW(0, PROGRESS_CLASSW, nullptr, WS_CHILD | WS_VISIBLE | PBS_SMOOTH,
                                      S(16), S(440), S(628), S(16),
                                      hwnd, reinterpret_cast<HMENU>(IDC_PROGRESS), g_hInst, nullptr);
        SendMessageW(g_hProgress, PBM_SETRANGE, 0, MAKELPARAM(0, 100));

        // Monospace Journal
        g_hLogEdit = CreateWindowExW(WS_EX_CLIENTEDGE, L"EDIT", L"",
                                     WS_CHILD | WS_VISIBLE | ES_MULTILINE | ES_AUTOVSCROLL | ES_READONLY | WS_VSCROLL,
                                     S(16), S(466), S(628), S(122),
                                     hwnd, reinterpret_cast<HMENU>(IDC_LOG_EDIT), g_hInst, nullptr);
        SendMessageW(g_hLogEdit, EM_SETLIMITTEXT, 0x7FFFFFFE, 0);

        // Bottom Action Buttons
        g_hBtnInstall = CreateWindowW(L"BUTTON", L"Установить / Обновить",
                                      WS_CHILD | WS_VISIBLE | WS_TABSTOP | BS_DEFPUSHBUTTON,
                                      S(16), S(600), S(210), S(32),
                                      hwnd, reinterpret_cast<HMENU>(IDC_BTN_INSTALL), g_hInst, nullptr);
        g_hBtnVerify  = CreateWindowW(L"BUTTON", L"Проверить",
                                      WS_CHILD | WS_VISIBLE | WS_TABSTOP | BS_PUSHBUTTON,
                                      S(236), S(600), S(124), S(32),
                                      hwnd, reinterpret_cast<HMENU>(IDC_BTN_VERIFY), g_hInst, nullptr);
        g_hBtnLaunch  = CreateWindowW(L"BUTTON", L"Запустить V12",
                                      WS_CHILD | WS_VISIBLE | WS_TABSTOP | BS_PUSHBUTTON,
                                      S(370), S(600), S(136), S(32),
                                      hwnd, reinterpret_cast<HMENU>(IDC_BTN_LAUNCH), g_hInst, nullptr);
        g_hBtnClose   = CreateWindowW(L"BUTTON", L"Закрыть",
                                      WS_CHILD | WS_VISIBLE | WS_TABSTOP | BS_PUSHBUTTON,
                                      S(534), S(600), S(110), S(32),
                                      hwnd, reinterpret_cast<HMENU>(IDC_BTN_CLOSE), g_hInst, nullptr);

        // Assign clean Segoe UI / Consolas fonts
        EnumChildWindows(hwnd, [](HWND child, LPARAM lp) -> BOOL {
            SendMessageW(child, WM_SETFONT, static_cast<WPARAM>(lp), TRUE);
            return TRUE;
        }, reinterpret_cast<LPARAM>(g_hFontBody));

        SendMessageW(g_hBannerTitle, WM_SETFONT, reinterpret_cast<WPARAM>(g_hFontTitle), TRUE);
        SendMessageW(g_hStatusLabel, WM_SETFONT, reinterpret_cast<WPARAM>(g_hFontSemibold), TRUE);
        SendMessageW(g_hBtnInstall,  WM_SETFONT, reinterpret_cast<WPARAM>(g_hFontSemibold), TRUE);
        SendMessageW(g_hLogEdit,     WM_SETFONT, reinterpret_cast<WPARAM>(g_hFontMono), TRUE);

        AppendLogUi(L"Мастер установки Cut Rite Modular V12 (Sawteq B-200 Edition) готов к работе.");
        if (HasEmbeddedPayloadResource()) {
            AppendLogUi(L"Режим: автономный установщик (весь пакет payload встроен в этот .exe).");
        }
        UpdateUiForTargetPath();
        if (HasBaseCutRiteFiles(g_initOpt.targetDir)) {
            AppendLogUi(L"Найдена установленная сборка V12: " + g_initOpt.targetDir.wstring() +
                        L" — просто нажмите «Установить / Обновить».");
        } else {
            AppendLogUi(L"Проверьте пути (папка V12 и папка выгрузки на пилу) и нажмите «Установить / Обновить» или «Проверить».");
        }
        break;
    }
    case WM_PAINT: {
        PAINTSTRUCT ps{};
        HDC hdc = BeginPaint(hwnd, &ps);
        RECT rc{};
        GetClientRect(hwnd, &rc);
        RECT bannerRc = { 0, 0, rc.right, S(kBannerBaseH) };
        FillRect(hdc, &bannerRc, g_hBrushWhite);
        HPEN oldPen = static_cast<HPEN>(SelectObject(hdc, g_hPenDivider));
        MoveToEx(hdc, 0, S(kBannerBaseH), nullptr);
        LineTo(hdc, rc.right, S(kBannerBaseH));
        SelectObject(hdc, oldPen);
        EndPaint(hwnd, &ps);
        return 0;
    }
    case WM_CTLCOLORSTATIC: {
        HDC hdc = reinterpret_cast<HDC>(wParam);
        HWND ctrl = reinterpret_cast<HWND>(lParam);
        if (ctrl == g_hBannerTitle) {
            SetTextColor(hdc, RGB(16, 52, 98));
            SetBkColor(hdc, RGB(255, 255, 255));
            return reinterpret_cast<LRESULT>(g_hBrushWhite);
        }
        if (ctrl == g_hBannerSub || ctrl == g_hBannerIcon) {
            SetTextColor(hdc, RGB(86, 95, 108));
            SetBkColor(hdc, RGB(255, 255, 255));
            return reinterpret_cast<LRESULT>(g_hBrushWhite);
        }
        if (ctrl == g_hLogEdit) {
            SetTextColor(hdc, RGB(28, 33, 40));
            SetBkColor(hdc, RGB(255, 255, 255));
            return reinterpret_cast<LRESULT>(g_hBrushWhite);
        }
        if (ctrl == g_hStatusLabel) {
            SetTextColor(hdc, RGB(22, 64, 114));
            SetBkColor(hdc, GetSysColor(COLOR_BTNFACE));
            return reinterpret_cast<LRESULT>(GetSysColorBrush(COLOR_BTNFACE));
        }
        SetTextColor(hdc, GetSysColor(COLOR_WINDOWTEXT));
        SetBkColor(hdc, GetSysColor(COLOR_BTNFACE));
        return reinterpret_cast<LRESULT>(GetSysColorBrush(COLOR_BTNFACE));
    }
    case WM_CTLCOLORBTN: {
        HDC hdc = reinterpret_cast<HDC>(wParam);
        SetBkColor(hdc, GetSysColor(COLOR_BTNFACE));
        return reinterpret_cast<LRESULT>(GetSysColorBrush(COLOR_BTNFACE));
    }
    case WM_COMMAND: {
        int id = LOWORD(wParam);
        if (id == IDC_TARGET_EDIT && HIWORD(wParam) == EN_CHANGE) {
            UpdateUiForTargetPath();
        } else if (id == IDC_BTN_BROWSE_DST) {
            std::wstring chosen;
            if (BrowseFolder(hwnd, chosen, L"Выберите папку установки Cut Rite V12")) {
                SetWindowTextW(g_hTargetEdit, chosen.c_str());
                UpdateUiForTargetPath();
            }
        } else if (id == IDC_BTN_BROWSE_SAW) {
            std::wstring chosen;
            if (BrowseFolder(hwnd, chosen, L"Выберите папку выгрузки программ на пилу Sawteq B-200")) {
                SetWindowTextW(g_hSawEdit, chosen.c_str());
            }
        } else if (id == IDC_BTN_BROWSE_SRC) {
            std::wstring chosen;
            if (BrowseFolder(hwnd, chosen, L"Выберите папку базовой полной сборки Cut Rite V12")) {
                SetWindowTextW(g_hSrcEdit, chosen.c_str());
            }
        } else if (id == IDC_CHK_PROFILE) {
            UpdateUiForTargetPath();
        } else if (id == IDC_BTN_INSTALL && !g_busy.exchange(true)) {
            InstallOptions opt = ReadUiOptions();
            SetControlsEnabled(false);
            SendMessageW(g_hProgress, PBM_SETPOS, 0, 0);
            SetWindowTextW(g_hStatusLabel, L"Выполняется установка...");
            std::thread([opt]() {
                bool ok = RunInstall(g_setupRoot, opt, MakeGuiSink());
                PostMessageW(g_hWnd, WM_APP_DONE, ok ? 1 : 0, 1);
            }).detach();
        } else if (id == IDC_BTN_VERIFY && !g_busy.exchange(true)) {
            InstallOptions opt = ReadUiOptions();
            SetControlsEnabled(false);
            SendMessageW(g_hProgress, PBM_SETPOS, 0, 0);
            SetWindowTextW(g_hStatusLabel, L"Выполняется проверка целостности...");
            std::thread([opt]() {
                bool ok = RunVerify(opt, MakeGuiSink());
                PostMessageW(g_hWnd, WM_APP_DONE, ok ? 1 : 0, 0);
            }).detach();
        } else if (id == IDC_BTN_LAUNCH) {
            InstallOptions opt = ReadUiOptions();
            fs::path exe = opt.targetDir / L"CutRite12.exe";
            if (!fs::exists(exe)) {
                MessageBoxW(hwnd, (L"Лаунчер не найден:\n" + exe.wstring()).c_str(), L"Cut Rite V12", MB_ICONERROR | MB_OK);
            } else {
                DWORD launchErr = 0;
                if (!LaunchUnelevated(exe, L"", opt.targetDir, false, launchErr)) {
                    MessageBoxW(hwnd, (L"Не удалось запустить CutRite12.exe (Win32=" + std::to_wstring(launchErr) + L")").c_str(),
                                L"Cut Rite V12", MB_ICONERROR | MB_OK);
                }
            }
        } else if (id == IDC_BTN_CLOSE) {
            PostMessageW(hwnd, WM_CLOSE, 0, 0);
        }
        break;
    }
    case WM_APP_LOG: {
        auto* text = reinterpret_cast<std::wstring*>(lParam);
        if (text) {
            AppendLogUi(*text);
            delete text;
        }
        break;
    }
    case WM_APP_PROGRESS: {
        if (g_hProgress) SendMessageW(g_hProgress, PBM_SETPOS, wParam, 0);
        auto* status = reinterpret_cast<std::wstring*>(lParam);
        if (status) {
            if (g_hStatusLabel) SetWindowTextW(g_hStatusLabel, status->c_str());
            delete status;
        }
        break;
    }
    case WM_APP_DONE: {
        g_busy.store(false);
        SetControlsEnabled(true);
        bool ok = (wParam != 0);
        bool wasInstall = (lParam != 0);
        if (wasInstall && !ok) {
            MessageBoxW(hwnd, L"Во время установки произошла ошибка. Подробности смотрите в журнале.",
                        L"Cut Rite V12 Setup", MB_ICONERROR | MB_OK);
        }
        break;
    }
    case WM_CLOSE:
        if (g_busy.load()) return 0;
        DestroyWindow(hwnd);
        break;
    case WM_DESTROY:
        g_hWnd = nullptr;
        if (g_hFontTitle)     DeleteObject(g_hFontTitle);
        if (g_hFontBody)      DeleteObject(g_hFontBody);
        if (g_hFontSemibold)  DeleteObject(g_hFontSemibold);
        if (g_hFontMono)      DeleteObject(g_hFontMono);
        if (g_hBrushWhite)    DeleteObject(g_hBrushWhite);
        if (g_hPenDivider)    DeleteObject(g_hPenDivider);
        if (g_hBannerIconImg) DestroyIcon(g_hBannerIconImg);
        PostQuitMessage(0);
        break;
    default:
        return DefWindowProcW(hwnd, msg, wParam, lParam);
    }
    return 0;
}

bool ParseCli(InstallOptions& opt, bool& runSilent, bool& runVerify) {
    runSilent = false;
    runVerify = false;
    int argc = 0;
    LPWSTR* argv = CommandLineToArgvW(GetCommandLineW(), &argc);
    if (!argv) return false;

    for (int i = 1; i < argc; ++i) {
        std::wstring a(argv[i]);
        std::wstring low = ToLower(a);
        if (low == L"/silent" || low == L"/s" || low == L"--silent") {
            runSilent = true;
        } else if (low == L"/verify" || low == L"--verify") {
            runVerify = true;
        } else if (low.rfind(L"/target=", 0) == 0) {
            opt.targetDir = TrimTrailingSlash(a.substr(8));
        } else if (low.rfind(L"/source=", 0) == 0) {
            opt.sourceDir = TrimTrailingSlash(a.substr(8));
        } else if (low.rfind(L"/sawpath=", 0) == 0) {
            opt.sawPath = TrimTrailingSlash(a.substr(9));
            opt.sawPathExplicit = true;
        } else if (low == L"/no-profile") {
            opt.doProfile = false;
        } else if (low == L"/force-profile") {
            opt.forceProfile = true;
        } else if (low == L"/no-licence") {
            opt.doLicence = false;
        } else if (low == L"/no-patch") {
            opt.doDiskPatch = false;
        } else if (low == L"/workflow") {
            opt.doWorkflow = true;
        } else if (low == L"/no-workflow") {
            opt.doWorkflow = false;
        } else if (low == L"/no-shortcuts") {
            opt.doShortcuts = false;
        } else if (low == L"/no-daemon") {
            opt.doStartDaemon = false;
        }
    }
    LocalFree(argv);
    return true;
}

} // namespace

int WINAPI wWinMain(HINSTANCE hInstance, HINSTANCE, PWSTR, int) {
    g_hInst = hInstance;

    wchar_t exePath[1024] = {};
    GetModuleFileNameW(nullptr, exePath, 1024);
    g_setupRoot = fs::path(exePath).parent_path();

    bool runSilent = false;
    bool runVerify = false;
    g_initOpt.targetDir = DetectCleanV12TargetDir();
    ParseCli(g_initOpt, runSilent, runVerify);

    if (runSilent || runVerify) {
        InitCliConsole();
        ProgressSink cliSink = MakeCliSink();
        bool ok = runSilent ? RunInstall(g_setupRoot, g_initOpt, cliSink)
                            : RunVerify(g_initOpt, cliSink);
        return ok ? 0 : 1;
    }

    g_dpi = QuerySystemDpi();

    INITCOMMONCONTROLSEX icc{ sizeof(icc), ICC_PROGRESS_CLASS | ICC_STANDARD_CLASSES };
    InitCommonControlsEx(&icc);

    WNDCLASSEXW wc{};
    wc.cbSize = sizeof(wc);
    wc.lpfnWndProc = WndProc;
    wc.hInstance = hInstance;
    wc.hIcon = LoadIconW(hInstance, MAKEINTRESOURCEW(IDI_APPICON));
    wc.hIconSm = static_cast<HICON>(LoadImageW(hInstance, MAKEINTRESOURCEW(IDI_APPICON), IMAGE_ICON,
                                               GetSystemMetrics(SM_CXSMICON), GetSystemMetrics(SM_CYSMICON), LR_DEFAULTCOLOR));
    wc.hCursor = LoadCursorW(nullptr, IDC_ARROW);
    wc.hbrBackground = reinterpret_cast<HBRUSH>(COLOR_BTNFACE + 1);
    wc.lpszClassName = L"CutRiteV12SetupWnd";
    RegisterClassExW(&wc);

    DWORD style = WS_VISIBLE | WS_CAPTION | WS_SYSMENU | WS_MINIMIZEBOX;
    DWORD exStyle = WS_EX_DLGMODALFRAME;
    RECT rc = { 0, 0, S(kClientBaseW), S(kClientBaseH) };
    AdjustWindowRectEx(&rc, style, FALSE, exStyle);
    int winW = rc.right - rc.left;
    int winH = rc.bottom - rc.top;
    int x = (GetSystemMetrics(SM_CXSCREEN) - winW) / 2;
    int y = (GetSystemMetrics(SM_CYSCREEN) - winH) / 2;

    g_hWnd = CreateWindowExW(
        exStyle,
        wc.lpszClassName,
        L"Мастер установки Cut Rite Modular V12 (Sawteq B-200 Edition)",
        style,
        x, y, winW, winH,
        nullptr, nullptr, hInstance, nullptr);

    MSG msg{};
    while (GetMessageW(&msg, nullptr, 0, 0)) {
        if (!IsDialogMessageW(g_hWnd, &msg)) {
            TranslateMessage(&msg);
            DispatchMessageW(&msg);
        }
    }
    return static_cast<int>(msg.wParam);
}
