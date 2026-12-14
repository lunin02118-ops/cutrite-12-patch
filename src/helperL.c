/* helperL.c — Production x86 runtime patcher for Cut Rite Modular V12 (Sawteq B-200).
 *
 * Injected by native CutRite12.exe --daemon via CreateRemoteThread(_entry@4).
 * Responsibilities:
 *   1. Bsrlib.dll in-memory repairs (pattern capacity 9999, licence gate twins,
 *      bsrlibfunc960 status epilogue, bsrlibfunc1373 batch-loader tail).
 *   2. Runtime AOB code patching for Themida-packed modules (MENU.EXE, V12.exe,
 *      OPTIMISE.EXE, SAWLINK.EXE, MCHLINK.EXE) as soon as their code unpacks.
 *   3. Race-free version-record seed (MASK -> mov cx, 0x28b1 -> "001200") plus
 *      record_fix() safety net on the live version-record slot.
 *
 * Log: <exeDir>\helperL.log (no hardcoded installation paths).
 */
#define WIN32_LEAN_AND_MEAN
#include <windows.h>

static volatile LONG g_inited;
static char g_exedir[MAX_PATH];
static char g_logpath[MAX_PATH];
static char g_exename[40];

static int g_bsr;
static int g_bsr_skip;

static const char *exe_dir(void)
{
    if (!g_exedir[0]) {
        DWORD n = GetModuleFileNameA(NULL, g_exedir, MAX_PATH - 48);
        char *sl = NULL;
        DWORD i;
        for (i = 0; i < n; i++) {
            if (g_exedir[i] == '\\' || g_exedir[i] == '/') sl = g_exedir + i;
        }
        if (sl) sl[1] = 0;
        else lstrcpyA(g_exedir, ".\\");
    }
    return g_exedir;
}

#define MAX_HELPER_LOG_BYTES (1024 * 1024)

static HANDLE open_rotated_log(const char *path)
{
    HANDLE f = CreateFileA(path, FILE_APPEND_DATA, FILE_SHARE_READ | FILE_SHARE_WRITE,
                           0, OPEN_ALWAYS, FILE_ATTRIBUTE_NORMAL, 0);
    if (f == INVALID_HANDLE_VALUE) return INVALID_HANDLE_VALUE;
    {
        DWORD hi = 0;
        DWORD lo = GetFileSize(f, &hi);
        if (lo != INVALID_FILE_SIZE && (hi > 0 || lo >= MAX_HELPER_LOG_BYTES)) {
            char oldp[MAX_PATH];
            CloseHandle(f);
            lstrcpynA(oldp, path, MAX_PATH - 5);
            lstrcatA(oldp, ".old");
            MoveFileExA(path, oldp, MOVEFILE_REPLACE_EXISTING);
            f = CreateFileA(path, FILE_APPEND_DATA, FILE_SHARE_READ | FILE_SHARE_WRITE,
                            0, OPEN_ALWAYS, FILE_ATTRIBUTE_NORMAL, 0);
        }
    }
    return f;
}

static void logline(const char *s)
{
    char pre[80];
    HANDLE f;
    DWORD w;
    if (!g_logpath[0]) {
        lstrcpynA(g_logpath, exe_dir(), MAX_PATH - 16);
        lstrcatA(g_logpath, "helperL.log");
    }
    wsprintfA(pre, "[%lu %lu %s] ", (unsigned long)GetCurrentProcessId(),
              (unsigned long)GetCurrentThreadId(), g_exename[0] ? g_exename : "?");
    f = open_rotated_log(g_logpath);
    if (f == INVALID_HANDLE_VALUE) {
        char appd[MAX_PATH];
        DWORD len = GetEnvironmentVariableA("LOCALAPPDATA", appd, MAX_PATH - 32);
        if (len > 0 && len < MAX_PATH - 32) {
            if (appd[len - 1] != '\\') lstrcatA(appd, "\\");
            lstrcatA(appd, "CutRite12");
            CreateDirectoryA(appd, NULL);
            lstrcatA(appd, "\\helperL.log");
            f = open_rotated_log(appd);
            if (f != INVALID_HANDLE_VALUE) {
                lstrcpynA(g_logpath, appd, MAX_PATH);
            }
        }
    }
    if (f == INVALID_HANDLE_VALUE) return;
    WriteFile(f, pre, (DWORD)lstrlenA(pre), &w, 0);
    WriteFile(f, s, (DWORD)lstrlenA(s), &w, 0);
    WriteFile(f, "\r\n", 2, &w, 0);
    CloseHandle(f);
}

