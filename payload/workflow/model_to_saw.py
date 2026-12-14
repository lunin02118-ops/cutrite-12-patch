# -*- coding: utf-8 -*-
"""
СКВОЗНОЙ ПРОИЗВОДСТВЕННЫЙ КОНВЕЙЕР:
БАЗИС (.b3d BZ80 / .json BZ85 / .bazexp) ->
  1. Задания на пилу HOMAG Sawteq B-200 (.saw CADmatic 4/5 через Cut Rite V9)
  2. Управляющие программы присадки ЧПУ (.mpr WoodWOP 4.0)
  3. Этикетки со штрихкодами 100x50 мм под принтер ПИОНЕР RP310 (PDF)
  4. Альбом карт присадки и спецификация деталей (PDF A4)
"""
import os
import re
import sys
import json
import math
import zlib
import shutil
import pathlib
import subprocess
import datetime
import xml.etree.ElementTree as ET
import numpy as np

from reportlab.lib.pagesizes import A4, mm
from reportlab.pdfgen import canvas
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.graphics.barcode import code128

# --- Пути по умолчанию ---
DEFAULT_MODEL = str(
    pathlib.Path.home()
    / "Documents"
    / "02_Инженерные_Материалы_и_САПР"
    / "Архив_Bazis_и_SolidToBazis"
    / "Модели"
    / "Samples"
    / "Секретер.b3d"
)
CUTRITE_VER = "12"
_SCRIPT_V12 = pathlib.Path(__file__).resolve().parent.parent
_DEFAULT_V12_ROOT = pathlib.Path(
    os.environ.get("CUTRITE_V12_DIR")
    or (str(_SCRIPT_V12) if (_SCRIPT_V12 / "Work").is_dir() else r"C:\V12")
)
WORK_DIR = _DEFAULT_V12_ROOT / "Work"
IMPORT_DIR = WORK_DIR / "IMPORT"
SAW_ROOT = pathlib.Path(os.environ.get("CUTRITE_SAW_ROOT", r"C:\SawTransfer\B200"))


def set_cutrite_version(ver="9"):
    global WORK_DIR, IMPORT_DIR, CUTRITE_VER
    CUTRITE_VER = str(ver)
    if CUTRITE_VER == "12":
        WORK_DIR = _DEFAULT_V12_ROOT / "Work"
    else:
        WORK_DIR = pathlib.Path(r"C:\V90\Work")
    IMPORT_DIR = WORK_DIR / "IMPORT"
    IMPORT_DIR.mkdir(parents=True, exist_ok=True)

# --- Справочник листовых материалов (Имя в БАЗИС -> (Код Cut Rite, Длина листа, Ширина листа, Толщина)) ---
MATERIALS = {
    "ДСП бук 16":                   ("DSP_BUK_16",        2800.0, 2070.0, 16.0),
    "ДВП кашированная бук":         ("DVP_BUK_3",         2745.0, 1700.0, 3.0),
    "ДВП ламинированная клен":      ("DVP_KLEN_3",        2800.0, 2070.0, 3.0),
    "ДВП ламинированная клен (56)": ("DVP_KLEN_3",        2800.0, 2070.0, 3.0),
    "ЛДСП Дуб Сонома 16":           ("DSP_DUB_SONOMA_16", 2800.0, 2070.0, 16.0),
    "ХДФ Дуб Сонома 3":             ("HDF_SONOMA_3",      2800.0, 2070.0, 3.0),
    "ЛДСП Белый шагрень 16":        ("DSP_WHITE_16",      2800.0, 2070.0, 16.0),
    "ЛДСП Белый Глянец 16":         ("DSP_WHITE_GL_16",   2800.0, 2070.0, 16.0),
    "ХДФ Белый 3":                  ("HDF_WHITE_3",       2800.0, 2070.0, 3.0),
    "ЛДСП Венге Цаво 16":           ("DSP_WENGE_16",      2800.0, 2070.0, 16.0),
    "ЛДСП Венге Магия 16":          ("DSP_WENGE_M_16",    2800.0, 2070.0, 16.0),
    "ХДФ Венге 3":                  ("HDF_WENGE_3",       2800.0, 2070.0, 3.0),
    "ЛДСП Ясень Шимо светлый 16":   ("DSP_SHIMO_16",      2800.0, 2070.0, 16.0),
    "ЛДСП Серый Графит 16":         ("DSP_GRAFIT_16",     2800.0, 2070.0, 16.0),
    "ЛДСП Антрацит 16":             ("DSP_ANTRACIT_16",   2800.0, 2070.0, 16.0),
    "ХДФ Серый 3":                  ("HDF_GREY_3",        2800.0, 2070.0, 3.0),
    "ЛДСП Кашемир Серый 16":        ("DSP_CASHMERE_16",   2800.0, 2070.0, 16.0),
    "ХДФ Кашемир 3":                ("HDF_CASHMERE_3",    2800.0, 2070.0, 3.0),
    "ЛДСП Орех Экко 16":            ("DSP_OREH_16",       2800.0, 2070.0, 16.0),
    "ХДФ Орех 3":                   ("HDF_OREH_3",        2800.0, 2070.0, 3.0),
}

# --- Справочник кромок (Обозначение Sign в БАЗИС -> Код для пилы/этикетки) ---
EDGES = {
    "Бук2/19":            "BUK-2",
    "Бук 2/19":           "BUK-2",
    "Бук0.4/19":          "BUK-04",
    "Бук 0,4/19":         "BUK-04",
    "Ор770":              "OR-05",
    "Дуб Сонома 2/19":    "SONOMA-2",
    "Дуб Сонома 0.4/19":  "SONOMA-04",
    "Белый 2/19":         "WHITE-2",
    "Белый 0.4/19":       "WHITE-04",
    "Венге 2/19":         "WENGE-2",
    "Венге 0.4/19":       "WENGE-04",
    "Шимо 2/19":          "SHIMO-2",
    "Шимо 0.4/19":        "SHIMO-04",
    "Графит 2/19":        "GRAFIT-2",
    "Графит 0.4/19":      "GRAFIT-04",
    "Кашемир 2/19":       "CASHMERE-2",
    "Кашемир 0.4/19":     "CASHMERE-04",
    "Орех 2/19":          "OREH-2",
    "Орех 0.4/19":        "OREH-04",
}

# Децимальный шифр типового изделия по ГОСТ 2.201-80 (Классификатор ЕСКД: 741121 — мебель корпусная, секретеры и шкафы)
DEFAULT_PRODUCT_CIPHER = "МК.741121.001"

# Пресеты быстрой смены декора (цвета/фактуры ЛДСП и кромки) при запуске типового заказа без изменения присадки
COLOR_PRESETS = {
    "0":              ("ДСП бук 16",                 "ДВП кашированная бук",         "BUK-2",      "OR-05"),
    "бук":            ("ДСП бук 16",                 "ДВП ламинированная клен (56)", "BUK-2",      "BUK-04"),
    "бук_базовый":    ("ДСП бук 16",                 "ДВП кашированная бук",         "BUK-2",      "BUK-04"),
    "base":           ("ДСП бук 16",                 "ДВП ламинированная клен (56)", "BUK-2",      "BUK-04"),
    "1":              ("ЛДСП Дуб Сонома 16",         "ХДФ Дуб Сонома 3",             "SONOMA-2",   "SONOMA-04"),
    "дуб_сонома":     ("ЛДСП Дуб Сонома 16",         "ХДФ Дуб Сонома 3",             "SONOMA-2",   "SONOMA-04"),
    "sonoma":         ("ЛДСП Дуб Сонома 16",         "ХДФ Дуб Сонома 3",             "SONOMA-2",   "SONOMA-04"),
    "2":              ("ЛДСП Белый шагрень 16",      "ХДФ Белый 3",                  "WHITE-2",    "WHITE-04"),
    "белый_шагрень":  ("ЛДСП Белый шагрень 16",      "ХДФ Белый 3",                  "WHITE-2",    "WHITE-04"),
    "белый_глянец":   ("ЛДСП Белый Глянец 16",       "ХДФ Белый 3",                  "WHITE-2",    "WHITE-04"),
    "white":          ("ЛДСП Белый шагрень 16",      "ХДФ Белый 3",                  "WHITE-2",    "WHITE-04"),
    "3":              ("ЛДСП Венге Магия 16",        "ХДФ Венге 3",                  "WENGE-2",    "WENGE-04"),
    "венге_цаво":     ("ЛДСП Венге Цаво 16",         "ХДФ Венге 3",                  "WENGE-2",    "WENGE-04"),
    "венге_магия":    ("ЛДСП Венге Магия 16",        "ХДФ Венге 3",                  "WENGE-2",    "WENGE-04"),
    "венге_лофт":     ("ЛДСП Венге Магия 16",        "ХДФ Венге 3",                  "WENGE-2",    "WENGE-04"),
    "wenge":          ("ЛДСП Венге Цаво 16",         "ХДФ Венге 3",                  "WENGE-2",    "WENGE-04"),
    "4":              ("ЛДСП Серый Графит 16",       "ХДФ Серый 3",                  "GRAFIT-2",   "GRAFIT-04"),
    "ясень_шимо":     ("ЛДСП Ясень Шимо светлый 16", "ДВП ламинированная клен (56)", "SHIMO-2",    "SHIMO-04"),
    "shimo":          ("ЛДСП Ясень Шимо светлый 16", "ДВП ламинированная клен (56)", "SHIMO-2",    "SHIMO-04"),
    "серый_графит":   ("ЛДСП Серый Графит 16",       "ХДФ Серый 3",                  "GRAFIT-2",   "GRAFIT-04"),
    "антрацит":       ("ЛДСП Антрацит 16",           "ХДФ Серый 3",                  "GRAFIT-2",   "GRAFIT-04"),
    "graphite":       ("ЛДСП Серый Графит 16",       "ХДФ Серый 3",                  "GRAFIT-2",   "GRAFIT-04"),
    "5":              ("ЛДСП Кашемир Серый 16",      "ХДФ Кашемир 3",                "CASHMERE-2", "CASHMERE-04"),
    "кашемир":        ("ЛДСП Кашемир Серый 16",      "ХДФ Кашемир 3",                "CASHMERE-2", "CASHMERE-04"),
    "кашемир_серый":  ("ЛДСП Кашемир Серый 16",      "ХДФ Кашемир 3",                "CASHMERE-2", "CASHMERE-04"),
    "6":              ("ЛДСП Орех Экко 16",          "ХДФ Орех 3",                   "OREH-2",     "OREH-04"),
    "орех_экко":      ("ЛДСП Орех Экко 16",          "ХДФ Орех 3",                   "OREH-2",     "OREH-04"),
}


def register_fonts():
    """Регистрация кириллических шрифтов Windows для PDF-генератора."""
    fonts_dir = pathlib.Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts"
    regular = fonts_dir / "arial.ttf"
    bold = fonts_dir / "arialbd.ttf"
    if regular.exists():
        pdfmetrics.registerFont(TTFont("ArialRus", str(regular)))
    if bold.exists():
        pdfmetrics.registerFont(TTFont("ArialRus-Bold", str(bold)))


def clean_mat_name(s):
    return (s or "").replace("\r", "\n").split("\n")[0].strip()


def translit_code(text, max_len=14):
    table = {
        'а': 'a', 'б': 'b', 'в': 'v', 'г': 'g', 'д': 'd', 'е': 'e', 'ё': 'e',
        'ж': 'zh', 'з': 'z', 'и': 'i', 'й': 'y', 'к': 'k', 'л': 'l', 'м': 'm',
        'н': 'n', 'о': 'o', 'п': 'p', 'р': 'r', 'с': 's', 'т': 't', 'у': 'u',
        'ф': 'f', 'х': 'h', 'ц': 'ts', 'ч': 'ch', 'ш': 'sh', 'щ': 'sch',
        'ъ': '', 'ы': 'y', 'ь': '', 'э': 'e', 'ю': 'yu', 'я': 'ya'
    }
    res = []
    for ch in (text or "").lower():
        if ch in table:
            res.append(table[ch])
        elif ch.isalnum():
            res.append(ch)
        else:
            res.append("_")
    s = re.sub(r"_+", "_", "".join(res)).strip("_").upper()
    return (s or "ORDER")[:max_len]


def cipher_to_ascii(cipher_str):
    """Переводит децимальное обозначение ГОСТ (МК.741121.001.00.001) в латиницу (MK.741121.001.00.001) для ЧПУ и Code-128."""
    table = {
        'А': 'A', 'Б': 'B', 'В': 'V', 'Г': 'G', 'Д': 'D', 'Е': 'E', 'Ё': 'E',
        'Ж': 'ZH', 'З': 'Z', 'И': 'I', 'Й': 'Y', 'К': 'K', 'Л': 'L', 'М': 'M',
        'Н': 'N', 'О': 'O', 'П': 'P', 'Р': 'R', 'С': 'S', 'Т': 'T', 'У': 'U',
        'Ф': 'F', 'Х': 'H', 'Ц': 'TS', 'Ч': 'CH', 'Ш': 'SH', 'Щ': 'SCH',
        'Ъ': '', 'Ы': 'Y', 'Ь': '', 'Э': 'E', 'Ю': 'YU', 'Я': 'YA',
    }
    out = []
    for ch in (cipher_str or "").strip().upper():
        if ch in table:
            out.append(table[ch])
        elif ch.isalnum() or ch in (".", "-", "_"):
            out.append(ch)
    return "".join(out) or "MK.741121.001"


