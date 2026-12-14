#pragma once

#include "setup_common.hpp"

#include <compressapi.h>
#include <cstring>

namespace setup {

inline constexpr int kPayloadResourceId = 201; // matches IDR_PAYLOAD_PAK in Setup.rc
inline constexpr uint32_t kPakVersion = 1;
inline constexpr char kPakMagic[8] = { 'C', 'R', 'V', '1', '2', 'P', 'A', 'K' };

struct PakHeader {
    char magic[8];
    uint32_t version;
    uint32_t fileCount;
    uint32_t rawSize;
    uint32_t rawCrc32;
};
static_assert(sizeof(PakHeader) == 24, "PakHeader must be 24 bytes");

inline uint32_t ComputeCrc32(const void* data, size_t len) {
    uint32_t crc = 0xFFFFFFFFu;
    const auto* p = static_cast<const uint8_t*>(data);
    for (size_t i = 0; i < len; ++i) {
        crc ^= p[i];
        for (int b = 0; b < 8; ++b) {
            const uint32_t mask = (crc & 1u) ? 0xEDB88320u : 0u;
            crc = (crc >> 1) ^ mask;
        }
    }
    return ~crc;
}

inline bool HasEmbeddedPayloadResource() {
    return FindResourceW(nullptr, MAKEINTRESOURCEW(kPayloadResourceId), RT_RCDATA) != nullptr;
}

inline std::wstring Utf8ToWide(const std::string& s) {
    if (s.empty()) return {};
    int needed = MultiByteToWideChar(CP_UTF8, 0, s.data(), static_cast<int>(s.size()), nullptr, 0);
    if (needed <= 0) return {};
    std::wstring out(static_cast<size_t>(needed), L'\0');
    MultiByteToWideChar(CP_UTF8, 0, s.data(), static_cast<int>(s.size()), out.data(), needed);
    return out;
}

inline bool IsSafeRelativePakPath(const fs::path& rel) {
    if (rel.empty() || rel.is_absolute() || rel.has_root_name() || rel.has_root_directory()) return false;
    for (const auto& part : rel) {
        if (part == L".." || part == L".") return false;
    }
    return true;
}

inline bool ExtractEmbeddedPayloadToDir(const fs::path& dstDir, int& fileCountOut, std::wstring& errOut) {
    fileCountOut = 0;
    HRSRC hRes = FindResourceW(nullptr, MAKEINTRESOURCEW(kPayloadResourceId), RT_RCDATA);
    if (!hRes) {
        errOut = L"Встроенный ресурс payload не найден в Setup.exe (Win32=" + std::to_wstring(GetLastError()) + L")";
        return false;
    }
    DWORD resSize = SizeofResource(nullptr, hRes);
    HGLOBAL hMem = LoadResource(nullptr, hRes);
    const uint8_t* resData = hMem ? static_cast<const uint8_t*>(LockResource(hMem)) : nullptr;
    if (!resData || resSize < sizeof(PakHeader)) {
        errOut = L"Некорректный заголовок встроенного пакета payload";
        return false;
    }

    PakHeader hdr{};
    std::memcpy(&hdr, resData, sizeof(hdr));
    if (std::memcmp(hdr.magic, kPakMagic, sizeof(kPakMagic)) != 0 || hdr.version != kPakVersion) {
        errOut = L"Неподдерживаемый формат встроенного пакета payload";
        return false;
    }
    if (hdr.rawSize == 0 || hdr.rawSize > 256u * 1024u * 1024u || hdr.fileCount == 0 || hdr.fileCount > 10000) {
        errOut = L"Некорректный заголовок встроенного пакета payload";
        return false;
    }

    DECOMPRESSOR_HANDLE hDecomp = nullptr;
    if (!CreateDecompressor(COMPRESS_ALGORITHM_LZMS, nullptr, &hDecomp) || !hDecomp) {
        errOut = L"Не удалось инициализировать нативный LZMS-декомпрессор (Win32=" + std::to_wstring(GetLastError()) + L")";
        return false;
    }

    std::vector<uint8_t> raw(hdr.rawSize);
    SIZE_T decompOut = 0;
    BOOL ok = Decompress(hDecomp,
                         resData + sizeof(PakHeader),
                         resSize - sizeof(PakHeader),
                         raw.data(),
                         raw.size(),
                         &decompOut);
    DWORD le = GetLastError();
    CloseDecompressor(hDecomp);
    if (!ok || decompOut != hdr.rawSize) {
        errOut = L"Ошибка распаковки встроенного пакета payload (Win32=" + std::to_wstring(le) + L")";
        return false;
    }

    if (ComputeCrc32(raw.data(), raw.size()) != hdr.rawCrc32) {
        errOut = L"Ошибка контрольной суммы CRC-32 встроенного пакета payload (файл повреждён)";
        return false;
    }

    std::error_code ec;
    fs::create_directories(dstDir, ec);
    if (ec) {
        errOut = L"Не удалось создать временный каталог распаковки: " + dstDir.wstring();
        return false;
    }

    size_t pos = 0;
    for (uint32_t idx = 0; idx < hdr.fileCount; ++idx) {
        if (pos + 4 > raw.size()) {
            errOut = L"Некорректный заголовок встроенного пакета payload";
            return false;
        }
        uint32_t pathLen = 0;
        std::memcpy(&pathLen, raw.data() + pos, 4);
        pos += 4;
        if (pathLen == 0 || pathLen > 1024 || pos + pathLen + 8 > raw.size()) {
            errOut = L"Некорректный заголовок встроенного пакета payload";
            return false;
        }
        std::string relUtf8(reinterpret_cast<const char*>(raw.data() + pos), pathLen);
        pos += pathLen;

        uint32_t fSize = 0;
        uint32_t fCrc = 0;
        std::memcpy(&fSize, raw.data() + pos, 4);
        std::memcpy(&fCrc, raw.data() + pos + 4, 4);
        pos += 8;
        if (pos + fSize > raw.size()) {
            errOut = L"Некорректный заголовок встроенного пакета payload";
            return false;
        }
        if (ComputeCrc32(raw.data() + pos, fSize) != fCrc) {
            errOut = L"Ошибка контрольной суммы CRC-32 встроенного пакета payload (файл повреждён)";
            return false;
        }

        fs::path relPath(Utf8ToWide(relUtf8));
        if (!IsSafeRelativePakPath(relPath)) {
            errOut = L"Неподдерживаемый формат встроенного пакета payload";
            return false;
        }
        if (!WriteBytesAtomic(dstDir / relPath, raw.data() + pos, fSize, errOut)) {
            return false;
        }
        pos += fSize;
    }

    if (pos != raw.size()) {
        errOut = L"Обнаружены лишние данные в конце встроенного пакета payload";
        return false;
    }

    fileCountOut = static_cast<int>(hdr.fileCount);
    return true;
}

struct TempDirCleanupGuard {
    fs::path dir;
    ~TempDirCleanupGuard() {
        if (!dir.empty()) {
            std::error_code ec;
            fs::remove_all(dir, ec);
        }
    }
};

inline bool EnsurePayloadRoot(const fs::path& setupRoot, fs::path& payloadRootOut,
                              fs::path& tempCleanupDirOut, const ProgressSink& sink, std::wstring& errOut) {
    tempCleanupDirOut.clear();
    std::error_code ec;
    fs::path localPayload = setupRoot / L"payload";
    if (fs::exists(localPayload / L"bin" / L"CutRite12.exe", ec)) {
        payloadRootOut = localPayload;
        return true;
    }

    if (!HasEmbeddedPayloadResource()) {
        errOut = L"Не найден каталог payload рядом с Setup.exe: " + localPayload.wstring();
        return false;
    }

    wchar_t tempBase[MAX_PATH] = {};
    DWORD n = GetTempPathW(MAX_PATH, tempBase);
    if (n == 0 || n >= MAX_PATH) {
        errOut = L"Не удалось создать временный каталог распаковки: %TEMP%";
        return false;
    }

    fs::path tempDir = fs::path(tempBase) /
        (L"CRV12PAK_" + std::to_wstring(GetCurrentProcessId()) + L"_" + std::to_wstring(GetTickCount64()));
    int count = 0;
    if (!ExtractEmbeddedPayloadToDir(tempDir, count, errOut)) {
        fs::remove_all(tempDir, ec);
        return false;
    }
    sink.Log(L"  - Автономный пакет: распаковано " + std::to_wstring(count) + L" файлов.");
    payloadRootOut = tempDir;
    tempCleanupDirOut = tempDir;
    return true;
}

} // namespace setup