static int patch_bytes(unsigned char *p, const unsigned char *nw, int n)
{
    DWORD old;
    int i, same = 1;
    for (i = 0; i < n; i++) {
        if (p[i] != nw[i]) { same = 0; break; }
    }
    if (same) return 1;
    if (!VirtualProtect(p, (SIZE_T)n, PAGE_EXECUTE_READWRITE, &old)) return 0;
    CopyMemory(p, nw, (SIZE_T)n);
    VirtualProtect(p, (SIZE_T)n, old, &old);
    FlushInstructionCache(GetCurrentProcess(), p, (SIZE_T)n);
    return 1;
}

/* ---- Bsrlib.dll runtime repairs ------------------------------------------------ */

static void patch_bsrlib(void)
{
    HMODULE hb;
    unsigned char *p;
    FARPROC f, f511, f276;
    IMAGE_DOS_HEADER *dos;
    IMAGE_NT_HEADERS *nt;
    int i, k, n_fixed = 0;

    static const unsigned char nw511[]  = { 0x66, 0xB8, 0x0F, 0x27, 0xC3 };       /* mov ax, 9999; ret */
    static const unsigned char nw_ret1[] = { 0xB8, 0x01, 0x00, 0x00, 0x00, 0xC3 }; /* mov eax, 1; ret */
    static const unsigned char nw960[]  = { 0x8B, 0xC6, 0x90 };                   /* mov eax, esi; nop */
    static const unsigned char nw1373[] = { 0x66, 0x85, 0xDB, 0x74 };             /* test bx, bx; jz */
    static const struct { const char *exp; int off; } twins[] = {
        { "bsrlibfunc2103", 0x10  },
        { "bsrlibfunc809",  0x100 },
        { "bsrlibfunc816",  0x60  },
        { "bsrlibfunc1175", 0x60  },
        { "bsrlibfunc1539", 0x620 }
    };

    if (g_bsr) return;
    hb = GetModuleHandleA("Bsrlib.dll");
    if (!hb) return;

    /* 1. Pattern capacity: prevent -12638 underflow in ALL modules */
    f511 = GetProcAddress(hb, "bsrlibfunc511");
    if (f511 && f511 != (FARPROC)-1) {
        p = (unsigned char *)f511;
        if ((p[0] == 0x66 && p[1] == 0xA1 && p[6] == 0xC3) || (p[0] == 0x66 && p[1] == 0xB8)) {
            if (patch_bytes(p, nw511, (int)sizeof(nw511))) n_fixed++;
        }
    }

    /* 2. Cached licence check (sub_8E630 = bsrlibfunc276 + 0x40) */
    f276 = GetProcAddress(hb, "bsrlibfunc276");
    if (f276 && f276 != (FARPROC)-1) {
        unsigned char *ps = ((unsigned char *)f276) + 0x40;
        if ((ps[0] == 0xFF && ps[1] == 0x15) || (ps[0] == 0xB8 && ps[5] == 0xC3)) {
            if (patch_bytes(ps, nw_ret1, (int)sizeof(nw_ret1))) n_fixed++;
        }
    }

    /* 3. Five uncached twin licence checks */
    for (k = 0; k < (int)(sizeof(twins) / sizeof(twins[0])); k++) {
        f = GetProcAddress(hb, twins[k].exp);
        if (f && f != (FARPROC)-1) {
            unsigned char *ps = ((unsigned char *)f) + twins[k].off;
            if ((ps[0] == 0x55 && ps[1] == 0x8B && ps[2] == 0xEC && ps[3] == 0x81 && ps[4] == 0xEC
                 && ps[5] == 0x0C && ps[6] == 0x08 && ps[7] == 0x00 && ps[8] == 0x00)
                || (ps[0] == 0xB8 && ps[5] == 0xC3)) {
                if (patch_bytes(ps, nw_ret1, (int)sizeof(nw_ret1))) n_fixed++;
            }
        }
    }

    /* 4-5. bsrlibfunc960 & bsrlibfunc1373 repairs (skipped for MENU.EXE / V12.exe) */
    if (!g_bsr_skip) {
        f = GetProcAddress(hb, "bsrlibfunc959");
        if (f && f != (FARPROC)-1) {
            p = (unsigned char *)f;
            if (p[0] == 0x55 && p[9] == 0x08 && p[10] == 0xE8) {
                p = p + 15 + *(int *)(p + 11);
                for (i = 0x100; i < 0x3600; i++) {
                    if (p[i] == 0x66 && p[i + 1] == 0x31 && p[i + 2] == 0xF6 && p[i + 3] == 0x5E
                        && p[i + 4] == 0x5B && p[i + 5] == 0xE8 && p[i + 10] == 0x8B
                        && p[i + 11] == 0xE5 && p[i + 12] == 0x5D && p[i + 13] == 0xC3) {
                        if (patch_bytes(p + i, nw960, (int)sizeof(nw960))) n_fixed++;
                        break;
                    }
                }
            }
        }

        dos = (IMAGE_DOS_HEADER *)hb;
        nt = (IMAGE_NT_HEADERS *)((char *)hb + dos->e_lfanew);
        p = (unsigned char *)hb;
        for (i = 0x1000; i < (int)nt->OptionalHeader.SizeOfImage - 8; i++) {
            if (p[i] == 0x66 && p[i + 1] == 0x85 && p[i + 2] == 0xDB && (p[i + 3] == 0xEB || p[i + 3] == 0x74)
                && p[i + 4] == 0x2C && p[i + 5] == 0x6A && p[i + 6] == 0x01 && p[i + 7] == 0x68) {
                if (patch_bytes(p + i, nw1373, (int)sizeof(nw1373))) n_fixed++;
                break;
            }
        }
    }

    g_bsr = 1;
    {
        char msg[96];
        wsprintfA(msg, "Bsrlib repairs applied: %d (skip960=%d)", n_fixed, g_bsr_skip);
        logline(msg);
    }
}

