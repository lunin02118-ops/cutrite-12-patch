#pragma once

#include "setup_common.hpp"

#include <cstring>
#include <sstream>

namespace setup {

struct AobRule {
    const char* name;
    const char* pattern;
    size_t patchOffset;
    std::vector<uint8_t> replacement;
};

struct CompiledAob {
    const char* name;
    std::vector<uint8_t> bytes;
    std::vector<uint8_t> mask;
    size_t patchOffset;
    std::vector<uint8_t> replacement;
};

inline CompiledAob CompileAob(const AobRule& r) {
    CompiledAob c{};
    c.name = r.name;
    c.patchOffset = r.patchOffset;
    c.replacement = r.replacement;
    std::istringstream iss(r.pattern);
    std::string tok;
    while (iss >> tok) {
        if (tok == "??") {
            c.bytes.push_back(0);
            c.mask.push_back(0);
        } else {
            c.bytes.push_back(static_cast<uint8_t>(std::stoul(tok, nullptr, 16)));
            c.mask.push_back(0xFF);
        }
    }
    return c;
}

inline std::vector<size_t> FindAobMatches(const std::vector<uint8_t>& data, const CompiledAob& pat) {
    std::vector<size_t> hits;
    const size_t n = pat.bytes.size();
    if (n == 0 || data.size() < n) return hits;

    size_t anchor = 0;
    while (anchor < n && pat.mask[anchor] == 0) ++anchor;
    if (anchor == n) return hits;
    const uint8_t anchorByte = pat.bytes[anchor];

    const size_t limit = data.size() - n;
    for (size_t i = 0; i <= limit; ++i) {
        if (data[i + anchor] != anchorByte) continue;
        bool ok = true;
        for (size_t j = 0; j < n; ++j) {
            if (pat.mask[j] && data[i + j] != pat.bytes[j]) {
                ok = false;
                break;
            }
        }
        if (ok) hits.push_back(i);
    }
    return hits;
}

inline bool HasPlainTextSection(const std::vector<uint8_t>& d) {
    if (d.size() < sizeof(IMAGE_DOS_HEADER)) return false;
    const auto* dos = reinterpret_cast<const IMAGE_DOS_HEADER*>(d.data());
    if (dos->e_magic != IMAGE_DOS_SIGNATURE || dos->e_lfanew <= 0) return false;
    size_t ntOff = static_cast<size_t>(dos->e_lfanew);
    if (ntOff + sizeof(IMAGE_NT_HEADERS32) > d.size()) return false;
    const auto* nt = reinterpret_cast<const IMAGE_NT_HEADERS32*>(d.data() + ntOff);
    if (nt->Signature != IMAGE_NT_SIGNATURE) return false;
    size_t secOff = ntOff + offsetof(IMAGE_NT_HEADERS32, OptionalHeader) + nt->FileHeader.SizeOfOptionalHeader;
    size_t numSec = nt->FileHeader.NumberOfSections;
    if (secOff + numSec * sizeof(IMAGE_SECTION_HEADER) > d.size()) return false;
    const auto* secs = reinterpret_cast<const IMAGE_SECTION_HEADER*>(d.data() + secOff);
    for (size_t i = 0; i < numSec; ++i) {
        if (std::memcmp(secs[i].Name, ".text\0\0\0", 6) == 0) return true;
    }
    return false;
}

inline bool ContainsAscii(const std::vector<uint8_t>& d, const char* needle) {
    const size_t nlen = std::strlen(needle);
    if (nlen == 0 || d.size() < nlen) return false;
    auto it = std::search(d.begin(), d.end(),
                          reinterpret_cast<const uint8_t*>(needle),
                          reinterpret_cast<const uint8_t*>(needle) + nlen);
    return it != d.end();
}

// Provenance: Cut Rite Modular V12.02.4 unpacked x86 PE modules containing "GSLM6 %d".
inline const std::vector<CompiledAob>& ExePatchRules() {
    static const std::vector<CompiledAob> kRules = {
        CompileAob({ "VES",
            "55 8B EC 83 EC 58 A1 ?? ?? ?? ?? 33 C5 89 45 FC 53 8B 5D 10 56 66 8B 75 14 57 8B 7D 08 "
            "66 85 F6 74 18 66 8B 45 0C 98 50 57 68",
            0, { 0xB8, 0x01, 0x00, 0x00, 0x00, 0xC3 } }),
        CompileAob({ "CMP",
            "1B C0 83 C8 01 85 C0 79 70 8D 85",
            7, { 0xEB } }),
        CompileAob({ "VER",
            "0F B7 4D FC 0F B7 55 F8 3B CA 75 09 B8 01",
            10, { 0x90, 0x90 } }),
        CompileAob({ "NUM",
            "66 0F 2F 05 ?? ?? ?? ?? 76 06 33 C0 EB 07 EB 05",
            8, { 0xEB } }),
        CompileAob({ "VER2",
            "FF 15 ?? ?? ?? ?? 0F B7 F0 83 C4 04 66 85 F6 75 0C",
            15, { 0xEB } }),
        CompileAob({ "NUM2",
            "55 8B EC 83 EC 08 8B 0D ?? ?? ?? ?? F2 0F 10 25 ?? ?? ?? ?? F2 0F 10 15 ?? ?? ?? ?? "
            "F2 0F 10 1D ?? ?? ?? ?? 0F B6 41 03",
            0, { 0xB8, 0x01, 0x00, 0x00, 0x00, 0xC3 } }),
        CompileAob({ "NUM3",
            "55 8B EC 83 EC 08 8B 0D ?? ?? ?? ?? F2 0F 10 15 ?? ?? ?? ?? "
            "0F B6 41 03 66 0F 6E C8 0F B6 41 04",
            0, { 0xB8, 0x01, 0x00, 0x00, 0x00, 0xC3 } }),
        // Force V12 version-record XOR seed (0x28B1) so the statically linked GSLM6 decoder
        // produces "001200" in all 63 unpacked modules regardless of V9 dongle seed, satisfying
        // all 25+ algebraic version-check helpers across Import/Batch/RunCalc/Report/etc.
        CompileAob({ "SEED",
            "66 8B 0D ?? ?? ?? ?? 83 C4 08 DD 9D ?? ?? ?? ?? F2 0F 10 85 ?? ?? ?? ?? "
            "33 D2 F2 0F 58 05 ?? ?? ?? ?? F2 0F 2C C0 66 89 46 04",
            0, { 0x66, 0xB9, 0xB1, 0x28, 0x90, 0x90, 0x90 } }),
        // Skip machine-binding checks in VCL (0x3EB GetUserNameA, 0x3EC GetComputerNameExA,
        // 0x3F4 WMI Win32_ComputerSystemProduct.UUID via GWUD, 0x3ED bsrlibfunc1509 install path).
        // Jumps +0x1C7 bytes from 3EB prologue directly to post-3ED (mov [ebp-49Ch], eax) with eax=0.
        CompileAob({ "VCL_HWID",
            "B8 EB 03 00 00 68 05 01 00 00 66 89 03 8B F8",
            0, { 0x33, 0xC0, 0xE9, 0xC0, 0x01, 0x00, 0x00 } }),
        // Skip 0x3EA syscheck.dll hardware fingerprint comparison in VCL (jmp +0xBE to 3F5).
        CompileAob({ "VCL_3EA",
            "B8 EA 03 00 00 C7 85 70 FB FF FF 00 00 00 00 66 89 03",
            0, { 0xE9, 0xB9, 0x00, 0x00, 0x00 } }),
        // Skip 0x3F5 hardware/cloud fingerprint comparison in VCL (jl +0x49 -> jmp +0x49).
        CompileAob({ "VCL_3F5",
            "B8 F5 03 00 00 8D 96 75 04 00 00 66 89 03 8B F8 83 3E 28 "
            "8D 85 38 FF FF FF 89 85 74 FB FF FF 89 95 78 FB FF FF 7C 49",
            37, { 0xEB } }),
    };
    return kRules;
}

// V12.exe-specific launcher & licensing-mode patches (SetLicMode=2, GSLM=2, feature word 0x54e9, GPID/gates).
inline const std::vector<CompiledAob>& V12ExePatchRules() {
    static const std::vector<CompiledAob> kV12Rules = {
        CompileAob({ "V12_SETLICMODE", "6A 00 E8 79 1F 01 00 6A 01 E8 F2 23 01 00", 8, { 0x02 } }),
        CompileAob({ "V12_65F5",       "8B B5 A0 C5 FF FF 74 52 0F B7 85 BC C5 FF FF", 6, { 0xEB } }),
        CompileAob({ "V12_FEAT",       "A1 10 88 72 00 0F B7 40 2A 66 89 06", 5, { 0x66, 0xB8, 0xE9, 0x54 } }),
        CompileAob({ "V12_F004",       "6A 50 C7 85 30 B3 FF FF 00 00 00 00 89 9D 3C B3 FF FF", 8, { 0x01 } }),
        CompileAob({ "V12_F04F",       "83 C4 04 66 85 C0 75 11 8B 85 44 B3 FF FF", 6, { 0xEB } }),
        CompileAob({ "V12_F071",       "83 C4 08 66 85 C0 75 11 8B 85 44 B3 FF FF", 6, { 0xEB } }),
        CompileAob({ "V12_GSLM",       "83 C4 04 8D 70 FE F7 DE 1B F6 83 C6 02 FF 75 EC", 3,
                     { 0xBE, 0x02, 0x00, 0x00, 0x00, 0x90, 0x90, 0x90, 0x90, 0x90 } }),
        CompileAob({ "V12_17DF7",      "83 C4 04 83 FE 02 75 2D 85 C0 74 29 8A 00 3C 32", 6, { 0x90, 0x90 } }),
        CompileAob({ "V12_17E05",      "8A 00 3C 32 74 04 3C 33 75 1F 0F BE C0 50 6A 02", 8, { 0x90, 0x90 } }),
        CompileAob({ "V12_17E58",      "83 C4 14 85 C0 0F 84 BE 00 00 00 68 20 FD 78 00", 5,
                     { 0x90, 0x90, 0x90, 0x90, 0x90, 0x90 } }),
        CompileAob({ "V12_17E9E_A",    "83 C4 18 85 C0 74 7C 66 83 7D 0C 00 74 42 68 20 FD 78 00", 5, { 0x90, 0x90 } }),
        CompileAob({ "V12_17E9E_B",    "83 C4 18 85 C0 74 7C 66 83 7D 0C 00 74 42 68 20 FD 78 00", 12, { 0x90, 0x90 } }),
        CompileAob({ "V12_19D0B",      "66 3B 86 44 04 00 00 0F 94 C1 66 8B C1 5E 5D C3", 7, { 0xB1, 0x01, 0x90 } }),
        CompileAob({ "V12_1AB88_A",    "83 C4 10 66 85 C0 0F 84 F7 07 00 00 E8 3D E1 FF FF 85 C0 0F 84 EA 07 00 00", 6,
                     { 0x90, 0x90, 0x90, 0x90, 0x90, 0x90 } }),
        CompileAob({ "V12_1AB88_B",    "83 C4 10 66 85 C0 0F 84 F7 07 00 00 E8 3D E1 FF FF 85 C0 0F 84 EA 07 00 00", 19,
                     { 0x90, 0x90, 0x90, 0x90, 0x90, 0x90 } }),
    };
    return kV12Rules;
}

// Provenance: Cut Rite V12.02.4 Bsrlib.dll anti-VM check function.
inline const CompiledAob& BsrlibAntiVmOrigRule() {
    static const CompiledAob kRule = CompileAob({
        "BSRLIB_ANTIVM",
        "55 8B EC 81 EC 4C 06 00 00 A1 ?? ?? ?? ?? 33 C5 89 45 FC A1 ?? ?? ?? ?? 83 F8 FF 0F 85 0D 06 00",
        0, { 0x31, 0xC0, 0xC3, 0x90, 0x90, 0x90, 0x90, 0x90, 0x90 }
    });
    return kRule;
}

inline bool ApplyDiskPatches(const fs::path& targetDir, const ProgressSink& sink, int& patchedFilesOut, std::wstring& errOut) {
    patchedFilesOut = 0;
    fs::path bakDir = targetDir / L"bak_v12orig";
    std::error_code ec;

    // 1. Patch plain-text V12 *.exe modules containing GSLM6 licence checks
    for (const auto& entry : fs::directory_iterator(targetDir, ec)) {
        if (!entry.is_regular_file(ec)) continue;
        fs::path p = entry.path();
        std::wstring fnLow = ToLower(p.filename().wstring());
        if (!fnLow.ends_with(L".exe") || fnLow == L"cutrite12.exe") continue;

        std::vector<uint8_t> d;
        if (!ReadAllBytes(p, d)) continue;
        if (!HasPlainTextSection(d) || !ContainsAscii(d, "GSLM6 %d")) continue;

        struct Hit { size_t off; const std::vector<uint8_t>* rep; };
        std::vector<Hit> toApply;
        auto collectRules = [&](const std::vector<CompiledAob>& rules) {
            for (const auto& rule : rules) {
                for (size_t base : FindAobMatches(d, rule)) {
                    size_t off = base + rule.patchOffset;
                    if (off + rule.replacement.size() <= d.size() &&
                        std::memcmp(d.data() + off, rule.replacement.data(), rule.replacement.size()) != 0) {
                        toApply.push_back({ off, &rule.replacement });
                    }
                }
            }
        };
        collectRules(ExePatchRules());
        if (fnLow == L"v12.exe") {
            collectRules(V12ExePatchRules());
        }
        if (toApply.empty()) continue;

        fs::create_directories(bakDir, ec);
        fs::path bakPath = bakDir / p.filename();
        if (!fs::exists(bakPath, ec)) {
            fs::copy_file(p, bakPath, fs::copy_options::none, ec);
        }

        for (const auto& h : toApply) {
            std::memcpy(d.data() + h.off, h.rep->data(), h.rep->size());
        }
        if (!WriteBytesAtomic(p, d.data(), d.size(), errOut)) {
            return false;
        }
        ++patchedFilesOut;
    }

    // 2. Patch Bsrlib.dll anti-VM check if unpatched
    fs::path bsrPath = targetDir / L"Bsrlib.dll";
    if (fs::exists(bsrPath, ec)) {
        std::vector<uint8_t> d;
        if (!ReadAllBytes(bsrPath, d)) {
            errOut = L"Не удалось прочитать Bsrlib.dll";
            return false;
        }
        const auto& rule = BsrlibAntiVmOrigRule();
        auto hits = FindAobMatches(d, rule);
        if (!hits.empty()) {
            fs::create_directories(bakDir, ec);
            fs::path bakPath = bakDir / L"Bsrlib.dll";
            if (!fs::exists(bakPath, ec)) {
                fs::copy_file(bsrPath, bakPath, fs::copy_options::none, ec);
            }
            for (size_t off : hits) {
                std::memcpy(d.data() + off, rule.replacement.data(), rule.replacement.size());
            }
            if (!WriteBytesAtomic(bsrPath, d.data(), d.size(), errOut)) {
                return false;
            }
            ++patchedFilesOut;
            sink.Log(L"  - Пропатчен Bsrlib.dll (снята анти-VM проверка, бэкап в bak_v12orig).");
        }
    }

    return true;
}

inline bool VerifyDiskPatches(const fs::path& targetDir) {
    std::vector<uint8_t> v12b, impB, bsrB;
    if (!ReadAllBytes(targetDir / L"V12.exe", v12b) ||
        !ReadAllBytes(targetDir / L"Import.exe", impB) ||
        !ReadAllBytes(targetDir / L"Bsrlib.dll", bsrB)) {
        return false;
    }
    for (const auto& rule : ExePatchRules()) {
        if (!FindAobMatches(v12b, rule).empty() || !FindAobMatches(impB, rule).empty()) {
            return false;
        }
    }
    for (const auto& rule : V12ExePatchRules()) {
        if (!FindAobMatches(v12b, rule).empty()) {
            return false;
        }
    }
    return FindAobMatches(bsrB, BsrlibAntiVmOrigRule()).empty();
}

} // namespace setup