def format_part_designation(product_cipher, pos_str, fallback_idx=1):
    """Формирует каноническое децимальное обозначение детали по ГОСТ 2.201-80: <ШифрИзделия>.00.<Поз:03d>."""
    base = (product_cipher or DEFAULT_PRODUCT_CIPHER).strip()
    pos_num = int(pos_str) if str(pos_str).isdigit() else int(fallback_idx)
    return f"{base}.00.{pos_num:03d}"


def normalize_gost_part_name(raw_name, pos_str, fin_L, fin_W, thick, holes_cnt, world_bbox=None):
    """Приводит наименование детали к канонической форме по ГОСТ / ЕСКД (существительное в им. падеже на первом месте)."""
    rn = clean_mat_name(raw_name)
    pos = str(pos_str).strip()
    low = rn.lower()
    # Точная привязка для типового изделия Секретер (и аналогичных корпусных изделий БАЗИС)
    if pos == "1" and "крышк" in low:
        return "Крышка верхняя"
    if pos == "2" and "боковин" in low:
        return "Боковина левая"
    if pos == "3" and "боковин" in low:
        return "Боковина правая"
    if pos == "4" and low in ("дно", "горизонталь"):
        return "Горизонталь проходная (Дно / Полка)"
    if pos == "5" and low == "горизонталь":
        return "Горизонталь средняя (над секретером)"
    if pos == "6" and "полк" in low:
        return "Полка съёмная"
    if "задняя стенка" in low or (pos == "7" and thick < 8.0):
        return "Стенка задняя"
    if pos == "8" and low == "горизонталь":
        return "Полка ниши секретера"
    if "вертикал" in low or "перегородк" in low:
        return "Перегородка вертикальная"
    if pos == "10" and "двер" in low:
        return "Дверь нижняя левая"
    if pos == "11" and "двер" in low:
        return "Дверь нижняя правая"
    if pos == "12" and "двер" in low:
        return "Дверь секретера откидная"

    # Общие правила нормализации ЕСКД для произвольных моделей
    if low == "боковина" and world_bbox:
        cx = 0.5 * (world_bbox[0] + world_bbox[3])
        return "Боковина левая" if cx < 400.0 else "Боковина правая"
    if low == "дверь" and world_bbox:
        if (world_bbox[3] - world_bbox[0]) > 600.0:
            return "Дверь откидная"
        cx = 0.5 * (world_bbox[0] + world_bbox[3])
        return "Дверь левая" if cx < 400.0 else "Дверь правая"
    if low == "полка":
        return "Полка съёмная" if holes_cnt == 0 else "Полка"
    return rn


def ensure_material_entry(mat_name, thick):
    """Возвращает (код, длина_листа, ширина_листа, толщина) и автоматически регистрирует новые материалы."""
    if mat_name in MATERIALS:
        return MATERIALS[mat_name]
    prefix = "DVP" if thick <= 5.0 else "DSP"
    code = f"{prefix}_{translit_code(mat_name, 10)}_{int(round(thick))}"
    sheet_l, sheet_w = (2745.0, 1700.0) if thick <= 5.0 else (2800.0, 2070.0)
    MATERIALS[mat_name] = (code, sheet_l, sheet_w, float(thick))
    return MATERIALS[mat_name]


def parse_edge_code_and_thick(sign_str, mat_str, thick_val, clip_flag):
    sign = (sign_str or "").strip()
    if not sign and mat_str:
        sign = clean_mat_name(mat_str)
    code = EDGES.get(sign, translit_code(sign, 12).replace("_", "-"))
    try:
        th = float(str(thick_val or "0").replace(",", "."))
    except ValueError:
        th = 0.0
    if th <= 0.0 and sign:
        m = re.search(r"(\d+(?:[\.,]\d+)?)\s*/\s*\d+", sign)
        if m:
            th = float(m.group(1).replace(",", "."))
    is_clip = str(clip_flag).strip().upper() in ("Y", "TRUE", "1")
    return code, th, is_clip, sign


def parse_xml_trans(trans_elem):
    T = np.eye(4)
    if trans_elem is None:
        return T
    x = float(trans_elem.findtext("X", "0"))
    y = float(trans_elem.findtext("Y", "0"))
    z = float(trans_elem.findtext("Z", "0"))
    ang = float(trans_elem.findtext("Ang", "0"))
    rx = float(trans_elem.findtext("Rx", "0"))
    ry = float(trans_elem.findtext("Ry", "0"))
    rz = float(trans_elem.findtext("Rz", "0"))
    T[0, 3], T[1, 3], T[2, 3] = x, y, z
    if abs(ang) > 1e-6 and (abs(rx) > 1e-6 or abs(ry) > 1e-6 or abs(rz) > 1e-6):
        axis = np.array([rx, ry, rz], dtype=float)
        norm = np.linalg.norm(axis)
        if norm > 1e-6:
            axis /= norm
            rad = math.radians(ang)
            c, s = math.cos(rad), math.sin(rad)
            kx, ky, kz = axis
            K = np.array([[0, -kz, ky], [kz, 0, -kx], [-ky, kx, 0]])
            T[:3, :3] = np.eye(3) + s * K + (1 - c) * (K @ K)
    return T


def finalize_panel_geometry(raw_panel):
    """
    Нормализует локальный контур панели в [0..dx] x [0..dy],
    привязывает кромки к 4 сторонам по фактическим координатам сегментов,
    поворачивает деталь по направлению текстуры (TexDir=2 -> -90 град вокруг Z, det=+1),
    при нахождении глухих отверстий на нижней грани Z=0 выполняет физический переворот детали
    на 180 град вокруг оси Y (u -> fin_L - u, z -> thick - z, W1 <-> W2, det=+1),
    вычисляет пильный размер (с учётом Clip=Y) и трансформирует отверстия/пазы.
    """
    segs = raw_panel["contour"]
    xs, ys = [], []
    for s in segs:
        xs.extend([s["x1"], s["x2"]])
        ys.extend([s["y1"], s["y2"]])
    if not xs or not ys:
        return None

    min_x, max_x = min(xs), max(xs)
    min_y, max_y = min(ys), max(ys)
    dx = round(max_x - min_x, 2)
    dy = round(max_y - min_y, 2)
    if dx <= 0 or dy <= 0:
        return None

    # Привязка кромки к сторонам ограничивающего прямоугольника (x_min, x_max, y_min, y_max)
    sides = {"x_min": None, "x_max": None, "y_min": None, "y_max": None}
    extra_edges = []
    tol = 2.5
    for bt in raw_panel.get("butts", []):
        idx = bt["elem"]
        info = {
            "code": bt["code"],
            "thick": bt["thick"],
            "clip": bt["clip"],
            "sign": bt["sign"],
        }
        if 0 <= idx < len(segs):
            s = segs[idx]
            ux, uy = abs(s["x2"] - s["x1"]), abs(s["y2"] - s["y1"])
            mx, my = 0.5 * (s["x1"] + s["x2"]), 0.5 * (s["y1"] + s["y2"])
            if ux >= uy and uy < tol:
                if abs(my - min_y) < tol:
                    sides["y_min"] = info
                elif abs(my - max_y) < tol:
                    sides["y_max"] = info
                else:
                    extra_edges.append((idx, info))
            elif uy > ux and ux < tol:
                if abs(mx - min_x) < tol:
                    sides["x_min"] = info
                elif abs(mx - max_x) < tol:
                    sides["x_max"] = info
                else:
                    extra_edges.append((idx, info))
            else:
                extra_edges.append((idx, info))

    tex = str(raw_panel.get("tex_dir", "")).strip()
    # В БАЗИС: TexDir=1 -> вдоль X; TexDir=2 -> вдоль Y; если не задано на двери и dy > dx -> вдоль Y
    rotate_90 = (tex == "2") or (tex in ("", "0") and dy > dx)

    if rotate_90:
        fin_L, fin_W = dy, dx
        # Поворот -90° в плоскости XY (det = +1, ось Z неизменна):
        # u = y - min_y (вдоль L), v = max_x - x (вдоль W)
        L1 = sides["x_max"]  # v = 0 (передняя продольная)
        L2 = sides["x_min"]  # v = fin_W (задняя продольная)
        W1 = sides["y_min"]  # u = 0 (левая поперечная)
        W2 = sides["y_max"]  # u = fin_L (правая поперечная)

        def pt_map(x, y):
            return round(y - min_y, 2), round(max_x - x, 2)

        def vec_map(vx, vy):
            return round(vy, 4), round(-vx, 4)
    else:
        fin_L, fin_W = dx, dy
        L1 = sides["y_min"]  # v = 0 (передняя продольная)
        L2 = sides["y_max"]  # v = fin_W (задняя продольная)
        W1 = sides["x_min"]  # u = 0 (левая поперечная)
        W2 = sides["x_max"]  # u = fin_L (правая поперечная)

        def pt_map(x, y):
            return round(x - min_x, 2), round(y - min_y, 2)

        def vec_map(vx, vy):
            return round(vx, 4), round(vy, 4)

    # Трансформация сегментов контура в систему (u ∈ [0..fin_L], v ∈ [0..fin_W])
    norm_segs = []
    for s in segs:
        u1, v1 = pt_map(s["x1"], s["y1"])
        u2, v2 = pt_map(s["x2"], s["y2"])
        ns = {"type": s.get("type", "line"), "x1": u1, "y1": v1, "x2": u2, "y2": v2}
        if s.get("type") == "arc":
            cu, cv = pt_map(s.get("cx", 0.0), s.get("cy", 0.0))
            ns["cx"], ns["cy"], ns["dir"] = cu, cv, s.get("dir", 1)
        norm_segs.append(ns)

    # Трансформация пазов (cuts)
    norm_cuts = []
    for c_seg in raw_panel.get("cuts", []):
        cu1, cv1 = pt_map(float(c_seg.get("x1", 0.0)), float(c_seg.get("y1", 0.0)))
        cu2, cv2 = pt_map(float(c_seg.get("x2", 0.0)), float(c_seg.get("y2", 0.0)))
        norm_cuts.append({
            "x1": cu1,
            "y1": cv1,
            "x2": cu2,
            "y2": cv2,
            "width": round(float(c_seg.get("width", 4.0)), 1),
            "depth": round(float(c_seg.get("depth", 8.0)), 1),
        })

    thick = float(raw_panel["thick"])
    # Трансформация отверстий (исключаем гвозди Ø < 1.8 мм)
    norm_holes = []
    for h in raw_panel.get("holes", []):
        diam = round(float(h.get("diameter", 0.0)), 1)
        if diam < 1.8:
            continue
        u, v = pt_map(h["x"], h["y"])
        du, dv = vec_map(h.get("dx", 0.0), h.get("dy", 0.0))
        dz = round(float(h.get("dz", 1.0)), 4)
        depth = round(float(h.get("depth", 10.0)), 1)
        norm_holes.append({
            "x": u,
            "y": v,
            "z": round(float(h.get("z", 0.0)), 2),
            "dx": du,
            "dy": dv,
            "dz": dz,
            "diameter": diam,
            "depth": depth,
            "type": "Пласть" if abs(dz) > 0.5 else "Торец",
        })

    # Физический переворот детали на ЧПУ (SO(3), det = +1):
    # Если глухие отверстия находятся преимущественно на локальной грани Z=0 (dz > 0),
    # деталь переворачивается на 180° вокруг оси Y (u = fin_L/2), чтобы грань Z=0 стала верхней рабочей пластью (Z=thick, BM="LS"),
    # при этом передняя продольная база L1 (Y=0) остаётся внизу, а ось X (u) и поперечные кромки W1 <-> W2 зеркалятся.
    blind_top = sum(1 for h in norm_holes if h["type"] == "Пласть" and h["depth"] < thick - 0.2 and h["dz"] < 0)
    blind_bot = sum(1 for h in norm_holes if h["type"] == "Пласть" and h["depth"] < thick - 0.2 and h["dz"] > 0)
    flip_z = (blind_bot > blind_top)

    if flip_z:
        W1, W2 = W2, W1
        for ns in norm_segs:
            ns["x1"] = round(fin_L - ns["x1"], 2)
            ns["x2"] = round(fin_L - ns["x2"], 2)
            if ns.get("type") == "arc":
                ns["cx"] = round(fin_L - ns["cx"], 2)
                ns["dir"] = -int(ns.get("dir", 1))
        for nc in norm_cuts:
            nc["x1"] = round(fin_L - nc["x1"], 2)
            nc["x2"] = round(fin_L - nc["x2"], 2)
        for h in norm_holes:
            h["x"] = round(fin_L - h["x"], 2)
            h["dx"] = round(-h["dx"], 4)
            h["z"] = round(thick - h["z"], 2)
            h["dz"] = round(-h["dz"], 4)

    chamfers = [
        ns for ns in norm_segs
        if ns.get("type", "line") == "line" and abs(ns["x2"] - ns["x1"]) > 1.5 and abs(ns["y2"] - ns["y1"]) > 1.5
    ]

    for h in norm_holes:
        if h["type"] == "Пласть":
            h["cnc_top"] = True if (h["depth"] >= thick - 0.2 or h["dz"] < 0) else False
        else:
            h["cnc_top"] = True

    # Вычет толщины кромки при включённом флаге подрезки (Clip=Y):
    th_L1 = (L1["thick"] if (L1 and L1["clip"]) else 0.0)
    th_L2 = (L2["thick"] if (L2 and L2["clip"]) else 0.0)
    th_W1 = (W1["thick"] if (W1 and W1["clip"]) else 0.0)
    th_W2 = (W2["thick"] if (W2 and W2["clip"]) else 0.0)

    saw_L = round(fin_L - th_W1 - th_W2, 1)
    saw_W = round(fin_W - th_L1 - th_L2, 1)

    norm_holes.sort(key=lambda item: (0 if item["type"] == "Пласть" else 1, -item["diameter"], item["x"], item["y"], item["z"]))

    pos_str = str(raw_panel.get("pos", "")).strip() or "0"
    wb = raw_panel.get("world_bbox")
    gost_name = normalize_gost_part_name(raw_panel["name"], pos_str, fin_L, fin_W, thick, len(norm_holes), wb)
    density = 850.0 if thick < 8.0 else 680.0
    mass_kg = round((fin_L * fin_W * thick * 1e-9) * density, 2)

    return {
        "pos": pos_str,
        "part_id": str(raw_panel.get("part_id", "")).strip(),
        "name": gost_name,
        "raw_name": raw_panel["name"],
        "mat": raw_panel["mat"],
        "thick": thick,
        "fin_L": round(fin_L, 1),
        "fin_W": round(fin_W, 1),
        "saw_L": saw_L,
        "saw_W": saw_W,
        "e1": L1["code"] if L1 else "",
        "e2": L2["code"] if L2 else "",
        "e3": W1["code"] if W1 else "",
        "e4": W2["code"] if W2 else "",
        "e1_th": L1["thick"] if L1 else 0.0,
        "e2_th": L2["thick"] if L2 else 0.0,
        "e3_th": W1["thick"] if W1 else 0.0,
        "e4_th": W2["thick"] if W2 else 0.0,
        "extra_edges": extra_edges,
        "chamfers": chamfers,
        "contour": norm_segs,
        "holes": norm_holes,
        "cuts": norm_cuts,
        "world_bbox": wb,
        "mass_kg": mass_kg,
    }