/* ---- Runtime AOB code patcher for Themida-packed modules ----------------------- */

typedef struct {
    const char *pat;
    int npat;
    const char *newb;
    int off;
    int nnew;
    const char *name;
    int state;      /* 0 = pending, 1 = applied, 2 = absent */
    DWORD seen0;
} CODEPATCH;

#define AOB_RULE(nm, pat_lit, offset, rep_lit) \
    { (pat_lit), (int)(sizeof(pat_lit) - 1), (rep_lit), (offset), (int)(sizeof(rep_lit) - 1), (nm), 0, 0 }

static CODEPATCH g_patches[] = {
    AOB_RULE("VES",
        "\x55\x8b\xec\x83\xec\x58\xa1????\x33\xc5\x89\x45\xfc\x53\x8b\x5d\x10\x56\x66\x8b\x75\x14\x57\x8b\x7d\x08"
        "\x66\x85\xf6\x74\x18\x66\x8b\x45\x0c\x98\x50\x57\x68",
        0, "\xb8\x01\x00\x00\x00\xc3"),
    AOB_RULE("CMP",
        "\x1b\xc0\x83\xc8\x01\x85\xc0\x79\x70\x8d\x85",
        7, "\xeb"),
    AOB_RULE("VER",
        "\x0f\xb7\x4d\xfc\x0f\xb7\x55\xf8\x3b\xca\x75\x09\xb8\x01",
        10, "\x90\x90"),
    AOB_RULE("MASK",
        "\x66\x8b\x0d????\x83\xc4\x08\xdd\x9d",
        0, "\x66\xb9\xb1\x28\x90\x90\x90"),
    AOB_RULE("NUM",
        "\x66\x0f\x2f\x05????\x76\x06\x33\xc0\xeb\x07\xeb\x05",
        8, "\xeb"),
    AOB_RULE("NUM2",
        "\x55\x8b\xec\x83\xec\x08\x8b\x0d????\xf2\x0f\x10\x25????\xf2\x0f\x10\x15????\xf2\x0f\x10\x1d????\x0f\xb6\x41\x03",
        0, "\xb8\x01\x00\x00\x00\xc3"),
    AOB_RULE("NUM3",
        "\x55\x8b\xec\x83\xec\x08\x8b\x0d????\xf2\x0f\x10\x15????\x0f\xb6\x41\x03\x66\x0f\x6e\xc8\x0f\xb6\x41\x04",
        0, "\xb8\x01\x00\x00\x00\xc3"),
    AOB_RULE("VER2",
        "\xff\x15????\x0f\xb7\xf0\x83\xc4\x04\x66\x85\xf6\x75\x0c",
        15, "\xeb"),
    AOB_RULE("VCL_HWID",
        "\xb8\xeb\x03\x00\x00\x68\x05\x01\x00\x00\x66\x89\x03\x8b\xf8",
        0, "\x33\xc0\xe9\xc0\x01\x00\x00"),
    AOB_RULE("VCL_3EA",
        "\xb8\xea\x03\x00\x00\xc7\x85\x70\xfb\xff\xff\x00\x00\x00\x00\x66\x89\x03",
        0, "\xe9\xb9\x00\x00\x00"),
    AOB_RULE("VCL_3F5",
        "\xb8\xf5\x03\x00\x00\x8d\x96\x75\x04\x00\x00\x66\x89\x03\x8b\xf8\x83\x3e\x28"
        "\x8d\x85\x38\xff\xff\xff\x89\x85\x74\xfb\xff\xff\x89\x95\x78\xfb\xff\xff\x7c\x49",
        37, "\xeb"),
};
#define NPATCH ((int)(sizeof(g_patches) / sizeof(g_patches[0])))

