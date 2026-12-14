#pragma once

#include "setup_common.hpp"
#include "setup_patcher.hpp"
#include "setup_payload.hpp"

namespace setup {

inline bool ApplyRegistryBlob(const fs::path& blobFile, bool& hklmOkOut, bool& hkcuOkOut, std::wstring& errOut) {
    hklmOkOut = false;
    hkcuOkOut = false;
    std::vector<uint8_t> data;
    if (!ReadAllBytes(blobFile, data) || data.size() != kExpectedRegBlobSize) {
        errOut = L"Некорректный файл reg_248A.bin (ожидается 117 байт): " + blobFile.wstring();
        return false;
    }

    DWORD cloudMode = 0;
    HKEY hKey = nullptr;
    LSTATUS stHklm = RegCreateKeyExW(HKEY_LOCAL_MACHINE, L"SOFTWARE\\Cut Rite", 0, nullptr, 0,
                                     KEY_SET_VALUE | KEY_WOW64_32KEY, nullptr, &hKey, nullptr);
    if (stHklm == ERROR_SUCCESS) {
        stHklm = RegSetValueExW(hKey, L"{248A138B-C1AF-4F2B-876C-2DE3AFB45958}", 0,
                                REG_BINARY, data.data(), static_cast<DWORD>(data.size()));
        RegSetValueExW(hKey, L"CloudMode", 0, REG_DWORD,
                       reinterpret_cast<const BYTE*>(&cloudMode), sizeof(cloudMode));
        RegCloseKey(hKey);
        hklmOkOut = (stHklm == ERROR_SUCCESS);
    }

    hKey = nullptr;
    LSTATUS stHkcu = RegCreateKeyExW(HKEY_CURRENT_USER, L"Software\\Cut Rite", 0, nullptr, 0,
                                     KEY_SET_VALUE, nullptr, &hKey, nullptr);
    if (stHkcu == ERROR_SUCCESS) {
        stHkcu = RegSetValueExW(hKey, L"{248A138B-C1AF-4F2B-876C-2DE3AFB45958}", 0,
                                REG_BINARY, data.data(), static_cast<DWORD>(data.size()));
        RegSetValueExW(hKey, L"CloudMode", 0, REG_DWORD,
                       reinterpret_cast<const BYTE*>(&cloudMode), sizeof(cloudMode));
        RegCloseKey(hKey);
        hkcuOkOut = (stHkcu == ERROR_SUCCESS);
    }

    if (!hkcuOkOut) {
        errOut = L"Не удалось записать лицензионный блоб в HKCU\\Software\\Cut Rite (код=" + std::to_wstring(stHkcu) + L")";
        return false;
    }
    return true;
}

inline bool CheckRegistryBlob(HKEY root, const wchar_t* sub, REGSAM sam) {
    HKEY k = nullptr;
    if (RegOpenKeyExW(root, sub, 0, KEY_QUERY_VALUE | sam, &k) != ERROR_SUCCESS) return false;
    DWORD type = 0, sz = 0;
    bool ok = (RegQueryValueExW(k, L"{248A138B-C1AF-4F2B-876C-2DE3AFB45958}", nullptr, &type, nullptr, &sz) == ERROR_SUCCESS &&
               type == REG_BINARY && sz == kExpectedRegBlobSize);
    RegCloseKey(k);
    return ok;
}

inline bool IsDaemonActive() {
    HANDLE h = OpenMutexW(SYNCHRONIZE, FALSE, kMutexName);
    if (h) {
        CloseHandle(h);
        return true;
    }
    return false;
}

inline bool StopNativeDaemon(const fs::path& targetDir, const ProgressSink& sink) {
    if (!IsDaemonActive()) return true;
    sink.Log(L"  - Обнаружена запущенная служба CutRite12.exe --daemon, останавливаю...");
    if (HANDLE hEv = OpenEventW(EVENT_MODIFY_STATE, FALSE, L"Local\\CutRiteV12_Stop_Event")) {
        SetEvent(hEv);
        CloseHandle(hEv);
    }
    std::error_code ec;
    fs::path stopPath = targetDir / L"v12go.stop";
    {
        std::ofstream f(stopPath, std::ios::binary | std::ios::trunc);
        f << "stop\n";
    }
    fs::path cutriteExe = targetDir / L"CutRite12.exe";
    if (fs::exists(cutriteExe, ec)) {
        std::wstring cmd = L"\"" + cutriteExe.wstring() + L"\" --stop";
        std::vector<wchar_t> cmdVec(cmd.begin(), cmd.end());
        cmdVec.push_back(L'\0');
        STARTUPINFOW si{};
        si.cb = sizeof(si);
        si.dwFlags = STARTF_USESHOWWINDOW;
        si.wShowWindow = SW_HIDE;
        PROCESS_INFORMATION pi{};
        if (CreateProcessW(nullptr, cmdVec.data(), nullptr, nullptr, FALSE,
                           CREATE_NO_WINDOW, nullptr, targetDir.c_str(), &si, &pi)) {
            WaitForSingleObject(pi.hProcess, 4000);
            CloseHandle(pi.hThread);
            CloseHandle(pi.hProcess);
        }
    }
    for (int i = 0; i < 200; ++i) {
        if (!IsDaemonActive()) break;
        Sleep(25);
    }
    fs::remove(stopPath, ec);
    return !IsDaemonActive();
}

inline bool StartNativeDaemon(const fs::path& cutriteExe, const fs::path& targetDir, DWORD& errOut) {
    errOut = 0;
    if (IsDaemonActive()) return true;

    DWORD unelevErr = 0;
    if (LaunchUnelevated(cutriteExe, L"--daemon", targetDir, true, unelevErr)) {
        for (int i = 0; i < 150; ++i) {
            Sleep(20);
            if (IsDaemonActive()) return true;
        }
    }

    std::wstring cmd = L"\"" + cutriteExe.wstring() + L"\" --daemon";
    std::vector<wchar_t> cmdVec(cmd.begin(), cmd.end());
    cmdVec.push_back(L'\0');

    STARTUPINFOW si{};
    si.cb = sizeof(si);
    si.dwFlags = STARTF_USESHOWWINDOW;
    si.wShowWindow = SW_HIDE;
    PROCESS_INFORMATION pi{};
    if (!CreateProcessW(nullptr, cmdVec.data(), nullptr, nullptr, FALSE,
                        CREATE_NO_WINDOW | DETACHED_PROCESS, nullptr, targetDir.c_str(), &si, &pi)) {
        errOut = GetLastError();
        return false;
    }
    CloseHandle(pi.hThread);
    CloseHandle(pi.hProcess);

    for (int i = 0; i < 150; ++i) {
        Sleep(20);
        if (IsDaemonActive()) return true;
    }
    errOut = WAIT_TIMEOUT;
    return false;
}

inline bool UpdateSawListCtlPath(const fs::path& sawCtl, const fs::path& sawPath,
                                 const fs::path* backupDir, bool& changedOut, std::wstring& errOut) {
    changedOut = false;
    std::vector<uint8_t> rawSaw;
    if (!ReadAllBytes(sawCtl, rawSaw)) {
        errOut = L"Не удалось прочитать sawlist.ctl: " + sawCtl.wstring();
        return false;
    }
    std::string txt(rawSaw.begin(), rawSaw.end());
    std::string sawCp = WideToCp1251(TrimTrailingSlash(sawPath.wstring()));
    if (sawCp.empty()) {
        errOut = L"Не удалось преобразовать SawPath в CP1251: " + sawPath.wstring();
        return false;
    }
    std::string sawWithSlash = sawCp;
    if (sawWithSlash.back() != '\\') sawWithSlash.push_back('\\');

    bool changed = false;
    size_t b200Pos = txt.find("/SAWNAME=\"Sawteq B-200\"");
    if (b200Pos != std::string::npos) {
        size_t eol = txt.find('\n', b200Pos);
        size_t spKey = txt.find("/SAWPATH=\"", b200Pos);
        if (spKey != std::string::npos && (eol == std::string::npos || spKey < eol)) {
            size_t valStart = spKey + 10;
            size_t valEnd = txt.find('"', valStart);
            if (valEnd != std::string::npos && (eol == std::string::npos || valEnd < eol)) {
                std::string curVal = txt.substr(valStart, valEnd - valStart);
                if (curVal != sawWithSlash) {
                    txt.replace(valStart, valEnd - valStart, sawWithSlash);
                    changed = true;
                }
            }
        }
    }
    changed |= ReplaceBytesInString(txt, "C:\\SawTransfer\\B200", sawCp);
    changed |= ReplaceBytesInString(txt, "C:\\SAWTRANSFER\\B200", sawCp);
    if (!changed) return true;

    if (backupDir && !backupDir->empty()) {
        std::wstring bakErr;
        CopyFileChecked(sawCtl, *backupDir / L"sawlist.ctl", bakErr);
    }
    if (!WriteBytesAtomic(sawCtl, txt.data(), txt.size(), errOut)) {
        return false;
    }
    changedOut = true;
    return true;
}

inline bool IsSawteqB200Profile(const fs::path& workDir) {
    std::vector<uint8_t> sawB, lbB;
    if (!ReadAllBytes(workDir / L"sawlist.ctl", sawB) ||
        !ReadAllBytes(workDir / L"DB" / L"ptdefv12.lb3", lbB)) {
        return false;
    }
    std::string sawS(sawB.begin(), sawB.end());
    std::string lbS(lbB.begin(), lbB.end());
    size_t idx = lbS.find("INFOBOX12");
    bool lbOk = (idx != std::string::npos) && (lbS.substr(idx, 60).find(",25,") != std::string::npos);
    return (sawS.find("Sawteq B-200") != std::string::npos) && lbOk;
}

inline bool SyncProfileDirSafe(const fs::path& profileSrc, const fs::path& workDir, bool forceProfile,
                               int& copiedOut, int& preservedOut, int& backedUpOut,
                               const fs::path& backupRoot, std::wstring& errOut) {
    copiedOut = 0;
    preservedOut = 0;
    backedUpOut = 0;
    std::error_code ec;
    for (const wchar_t* sub : { L"DATA", L"DB", L"IMPORT", L"EXPORT", L"BACKUP", L"MPR", L"ARCHIVE" }) {
        fs::create_directories(workDir / sub, ec);
    }

    for (const auto& entry : fs::recursive_directory_iterator(profileSrc, ec)) {
        if (ec) {
            errOut = L"Ошибка обхода профиля-источника: " + profileSrc.wstring();
            return false;
        }
        fs::path rel = fs::relative(entry.path(), profileSrc, ec);
        if (ec) return false;
        fs::path dst = workDir / rel;
        if (entry.is_directory(ec)) {
            fs::create_directories(dst, ec);
            continue;
        }
        if (!entry.is_regular_file(ec)) continue;

        if (!fs::exists(dst, ec)) {
            if (!CopyFileChecked(entry.path(), dst, errOut)) return false;
            ++copiedOut;
        } else if (FilesIdentical(entry.path(), dst)) {
            ++preservedOut;
        } else if (forceProfile) {
            if (!backupRoot.empty()) {
                if (!CopyFileChecked(dst, backupRoot / rel, errOut)) return false;
                ++backedUpOut;
            }
            if (!CopyFileChecked(entry.path(), dst, errOut)) return false;
            ++copiedOut;
        } else {
            ++preservedOut;
        }
    }
    return true;
}

inline bool RunInstall(const fs::path& setupRoot, const InstallOptions& opt, const ProgressSink& sink) {
    std::wstring err;

    sink.Log(L"=== Начало установки Cut Rite Modular V12 (Sawteq B-200 Edition) ===");
    sink.Log(L"Целевой каталог: " + opt.targetDir.wstring());
    sink.Log(L"Папка выгрузки на пилу: " + opt.sawPath.wstring());
    sink.Progress(5, L"Подготовка пакета установки...");

    fs::path payloadDir;
    fs::path tempCleanupDir;
    if (!EnsurePayloadRoot(setupRoot, payloadDir, tempCleanupDir, sink, err)) {
        sink.Log(L"[ОШИБКА] " + err);
        sink.Progress(0, L"Ошибка: пакет payload недоступен");
        return false;
    }
    TempDirCleanupGuard payloadGuard{ tempCleanupDir };

    if (!fs::exists(payloadDir / L"bin" / L"CutRite12.exe")) {
        sink.Log(L"[ОШИБКА] Не найден бинарник CutRite12.exe в пакете payload: " + payloadDir.wstring());
        sink.Progress(0, L"Ошибка: повреждённый пакет payload");
        return false;
    }

    // [1/7] Verify or copy base full Cut Rite V12 distribution
    std::error_code ec;
    bool hasBaseV12 = fs::exists(opt.targetDir / L"V12.exe", ec) && fs::exists(opt.targetDir / L"MENU.EXE", ec);
    if (!hasBaseV12) {
        sink.Progress(10, L"[1/7] Копирование базовой сборки Cut Rite V12...");
        sink.Log(L"[1/7] Проверка исходного дистрибутива полной версии Cut Rite V12...");
        if (opt.sourceDir.empty() || !fs::exists(opt.sourceDir, ec)) {
            sink.Log(L"[ОШИБКА] В целевой папке нет V12.exe/MENU.EXE, а папка базового дистрибутива не указана или не найдена.");
            sink.Log(L"         Установите официальный Cut Rite V12 или укажите путь к полной сборке V12 (НЕ v12Trial!).");
            sink.Progress(0, L"Ошибка: не найдена базовая сборка V12");
            return false;
        }
        if (fs::exists(opt.sourceDir / L"v12Trial.exe", ec) && !fs::exists(opt.sourceDir / L"V12.exe", ec)) {
            sink.Log(L"[ОШИБКА] В источнике обнаружена триальная сборка (v12Trial.exe без V12.exe).");
            sink.Log(L"         Патчи и лаунчер рассчитаны на полную сборку Cut Rite V12.");
            sink.Progress(0, L"Ошибка: несовместимая триальная сборка");
            return false;
        }
        if (!fs::exists(opt.sourceDir / L"V12.exe", ec) || !fs::exists(opt.sourceDir / L"MENU.EXE", ec)) {
            sink.Log(L"[ОШИБКА] В папке-источнике нет V12.exe и MENU.EXE: " + opt.sourceDir.wstring());
            sink.Progress(0, L"Ошибка: неполная папка-источник");
            return false;
        }
        sink.Log(L"  - Копирование базовой сборки из " + opt.sourceDir.wstring() + L"...");
        if (!CopyDirChecked(opt.sourceDir, opt.targetDir, err, true)) {
            sink.Log(L"[ОШИБКА] " + err);
            sink.Progress(0, L"Ошибка копирования базовой сборки");
            return false;
        }
        sink.Log(L"  - Базовые файлы Cut Rite V12 скопированы.");
    } else {
        sink.Log(L"[1/7] Базовая полная сборка Cut Rite V12 обнаружена в " + opt.targetDir.wstring());
    }
    sink.Progress(20, L"[2/7] Развёртывание лаунчера и дисковых патчей...");

    // [2/7] Native launcher & helperL / lic_v21 / reg_248A
    if (opt.doLicence) {
        sink.Log(L"[2/7] Установка нативного лаунчера CutRite12.exe и модулей лицензирования...");
        if (!StopNativeDaemon(opt.targetDir, sink)) {
            sink.Log(L"[ОШИБКА] Не удалось остановить запущенную службу CutRite12.exe --daemon перед обновлением файлов.");
            sink.Progress(0, L"Ошибка остановки службы лицензирования");
            return false;
        }
        fs::path binSrc = payloadDir / L"bin";
        fs::path licDir = opt.targetDir / L"v12_lic";
        fs::create_directories(licDir, ec);

        if (!CopyFileChecked(binSrc / L"CutRite12.exe", opt.targetDir / L"CutRite12.exe", err) ||
            !CopyFileChecked(binSrc / L"v12.ico", opt.targetDir / L"v12.ico", err) ||
            !CopyFileChecked(binSrc / L"helperL.dll", licDir / L"helperL.dll", err) ||
            !CopyFileChecked(binSrc / L"lic_v21.dll", licDir / L"lic_v21.dll", err) ||
            !CopyFileChecked(payloadDir / L"reg" / L"reg_248A.bin", licDir / L"reg_248A.bin", err)) {
            sink.Log(L"[ОШИБКА] " + err);
            sink.Progress(0, L"Ошибка копирования модулей лицензирования");
            return false;
        }
        sink.Log(L"  - Нативный CutRite12.exe (без Python) и v12_lic развёрнуты.");

        if (opt.doDiskPatch) {
            int patchedCnt = 0;
            if (!ApplyDiskPatches(opt.targetDir, sink, patchedCnt, err)) {
                sink.Log(L"[ОШИБКА] Ошибка дискового патчинга: " + err);
                sink.Progress(0, L"Ошибка дискового патчинга");
                return false;
            }
            if (patchedCnt > 0) {
                sink.Log(L"  - Дисковые патчи применены к " + std::to_wstring(patchedCnt) + L" модулям (оригиналы в bak_v12orig).");
            } else {
                sink.Log(L"  - Дисковые патчи уже применены (актуальное состояние).");
            }
        }
    } else {
        sink.Log(L"[2/7] Установка лицензии и патчей пропущена (отключено пользователем).");
    }
    sink.Progress(40, L"[3/7] Настройка профиля Sawteq B-200...");

    std::wstring progDataStr = GetKnownDir(CSIDL_COMMON_APPDATA);
    if (progDataStr.empty()) progDataStr = L"C:\\ProgramData";
    fs::path progData(progDataStr);
    fs::path vh = progData / L"v12hist";
    std::wstring appDataStr = GetKnownDir(CSIDL_APPDATA);
    fs::path appVh = appDataStr.empty() ? fs::path{} : (fs::path(appDataStr) / L"v12hist");
    std::wstring dirTag = ComputeV12DirTag(opt.targetDir);

    // [3/7] Work profile Sawteq B-200 + history.ctl default profile pre-seeding
    if (opt.doProfile) {
        sink.Log(L"[3/7] Настройка рабочего профиля Sawteq B-200 (Work)...");
        fs::path profileSrc = payloadDir / L"profile";
        fs::path workDir = opt.targetDir / L"Work";
        bool hadExistingWork = fs::exists(workDir / L"systemv12.ctl", ec) || fs::exists(workDir / L"$id12.ctl", ec);
        bool isConfiguredB200 = hadExistingWork && IsSawteqB200Profile(workDir);
        bool shouldOverwriteWork = !hadExistingWork || !isConfiguredB200 || opt.forceProfile;
        fs::path backupRoot = workDir / L"BACKUP" / (L"Setup_" + MakeTimestampTag());

        int copied = 0, preserved = 0, backedUp = 0;
        if (!SyncProfileDirSafe(profileSrc, workDir, shouldOverwriteWork,
                                copied, preserved, backedUp, backupRoot, err)) {
            sink.Log(L"[ОШИБКА] " + err);
            sink.Progress(0, L"Ошибка копирования профиля Work");
            return false;
        }

        if (shouldOverwriteWork) {
            // Adapt systemv12.ctl paths to actual targetDir (CP1251)
            fs::path sysCtl = workDir / L"systemv12.ctl";
            std::vector<uint8_t> rawSys;
            if (ReadAllBytes(sysCtl, rawSys)) {
                std::string txt(rawSys.begin(), rawSys.end());
                std::string dstCp = WideToCp1251(TrimTrailingSlash(opt.targetDir.wstring()));
                if (ReplaceBytesInString(txt, "C:\\V12", dstCp)) {
                    if (!WriteBytesAtomic(sysCtl, txt.data(), txt.size(), err)) {
                        sink.Log(L"[ОШИБКА] " + err);
                        sink.Progress(0, L"Ошибка обновления systemv12.ctl");
                        return false;
                    }
                }
            }
            bool sawChanged = false;
            if (!UpdateSawListCtlPath(workDir / L"sawlist.ctl", opt.sawPath, nullptr, sawChanged, err)) {
                sink.Log(L"[ОШИБКА] " + err);
                sink.Progress(0, L"Ошибка обновления sawlist.ctl");
                return false;
            }
            if (!hadExistingWork) {
                sink.Log(L"  - Профиль Sawteq B-200 развёрнут (файлов: " + std::to_wstring(copied) + L").");
            } else if (!isConfiguredB200) {
                sink.Log(L"  - Обнаружен базовый (ненастроенный) профиль Work — развёрнут профиль Sawteq B-200 (файлов: " +
                         std::to_wstring(copied) + L"; бэкап исходного Work: " + std::to_wstring(backedUp) + L").");
            } else {
                sink.Log(L"  - Профиль Work перезаписан (добавлено/обновлено: " + std::to_wstring(copied) +
                         L"; бэкап старых файлов: " + std::to_wstring(backedUp) + L").");
            }
        } else {
            bool sawChanged = false;
            if (opt.sawPathExplicit) {
                if (!UpdateSawListCtlPath(workDir / L"sawlist.ctl", opt.sawPath, &backupRoot, sawChanged, err)) {
                    sink.Log(L"[ОШИБКА] " + err);
                    sink.Progress(0, L"Ошибка обновления sawlist.ctl");
                    return false;
                }
            }
            sink.Log(L"  - Существующий профиль Work сохранён без затирания пользовательских баз и параметров (сохранено: " +
                     std::to_wstring(preserved) + L", добавлено: " + std::to_wstring(copied) +
                     (sawChanged ? L", обновлён SawPath с бэкапом" : L"") +
                     L"; для полной перезаписи с бэкапом укажите /FORCE-PROFILE).");
        }

        // Enforce Russian language in root <TargetDir>\systemv12.ctl if present (eliminates Cesky fallback)
        if (!FixRootSystemLang(opt.targetDir / L"systemv12.ctl", err)) {
            sink.Log(L"[ОШИБКА] " + err);
            sink.Progress(0, L"Ошибка настройки языка root systemv12.ctl");
            return false;
        }

        // Seed history.ctl with RECENT,14,<TargetDir>\Work so the very first GUI launch opens Sawteq B-200 profile directly
        bool seeded = false;
        if (!SeedHistoryProfileCtl(vh / dirTag / L"history.ctl", workDir, seeded, err)) {
            sink.Log(L"[ОШИБКА] " + err);
            sink.Progress(0, L"Ошибка записи history.ctl");
            return false;
        }
        if (!appVh.empty()) {
            bool dummy = false;
            SeedHistoryProfileCtl(appVh / dirTag / L"history.ctl", workDir, dummy, err);
        }
        if (seeded) {
            sink.Log(L"  - Профиль Work прописан в history.ctl для автозагрузки.");
        }

        if (IsUnderProgramFiles(opt.targetDir)) {
            std::wstring aclErr;
            if (GrantUsersModifyAccess(workDir, aclErr)) {
                sink.Log(L"  - Настроены права записи пользователей на каталог Work (установка в Program Files).");
            } else {
                sink.Log(L"  [!] Предупреждение ACL для Work: " + aclErr);
            }
        }
    } else {
        sink.Log(L"[3/7] Профиль Sawteq B-200 пропущен (отключено пользователем).");
    }
    sink.Progress(60, L"[4/7] Регистрация лицензии и реестра...");

    // [4/7] Licence files, CP1251 v12.ctl & Registry
    if (opt.doLicence) {
        sink.Log(L"[4/7] Регистрация лицензии (UpdateInfo, CP1251 v12.ctl, реестр)...");
        fs::path licSrc = payloadDir / L"bin" / L"lic_v21.dll";
        for (const wchar_t* fn : { L"UpdateInfo.dll", L"UpdateInfo.old", L"UpdateInfo.txt", L"UpdateInfo.bak" }) {
            if (!CopyFileChecked(licSrc, vh / fn, err)) {
                sink.Log(L"[ОШИБКА] " + err);
                sink.Progress(0, L"Ошибка записи UpdateInfo");
                return false;
            }
        }

        std::vector<fs::path> ctlTargets = { vh / L"v12.ctl", vh / dirTag / L"v12.ctl" };
        if (!appVh.empty()) {
            ctlTargets.push_back(appVh / L"v12.ctl");
            ctlTargets.push_back(appVh / dirTag / L"v12.ctl");
        }
        for (const auto& ctlPath : ctlTargets) {
            if (!UpdateV12CtlIni(ctlPath, err)) {
                sink.Log(L"[ОШИБКА] " + err);
                sink.Progress(0, L"Ошибка записи v12.ctl");
                return false;
            }
        }

        bool hklmOk = false, hkcuOk = false;
        if (!ApplyRegistryBlob(payloadDir / L"reg" / L"reg_248A.bin", hklmOk, hkcuOk, err)) {
            sink.Log(L"[ОШИБКА] " + err);
            sink.Progress(0, L"Ошибка записи реестра лицензии");
            return false;
        }
        if (!hklmOk) {
            sink.Log(L"  [!] Предупреждение: HKLM\\SOFTWARE\\WOW6432Node\\Cut Rite не записан (нет прав администратора); HKCU записан.");
        } else {
            sink.Log(L"  - Блоб лицензии (117 байт) записан в HKLM и HKCU, v12.ctl записан в CP1251 (" + dirTag + L").");
        }

        fs::path haspStore = progData / L"d0Oxn7f2nypLVtK" / L"License.dat";
        if (fs::exists(haspStore, ec)) {
            SetFileAttributesW(haspStore.c_str(), FILE_ATTRIBUTE_NORMAL);
            fs::remove(haspStore, ec);
        }

        {
            std::wstring vhAclErr;
            GrantUsersModifyAccess(vh, vhAclErr);
        }
    } else {
        sink.Log(L"[4/7] Регистрация лицензии пропущена (отключено пользователем).");
    }
    sink.Progress(75, L"[5/7] Развёртывание конвейера Базис -> HOMAG...");

    // [5/7] Workflow integration
    if (opt.doWorkflow) {
        sink.Log(L"[5/7] Развёртывание конвейера Базис-Мебельщик -> HOMAG...");
        fs::path wfSrc = payloadDir / L"workflow";
        fs::path wfDst = opt.targetDir / L"Workflow";
        fs::create_directories(wfDst, ec);
        fs::create_directories(opt.sawPath, ec);

        if (!CopyFileChecked(wfSrc / L"model_to_saw.py", wfDst / L"model_to_saw.py", err) ||
            !CopyFileChecked(wfSrc / L"gost_docs.py", wfDst / L"gost_docs.py", err) ||
            !CopyFileChecked(wfSrc / L"model_chain_v12.bat", wfDst / L"model_chain_v12.bat", err)) {
            sink.Log(L"[ОШИБКА] " + err);
            sink.Progress(0, L"Ошибка копирования скриптов конвейера");
            return false;
        }

        std::string targetUtf8 = WideToUtf8(TrimTrailingSlash(opt.targetDir.wstring()));
        for (const wchar_t* batName : { L"Раскрой_заказа_в_CutRite_V12.bat", L"Запуск_типового_заказа_смена_цвета.bat" }) {
            fs::path srcBat = wfSrc / batName;
            fs::path dstBat = opt.sawPath / batName;
            std::vector<uint8_t> raw;
            if (!ReadAllBytes(srcBat, raw)) {
                sink.Log(L"[ОШИБКА] Не найден файл конвейера: " + srcBat.wstring());
                sink.Progress(0, L"Ошибка чтения батника конвейера");
                return false;
            }
            std::string txt(raw.begin(), raw.end());
            ReplaceBytesInString(txt, "set \"CUTRITE_V12_DIR=C:\\V12\"", "set \"CUTRITE_V12_DIR=" + targetUtf8 + "\"");
            if (!WriteBytesAtomic(dstBat, txt.data(), txt.size(), err)) {
                sink.Log(L"[ОШИБКА] " + err);
                sink.Progress(0, L"Ошибка записи батника в папку выгрузки");
                return false;
            }
        }
        sink.Log(L"  - Конвейер развёрнут в " + wfDst.wstring() + L" и " + opt.sawPath.wstring());
    } else {
        sink.Log(L"[5/7] Конвейер Базис -> HOMAG пропущен (отключено пользователем).");
    }
    sink.Progress(85, L"[6/7] Создание ярлыков и автозапуска...");

    // [6/7] Shortcuts & Native Autostart Service
    if (opt.doShortcuts) {
        sink.Log(L"[6/7] Создание ярлыков на Рабочем столе и в Автозагрузке...");
        fs::path desktop(GetKnownDir(CSIDL_DESKTOPDIRECTORY));
        fs::path startup(GetKnownDir(CSIDL_STARTUP));
        fs::path cutriteExe = opt.targetDir / L"CutRite12.exe";

        if (!CreateShortcut(desktop / L"Cut Rite V12.lnk", cutriteExe, L"", opt.targetDir, cutriteExe, 0, L"Cut Rite Modular V12")) {
            sink.Log(L"[ОШИБКА] Не удалось создать ярлык Cut Rite V12.lnk");
            sink.Progress(0, L"Ошибка создания ярлыка");
            return false;
        }

        fs::path batchScript = opt.sawPath / L"Раскрой_заказа_в_CutRite_V12.bat";
        if (fs::exists(batchScript, ec)) {
            if (!CreateShortcut(desktop / L"Раскрой заказа (Cut Rite V12).lnk", batchScript, L"", opt.sawPath, cutriteExe, 0,
                                L"Быстрый раскрой заказа из Базиса в Cut Rite V12")) {
                sink.Log(L"[ОШИБКА] Не удалось создать ярлык Раскрой заказа (Cut Rite V12).lnk");
                sink.Progress(0, L"Ошибка создания ярлыка раскроя");
                return false;
            }
        }

        if (!CreateShortcut(startup / L"CutRite12_Licence_Service.lnk", cutriteExe, L"--daemon", opt.targetDir, cutriteExe, 0,
                            L"Нативная служба лицензирования Cut Rite V12")) {
            sink.Log(L"[ОШИБКА] Не удалось создать ярлык автозагрузки CutRite12_Licence_Service.lnk");
            sink.Progress(0, L"Ошибка создания ярлыка автозагрузки");
            return false;
        }
        sink.Log(L"  - Ярлыки на Рабочем столе и в Автозагрузке созданы (полностью нативно, без Python).");
    } else {
        sink.Log(L"[6/7] Создание ярлыков пропущено (отключено пользователем).");
    }
    sink.Progress(95, L"[7/7] Запуск нативной службы лицензирования...");

    // [7/7] Start native background daemon (WITHOUT launching Cut Rite GUI)
    if (opt.doLicence && opt.doStartDaemon) {
        sink.Log(L"[7/7] Запуск нативной службы лицензирования (без открытия окна Cut Rite)...");
        DWORD daemonErr = 0;
        if (StartNativeDaemon(opt.targetDir / L"CutRite12.exe", opt.targetDir, daemonErr)) {
            sink.Log(L"  - Служба лицензирования активна (мьютекс Local\\CutRiteV12_Watcher_Mutex подтверждён).");
        } else {
            sink.Log(L"[ОШИБКА] Не удалось поднять нативную службу лицензирования CutRite12.exe --daemon (Win32=" +
                     std::to_wstring(daemonErr) + L").");
            sink.Progress(0, L"Ошибка запуска службы лицензирования");
            return false;
        }
    } else {
        sink.Log(L"[7/7] Запуск службы пропущен по параметрам запуска.");
    }
    sink.Progress(100, L"Установка и настройка успешно завершены");

    sink.Log(L"==================================================");
    sink.Log(L"  УСТАНОВКА И НАСТРОЙКА УСПЕШНО ЗАВЕРШЕНЫ!");
    sink.Log(L"==================================================");
    return true;
}

inline bool RunVerify(const InstallOptions& opt, const ProgressSink& sink) {
    std::error_code ec;
    int okCount = 0;
    int total = 0;
    std::vector<std::wstring> failedNames;

    auto check = [&](const std::wstring& name, bool cond, const std::wstring& details = L"") {
        ++total;
        if (cond) {
            ++okCount;
            sink.Log(L"  [OK]   " + name + (details.empty() ? L"" : L" " + details));
        } else {
            failedNames.push_back(name);
            sink.Log(L"  [FAIL] " + name + (details.empty() ? L"" : L" " + details));
        }
    };

    sink.Progress(10, L"Проверка целостности Cut Rite V12...");
    sink.Log(L"=== Проверка целостности Cut Rite V12 (" + opt.targetDir.wstring() + L") ===");

    // 1-6. Core executables
    check(L"CutRite12.exe (нативный лаунчер+демон)", fs::exists(opt.targetDir / L"CutRite12.exe", ec));
    check(L"V12.exe", fs::exists(opt.targetDir / L"V12.exe", ec));
    check(L"MENU.EXE", fs::exists(opt.targetDir / L"MENU.EXE", ec));
    check(L"BATCH.EXE", fs::exists(opt.targetDir / L"BATCH.EXE", ec));
    check(L"IMPORT.EXE", fs::exists(opt.targetDir / L"IMPORT.EXE", ec));
    check(L"SAWLINK.EXE", fs::exists(opt.targetDir / L"SAWLINK.EXE", ec));

    // 7. Native licence modules in <targetDir>\v12_lic
    fs::path licDir = opt.targetDir / L"v12_lic";
    bool licModOk = fs::exists(licDir / L"helperL.dll", ec) &&
                    fs::file_size(licDir / L"helperL.dll", ec) >= kMinHelperDllSize &&
                    fs::exists(licDir / L"lic_v21.dll", ec) &&
                    fs::exists(licDir / L"reg_248A.bin", ec) &&
                    fs::file_size(licDir / L"reg_248A.bin", ec) == kExpectedRegBlobSize;
    check(L"v12_lic (helperL.dll, lic_v21.dll, reg_248A.bin)", licModOk);

    // 8. ProgramData\v12hist + CP1251 v12.ctl + seeded history.ctl
    std::wstring progDataStr = GetKnownDir(CSIDL_COMMON_APPDATA);
    if (progDataStr.empty()) progDataStr = L"C:\\ProgramData";
    fs::path vh = fs::path(progDataStr) / L"v12hist";
    std::wstring dirTag = ComputeV12DirTag(opt.targetDir);
    bool histFilesOk = fs::exists(vh / L"UpdateInfo.dll", ec) && fs::exists(vh / L"UpdateInfo.old", ec) &&
                       fs::exists(vh / L"UpdateInfo.txt", ec) && fs::exists(vh / L"UpdateInfo.bak", ec) &&
                       fs::exists(vh / L"v12.ctl", ec);
    bool ctlCp1251Ok = false;
    if (histFilesOk) {
        std::vector<uint8_t> ctlBytes;
        if (ReadAllBytes(vh / L"v12.ctl", ctlBytes)) {
            const uint8_t needle[] = { 'D','E','F','A','U','L','T','_','L','A','N','G','U','A','G','E','=',0xD0,0xF3,0xF1,0xF1,0xEA,0xE8,0xE9 };
            ctlCp1251Ok = std::search(ctlBytes.begin(), ctlBytes.end(), std::begin(needle), std::end(needle)) != ctlBytes.end();
        }
    }
    bool histProfileOk = false;
    {
        std::vector<uint8_t> hBytes;
        if (ReadAllBytes(vh / dirTag / L"history.ctl", hBytes)) {
            std::string hs(hBytes.begin(), hBytes.end());
            histProfileOk = (hs.find("RECENT,14,") != std::string::npos);
        }
    }
    check(L"v12hist (UpdateInfo.* + v12.ctl CP1251 + history.ctl)", histFilesOk && ctlCp1251Ok && histProfileOk);

    // 9. Registry blob (117 bytes in HKCU + HKLM)
    bool hkcuReg = CheckRegistryBlob(HKEY_CURRENT_USER, L"Software\\Cut Rite", 0);
    bool hklmReg = CheckRegistryBlob(HKEY_LOCAL_MACHINE, L"SOFTWARE\\Cut Rite", KEY_WOW64_32KEY);
    check(L"Реестр лицензии (117 байт HKCU+HKLM)", hkcuReg && hklmReg,
          (!hklmReg && hkcuReg) ? L"(HKCU OK, HKLM отсутствует)" : L"");

    sink.Progress(50, L"Проверка профиля Sawteq B-200 и баз данных...");

    // 10. Work profile paths (sawlist.ctl + systemv12.ctl) & root systemv12.ctl language
    bool profileOk = false;
    {
        std::vector<uint8_t> sawB, sysB;
        if (ReadAllBytes(opt.targetDir / L"Work" / L"sawlist.ctl", sawB) &&
            ReadAllBytes(opt.targetDir / L"Work" / L"systemv12.ctl", sysB)) {
            std::string sawS(sawB.begin(), sawB.end());
            std::string sysS(sysB.begin(), sysB.end());
            std::string wantSaw = WideToCp1251(TrimTrailingSlash(opt.sawPath.wstring()));
            std::string wantDst = WideToCp1251(TrimTrailingSlash(opt.targetDir.wstring()));
            bool rootLangOk = true;
            std::vector<uint8_t> rootSysB;
            if (ReadAllBytes(opt.targetDir / L"systemv12.ctl", rootSysB)) {
                std::string rootS(rootSysB.begin(), rootSysB.end());
                rootLangOk = (rootS.find("SYSLANGNAME,\xD0\xF3\xF1\xF1\xEA\xE8\xE9") != std::string::npos);
            }
            profileOk = (sawS.find(wantSaw) != std::string::npos) &&
                        (sysS.find(wantDst) != std::string::npos) &&
                        (sysS.find("SYSLANGNAME,\xD0\xF3\xF1\xF1\xEA\xE8\xE9") != std::string::npos) &&
                        rootLangOk;
        }
    }
    check(L"Профиль Sawteq B-200 и русский язык (systemv12.ctl + sawlist.ctl)", profileOk);

    // 11. ptdefv12.lb3 Barcode length 25 + edge/material databases present
    bool lb3Ok = false;
    {
        std::vector<uint8_t> lb;
        if (ReadAllBytes(opt.targetDir / L"Work" / L"DB" / L"ptdefv12.lb3", lb)) {
            std::string s(lb.begin(), lb.end());
            size_t idx = s.find("INFOBOX12");
            if (idx != std::string::npos) {
                lb3Ok = s.substr(idx, 60).find(",25,") != std::string::npos;
            }
        }
    }
    bool dbsOk = fs::exists(opt.targetDir / L"Work" / L"DB" / L"medgev12.mdb", ec) &&
                 fs::exists(opt.targetDir / L"Work" / L"DB" / L"mmatv12.mdb", ec);
    check(L"Базы Work\\DB (ptdefv12.lb3 Barcode=25, medgev12/mmatv12)", lb3Ok && dbsOk);

    sink.Progress(75, L"Проверка дисковых патчей V12.exe, Import.exe и Bsrlib.dll...");

    // 12. Disk patches applied
    check(L"Дисковые патчи V12.exe, Import.exe и Bsrlib.dll", VerifyDiskPatches(opt.targetDir));

    // 13. Workflow files (when deployed)
    if (opt.doWorkflow || fs::exists(opt.targetDir / L"Workflow", ec)) {
        fs::path wfDst = opt.targetDir / L"Workflow";
        bool wfOk = fs::exists(wfDst / L"model_to_saw.py", ec) &&
                    fs::exists(wfDst / L"gost_docs.py", ec) &&
                    fs::exists(wfDst / L"model_chain_v12.bat", ec);
        check(L"Конвейер Workflow (model_to_saw.py, gost_docs.py, model_chain_v12.bat)", wfOk);
    }

    // 14. Watcher Daemon Mutex (unless skipped)
    if (opt.doStartDaemon) {
        check(L"Служба лицензирования (мьютекс активен)", IsDaemonActive());
    }

    // 14-16. Shortcuts (unless skipped)
    if (opt.doShortcuts) {
        fs::path desk(GetKnownDir(CSIDL_DESKTOPDIRECTORY));
        fs::path startup(GetKnownDir(CSIDL_STARTUP));
        check(L"Ярлык Рабочего стола Cut Rite V12.lnk", fs::exists(desk / L"Cut Rite V12.lnk", ec));
        check(L"Ярлык Рабочего стола Раскрой заказа", fs::exists(desk / L"Раскрой заказа (Cut Rite V12).lnk", ec));
        check(L"Автозагрузка CutRite12_Licence_Service.lnk", fs::exists(startup / L"CutRite12_Licence_Service.lnk", ec));
    }

    sink.Log(L"--------------------------------------------------");
    if (failedNames.empty()) {
        std::wstring summary = L"Все проверки пройдены (" + std::to_wstring(okCount) + L"/" + std::to_wstring(total) + L")";
        sink.Progress(100, summary);
        sink.Log(L"ВСЕ ПРОВЕРКИ ПРОЙДЕНЫ УСПЕШНО (" + std::to_wstring(okCount) + L"/" + std::to_wstring(total) + L")!");
        return true;
    }
    std::wstring summary = L"Обнаружены ошибки (" + std::to_wstring(okCount) + L"/" + std::to_wstring(total) + L")";
    sink.Progress(100, summary);
    sink.Log(L"ОБНАРУЖЕНЫ ОШИБКИ: пройдено " + std::to_wstring(okCount) + L" из " + std::to_wstring(total) + L".");
    return false;
}

} // namespace setup