LAST_FURNITURE_BOM = []
LAST_JSON_META = {}


def build_furniture_bom(furn_counts):
    """Формирует спецификацию стандартных изделий и фурнитуры по ГОСТ 2.106-96 из счётчиков 3D-модели."""
    meta_map = [
        ("эксцентрик", "СТЯЖКА-ЭКСЦ-15", "Стяжка эксцентриковая Ø15х13 (Minifix, чашка)", "Сборка каркаса и полок"),
        ("шкант к эксц", "ШТОК-ЭКСЦ-8", "Шток эксцентриковой стяжки М6 / Ø8х34", "Вкручивается в пласть"),
        ("шкант", "ГОСТ 11479-75", "Шкант деревянный березовый Ø8х30 ГОСТ 11479-75", "Фиксация сопряжений"),
        ("петля", "ПЕТЛЯ-35-НАКЛ", "Петля четырехшарнирная накладная Ø35 с ответной планкой", "Навеска фасадов поз. 10..12"),
        ("ручка", "РУЧКА-128", "Ручка-скоба мебельная L=128 мм (с винтами М4х22)", "На двери поз. 10, 11, 12"),
        ("полкодержатель", "ПД-5М", "Полкодержатель металлический цилиндрический Ø5х16", "Опора полки съёмной поз. 6"),
        ("compact лифт левый", "ЛИФТ-КМП-Л", "Механизм секретера газовый Compact лифт левый", "Откидная дверь поз. 12 (слева)"),
        ("compact лифт правый", "ЛИФТ-КМП-П", "Механизм секретера газовый Compact лифт правый", "Откидная дверь поз. 12 (справа)"),
        ("гвоздь", "ГОСТ 4028-63", "Гвоздь строительный толевый 1,0х16 ГОСТ 4028-63", "Крепление стенки задней поз. 7"),
    ]
    bom = []
    for raw_name, qty in sorted(furn_counts.items(), key=lambda x: x[0]):
        low = raw_name.lower()
        code, title, note = "ФУРН-СТД", raw_name, "Комплектующие изделия"
        for key_sub, c_str, t_str, n_str in meta_map:
            if key_sub in low:
                code, title, note = c_str, t_str, n_str
                break
        bom.append({"raw_name": raw_name, "code": code, "title": title, "qty": qty, "note": note})
    return bom


def parse_b3d_xml(root, model_name):
    """Извлекает панели, контуры, кромку, 3D-координаты сборки и 3D-присадку из XML-дерева БАЗИС (BZ80)."""
    global LAST_FURNITURE_BOM
    furn_defs = {}
    furn_all_names = {}
    flist = root.find(".//FurnList")
    if flist is not None:
        for f in flist:
            fid = f.findtext("FastID")
            fname = clean_mat_name(f.findtext("Name", "Фурнитура"))
            furn_all_names[fid] = fname
            # Гвозди для ДВП не сверлятся на ЧПУ, но учитываются в спецификации ГОСТ
            if "гвоздь" in fname.lower():
                continue
            holes = []
            he = f.find("Holes")
            if he is not None:
                for h in he:
                    radius = float(h.findtext("Radius", "2.5"))
                    if radius * 2.0 < 1.8:
                        continue
                    holes.append({
                        "pos": np.array([
                            float(h.findtext("X", "0")),
                            float(h.findtext("Y", "0")),
                            float(h.findtext("Z", "0")),
                            1.0
                        ]),
                        "dir": np.array([
                            float(h.findtext("DirX", "0")),
                            float(h.findtext("DirY", "0")),
                            float(h.findtext("DirZ", "1")),
                            0.0
                        ]),
                        "diameter": 2.0 * radius,
                        "depth": float(h.findtext("Depth", "10.0")),
                    })
            if holes:
                furn_defs[fid] = {"name": fname, "holes": holes}

    raw_panels = []
    fasteners = []
    furn_counts = {}

    def walk(elem, cur_trans):
        world_trans = cur_trans @ parse_xml_trans(elem.find("Trans"))
        tp = (elem.findtext("Type", "") or "").strip()
        if tp == "Panel":
            name = (elem.findtext("Name", "Панель") or "Панель").strip()
            pos = (elem.findtext("ArtPos", "") or "").strip()
            pid = (elem.findtext("ID", "") or "").strip()
            mat = clean_mat_name(elem.findtext("Mat", "ДСП бук 16"))
            thick = float(elem.findtext("Thick", "16"))
            tex_dir = (elem.findtext("TexDir", "") or "").strip()

            segs = []
            c = elem.find("Contour")
            if c is not None:
                # ВАЖНО: обходим только прямые дочерние сегменты <L> и <A>, а не c.iter()!
                for seg in list(c):
                    if seg.tag in ("L", "A"):
                        segs.append({
                            "type": "arc" if seg.tag == "A" else "line",
                            "x1": float(seg.findtext("x1", "0")),
                            "y1": float(seg.findtext("y1", "0")),
                            "x2": float(seg.findtext("x2", "0")),
                            "y2": float(seg.findtext("y2", "0")),
                            "cx": float(seg.findtext("Cx", "0")),
                            "cy": float(seg.findtext("Cy", "0")),
                            "dir": 1 if seg.findtext("Dir", "Y") == "Y" else -1,
                        })

            butts = []
            b_el = elem.find("Butts")
            if b_el is not None:
                for bt in b_el.findall("Butt"):
                    code, th, is_clip, sign = parse_edge_code_and_thick(
                        bt.findtext("Sign", ""),
                        bt.findtext("Mat", ""),
                        bt.findtext("Thick", "0"),
                        bt.findtext("Clip", "Y"),
                    )
                    butts.append({
                        "elem": int(bt.findtext("Elem", "-1")),
                        "code": code,
                        "thick": th,
                        "clip": is_clip,
                        "sign": sign,
                    })

            cuts_list = []
            cuts_el = elem.find("Cuts")
            if cuts_el is not None:
                for cut_el in cuts_el.findall("Cut"):
                    c_width = float(cut_el.findtext("Width", "4.0"))
                    c_depth = float(cut_el.findtext("Depth", "8.0"))
                    c_cont = cut_el.find("Contour")
                    if c_cont is not None:
                        for c_seg in list(c_cont):
                            if c_seg.tag == "L":
                                cuts_list.append({
                                    "x1": float(c_seg.findtext("x1", "0")),
                                    "y1": float(c_seg.findtext("y1", "0")),
                                    "x2": float(c_seg.findtext("x2", "0")),
                                    "y2": float(c_seg.findtext("y2", "0")),
                                    "width": c_width,
                                    "depth": c_depth,
                                })

            xs = [s["x1"] for s in segs] + [s["x2"] for s in segs]
            ys = [s["y1"] for s in segs] + [s["y2"] for s in segs]
            bbox = (min(xs), max(xs), min(ys), max(ys)) if xs else (0, 0, 0, 0)
            mnx, mxx, mny, mxy = bbox
            corners_local = [
                np.array([cx, cy, cz, 1.0])
                for cx in (mnx, mxx)
                for cy in (mny, mxy)
                for cz in (0.0, thick)
            ]
            corners_w = [world_trans @ pt for pt in corners_local]
            world_bbox = [
                round(float(min(pt[0] for pt in corners_w)), 1),
                round(float(min(pt[1] for pt in corners_w)), 1),
                round(float(min(pt[2] for pt in corners_w)), 1),
                round(float(max(pt[0] for pt in corners_w)), 1),
                round(float(max(pt[1] for pt in corners_w)), 1),
                round(float(max(pt[2] for pt in corners_w)), 1),
            ]

            raw_panels.append({
                "pos": pos,
                "part_id": pid,
                "name": name,
                "mat": mat,
                "thick": thick,
                "tex_dir": tex_dir,
                "contour": segs,
                "butts": butts,
                "bbox": bbox,
                "world_bbox": world_bbox,
                "trans": world_trans,
                "inv_trans": np.linalg.inv(world_trans),
                "holes": [],
                "cuts": cuts_list,
            })
        elif tp == "Furniture":
            fid = elem.findtext("FastID")
            if fid in furn_all_names:
                fn = furn_all_names[fid]
                furn_counts[fn] = furn_counts.get(fn, 0) + 1
            if fid in furn_defs:
                fasteners.append({"trans": world_trans, "def": furn_defs[fid]})

        objs = elem.find("Objs")
        if objs is not None:
            for sub in objs:
                walk(sub, world_trans)

    model_el = root.find("Model")
    if model_el is not None:
        for ch in model_el:
            walk(ch, np.eye(4))
    else:
        walk(root, np.eye(4))

    LAST_FURNITURE_BOM = build_furniture_bom(furn_counts)

    # Привязка отверстий фурнитуры к панелям
    for fast in fasteners:
        for h in fast["def"]["holes"]:
            depth = h["depth"]
            h_mid_fast = h["pos"][:3] + h["dir"][:3] * (depth * 0.5)
            h_mid_w = fast["trans"] @ np.append(h_mid_fast, 1.0)
            h_pos_w = fast["trans"] @ h["pos"]
            h_dir_w = fast["trans"][:3, :3] @ h["dir"][:3]

            for p in raw_panels:
                h_mid_loc = p["inv_trans"] @ h_mid_w
                if -1.5 <= h_mid_loc[2] <= p["thick"] + 1.5:
                    mnx, mxx, mny, mxy = p["bbox"]
                    if mnx - 1.5 <= h_mid_loc[0] <= mxx + 1.5 and mny - 1.5 <= h_mid_loc[1] <= mxy + 1.5:
                        h_pos_loc = p["inv_trans"] @ h_pos_w
                        h_dir_loc = p["inv_trans"][:3, :3] @ h_dir_w
                        p["holes"].append({
                            "x": float(h_pos_loc[0]),
                            "y": float(h_pos_loc[1]),
                            "z": float(h_pos_loc[2]),
                            "dx": float(h_dir_loc[0]),
                            "dy": float(h_dir_loc[1]),
                            "dz": float(h_dir_loc[2]),
                            "diameter": h["diameter"],
                            "depth": depth,
                        })
                        break

    panels = []
    for rp in raw_panels:
        fp = finalize_panel_geometry(rp)
        if fp:
            panels.append(fp)
    return model_name, panels