static const char RECPTR_PAT[] = "\xa1????\x83\xf8\x01\x74\x32\xb9????\x0f\x1f\x40\x00\x8a\x11";
static const char REC_PLAIN[7] = { '0', '0', '1', '2', '0', '0', 0 };
static unsigned *g_recslot;
static int g_recfixes;

static int match_at(const unsigned char *base, int i, const char *pat, int np)
{
    int j;
    for (j = 0; j < np; j++) {
        if (pat[j] != '?' && base[i + j] != (unsigned char)pat[j]) return 0;
    }
    return 1;
}

static unsigned char *code_range(unsigned *size)
{
    unsigned char *base = (unsigned char *)GetModuleHandleA(NULL);
    IMAGE_DOS_HEADER *dos = (IMAGE_DOS_HEADER *)base;
    IMAGE_NT_HEADERS *nt;
    IMAGE_SECTION_HEADER *sec;
    int i;
    unsigned char *tb = NULL;
    unsigned ts = 0;

    *size = 0;
    if (!base || dos->e_magic != IMAGE_DOS_SIGNATURE) return NULL;
    nt = (IMAGE_NT_HEADERS *)(base + dos->e_lfanew);
    if (nt->Signature != IMAGE_NT_SIGNATURE) return NULL;
    sec = (IMAGE_SECTION_HEADER *)((char *)&nt->OptionalHeader + nt->FileHeader.SizeOfOptionalHeader);

    for (i = 0; i < nt->FileHeader.NumberOfSections; i++) {
        if (lstrcmpA((const char *)sec[i].Name, ".text") == 0) {
            tb = base + sec[i].VirtualAddress;
            ts = sec[i].Misc.VirtualSize;
            break;
        }
    }
    if (!tb || !ts) {
        unsigned first = nt->OptionalHeader.SizeOfImage;
        for (i = 0; i < nt->FileHeader.NumberOfSections; i++) {
            if (sec[i].VirtualAddress && sec[i].VirtualAddress < first)
                first = sec[i].VirtualAddress;
        }
        tb = base + first;
        ts = nt->OptionalHeader.SizeOfImage - first;
        if (ts > 0x400000) ts = 0x400000;
    }
    *size = ts;
    return tb;
}

static void patch_code(void)
{
    unsigned ts = 0;
    unsigned char *tb = code_range(&ts);
    int i, k, changed = 0;
    DWORD now = GetTickCount();
    char line[256], tok[40];

    if (!tb || !ts) return;

    for (k = 0; k < NPATCH; k++) {
        CODEPATCH *pc = &g_patches[k];
        int n_patched = 0;
        if (pc->state) continue;
        for (i = 0; i + pc->npat <= (int)ts; i++) {
            if (!match_at(tb, i, pc->pat, pc->npat)) continue;
            if (patch_bytes(tb + i + pc->off, (const unsigned char *)pc->newb, pc->nnew))
                n_patched++;
        }
        if (n_patched) {
            pc->state = 1;
            changed = 1;
        } else {
            if (!pc->seen0) pc->seen0 = now;
            if (now - pc->seen0 > 4000) {
                pc->state = 2;
                changed = 1;
            }
        }
    }

    if (!g_recslot) {
        for (i = 0; i + 17 <= (int)ts; i++) {
            if (match_at(tb, i, RECPTR_PAT, 17)) {
                g_recslot = (unsigned *)(ULONG_PTR)(*(unsigned *)(tb + i + 1));
                break;
            }
        }
    }

    if (changed) {
        lstrcpyA(line, "patches:");
        for (k = 0; k < NPATCH; k++) {
            wsprintfA(tok, " %s=%d", g_patches[k].name, g_patches[k].state);
            lstrcatA(line, tok);
        }
        wsprintfA(tok, " recslot=0x%x", (unsigned)(ULONG_PTR)g_recslot);
        lstrcatA(line, tok);
        logline(line);
    }
}

static void record_fix(void)
{
    unsigned char *rec;
    DWORD old;
    if (!g_recslot || IsBadReadPtr(g_recslot, 4)) return;
    rec = (unsigned char *)(ULONG_PTR)(*g_recslot);
    if ((unsigned)(ULONG_PTR)rec <= 0x10000u || (unsigned)(ULONG_PTR)rec >= 0x7fff0000u) return;
    if (rec[0] == REC_PLAIN[0] && rec[1] == REC_PLAIN[1] && rec[2] == REC_PLAIN[2] &&
        rec[3] == REC_PLAIN[3] && rec[4] == REC_PLAIN[4] && rec[5] == REC_PLAIN[5]) {
        return;
    }
    if (!VirtualProtect(rec, 8, PAGE_READWRITE, &old)) return;
    CopyMemory(rec, REC_PLAIN, 7);
    VirtualProtect(rec, 8, old, &old);
    g_recfixes++;
    if (g_recfixes <= 3 || (g_recfixes % 50) == 0) {
        char msg[128];
        wsprintfA(msg, "record_fix #%d: stamp at 0x%x -> '001200'", g_recfixes, (unsigned)(ULONG_PTR)rec);
        logline(msg);
    }
}

static int patches_settled(void)
{
    int k;
    if (!g_bsr) return 0;
    for (k = 0; k < NPATCH; k++) {
        if (!g_patches[k].state) return 0;
    }
    return 1;
}

static DWORD WINAPI code_patcher(LPVOID p)
{
    DWORD t0 = GetTickCount();
    int settled = 0;
    (void)p;

    do {
        patch_code();
        record_fix();
        patch_bsrlib();
        settled = patches_settled();
        if (settled) break;
        Sleep(3);
    } while (GetTickCount() - t0 < 20000);

    {
        char msg[128];
        wsprintfA(msg, "code_patcher: %s in %lu ms", settled ? "settled" : "timeout",
                  (unsigned long)(GetTickCount() - t0));
        logline(msg);
    }

    for (;;) {
        record_fix();
        Sleep(20);
    }
    return 0;
}

/* ---- IAT registry suppression for {248A138B-C1AF-4F2B-...} --------------------- */