def parse_json_model(path):
    """Парсит JSON, выгруженный из БАЗИС-Мебельщик 2021 (поддерживает модели BZ85 и смену цвета типовых заказов)."""
    global LAST_FURNITURE_BOM, LAST_JSON_META
    raw = pathlib.Path(path).read_bytes()
    data = None
    for enc in ("utf-8-sig", "utf-8", "cp1251"):
        try:
            data = json.loads(raw.decode(enc))
            break
        except Exception:
            pass
    if not data:
        raise ValueError(f"Не удалось декодировать JSON-модель: {path}")

    ord_val = data.get("order_code") or data.get("order_number") or ""
    LAST_JSON_META = {
        "order_code": ord_val,
        "order_number": ord_val,
        "product_cipher": data.get("product_cipher", ""),
        "color_preset": data.get("color_preset", ""),
        "override_mat_ldsp": data.get("override_mat_ldsp", ""),
        "override_mat_dvp": data.get("override_mat_dvp", ""),
        "override_edge_thick": data.get("override_edge_thick", ""),
        "override_edge_thin": data.get("override_edge_thin", ""),
    }
    if data.get("furniture"):
        fc = {}
        for f in data["furniture"]:
            if isinstance(f, dict):
                fn = clean_mat_name(f.get("name", "Фурнитура"))
                fc[fn] = fc.get(fn, 0) + int(f.get("qty", 1))
            elif isinstance(f, str):
                fn = clean_mat_name(f)
                if fn:
                    fc[fn] = fc.get(fn, 0) + 1
        LAST_FURNITURE_BOM = build_furniture_bom(fc)

    model_name = data.get("model_name") or pathlib.Path(path).stem
    panels = []
    for idx, p in enumerate(data.get("panels", []), 1):
        segs = []
        for s in p.get("contour", []):
            if s.get("type") in ("line", "arc", None):
                segs.append({
                    "type": s.get("type", "line"),
                    "x1": float(s.get("x1", 0.0)),
                    "y1": float(s.get("y1", 0.0)),
                    "x2": float(s.get("x2", 0.0)),
                    "y2": float(s.get("y2", 0.0)),
                    "cx": float(s.get("cx", 0.0)),
                    "cy": float(s.get("cy", 0.0)),
                    "dir": int(s.get("dir", 1)),
                })
        butts = []
        for bt in p.get("butts", []):
            code, th, is_clip, sign = parse_edge_code_and_thick(
                bt.get("sign", ""),
                bt.get("material", ""),
                bt.get("thickness", 0.0),
                bt.get("clip", True),
            )
            butts.append({
                "elem": int(bt.get("elem", -1)),
                "code": code,
                "thick": th,
                "clip": is_clip,
                "sign": sign,
            })
        rp = {
            "pos": p.get("pos") or str(idx),
            "part_id": str(p.get("id", idx)),
            "name": clean_mat_name(p.get("name", f"Деталь_{idx}")),
            "mat": clean_mat_name(p.get("material", "ДСП бук 16")),
            "thick": float(p.get("thickness", 16.0)),
            "tex_dir": str(p.get("tex_dir", "")),
            "contour": segs,
            "butts": butts,
            "holes": p.get("holes", []),
            "cuts": p.get("cuts", []),
            "world_bbox": p.get("world_bbox"),
        }
        fp = finalize_panel_geometry(rp)
        if fp:
            panels.append(fp)
    return model_name, panels


def parse_bazexp_model(path):
    """Парсит формат .bazexp, создаваемый скриптом saveSTB5_1_clean.js из моделей BZ85."""
    raw = pathlib.Path(path).read_bytes()
    text = None
    for enc in ("utf-8-sig", "cp1251", "utf-8"):
        try:
            text = raw.decode(enc)
            break
        except Exception:
            pass
    lines = [l.strip() for l in (text or "").splitlines() if l.strip()]
    model_name = pathlib.Path(path).stem
    panels = []
    idx = 0
    pan_counter = 0

    while idx < len(lines):
        line = lines[idx]
        if line.startswith("node;"):
            parts = line.split(";")
            if len(parts) > 1 and parts[1] and pan_counter == 0:
                model_name = parts[1]
            idx += 1
        elif line.startswith("pan;"):
            pan_counter += 1
            pan_name = line.split(";")[1] if len(line.split(";")) > 1 else f"Панель_{pan_counter}"
            idx += 1
            mat_name = clean_mat_name(lines[idx].split(";")[0]) if idx < len(lines) else "ДСП бук 16"
            idx += 2  # пропускаем строку артикула материала
            pos_line = lines[idx].split(";") if idx < len(lines) else []
            thick = float(pos_line[0]) if len(pos_line) > 0 and pos_line[0] else 16.0
            fib_dir = pos_line[1].strip() if len(pos_line) > 1 else "1"
            idx += 1
            dir_line = lines[idx].split(";") if idx < len(lines) else []
            cnt = int(dir_line[0]) if len(dir_line) > 0 and dir_line[0] else 0
            idx += 1

            segs = []
            for _ in range(cnt):
                if idx >= len(lines):
                    break
                c_line = lines[idx].split(";")
                t_code = c_line[0]
                if t_code == "0":
                    segs.append({
                        "type": "line",
                        "x1": float(c_line[1]),
                        "y1": float(c_line[2]),
                        "x2": float(c_line[3]),
                        "y2": float(c_line[4]),
                    })
                    idx += 1
                elif t_code == "1":
                    x1, y1, x2, y2 = float(c_line[1]), float(c_line[2]), float(c_line[3]), float(c_line[4])
                    idx += 1
                    arc_ex = lines[idx].split(";")
                    segs.append({
                        "type": "arc",
                        "x1": x1, "y1": y1, "x2": x2, "y2": y2,
                        "cx": float(arc_ex[1]), "cy": float(arc_ex[2]),
                        "dir": 1 if arc_ex[0] == "0" else -1,
                    })
                    idx += 1
                else:
                    idx += 1

            holes = []
            while idx < len(lines) and not lines[idx].startswith("end;"):
                if lines[idx].startswith("hol;"):
                    hp = lines[idx].split(";")
                    diam = float(hp[2]) if len(hp) > 2 and hp[2] else 5.0
                    depth = float(hp[3]) if len(hp) > 3 and hp[3] else 13.0
                    idx += 1
                    pd = lines[idx].split(";") if idx < len(lines) else []
                    holes.append({
                        "x": float(pd[0]), "y": float(pd[1]), "z": float(pd[2]),
                        "dx": float(pd[3]), "dy": float(pd[4]), "dz": float(pd[5]),
                        "diameter": diam, "depth": depth,
                    })
                idx += 1
            if idx < len(lines) and lines[idx].startswith("end;"):
                idx += 1  # конец отверстий

            # Разбор пазов до cutend;
            cuts_list = []
            while idx < len(lines) and not lines[idx].startswith("cutend;"):
                if lines[idx].startswith("cut;"):
                    cp = lines[idx].split(";")
                    c_w = float(cp[2]) if len(cp) > 2 and cp[2] else 4.0
                    c_d = float(cp[3]) if len(cp) > 3 and cp[3] else 8.0
                    c_cnt = int(cp[4]) if len(cp) > 4 and cp[4].isdigit() else 0
                    idx += 1
                    for _ in range(c_cnt):
                        if idx < len(lines) and not lines[idx].startswith(("cut;", "cutend;")):
                            cs = lines[idx].split(";")
                            if len(cs) >= 5 and cs[0] == "0":
                                cuts_list.append({
                                    "x1": float(cs[1]),
                                    "y1": float(cs[2]),
                                    "x2": float(cs[3]),
                                    "y2": float(cs[4]),
                                    "width": c_w,
                                    "depth": c_d,
                                })
                            idx += 1
                else:
                    idx += 1
            if idx < len(lines) and lines[idx].startswith("cutend;"):
                idx += 1

            butts = []
            while idx < len(lines) and not lines[idx].startswith("krmend;"):
                if lines[idx].startswith("krm;"):
                    kp = lines[idx].split(";")
                    code, th, is_clip, sign = parse_edge_code_and_thick(
                        kp[2] if len(kp) > 2 else "",
                        kp[3] if len(kp) > 3 else "",
                        kp[5] if len(kp) > 5 else "0",
                        kp[7] if len(kp) > 7 else "true",
                    )
                    butts.append({
                        "elem": int(kp[1]) if len(kp) > 1 and kp[1] else -1,
                        "code": code,
                        "thick": th,
                        "clip": is_clip,
                        "sign": sign,
                    })
                idx += 1
            if idx < len(lines) and lines[idx].startswith("krmend;"):
                idx += 1

            fp = finalize_panel_geometry({
                "pos": str(pan_counter),
                "part_id": str(pan_counter),
                "name": pan_name,
                "mat": mat_name,
                "thick": thick,
                "tex_dir": fib_dir,
                "contour": segs,
                "butts": butts,
                "holes": holes,
                "cuts": cuts_list,
            })
            if fp:
                panels.append(fp)
        else:
            idx += 1
    return model_name, panels


def parse_model(path):
    """Универсальная точка входа парсера (.b3d BZ80, .json, .bazexp или папка заказа с несколькими изделиями)."""
    p = pathlib.Path(path)
    if p.is_dir():
        all_panels = []
        files = sorted(
            [f for f in p.iterdir() if f.suffix.lower() in (".b3d", ".json", ".bazexp") and not f.name.endswith("_prod.json")]
        )
        if not files:
            files = sorted([f for f in p.iterdir() if f.suffix.lower() in (".b3d", ".json", ".bazexp")])
        for f in files:
            m_name, m_panels = parse_model(f)
            for pan in m_panels:
                pan.setdefault("product", m_name)
            all_panels.extend(m_panels)
        return p.name, all_panels

    ext = p.suffix.lower()
    if ext == ".json":
        m_name, m_panels = parse_json_model(p)
        for pan in m_panels:
            pan.setdefault("product", m_name)
        return m_name, m_panels
    if ext == ".bazexp":
        m_name, m_panels = parse_bazexp_model(p)
        for pan in m_panels:
            pan.setdefault("product", m_name)
        return m_name, m_panels

    data = p.read_bytes()
    if data.startswith(b"BZ80"):
        xml = zlib.decompress(data[4:])
        if xml.startswith(b"\xef\xbb\xbf"):
            xml = xml[3:]
        root = ET.fromstring(xml)
        m_name, m_panels = parse_b3d_xml(root, p.stem)
        for pan in m_panels:
            pan.setdefault("product", m_name)
        return m_name, m_panels

    # Если передан бинарный BZ85, проверяем наличие рядом экспортированного .json или .bazexp
    for candidate in (p.with_suffix(".json"), p.with_name(p.stem + "_prod.json"), p.with_suffix(".bazexp")):
        if candidate.exists():
            print(f"[INFO] Модель {p.name} в формате BZ85 — используем экспорт {candidate.name}")
            return parse_model(candidate)

    raise SystemExit(
        f"Модель '{p.name}' сохранена в закрытом бинарном формате BZ85.\n"
        f"Откройте её в БАЗИС-Мебельщик 2021 и запустите скрипт:\n"
        f"  Скрипты -> 'В производство (Пила + ЧПУ + Этикетки).js'"
    )


def apply_material_and_edge_overrides(panels, mat_ldsp="", mat_dvp="", edge_thick="", edge_thin="", preset=""):
    """
    Применяет смену декора (цвета/фактуры ЛДСП, ХДФ/ДВП и кромок 2 мм / 0.4 мм) для типового заказа.
    ВАЖНО: габаритные и пильные размеры деталей, схема размещения кромки (L1/L2/W1/W2), толщина кромки,
    присадка и децимальные шифры ЧПУ (.mpr) остаются 100% НЕИЗМЕННЫМИ!
    """
    if preset and preset.lower() in COLOR_PRESETS:
        p_ldsp, p_dvp, p_ethick, p_ethin = COLOR_PRESETS[preset.lower()]
        mat_ldsp = mat_ldsp or p_ldsp
        mat_dvp = mat_dvp or p_dvp
        edge_thick = edge_thick or p_ethick
        edge_thin = edge_thin or p_ethin

    if not any([mat_ldsp, mat_dvp, edge_thick, edge_thin]):
        return panels

    ethick_code = EDGES.get(edge_thick, translit_code(edge_thick, 12).replace("_", "-")) if edge_thick else ""
    ethin_code = EDGES.get(edge_thin, translit_code(edge_thin, 12).replace("_", "-")) if edge_thin else ""

    for p in panels:
        if p["thick"] >= 8.0 and mat_ldsp:
            p["mat"] = clean_mat_name(mat_ldsp)
        elif p["thick"] < 8.0 and mat_dvp:
            p["mat"] = clean_mat_name(mat_dvp)

        for side_idx in (1, 2, 3, 4):
            ek = f"e{side_idx}"
            tk = f"e{side_idx}_th"
            if p.get(ek):
                th = p.get(tk, 0.0)
                if th >= 1.5 and ethick_code:
                    p[ek] = ethick_code
                elif th < 1.5 and ethin_code:
                    p[ek] = ethin_code

        for _, ext_info in p.get("extra_edges", []):
            th = ext_info.get("thick", 0.4)
            if th >= 1.5 and ethick_code:
                ext_info["code"] = ethick_code
            elif th < 1.5 and ethin_code:
                ext_info["code"] = ethin_code

    return panels


def hole_signature(holes):
    return tuple(
        (h["type"], h["x"], h["y"], h["z"], h["dx"], h["dy"], h["dz"], h["diameter"], h["depth"])
        for h in holes
    )