typedef LONG (WINAPI *pfnRegQVA)(HKEY, LPCSTR, LPDWORD, LPDWORD, LPBYTE, LPDWORD);
typedef LONG (WINAPI *pfnRegQVW)(HKEY, LPCWSTR, LPDWORD, LPDWORD, LPBYTE, LPDWORD);
typedef LONG (WINAPI *pfnRegEVA)(HKEY, DWORD, LPSTR, LPDWORD, LPDWORD, LPDWORD, LPBYTE, LPDWORD);

static pfnRegQVA  g_origRegQVA  = NULL;
static pfnRegQVW  g_origRegQVW  = NULL;
static pfnRegEVA  g_origRegEVA  = NULL;

static LONG WINAPI hkRegQVA(HKEY hk, LPCSTR val, LPDWORD res, LPDWORD typ, LPBYTE dat, LPDWORD cb)
{
    if (val && lstrlenA(val) >= 19) {
        char pfx[20];
        lstrcpynA(pfx, val, 20);
        if (lstrcmpiA(pfx, "{248A138B-C1AF-4F2B") == 0) {
            logline("API RegQueryValueExA('{248A138B-C1AF-4F2B...}') -> suppressed (ERROR_FILE_NOT_FOUND)");
            return ERROR_FILE_NOT_FOUND;
        }
    }
    return g_origRegQVA(hk, val, res, typ, dat, cb);
}

static LONG WINAPI hkRegQVW(HKEY hk, LPCWSTR val, LPDWORD res, LPDWORD typ, LPBYTE dat, LPDWORD cb)
{
    if (val && lstrlenW(val) >= 19) {
        WCHAR pfx[20];
        lstrcpynW(pfx, val, 20);
        if (lstrcmpiW(pfx, L"{248A138B-C1AF-4F2B") == 0) {
            logline("API RegQueryValueExW('{248A138B-C1AF-4F2B...}') -> suppressed (ERROR_FILE_NOT_FOUND)");
            return ERROR_FILE_NOT_FOUND;
        }
    }
    return g_origRegQVW(hk, val, res, typ, dat, cb);
}

static LONG WINAPI hkRegEVA(HKEY hk, DWORD idx, LPSTR name, LPDWORD cchName, LPDWORD res, LPDWORD typ, LPBYTE dat, LPDWORD cb)
{
    LONG st = g_origRegEVA(hk, idx, name, cchName, res, typ, dat, cb);
    if (st == ERROR_SUCCESS && name && lstrlenA(name) >= 19) {
        /* Skip {248A138B-C1AF-4F2B-...} */
        char pfx[20];
        lstrcpynA(pfx, name, 20);
        if (lstrcmpiA(pfx, "{248A138B-C1AF-4F2B") == 0) {
            logline("API RegEnumValueA('{248A138B-C1AF-4F2B...}') -> masked");
            lstrcpynA(name, "{00000000-0000-0000-0000-000000000000}", cchName ? (int)*cchName : 39);
            if (cchName) *cchName = (DWORD)lstrlenA(name);
        }
    }
    return st;
}

static void hook_iat_module(HMODULE mod)
{
    BYTE *base;
    IMAGE_DOS_HEADER *dos;
    IMAGE_NT_HEADERS *nt;
    DWORD rva, sz;
    IMAGE_IMPORT_DESCRIPTOR *imp;
    if (!mod) return;
    base = (BYTE *)mod;
    dos = (IMAGE_DOS_HEADER *)base;
    if (dos->e_magic != IMAGE_DOS_SIGNATURE) return;
    nt = (IMAGE_NT_HEADERS *)(base + dos->e_lfanew);
    if (nt->Signature != IMAGE_NT_SIGNATURE) return;
    rva = nt->OptionalHeader.DataDirectory[IMAGE_DIRECTORY_ENTRY_IMPORT].VirtualAddress;
    sz  = nt->OptionalHeader.DataDirectory[IMAGE_DIRECTORY_ENTRY_IMPORT].Size;
    if (!rva || !sz) return;
    imp = (IMAGE_IMPORT_DESCRIPTOR *)(base + rva);
    __try {
        DWORD imgSz = nt->OptionalHeader.SizeOfImage;
        for (; imp->Name && imp->Name < imgSz; imp++) {
            IMAGE_THUNK_DATA *oft;
            IMAGE_THUNK_DATA *ft;
            if (!imp->OriginalFirstThunk || imp->OriginalFirstThunk >= imgSz) continue;
            if (!imp->FirstThunk || imp->FirstThunk >= imgSz) continue;
            oft = (IMAGE_THUNK_DATA *)(base + imp->OriginalFirstThunk);
            ft  = (IMAGE_THUNK_DATA *)(base + imp->FirstThunk);
            for (; oft->u1.AddressOfData; oft++, ft++) {
                IMAGE_IMPORT_BY_NAME *ibn;
                void *hook = NULL;
                void **orig = NULL;
                if (IMAGE_SNAP_BY_ORDINAL(oft->u1.Ordinal)) continue;
                if (oft->u1.AddressOfData >= imgSz) continue;
                ibn = (IMAGE_IMPORT_BY_NAME *)(base + oft->u1.AddressOfData);
                if (lstrcmpA((const char *)ibn->Name, "RegQueryValueExA") == 0) {
                    hook = (void *)hkRegQVA; orig = (void **)&g_origRegQVA;
                } else if (lstrcmpA((const char *)ibn->Name, "RegQueryValueExW") == 0) {
                    hook = (void *)hkRegQVW; orig = (void **)&g_origRegQVW;
                } else if (lstrcmpA((const char *)ibn->Name, "RegEnumValueA") == 0) {
                    hook = (void *)hkRegEVA; orig = (void **)&g_origRegEVA;
                }
                if (hook && orig) {
                    DWORD oldp = 0;
                    if (VirtualProtect(&ft->u1.Function, sizeof(DWORD), PAGE_READWRITE, &oldp)) {
                        if (!*orig) *orig = (void *)ft->u1.Function;
                        ft->u1.Function = (DWORD)hook;
                        VirtualProtect(&ft->u1.Function, sizeof(DWORD), oldp, &oldp);
                    }
                }
            }
        }
    } __except (EXCEPTION_EXECUTE_HANDLER) {
        logline("hook_iat_module: skipped packed/unreadable IAT");
    }
}

/* ---- Exported entry points (_entry@4, _peek@4) --------------------------------- */

__declspec(dllexport) DWORD WINAPI peek(LPVOID param)
{
    (void)param;
    return 0;
}

__declspec(dllexport) DWORD WINAPI entry(LPVOID param)
{
    char path[MAX_PATH], *nm;
    (void)param;
    if (InterlockedExchange(&g_inited, 1)) return 0;

    GetModuleFileNameA(NULL, path, MAX_PATH);
    nm = path + lstrlenA(path);
    while (nm > path && nm[-1] != '\\' && nm[-1] != ':') nm--;
    lstrcpynA(g_exename, nm, (int)sizeof(g_exename));

    g_bsr_skip = (lstrcmpiA(nm, "MENU.EXE") == 0 || lstrcmpiA(nm, "V12.exe") == 0);
    patch_bsrlib();
    if (g_bsr_skip) {
        hook_iat_module(GetModuleHandleA(NULL));
        hook_iat_module(GetModuleHandleA("Bsrlib.dll"));
    }

    if (lstrcmpiA(nm, "MENU.EXE") == 0 || lstrcmpiA(nm, "V12.exe") == 0 ||
        lstrcmpiA(nm, "OPTIMISE.EXE") == 0 || lstrcmpiA(nm, "SAWLINK.EXE") == 0 ||
        lstrcmpiA(nm, "MCHLINK.EXE") == 0) {
        DWORD tid = 0;
        HANDLE ht;
        patch_code();
        ht = CreateThread(0, 0, code_patcher, 0, 0, &tid);
        if (ht) CloseHandle(ht);
        else logline("code_patcher thread failed");
    }

    return 0;
}