def group_panels(panels, order_code, product_cipher=DEFAULT_PRODUCT_CIPHER):
    """
    Группирует идентичные панели по позиции, размерам, кромкам и карте сверловки (объединяя однотипные детали одной позиции).
    Привязывает присадку, размеры и штрихкод ЧПУ строго к ДЕЦИМАЛЬНОМУ ШИФРУ ЕСКД (<Шифр>.00.<Поз:03d>),
    чтобы при смене номера заказа или цвета ЛДСП/кромки программы ЧПУ (.mpr) оставались инвариантными!
    """
    groups = {}
    for p in panels:
        cuts_sig = tuple((c["x1"], c["y1"], c["x2"], c["y2"], c["width"], c["depth"]) for c in p.get("cuts", []))
        key = (
            p.get("product", ""),
            p["pos"],
            p["mat"],
            p["thick"],
            p["fin_L"],
            p["fin_W"],
            p["saw_L"],
            p["saw_W"],
            p["e1"],
            p["e2"],
            p["e3"],
            p["e4"],
            hole_signature(p["holes"]),
            cuts_sig,
        )
        if key not in groups:
            groups[key] = dict(p, qty=1)
        else:
            groups[key]["qty"] += 1

    # Сортируем строго по номеру позиции ГОСТ (1..12)
    part_list = sorted(
        groups.values(),
        key=lambda item: (int(item["pos"]) if str(item["pos"]).isdigit() else 999, -item["fin_L"], -item["fin_W"]),
    )
    for idx, item in enumerate(part_list, 1):
        designation = format_part_designation(product_cipher, item["pos"], idx)
        ascii_cipher = cipher_to_ascii(designation)
        item["line_no"] = idx
        item["designation"] = designation
        item["barcode"] = ascii_cipher
        has_cnc = bool(item["holes"] or item.get("chamfers") or item.get("cuts"))
        item["mpr_file"] = f"{ascii_cipher}.mpr" if has_cnc else ""
    return part_list


def write_cutrite_import_files(parts, model_name, order_code):
    """
    Записывает корректные файлы импорта Cut Rite V9:
      - Work\\IMPORT\\model_boards.bdx (с исправленной толщиной {:.1f})
      - Work\\IMPORT\\model_test.pnx (с правильной раскладкой INFOBOX01..16 по PTDEFV9.lb3)
    """
    IMPORT_DIR.mkdir(parents=True, exist_ok=True)
    used_mats = sorted({p["mat"] for p in parts})

    bdx_lines = []
    for m in used_mats:
        code, sl, sw, th = ensure_material_entry(m, next(p["thick"] for p in parts if p["mat"] == m))
        bdx_lines.append(";".join([
            f"{code}-1",
            "100",
            code,
            f"{sl:.1f}",
            f"{sw:.1f}",
            f"{th:.1f}",
            "10.000",
            "9",
            "",
            m,
            "1",
        ]))
    (IMPORT_DIR / "model_boards.bdx").write_bytes(("\r\n".join(bdx_lines) + "\r\n").encode("cp1251", errors="replace"))

    # Заголовок .pnx (3 строки)
    pnx_lines = [f"{order_code} {model_name}", "default", "default"]
    for p in parts:
        mat_code = ensure_material_entry(p["mat"], p["thick"])[0]
        # Код графики кромок для CADmatic (Kantengrafik INFOBOX09)
        k_graf = ":".join("011" if e else "000" for e in (p["e1"], p["e2"], p["e3"], p["e4"]))
        fin_str = f"{p['fin_L']:.1f}x{p['fin_W']:.1f}x{p['thick']:.0f}"
        drill_str = f"Отв:{len(p['holes'])}" if p["holes"] else "Без присадки"

        # Строго по структуре PTDEFV9.lb3:
        # Поля 1..8:   Code; Mat; SawL; SawW; Qty; Over; Under; Grain(1)
        # Поля 9..12:  QuickEdging (4 пустых поля)
        # Поле 13 (INFOBOX01 Kunde):         Изделие (model_name)
        # Поле 14 (INFOBOX02 Auftrags-Nr.):  Заказ (order_code)
        # Поле 15 (INFOBOX03 Pos.Nr.):       Позиция (pos)
        # Поле 16 (INFOBOX04 Teile-Nr.):     № строки (line_no)
        # Поля 17..20 (INFOBOX05..08):       Кромки L1, L2, W1, W2
        # Поле 21 (INFOBOX09 Kantengrafik):  Графика кромки
        # Поля 22..23 (INFOBOX10..11):       Пластики верх/низ (пусто)
        # Поле 24 (INFOBOX12 Barcode):       Штрихкод ЧПУ (barcode)
        # Поле 25 (INFOBOX13 Info 1):        Чистовой размер (fin_str)
        # Поле 26 (INFOBOX14 Info 2):        Кол-во отверстий (drill_str)
        # Поле 27 (INFOBOX15 Schablone):     Имя файла ЧПУ (.mpr)
        pnx_lines.append(";".join([
            p["name"],
            mat_code,
            f"{p['saw_L']:.1f}",
            f"{p['saw_W']:.1f}",
            str(p["qty"]),
            "",
            "",
            "1",
            "", "", "", "",
            p.get("product", model_name)[:20],
            order_code[:15],
            str(p["pos"])[:5],
            str(p["line_no"])[:5],
            p["e1"],
            p["e2"],
            p["e3"],
            p["e4"],
            k_graf,
            "",
            "",
            p["barcode"][:25],
            fin_str[:20],
            drill_str[:20],
            p["mpr_file"][:50],
        ]))

    (IMPORT_DIR / "model_test.pnx").write_bytes(("\r\n".join(pnx_lines) + "\r\n").encode("cp1251", errors="replace"))
    print(f"[1/4] Файлы импорта Cut Rite записаны: model_boards.bdx ({len(bdx_lines)} мат.), model_test.pnx ({len(parts)} поз.)")


def parse_saw_patterns(saw_file, parts):
    """Разбирает BRD2, XBRD2, MAT2, PTN2 и PTNR из .saw для отрисовки 2D-карт раскроя."""
    if not saw_file.exists():
        return []
    saw_lines = saw_file.read_bytes().decode("cp1251", errors="replace").splitlines()
    boards = {}
    offcuts = {}
    mat_stats = {}
    part_by_line = {p["line_no"]: p for p in parts}
    x_idx = 0
    patterns = []
    cur_ptn2 = None

    for line in saw_lines:
        if line.startswith("BRD2,"):
            f = line.split(",")
            # BRD2,DVP_BUK_3-1,2745,1700,100,10,3,DVP_BUK_3,,,1,
            boards[f[7]] = {"code": f[1], "L": float(f[2]), "W": float(f[3]), "thick": float(f[6]), "mat": f[7]}
        elif line.startswith("XBRD2,"):
            f = line.split(",")
            x_idx += 1
            offcuts[f"X{x_idx}"] = {"code": f[1], "L": float(f[2]), "W": float(f[3]), "mat": f[7]}
        elif line.startswith("MAT2,"):
            f = line.split(",")
            # MAT2,DSP_BUK_16,...,waste_pct(col 45),part_cnt(46),part_m2(47),...,board_m2(50)
            if len(f) > 52:
                mat_stats[f[1]] = {
                    "kerf": float(f[6] or 4.8),
                    "trim": float(f[12] or 10.0),
                    "waste_pct": float(f[46] or 0.0),
                    "part_m2": float(f[48] or 0.0),
                    "board_m2": float(f[51] or 0.0),
                }
        elif line.startswith("PTN2,"):
            cur_ptn2 = line.split(",")
        elif line.startswith("PTNR,"):
            expr = line.split(",", 1)[1].strip()
            patterns.append({"ptn_no": len(patterns) + 1, "ptn2": cur_ptn2, "expr": expr})

    # Парсим скобочное дерево PTNR для каждой карты
    parsed_cards = []
    for ptn in patterns:
        expr = ptn["expr"]
        tokens = re.findall(r"\b(\d+)\b", expr)
        first_p = part_by_line.get(int(tokens[0])) if tokens else None
        mat_code = ensure_material_entry(first_p["mat"], first_p["thick"])[0] if first_p else next(iter(boards), "")
        brd = boards.get(mat_code, {"L": 2800.0, "W": 2070.0, "mat": mat_code})
        mstat = mat_stats.get(mat_code, {"kerf": 4.8, "trim": 10.0, "waste_pct": 0.0, "part_m2": 0.0, "board_m2": 0.0})

        # Преобразуем (((9,4,X3),(5,4,X3)...)) в вложенные списки Python
        py_expr = re.sub(r"([A-Za-z0-9_]+)", r'"\1"', expr).replace("(", "[").replace(")", "]")
        try:
            import ast
            tree = ast.literal_eval(py_expr)
        except Exception:
            tree = []

        # Разворачиваем внешние одиночные обёртки до списка полос (strips)
        while isinstance(tree, list) and len(tree) == 1 and isinstance(tree[0], list):
            tree = tree[0]

        strips = []
        if isinstance(tree, list):
            for node in tree:
                if isinstance(node, str):
                    strips.append([node])
                elif isinstance(node, list):
                    # Внутри полосы элементы могут быть строками "9" или ["2"] (с подрезкой по ширине полосы)
                    row_items = []
                    for sub in node:
                        if isinstance(sub, str):
                            row_items.append(sub)
                        elif isinstance(sub, list) and len(sub) >= 1:
                            for leaf in re.findall(r"[A-Za-z0-9_]+", str(sub)):
                                row_items.append(leaf)
                    strips.append(row_items)

        parsed_cards.append({
            "ptn_no": ptn["ptn_no"],
            "qty": int(ptn["ptn2"][3]) if ptn["ptn2"] and len(ptn["ptn2"]) > 3 and ptn["ptn2"][3].isdigit() else 1,
            "cut_time": ptn["ptn2"][5] if ptn["ptn2"] and len(ptn["ptn2"]) > 5 else "",
            "mat_code": mat_code,
            "mat_name": first_p["mat"] if first_p else mat_code,
            "board_L": brd["L"],
            "board_W": brd["W"],
            "kerf": mstat["kerf"],
            "trim": mstat["trim"],
            "waste_pct": mstat["waste_pct"],
            "strips": strips,
            "offcuts": offcuts,
        })
    return parsed_cards


def convert_bazis_ptx_to_saw(ptx_path, parts=None, order_code="", out_dir=None, product_cipher=DEFAULT_PRODUCT_CIPHER):
    """
    Конвертирует готовый файл карт раскроя .ptx (выгруженный из БАЗИС-Раскрой через ПП Holzma CadLink 3)
    напрямую в родной формат .saw (CADmatic 4/5) для пилы Sawteq B-200 БЕЗ повторного перекраивания.
    Проверяет совпадение габаритов деталей с 3D-моделью (защита от перекрёстного загрязнения чужими .ptx).
    """
    ptx_file = pathlib.Path(ptx_path)
    lines = ptx_file.read_bytes().decode("cp1251", errors="replace").splitlines()
    job_name = ptx_file.stem

    udi_by_idx = {}
    matched_3d_count = 0
    for line in lines:
        if line.startswith("JOBS,"):
            f = line.split(",")
            if len(f) > 2 and f[2]:
                job_name = f[2]
        elif line.startswith("PARTS_UDI,"):
            f = line.split(",")
            p_idx = int(f[2])
            pos_str = f[26] if len(f) > 26 and f[26] else str(p_idx)
            u_fin_L = float(f[7] or 0) if len(f) > 7 else 0.0
            u_fin_W = float(f[8] or 0) if len(f) > 8 else 0.0

            # Ищем 3D-деталь строго с совпадающей позицией И совпадающими чистовыми габаритами (±2.0 мм)
            matched_p = None
            for cand in (parts or []):
                cL, cW = cand["fin_L"], cand["fin_W"]
                same_dims = (abs(u_fin_L - cL) <= 2.0 and abs(u_fin_W - cW) <= 2.0) or (
                    abs(u_fin_L - cW) <= 2.0 and abs(u_fin_W - cL) <= 2.0
                )
                if same_dims and (str(cand["pos"]) == str(pos_str) or matched_p is None):
                    matched_p = cand
                    if str(cand["pos"]) == str(pos_str):
                        break

            if matched_p:
                matched_3d_count += 1
            desig = matched_p["designation"] if matched_p else format_part_designation(product_cipher, pos_str, p_idx)
            bc = matched_p["barcode"] if matched_p else cipher_to_ascii(desig)
            mpr_name = matched_p["mpr_file"] if matched_p else ""
            drill_info = f"Отв:{len(matched_p['holes'])}" if matched_p and matched_p.get("holes") else "Без присадки"
            ord_str = order_code or (f[35] if len(f) > 35 and f[35] else "ORD")
            udi_by_idx[p_idx] = {
                "mat": matched_p["mat"] if matched_p else (f[3] if len(f) > 3 else ""),
                "name": matched_p["name"] if matched_p else (f[32] if len(f) > 32 and f[32] else (f[4] if len(f) > 4 else f"Part_{p_idx}")),
                "designation": desig,
                "saw_L": float(f[5] or 0) if len(f) > 5 else 0.0,
                "saw_W": float(f[6] or 0) if len(f) > 6 else 0.0,
                "fin_L": u_fin_L,
                "fin_W": u_fin_W,
                "qty": int(f[9] or 1) if len(f) > 9 else 1,
                "e1": matched_p["e1"] if matched_p else (f[11] if len(f) > 11 else ""),
                "e2": matched_p["e2"] if matched_p else (f[15] if len(f) > 15 else ""),
                "e3": matched_p["e3"] if matched_p else (f[19] if len(f) > 19 else ""),
                "e4": matched_p["e4"] if matched_p else (f[23] if len(f) > 23 else ""),
                "pos": pos_str,
                "model": f[34] if len(f) > 34 and f[34] else job_name,
                "order": ord_str,
                "barcode": bc,
                "mpr_file": mpr_name,
                "drill_info": drill_info,
                "matched_p": matched_p,
            }

    if parts and matched_3d_count == 0:
        print(
            f"  [ПРОПУСК PTX] Файл '{ptx_file.name}' содержит детали от другой модели "
            f"(совпадений по габаритам с текущей 3D-моделью: 0 из {len(udi_by_idx)})."
        )
        return None

    out_lines = []
    for line in lines:
        if line.startswith("JOBS,"):
            f = line.split(",")
            while len(f) < 10:
                f.append("0")
            f[6] = "default"
            f[7] = "default"
            out_lines.append(",".join(f))
        elif line.startswith("PARTS_REQ,"):
            f = line.split(",")
            p_idx = int(f[2])
            if p_idx in udi_by_idx:
                f[3] = udi_by_idx[p_idx]["name"]
            out_lines.append(",".join(f))
        elif line.startswith("PARTS_INF,"):
            f = line.split(",")
            p_idx = int(f[2])
            u = udi_by_idx.get(p_idx, {})
            out_lines.append(f"PARTS_INF,{f[1]},{p_idx},{u.get('name', f[3])},,{u.get('fin_L', 0):g},{u.get('fin_W', 0):g}")
        elif line.startswith("PARTS_UDI,"):
            f = line.split(",")
            p_idx = int(f[2])
            u = udi_by_idx.get(p_idx, {})
            k_graf = ":".join("011" if u.get(k) else "000" for k in ("e1", "e2", "e3", "e4"))
            fin_str = f"{u.get('fin_L',0):.1f}x{u.get('fin_W',0):.1f}"
            ibox = [
                u.get("model", "")[:20],
                u.get("order", "")[:15],
                str(u.get("pos", p_idx))[:15],
                str(p_idx)[:5],
                u.get("e1", ""),
                u.get("e2", ""),
                u.get("e3", ""),
                u.get("e4", ""),
                k_graf,
                "",
                "",
                u.get("barcode", "")[:25],
                fin_str[:20],
                u.get("drill_info", "")[:25],
                u.get("mpr_file", "")[:50],
                f"{u.get('saw_L',0):.1f} x {u.get('saw_W',0):.1f}",
            ]
            out_lines.append(f"PARTS_UDI,{f[1]},{p_idx}," + ",".join(ibox))
        else:
            out_lines.append(line)

    for old_f in WORK_DIR.glob(f"{job_name}.*"):
        old_f.unlink()

    IMPORT_DIR.mkdir(parents=True, exist_ok=True)
    tmp_ptx = IMPORT_DIR / f"{job_name}_import.ptx"
    tmp_ptx.write_bytes(("\r\n".join(out_lines) + "\r\n").encode("cp1251", errors="replace"))

    subprocess.run(
        [str(WORK_DIR.parent / "Import.exe"), f"IMPORT\\{tmp_ptx.name}", "/FORMAT:13", "/AUTO"],
        cwd=str(WORK_DIR),
        capture_output=True,
    )
    shutil.copy2(WORK_DIR / "default.spm", WORK_DIR / f"{job_name}.spm")
    shutil.copy2(WORK_DIR / "default.prm", WORK_DIR / f"{job_name}.prm")
    subprocess.run(
        [str(WORK_DIR.parent / "SawLink.exe"), "/AUTO", f"/SAWPATH={SAW_ROOT}", "/TRANSMODE=6", "/CADMATIC=CAD4"],
        cwd=str(WORK_DIR),
        capture_output=True,
    )
    saw_out = SAW_ROOT / f"{job_name}.saw"
    target_dir = pathlib.Path(out_dir) if out_dir else ptx_file.parent
    target_dir.mkdir(parents=True, exist_ok=True)
    if saw_out.exists():
        shutil.copy2(saw_out, target_dir / saw_out.name)

    ptx_part_to_ptns = {}
    if saw_out.exists():
        s_lines = saw_out.read_bytes().decode("cp1251", errors="replace").splitlines()
        p_no = 0
        for sl in s_lines:
            if sl.startswith("PTNR,"):
                p_no += 1
                for tok in re.findall(r"\b(\d+)\b", sl.split(",", 1)[1]):
                    ptx_part_to_ptns.setdefault(int(tok), set()).add(p_no)

    ptx_parts = []
    for p_idx, u in sorted(udi_by_idx.items()):
        mp = u["matched_p"]
        ptx_parts.append({
            "line_no": p_idx,
            "pos": u["pos"],
            "designation": u["designation"],
            "product": u["model"],
            "name": u["name"],
            "mat": u["mat"],
            "thick": mp["thick"] if mp else 16.0,
            "saw_L": u["saw_L"],
            "saw_W": u["saw_W"],
            "fin_L": u["fin_L"],
            "fin_W": u["fin_W"],
            "qty": u["qty"],
            "e1": u["e1"],
            "e2": u["e2"],
            "e3": u["e3"],
            "e4": u["e4"],
            "e1_th": mp["e1_th"] if mp else 0.0,
            "e2_th": mp["e2_th"] if mp else 0.0,
            "e3_th": mp["e3_th"] if mp else 0.0,
            "e4_th": mp["e4_th"] if mp else 0.0,
            "extra_edges": mp["extra_edges"] if mp else [],
            "chamfers": mp.get("chamfers", []) if mp else [],
            "holes": mp["holes"] if mp else [],
            "barcode": u["barcode"],
            "mpr_file": u["mpr_file"],
        })
    if ptx_parts:
        lbl_out = target_dir / f"{job_name}_Этикетки_100x50_RP310.pdf"
        generate_labels_pdf(ptx_parts, ptx_part_to_ptns, job_name, order_code or u["order"], lbl_out)

    print(f"  [PTX -> SAW] Карты БАЗИС-Раскроя '{ptx_file.name}' сконвертированы в '{saw_out.name}' без перекраивания!")
    return saw_out


def run_cutrite_chain(after_edit=False):
    """Запускает цепочку Cut Rite V9/V12 (import -> batch -> sawlink) или только sawlink после ручной правки."""
    if after_edit:
        res = subprocess.run(
            [str(WORK_DIR.parent / "sawlink.exe"), "/AUTO", f"/SAWPATH={SAW_ROOT}", "/TRANSMODE=6", "/CADMATIC=CAD4"],
            cwd=str(WORK_DIR),
            capture_output=True,
        )
        out_txt = res.stdout.decode("cp1251", errors="replace")
        err_txt = ""
        print(f"[2/4] Перевыгрузка .saw через SawLink CAD4 (Cut Rite V{CUTRITE_VER}) после ручной правки выполнена.")
    else:
        bat_name = "model_chain_v12.bat" if CUTRITE_VER == "12" else "model_chain.bat"
        bat_path = pathlib.Path(__file__).with_name(bat_name)
        res = subprocess.run(["cmd.exe", "/c", str(bat_path)], capture_output=True)
        out_txt = res.stdout.decode("cp1251", errors="replace")
        err_file = WORK_DIR / "!.err"
        err_txt = err_file.read_bytes().decode("cp1251", errors="replace").strip() if err_file.exists() else ""
        if err_txt:
            print(f"  [!] Предупреждение Cut Rite V{CUTRITE_VER} (!.err): {err_txt}")
        else:
            print(f"[2/4] Оптимизация Cut Rite V{CUTRITE_VER} и постпроцессор SawLink CAD4 выполнены без ошибок (!.err чист).")

    saw_file = SAW_ROOT / "model_test.saw"
    part_to_patterns = {}
    if saw_file.exists():
        saw_lines = saw_file.read_bytes().decode("cp1251", errors="replace").splitlines()
        ptn_idx = 0
        for line in saw_lines:
            if line.startswith("PTNR,"):
                ptn_idx += 1
                expr = line.split(",", 1)[1]
                for tok in re.findall(r"\b(\d+)\b", expr):
                    p_num = int(tok)
                    part_to_patterns.setdefault(p_num, set()).add(ptn_idx)
    return saw_file, part_to_patterns, out_txt, err_txt


def generate_mpr_files(parts, mpr_dir):
    """
    Генерирует файлы управляющих программ присадки и фрезерования скосов в формате WoodWOP 4.0 (.mpr)
    для станков с ЧПУ (Homag / Weeke / KDT / Filato).
    ВАЖНО: Имя файла (<ШифрЕСКД>.mpr) и его содержимое привязаны строго к децимальному шифру ГОСТ,
    габаритам, толщинам кромок и координатам присадки — и на 100% НЕ ЗАВИСЯТ от номера заказа и цвета ЛДСП/кромки!
    """
    mpr_dir.mkdir(parents=True, exist_ok=True)
    for old_f in mpr_dir.glob("*.mpr"):
        old_f.unlink()

    created = []
    for p in parts:
        if not p["mpr_file"]:
            continue
        mpr_path = mpr_dir / p["mpr_file"]
        L, B, D = p["fin_L"], p["fin_W"], p["thick"]
        e_th_scheme = (
            f"L1:{p.get('e1_th',0):.1f}мм L2:{p.get('e2_th',0):.1f}мм "
            f"W1:{p.get('e3_th',0):.1f}мм W2:{p.get('e4_th',0):.1f}мм"
        )
        lines = [
            "[H",
            'VERSION="4.0 Alpha"',
            'OP="1"',
            'FM="1"',
            'GP="0"',
            'UP="0"',
            'DW="0"',
            'VIEW="NOMIRROR"',
            "",
            "[001",
            f'L="{L:.1f}"',
            'KM="Чистовая длина детали (X)"',
            f'B="{B:.1f}"',
            'KM="Чистовая ширина детали (Y)"',
            f'D="{D:.1f}"',
            'KM="Толщина детали (Z)"',
            f'SL="{p["saw_L"]:.1f}"',
            'KM="Пильная длина заготовки"',
            f'SB="{p["saw_W"]:.1f}"',
            'KM="Пильная ширина заготовки"',
            "",
            r"<100 \WerkStck\\",
            'LA="L"',
            'BR="B"',
            'DI="D"',
            'FNX="0"',
            'FNY="0"',
            'AX="0"',
            'AY="0"',
            "",
            r"<101 \Kommentar\\",
            f'KM="ГОСТ Обозначение: {p.get("designation", p["barcode"])} | Поз.{p["pos"]} {p["name"]}"',
            f'KM="Чистовой: {L:.1f}x{B:.1f}x{D:.1f} | Пильный: {p["saw_L"]:.1f}x{p["saw_W"]:.1f}"',
            f'KM="Схема толщин кромки: {e_th_scheme}"',
            f'KM="Штрихкод ЧПУ (инвариантный децимальный шифр): {p["barcode"]}"',
            "",
        ]

        # 1. Вертикальное и горизонтальное сверление отверстий
        for h in p["holes"]:
            if h["type"] == "Пласть":
                is_thru = h["depth"] >= D - 0.2
                if is_thru:
                    bm = "LSL"
                else:
                    bm = "LS" if h.get("cnc_top", True) else "LSU"
                lines.extend([
                    r"<102 \BohrVert\\",
                    f'XA="{h["x"]:.2f}"',
                    f'YA="{h["y"]:.2f}"',
                    f'BM="{bm}"',
                    f'TI="{min(h["depth"], D):.1f}"',
                    f'DU="{h["diameter"]:.1f}"',
                    'AN="1"',
                    'MI="0"',
                    'S_="1"',
                    "",
                ])
            else:
                if abs(h["dx"]) >= abs(h["dy"]):
                    bm = "XP" if h["dx"] > 0 else "XM"
                else:
                    bm = "YP" if h["dy"] > 0 else "YM"
                lines.extend([
                    r"<103 \BohrHoriz\\",
                    f'XA="{h["x"]:.2f}"',
                    f'YA="{h["y"]:.2f}"',
                    f'ZA="{h["z"]:.2f}"',
                    f'BM="{bm}"',
                    f'TI="{h["depth"]:.1f}"',
                    f'DU="{h["diameter"]:.1f}"',
                    'AN="1"',
                    'MI="0"',
                    'S_="1"',
                    "",
                ])

        # 2. Фрезерование скосов / угловых вырезов контура (например, скос под плинтус 50х50 мм на Боковинах)
        for ch_seg in p.get("chamfers", []):
            lines.extend([
                r"<109 \Nuten\\",
                f'XA="{ch_seg["x1"]:.2f}"',
                f'YA="{ch_seg["y1"]:.2f}"',
                f'XE="{ch_seg["x2"]:.2f}"',
                f'YE="{ch_seg["y2"]:.2f}"',
                'NB="12.0"',
                'RK="NOWRK"',
                f'TI="{D + 0.5:.1f}"',
                'XY="100"',
                'T_="101"',
                'F_="5"',
                'S_="2"',
                "",
            ])

        # 3. Прорезание пазов (cuts)
        for cut_seg in p.get("cuts", []):
            lines.extend([
                r"<109 \Nuten\\",
                f'XA="{cut_seg["x1"]:.2f}"',
                f'YA="{cut_seg["y1"]:.2f}"',
                f'XE="{cut_seg["x2"]:.2f}"',
                f'YE="{cut_seg["y2"]:.2f}"',
                f'NB="{cut_seg.get("width", 4.0):.1f}"',
                'RK="NOWRK"',
                f'TI="{cut_seg.get("depth", 8.0):.1f}"',
                'XY="100"',
                'T_="101"',
                'F_="5"',
                'S_="2"',
                "",
            ])

        lines.append("!")
        mpr_path.write_bytes(("\r\n".join(lines) + "\r\n").encode("cp1251", errors="replace"))
        created.append(mpr_path)

    print(f"[3/4] Программы присадки и фрезерования ЧПУ (.mpr WoodWOP) созданы: {len(created)} файл(ов) в {mpr_dir}")
    return created


def draw_part_mini_diagram(c, x, y, w, h, part):
    """Рисует на этикетке схему детали с кромками L1/L2/W1/W2, контуром (скосами), стрелкой текстуры и отверстиями."""
    pad_l, pad_r, pad_t, pad_b = 26, 26, 9, 9
    avail_w = w - pad_l - pad_r
    avail_h = h - pad_t - pad_b
    rx = x + pad_l
    ry = y + pad_b

    fin_L = max(part["fin_L"], 1.0)
    fin_W = max(part["fin_W"], 1.0)

    c.setStrokeColorRGB(0.2, 0.2, 0.2)
    c.setFillColorRGB(0.97, 0.97, 0.97)
    c.setLineWidth(0.7)
    c.rect(rx, ry, avail_w, avail_h, stroke=1, fill=1)

    if part.get("chamfers"):
        c.setStrokeColorRGB(0.55, 0.1, 0.1)
        c.setLineWidth(0.9)
        for ch_s in part["chamfers"]:
            c.line(
                rx + (ch_s["x1"] / fin_L) * avail_w,
                ry + (ch_s["y1"] / fin_W) * avail_h,
                rx + (ch_s["x2"] / fin_L) * avail_w,
                ry + (ch_s["y2"] / fin_W) * avail_h,
            )

    c.setStrokeColorRGB(0.0, 0.0, 0.0)
    c.setLineWidth(2.2)
    if part["e1"]:  # L1 — нижняя (передняя продольная)
        c.line(rx, ry, rx + avail_w, ry)
    if part["e2"]:  # L2 — верхняя (задняя продольная)
        c.line(rx, ry + avail_h, rx + avail_w, ry + avail_h)
    if part["e3"]:  # W1 — левая поперечная
        c.line(rx, ry, rx, ry + avail_h)
    if part["e4"]:  # W2 — правая поперечная
        c.line(rx + avail_w, ry, rx + avail_w, ry + avail_h)

    c.setLineWidth(0.4)
    c.setStrokeColorRGB(0.45, 0.45, 0.45)
    cy_mid = ry + avail_h * 0.5
    c.line(rx + 5, cy_mid, rx + avail_w - 5, cy_mid)
    c.line(rx + avail_w - 8, cy_mid - 1.8, rx + avail_w - 5, cy_mid)
    c.line(rx + avail_w - 8, cy_mid + 1.8, rx + avail_w - 5, cy_mid)

    c.setStrokeColorRGB(0.1, 0.1, 0.1)
    c.setLineWidth(0.4)
    for hole in part["holes"]:
        hx = rx + (hole["x"] / fin_L) * avail_w
        hy = ry + (hole["y"] / fin_W) * avail_h
        r = 1.5 if hole["diameter"] >= 15 else (1.0 if hole["diameter"] >= 7 else 0.65)
        c.circle(hx, hy, r, stroke=1, fill=0)

    c.setFont("ArialRus-Bold", 5.0)
    c.setFillColorRGB(0, 0, 0)
    c.drawCentredString(rx + avail_w * 0.5, y + 1.5, f"L1: {part['e1'] or 'нет'}")
    c.drawCentredString(rx + avail_w * 0.5, ry + avail_h + 2.2, f"L2: {part['e2'] or 'нет'}")

    w1_lbl = (part["e3"] or "-")[:10]
    w2_lbl = (part["e4"] or "-")[:10]
    w_fs = 4.4
    while w_fs > 3.3 and (
        c.stringWidth(w1_lbl, "ArialRus-Bold", w_fs) > pad_l - 3.0
        or c.stringWidth(w2_lbl, "ArialRus-Bold", w_fs) > pad_r - 3.0
    ):
        w_fs = round(w_fs - 0.2, 2)
    c.setFont("ArialRus-Bold", w_fs)
    c.drawRightString(rx - 1.8, cy_mid - 1.5, w1_lbl)
    c.drawString(rx + avail_w + 1.8, cy_mid - 1.5, w2_lbl)


def generate_labels_pdf(parts, part_to_patterns, model_name, order_code, pdf_path):
    """
    Генерирует PDF-файл этикеток 100x50 мм под термопринтер ПИОНЕР RP310.
    На этикетку передаётся текущий НОМЕР ЗАКАЗА и ЦВЕТ МАТЕРИАЛА / КРОМКИ,
    при этом ОБОЗНАЧЕНИЕ ДЕТАЛИ и ШТРИХКОД ЧПУ (.mpr) остаются строго децимальными по ГОСТ!
    """
    register_fonts()
    page_w, page_h = 100 * mm, 50 * mm
    c = canvas.Canvas(str(pdf_path), pagesize=(page_w, page_h))
    now_str = datetime.datetime.now().strftime("%d.%m.%Y")

    total_labels = 0
    for p in parts:
        ptns = sorted(part_to_patterns.get(p["line_no"], []))
        ptn_str = ",".join(str(x) for x in ptns) if ptns else "-"
        qty = p["qty"]
        desig = p.get("designation") or p["barcode"]

        for copy_idx in range(1, qty + 1):
            total_labels += 1
            c.setStrokeColorRGB(0, 0, 0)
            c.setLineWidth(0.6)
            c.rect(2 * mm, 2 * mm, 96 * mm, 46 * mm, stroke=1, fill=0)
            c.line(2 * mm, 39.5 * mm, 98 * mm, 39.5 * mm)
            c.line(58 * mm, 16 * mm, 58 * mm, 39.5 * mm)
            c.line(2 * mm, 16 * mm, 98 * mm, 16 * mm)

            # Верхняя строка шапки: ЗАКАЗ № | ШИФР ГОСТ | ПОЗ. (Экз.)
            c.setFont("ArialRus-Bold", 7.3)
            c.drawString(3.5 * mm, 44.3 * mm, f"ЗАКАЗ № {order_code}")
            c.drawString(31.0 * mm, 44.3 * mm, f"ГОСТ: {desig}")
            c.drawRightString(96.5 * mm, 44.3 * mm, f"ПОЗ. {p['pos']} ({copy_idx}/{qty})")

            # Вторая строка шапки: Наименование по ГОСТ | Карта и Материал заказа (цвет/фактура ЛДСП)
            right_hdr = f"Карта №{ptn_str} | {p['mat']}"
            rh_fs = 6.4
            while rh_fs > 4.6 and c.stringWidth(right_hdr, "ArialRus-Bold", rh_fs) > 42 * mm:
                rh_fs = round(rh_fs - 0.2, 2)
            c.setFont("ArialRus-Bold", rh_fs)
            c.drawRightString(96.5 * mm, 40.6 * mm, right_hdr)

            avail_name_w = (94.0 * mm - c.stringWidth(right_hdr, "ArialRus-Bold", rh_fs)) - 3.5 * mm
            nm_fs = 7.4
            while nm_fs > 5.0 and c.stringWidth(p["name"], "ArialRus-Bold", nm_fs) > avail_name_w:
                nm_fs = round(nm_fs - 0.2, 2)
            c.setFont("ArialRus-Bold", nm_fs)
            c.drawString(3.5 * mm, 40.6 * mm, p["name"])

            # Левый блок: Пильный и Чистовой размеры + цвет кромки заказа + инвариантная УП ЧПУ
            c.setFont("ArialRus-Bold", 6.8)
            c.drawString(3.5 * mm, 35.8 * mm, "ПИЛЬНЫЙ РАЗМЕР (на пилу):")
            c.setFont("ArialRus-Bold", 10.2)
            c.drawString(3.5 * mm, 31.6 * mm, f"{p['saw_L']:.1f} x {p['saw_W']:.1f} x {p['thick']:.0f} мм")

            c.setFont("ArialRus", 6.5)
            c.drawString(3.5 * mm, 27.6 * mm, f"Чистовой (с кромкой): {p['fin_L']:.1f} x {p['fin_W']:.1f} мм")

            edge_summary = f"Кромка: L1:{p['e1'] or '-'} L2:{p['e2'] or '-'} W1:{p['e3'] or '-'} W2:{p['e4'] or '-'}"
            es_fs = 5.2
            while es_fs > 4.0 and c.stringWidth(edge_summary, "ArialRus-Bold", es_fs) > 53 * mm:
                es_fs = round(es_fs - 0.2, 2)
            c.setFont("ArialRus-Bold", es_fs)
            c.drawString(3.5 * mm, 23.6 * mm, edge_summary)

            n_chamf = len(p.get("chamfers", [])) + len(p.get("cuts", []))
            cnc_extra = f"+{n_chamf}фрез." if n_chamf else ""
            cnc_status = f"ЧПУ: {p['mpr_file']} (отв:{len(p['holes'])}{cnc_extra})" if p["mpr_file"] else "ЧПУ: без присадки"
            c.setFont("ArialRus", 6.0)
            c.drawString(3.5 * mm, 19.8 * mm, cnc_status)
            if p.get("extra_edges"):
                c.drawString(3.5 * mm, 16.8 * mm, f"Кромка скоса: {p['extra_edges'][0][1]['code']}")

            # Правый блок: Графическая схема детали с кромками и отверстиями
            draw_part_mini_diagram(c, 58.5 * mm, 16.8 * mm, 39 * mm, 21.8 * mm, p)

            # Нижний блок: Штрихкод Code-128 (инвариантный децимальный шифр ЧПУ)
            bc = code128.Code128(p["barcode"], barHeight=8.2 * mm, barWidth=0.25 * mm)
            bc.drawOn(c, 3 * mm, 5.3 * mm)
            c.setFont("ArialRus-Bold", 6.3)
            c.drawString(4.5 * mm, 2.6 * mm, f"Штрихкод ЧПУ: {p['barcode']} | Заказ № {order_code}")
            c.setFont("ArialRus", 5.3)
            c.drawRightString(96.5 * mm, 2.6 * mm, f"ПИОНЕР RP310 | {now_str}")

            c.showPage()

    c.save()
    print(f"[4/4] Этикетки со штрихкодами 100x50 мм созданы: {pdf_path} ({total_labels} шт.)")
    return total_labels


def generate_drilling_album_pdf(
    parts,
    part_to_patterns,
    model_name,
    order_code,
    pdf_path,
    panels=None,
    furniture_bom=None,
    product_cipher=DEFAULT_PRODUCT_CIPHER,
):
    """
    Генерирует полный комплект конструкторской и технологической документации по ГОСТ / ЕСКД (PDF A4):
      1. Спецификация изделия по ГОСТ 2.106-96 (Документация, Сборочные единицы, Детали с децимальными шифрами, Фурнитура)
      2. Сборочный чертёж (СБ) по ГОСТ 2.109-73 (3 проекции + разрезы + выносные позиции)
      3. Схема сборки монтажная (СХ) по ГОСТ 2.317-2011 (3D аксонометрия с разносом + инструкция + узлы + таблица крепежа)
      4. Рабочие чертежи деталей по ГОСТ 2.109-73 / ГОСТ 2.104-2006 на ВСЕ 12 позиций изделия
      5. Карты раскроя плит (Cut Rite V9 -> HOMAG Sawteq B-200)
    """
    from gost_docs import generate_full_gost_album_pdf

    register_fonts()
    saw_cards = parse_saw_patterns(SAW_ROOT / "model_test.saw", parts)
    ldsp_mat = next((p["mat"] for p in parts if p["thick"] >= 8.0), parts[0]["mat"] if parts else "ЛДСП 16")
    dvp_mat = next((p["mat"] for p in parts if p["thick"] < 8.0), "ДВП 3")
    edge_codes = sorted({e for p in parts for e in (p["e1"], p["e2"], p["e3"], p["e4"]) if e})
    color_info = f"ЛДСП: {ldsp_mat} | ДВП: {dvp_mat}\nКромка: {', '.join(edge_codes) or '-'}"

    total_pages = generate_full_gost_album_pdf(
        parts=parts,
        raw_panels=panels or [],
        furniture_bom=furniture_bom if furniture_bom is not None else LAST_FURNITURE_BOM,
        part_to_patterns=part_to_patterns,
        saw_cards=saw_cards,
        product_cipher=product_cipher,
        model_name=model_name,
        order_code=order_code,
        color_info=color_info,
        pdf_path=pdf_path,
    )
    print(
        f"[4/4] Комплект КД по ГОСТ/ЕСКД (Спецификация + СБ + Схема сборки + Чертежи всех деталей + Карты раскроя) "
        f"создан: {pdf_path} ({total_pages} л.)"
    )
    return total_pages


def parse_cli_args(argv):
    """
    Разбирает аргументы командной строки:
      model_to_saw.py [путь_к_модели] [номер_заказа]
        [--order N] [--cipher МК.741121.001]
        [--preset дуб_сонома|белый_глянец|венге_лофт|бук_базовый|антрацит|кашемир|орех_экко]
        [--mat-ldsp|--board-color "ЛДСП Дуб Сонома 16"] [--mat-dvp|--dvp-color "ХДФ Белый 3"]
        [--edge-thick|--edge-2mm "SONOMA-2"] [--edge-thin|--edge-04mm "SONOMA-04"]
        [--after-edit]
    """
    opts = {
        "model_path": DEFAULT_MODEL,
        "order_arg": "",
        "product_cipher": DEFAULT_PRODUCT_CIPHER,
        "preset": "",
        "mat_ldsp": "",
        "mat_dvp": "",
        "edge_thick": "",
        "edge_thin": "",
        "after_edit": False,
        "cutrite_ver": "12",
    }
    positional = []
    i = 0
    while i < len(argv):
        a = argv[i]
        if a == "--after-edit":
            opts["after_edit"] = True
            i += 1
        elif a in ("--cutrite-ver", "-v") and i + 1 < len(argv):
            opts["cutrite_ver"] = argv[i + 1]
            i += 2
        elif a in ("--order", "-o") and i + 1 < len(argv):
            opts["order_arg"] = argv[i + 1]
            i += 2
        elif a in ("--cipher", "-c") and i + 1 < len(argv):
            opts["product_cipher"] = argv[i + 1]
            i += 2
        elif a in ("--preset", "-p") and i + 1 < len(argv):
            opts["preset"] = argv[i + 1]
            i += 2
        elif a in ("--mat-ldsp", "--board-color", "--ldsp") and i + 1 < len(argv):
            opts["mat_ldsp"] = argv[i + 1]
            i += 2
        elif a in ("--mat-dvp", "--dvp-color", "--dvp") and i + 1 < len(argv):
            opts["mat_dvp"] = argv[i + 1]
            i += 2
        elif a in ("--edge-thick", "--edge-2mm", "--edge2") and i + 1 < len(argv):
            opts["edge_thick"] = argv[i + 1]
            i += 2
        elif a in ("--edge-thin", "--edge-04mm", "--edge04") and i + 1 < len(argv):
            opts["edge_thin"] = argv[i + 1]
            i += 2
        else:
            positional.append(a)
            i += 1

    if len(positional) >= 1:
        opts["model_path"] = positional[0]
    if len(positional) >= 2 and not opts["order_arg"]:
        opts["order_arg"] = positional[1]
    if len(positional) >= 3 and opts["product_cipher"] == DEFAULT_PRODUCT_CIPHER:
        opts["product_cipher"] = positional[2]
    return opts


def main():
    opts = parse_cli_args(sys.argv[1:])
    cutrite_ver = opts.get("cutrite_ver", "9")
    set_cutrite_version(cutrite_ver)

    model_path = opts["model_path"]
    order_arg = opts["order_arg"]
    after_edit = opts["after_edit"]

    p_in = pathlib.Path(model_path)
    # Если передан напрямую .ptx файл или папка с .ptx из БАЗИС-Раскроя
    if p_in.suffix.lower() == ".ptx" or (p_in.is_dir() and list(p_in.rglob("*.ptx")) and not list(p_in.glob("*.b3d"))):
        ptx_files = [p_in] if p_in.is_file() else sorted(p_in.rglob("*.ptx"))
        print(f"=== КОНВЕРТАЦИЯ ГОТОВЫХ КАРТ БАЗИС-РАСКРОЯ (.PTX -> .SAW) ===")
        for pf in ptx_files:
            convert_bazis_ptx_to_saw(pf, parts=None, order_code=order_arg, out_dir=pf.parent)
        return

    print(f"=== ЗАПУСК ПРОИЗВОДСТВЕННОГО КОНВЕЙЕРА (ЕСКД / ГОСТ + СМЕНА ЦВЕТА ТИПОВОГО ЗАКАЗА) ===")
    print(f"Источник модели: {model_path}")
    model_name, panels = parse_model(model_path)

    # Применяем параметры из JSON-выгрузки БАЗИС (если конструктор указал их в диалоге запуска)
    product_cipher = (
        opts["product_cipher"]
        if opts["product_cipher"] != DEFAULT_PRODUCT_CIPHER
        else (LAST_JSON_META.get("product_cipher") or DEFAULT_PRODUCT_CIPHER)
    )
    order_raw = order_arg or LAST_JSON_META.get("order_number") or model_name
    order_code = translit_code(order_raw, 10)
    preset = opts["preset"] or LAST_JSON_META.get("color_preset") or ""
    mat_ldsp = opts["mat_ldsp"] or LAST_JSON_META.get("override_mat_ldsp") or ""
    mat_dvp = opts["mat_dvp"] or LAST_JSON_META.get("override_mat_dvp") or ""
    edge_thick = opts["edge_thick"] or LAST_JSON_META.get("override_edge_thick") or ""
    edge_thin = opts["edge_thin"] or LAST_JSON_META.get("override_edge_thin") or ""

    # Подменяем цвет/фактуру ЛДСП и цвет кромок заказа БЕЗ изменения размеров, схемы кромкования и присадки ЧПУ
    panels = apply_material_and_edge_overrides(
        panels,
        mat_ldsp=mat_ldsp,
        mat_dvp=mat_dvp,
        edge_thick=edge_thick,
        edge_thin=edge_thin,
        preset=preset,
    )

    parts = group_panels(panels, order_code, product_cipher=product_cipher)
    print(f"Децимальный шифр изделия (ГОСТ 2.201-80): {product_cipher} | Заказ №: {order_code}")
    if preset or mat_ldsp or edge_thick or edge_thin:
        print(
            f"Применено исполнение цвета заказа: ЛДСП='{parts[0]['mat'] if parts else mat_ldsp}' | "
            f"Кромка 2мм='{edge_thick or preset}' | Кромка 0.4мм='{edge_thin or preset}'"
        )
    print(f"Извлечено панелей: {len(panels)} шт. -> сгруппировано позиций по ГОСТ: {len(parts)}")
    for p in parts:
        print(
            f"  Поз.{p['pos']:>2} | {p['designation']} | {p['qty']}x {p['name']:<32} [{p['mat']}] "
            f"Чист: {p['fin_L']:.1f}x{p['fin_W']:.1f} -> Пил: {p['saw_L']:.1f}x{p['saw_W']:.1f} | "
            f"Кромка: {p['e1'] or '-'}/{p['e2'] or '-'}/{p['e3'] or '-'}/{p['e4'] or '-'} | "
            f"Отв: {len(p['holes']):2d} | ЧПУ: {p['barcode']}"
        )

    # 3. Формирование выходной папки заказа со всеми артефактами
    order_dir = SAW_ROOT / f"Заказ_{order_code}_{clean_mat_name(model_name)}"
    order_dir.mkdir(parents=True, exist_ok=True)

    # Если конструктор предварительно раскроил этот заказ в БАЗИС-Раскрое (папка C:\SawTransfer\B200\<order_code>\*.ptx),
    # конвертируем готовые карты БАЗИС-Раскроя .ptx напрямую в .saw БЕЗ перекраивания (при совпадении размеров)!
    ptx_saw_dir = order_dir / "Из_БАЗИС_Раскроя_SAW"
    converted_ptx_count = 0
    bazis_ptx_dir = SAW_ROOT / order_code
    if bazis_ptx_dir.is_dir():
        for ptx_f in sorted(bazis_ptx_dir.rglob("*.ptx")):
            res_saw = convert_bazis_ptx_to_saw(ptx_f, parts=parts, order_code=order_code, out_dir=ptx_saw_dir)
            if res_saw is not None:
                converted_ptx_count += 1
    if converted_ptx_count == 0 and ptx_saw_dir.is_dir():
        shutil.rmtree(ptx_saw_dir, ignore_errors=True)

    # 1. Запись файлов BDX и PNX для Cut Rite V9 (только при первичном расчёте)
    if not after_edit:
        write_cutrite_import_files(parts, model_name, order_code)

    # 2. Прогон через Cut Rite V9 (import -> batch -> sawlink, либо только sawlink после ручной правки)
    saw_file, part_to_patterns, _, _ = run_cutrite_chain(after_edit=after_edit)
    if saw_file.exists():
        shutil.copy2(saw_file, order_dir / f"{order_code}.saw")

    # 4. Генерация инвариантных децимальных .MPR файлов присадки ЧПУ (не зависят от номера заказа и цвета!)
    generate_mpr_files(parts, order_dir / "CNC_MPR")

    # 5. Генерация PDF этикеток 100x50 мм со штрихкодами и полного комплекта КД по ГОСТ/ЕСКД (PDF A4)
    labels_pdf = order_dir / "Этикетки_100x50_RP310.pdf"
    drilling_pdf = order_dir / "Карты_присадки_и_спецификация.pdf"
    gost_kd_pdf = order_dir / f"{cipher_to_ascii(product_cipher)}_Альбом_КД_ГОСТ_и_Схема_сборки.pdf"
    generate_labels_pdf(parts, part_to_patterns, model_name, order_code, labels_pdf)
    generate_drilling_album_pdf(
        parts,
        part_to_patterns,
        model_name,
        order_code,
        drilling_pdf,
        panels=panels,
        furniture_bom=LAST_FURNITURE_BOM,
        product_cipher=product_cipher,
    )
    shutil.copy2(drilling_pdf, gost_kd_pdf)

    # 6. Создание ярлыков для ручной проверки/корректировки карт раскроя в Cut Rite (V9/V12) и перезапуска в другом цвете
    for old_bat in order_dir.glob("1_Открыть_редактор_карт_CutRite*.bat"):
        old_bat.unlink(missing_ok=True)
    abs_model = str(pathlib.Path(model_path).resolve())
    open_gui_bat = order_dir / f"1_Открыть_редактор_карт_CutRite_V{CUTRITE_VER}.bat"
    gui_work_dir = f"C:\\V{CUTRITE_VER}0\\Work" if CUTRITE_VER == "9" else str(_DEFAULT_V12_ROOT / "Work")
    gui_exe_path = f"C:\\V{CUTRITE_VER}0\\V{CUTRITE_VER}.exe" if CUTRITE_VER == "9" else str(_DEFAULT_V12_ROOT / "CutRite12.exe")
    open_gui_bat.write_bytes(
        (
            "@echo off\r\n"
            f'cd /d "{gui_work_dir}"\r\n'
            f'start "" "{gui_exe_path}"\r\n'
        ).encode("cp1251", errors="replace")
    )
    reexport_bat = order_dir / "2_Обновить_после_правки_в_CutRite.bat"
    reexport_bat.write_bytes(
        (
            "@echo off\r\n"
            "chcp 65001 >nul\r\n"
            f'python -X utf8 "{pathlib.Path(__file__).resolve()}" "{abs_model}" --order "{order_code}" '
            f'--cipher "{product_cipher}" --cutrite-ver "{CUTRITE_VER}" --after-edit\r\n'
            "pause\r\n"
        ).encode("utf-8")
    )
    color_change_bat = order_dir / "3_Запустить_типовой_заказ_в_другом_цвете.bat"
    color_change_bat.write_bytes(
        (
            "@echo off\r\n"
            "chcp 65001 >nul\r\n"
            "echo ============================================================================\r\n"
            f"echo   ЗАПУСК ТИПОВОГО ИЗДЕЛИЯ {product_cipher} ({model_name}) В НОВОМ ЦВЕТЕ ЗАКАЗА\r\n"
            "echo   Размеры, схема кромкования и УП присадки ЧПУ (.mpr) остаются неизменными!\r\n"
            "echo ============================================================================\r\n"
            "set /p NEW_ORDER=\"Введите новый номер заказа (например, 4050): \"\r\n"
            "echo Доступные пресеты: 1=дуб_сонома, 2=белый_глянец, 3=венге_лофт, 4=серый_графит, 5=кашемир, 6=орех_экко, 0=бук_базовый (или Enter для ручного ввода)\r\n"
            "set /p PRESET=\"Введите пресет цвета (или Enter): \"\r\n"
            "if not \"%PRESET%\"==\"\" (\r\n"
            f'    python -X utf8 "{pathlib.Path(__file__).resolve()}" "{abs_model}" --order "%NEW_ORDER%" --cipher "{product_cipher}" --preset "%PRESET%"\r\n'
            "    pause\r\n"
            "    exit /b\r\n"
            ")\r\n"
            "set /p MAT_LDSP=\"Введите новый материал/цвет ЛДСП 16мм (например, ЛДСП Дуб Сонома 16): \"\r\n"
            "set /p MAT_DVP=\"Введите новый материал ХДФ/ДВП 3мм (или Enter без изменений): \"\r\n"
            "set /p EDGE_2=\"Введите код/цвет кромки 2 мм (например, ПВХ 2x19 Дуб Сонома): \"\r\n"
            "set /p EDGE_04=\"Введите код/цвет кромки 0.4 мм (например, ПВХ 0.4x19 Дуб Сонома): \"\r\n"
            f'python -X utf8 "{pathlib.Path(__file__).resolve()}" "{abs_model}" --order "%NEW_ORDER%" --cipher "{product_cipher}" '
            '--mat-ldsp "%MAT_LDSP%" --mat-dvp "%MAT_DVP%" --edge-thick "%EDGE_2%" --edge-thin "%EDGE_04%"\r\n'
            "pause\r\n"
        ).encode("utf-8")
    )

    print(f"\n=== ГОТОВО! Выходная папка заказа: {order_dir} ===")
    print(f"  1. Задание на пилу Sawteq B-200          : {saw_file} (и копия {order_dir / (order_code + '.saw')})")
    print(f"  2. Инвариантные УП присадки ЧПУ (.mpr)   : {order_dir / 'CNC_MPR'} (шифр {cipher_to_ascii(product_cipher)}.00.001..012)")
    print(f"  3. Этикетки со штрихкодами 100x50 PDF    : {labels_pdf}")
    print(f"  4. Полный альбом КД по ГОСТ + Схема СХ   : {drilling_pdf}")
    print(f"  5. Копия альбома КД по шифру ЕСКД        : {gost_kd_pdf}")


if __name__ == "__main__":
    main()

