# -*- coding: utf-8 -*-
"""
Генератор комплекта конструкторской документации (КД) по ГОСТ / ЕСКД (PDF A4):
  1. Лист 1 (СП): Спецификация изделия по ГОСТ 2.106-96 + сводная производственная ведомость заказа
  2. Лист 2 (СБ): Сборочный чертёж изделия по ГОСТ 2.109-73 (3 проекции + разрезы А-А, Б-Б + позиции)
  3. Лист 3 (СХ): Схема сборки монтажная по ГОСТ 2.317-2011 (3D изометрическая взрыв-схема + порядок сборки + узлы + таблица крепежа)
  4. Листы 4..15: Рабочие чертежи деталей по ГОСТ 2.109-73 / ГОСТ 2.104-2006 (Форма 1) на ВСЕ позиции изделия
  5. Лист 16 (КР): Карты раскроя плит (Cut Rite V9 -> HOMAG Sawteq B-200)
"""
import datetime
import math
from reportlab.lib.pagesizes import A4, mm
from reportlab.pdfgen import canvas
from reportlab.graphics.barcode import code128


def draw_fitted_string(c, x, y, text, font_name="ArialRus", max_fs=7.0, min_fs=4.2, max_w=50 * mm, align="left"):
    """Рисует строку, автоматически уменьшая кегль до умещения в max_w без обрезки слов."""
    txt = str(text or "")
    fs = float(max_fs)
    while fs > min_fs and c.stringWidth(txt, font_name, fs) > max_w:
        fs = round(fs - 0.2, 2)
    cur_w = c.stringWidth(txt, font_name, fs)
    if cur_w > max_w and cur_w > 0:
        fs = max(2.6, round(fs * (max_w / cur_w) * 0.98, 2))
    c.setFont(font_name, fs)
    if align == "center":
        c.drawCentredString(x, y, txt)
    elif align == "right":
        c.drawRightString(x, y, txt)
    else:
        c.drawString(x, y, txt)
    return fs


def wrap_text_lines(c, text, font_name="ArialRus", fs=5.4, max_w=98 * mm):
    """Разбивает текст по словам так, чтобы ширина каждой строки не превышала max_w."""
    words = str(text or "").split()
    if not words:
        return []
    lines = []
    cur = [words[0]]
    for w in words[1:]:
        cand = " ".join(cur + [w])
        if c.stringWidth(cand, font_name, fs) <= max_w:
            cur.append(w)
        else:
            lines.append(" ".join(cur))
            cur = [w]
    if cur:
        lines.append(" ".join(cur))
    return lines


def draw_dim_line_h(c, x1, x2, y_base, y_dim, text, font_size=6.2):
    """Горизонтальная размерная линия со стрелками и выносными линиями по ГОСТ 2.307-2011."""
    if abs(x2 - x1) < 1.0:
        return
    if x1 > x2:
        x1, x2 = x2, x1
    c.saveState()
    c.setStrokeColorRGB(0.1, 0.1, 0.1)
    c.setFillColorRGB(0.1, 0.1, 0.1)
    c.setLineWidth(0.35)
    ext_dir = 1.4 * mm if y_dim >= y_base else -1.4 * mm
    c.line(x1, y_base, x1, y_dim + ext_dir)
    c.line(x2, y_base, x2, y_dim + ext_dir)
    c.line(x1, y_dim, x2, y_dim)

    arr_l = min(2.1 * mm, (x2 - x1) * 0.28)
    arr_w = 0.60 * mm
    p1 = c.beginPath()
    p1.moveTo(x1, y_dim)
    p1.lineTo(x1 + arr_l, y_dim + arr_w)
    p1.lineTo(x1 + arr_l, y_dim - arr_w)
    p1.close()
    c.drawPath(p1, stroke=0, fill=1)

    p2 = c.beginPath()
    p2.moveTo(x2, y_dim)
    p2.lineTo(x2 - arr_l, y_dim + arr_w)
    p2.lineTo(x2 - arr_l, y_dim - arr_w)
    p2.close()
    c.drawPath(p2, stroke=0, fill=1)

    c.setFont("ArialRus", font_size)
    tw = c.stringWidth(text, "ArialRus", font_size)
    mid_x = (x1 + x2) * 0.5
    if (x2 - x1) >= tw + 2.5 * mm:
        c.drawCentredString(mid_x, y_dim + 0.9 * mm, text)
    else:
        c.drawString(x2 + 0.8 * mm, y_dim + 0.6 * mm, text)
    c.restoreState()


def draw_dim_line_v(c, x_base, x_dim, y1, y2, text, font_size=6.2):
    """Вертикальная размерная линия со стрелками и выносными линиями по ГОСТ 2.307-2011."""
    if abs(y2 - y1) < 1.0:
        return
    if y1 > y2:
        y1, y2 = y2, y1
    c.saveState()
    c.setStrokeColorRGB(0.1, 0.1, 0.1)
    c.setFillColorRGB(0.1, 0.1, 0.1)
    c.setLineWidth(0.35)
    ext_dir = 1.4 * mm if x_dim >= x_base else -1.4 * mm
    c.line(x_base, y1, x_dim + ext_dir, y1)
    c.line(x_base, y2, x_dim + ext_dir, y2)
    c.line(x_dim, y1, x_dim, y2)

    arr_l = min(2.1 * mm, (y2 - y1) * 0.28)
    arr_w = 0.60 * mm
    p1 = c.beginPath()
    p1.moveTo(x_dim, y1)
    p1.lineTo(x_dim - arr_w, y1 + arr_l)
    p1.lineTo(x_dim + arr_w, y1 + arr_l)
    p1.close()
    c.drawPath(p1, stroke=0, fill=1)

    p2 = c.beginPath()
    p2.moveTo(x_dim, y2)
    p2.lineTo(x_dim - arr_w, y2 - arr_l)
    p2.lineTo(x_dim + arr_w, y2 - arr_l)
    p2.close()
    c.drawPath(p2, stroke=0, fill=1)

    c.setFont("ArialRus", font_size)
    tw = c.stringWidth(text, "ArialRus", font_size)
    span = y2 - y1
    text_offset = -1.1 * mm if x_dim < x_base else -0.9 * mm
    if span >= tw + 4.5 * mm:
        c.translate(x_dim + text_offset, (y1 + y2) * 0.5)
        c.rotate(90)
        c.drawCentredString(0, 0, text)
    else:
        # Выносим размерное число чуть выше короткого интервала, чтобы оно не сливалось со стрелками
        c.translate(x_dim + text_offset, y2 + 1.0 * mm + tw * 0.5)
        c.rotate(90)
        c.drawCentredString(0, 0, text)
    c.restoreState()


def draw_leader_callout(c, px, py, tx, ty, pos_str, sub_str=""):
    """Выносная линия с точкой и полкой позиции по ГОСТ 2.316-2008 (гарантированно внутри рамки 20..205 мм)."""
    c.saveState()
    c.setStrokeColorRGB(0.05, 0.05, 0.05)
    c.setFillColorRGB(0.05, 0.05, 0.05)
    c.setLineWidth(0.45)
    c.circle(px, py, 0.65 * mm, stroke=1, fill=1)

    shelf_w = 11.0 * mm if sub_str else 7.0 * mm
    if tx >= px:
        tx = min(tx, 203.5 * mm - shelf_w)
        shelf_end = tx + shelf_w
    else:
        tx = max(tx, 21.5 * mm + shelf_w)
        shelf_end = tx - shelf_w

    c.line(px, py, tx, ty)
    c.line(tx, ty, shelf_end, ty)
    cx = (tx + shelf_end) * 0.5
    c.setFont("ArialRus-Bold", 6.8)
    c.drawCentredString(cx, ty + 0.9 * mm, str(pos_str))
    if sub_str:
        c.setFont("ArialRus", 5.0)
        c.drawCentredString(cx, ty - 2.2 * mm, sub_str)
    c.restoreState()


def draw_gost_frame_and_stamp(
    c,
    designation,
    doc_title,
    sub_title,
    material_text,
    scale_str,
    mass_str,
    sheet_no,
    total_sheets,
    order_code,
    barcode_str="",
    mpr_file="",
    compact=False,
    author="Лунин В.И.",
):
    """
    Рисует рамку чертежа А4 по ГОСТ 2.301-68 (левое поле 20 мм, остальные 5 мм -> 185x287 мм)
    и основную надпись (штамп) по ГОСТ 2.104-2006:
      - compact=False: Форма 1 (185 x 55 мм) для чертежей деталей, СБ и СХ
      - compact=True:  Форма 2а (185 x 15 мм) для ведомостей и карт раскроя
    """
    c.saveState()
    c.setStrokeColorRGB(0, 0, 0)
    c.setFillColorRGB(0, 0, 0)
    # Внешняя рамка поля чертежа (20, 5) -> (205, 292)
    x0, y0, fw, fh = 20 * mm, 5 * mm, 185 * mm, 287 * mm
    c.setLineWidth(1.1)
    c.rect(x0, y0, fw, fh, stroke=1, fill=0)

    # Боковой штамп слева (инвентарный номер, ГОСТ 2.104-2006)
    c.setLineWidth(0.5)
    c.rect(8 * mm, 5 * mm, 12 * mm, 145 * mm, stroke=1, fill=0)
    c.line(13 * mm, 5 * mm, 13 * mm, 150 * mm)
    for hy in (30, 65, 90, 115):
        c.line(8 * mm, hy * mm, 20 * mm, hy * mm)

    now_date = datetime.datetime.now().strftime("%d.%m.%y")

    if compact:
        sh = 15 * mm
        c.setLineWidth(1.0)
        c.rect(x0, y0, fw, sh, stroke=1, fill=0)
        vx = [27, 37, 60, 75, 85, 195]
        for x_mm in vx:
            c.line(x_mm * mm, y0, x_mm * mm, y0 + sh)
        c.setLineWidth(0.4)
        c.line(x0, y0 + 5 * mm, 85 * mm, y0 + 5 * mm)
        c.line(x0, y0 + 10 * mm, 85 * mm, y0 + 10 * mm)
        c.line(195 * mm, y0 + 7 * mm, 205 * mm, y0 + 7 * mm)

        c.setFont("ArialRus", 5.3)
        for lx, txt in zip([23.5, 32, 48.5, 67.5, 80], ["Изм.", "Лист", "№ докум.", "Подп.", "Дата"]):
            c.drawCentredString(lx * mm, y0 + 1.4 * mm, txt)
        c.drawCentredString(32 * mm, y0 + 6.4 * mm, "Разраб.")
        c.drawCentredString(48.5 * mm, y0 + 6.4 * mm, author)
        c.drawCentredString(67.5 * mm, y0 + 6.4 * mm, "ЕСКД")
        c.drawCentredString(80 * mm, y0 + 6.4 * mm, now_date)

        c.drawCentredString(200 * mm, y0 + 11.2 * mm, "Лист")
        c.setFont("ArialRus-Bold", 8.2)
        c.drawCentredString(200 * mm, y0 + 2.0 * mm, f"{sheet_no}/{total_sheets}")
        draw_fitted_string(c, 140 * mm, y0 + 8.5 * mm, designation, "ArialRus-Bold", 10.5, 7.0, 106 * mm, align="center")
        draw_fitted_string(
            c, 140 * mm, y0 + 2.4 * mm,
            f"{doc_title} — {sub_title} | Заказ № {order_code}",
            "ArialRus", 7.0, 5.2, 106 * mm, align="center"
        )
        c.restoreState()
        return

    # Полная Форма 1 ГОСТ 2.104-2006 (185 x 55 мм)
    sh = 55 * mm
    c.setLineWidth(1.0)
    c.rect(x0, y0, fw, sh, stroke=1, fill=0)

    # Левый блок 65 мм (x: 20..85 мм)
    c.line(85 * mm, y0, 85 * mm, y0 + sh)
    # Правый блок 50 мм (x: 155..205 мм)
    c.line(155 * mm, y0, 155 * mm, y0 + 40 * mm)
    # Верхняя строка Обозначения документа (высота 15 мм: y = 45..60 мм, x = 85..205 мм)
    c.line(85 * mm, y0 + 40 * mm, 205 * mm, y0 + 40 * mm)
    # Разделение центрального блока (Наименование изделия/детали y=15..40 мм, Материал y=0..15 мм)
    c.line(85 * mm, y0 + 15 * mm, 205 * mm, y0 + 15 * mm)

    # Правый блок: Лит (15 мм) | Масса (17 мм) | Масштаб (18 мм) на высоте y0+20..y0+40
    c.line(155 * mm, y0 + 20 * mm, 205 * mm, y0 + 20 * mm)
    c.line(155 * mm, y0 + 35 * mm, 205 * mm, y0 + 35 * mm)
    c.line(170 * mm, y0 + 20 * mm, 170 * mm, y0 + 40 * mm)
    c.line(187 * mm, y0 + 20 * mm, 187 * mm, y0 + 40 * mm)
    # Строка Лист / Листов (y0+15..y0+20)
    c.line(175 * mm, y0 + 15 * mm, 175 * mm, y0 + 20 * mm)

    # Сетка левого блока (11 строк по 5 мм)
    c.setLineWidth(0.4)
    for r in range(1, 11):
        c.line(x0, y0 + r * 5 * mm, 85 * mm, y0 + r * 5 * mm)
    c.line(27 * mm, y0 + 30 * mm, 27 * mm, y0 + 55 * mm)
    c.line(37 * mm, y0, 37 * mm, y0 + 55 * mm)
    c.line(60 * mm, y0, 60 * mm, y0 + 55 * mm)
    c.line(75 * mm, y0, 75 * mm, y0 + 55 * mm)

    c.setFont("ArialRus", 5.5)
    for lx, txt in zip([23.5, 32, 48.5, 67.5, 80], ["Изм.", "Лист", "№ докум.", "Подп.", "Дата"]):
        c.drawCentredString(lx * mm, y0 + 31.3 * mm, txt)

    roles = [
        (26.3, "Разраб.", author, now_date),
        (21.3, "Пров.", "ОТК", now_date),
        (16.3, "Т. контр.", "Технолог", now_date),
        (6.3, "Н. контр.", "ГОСТ ЕСКД", now_date),
        (1.3, "Утв.", "", ""),
    ]
    for ry, role, person, dt in roles:
        c.drawString(21 * mm, y0 + ry * mm, role)
        if person:
            c.drawString(38 * mm, y0 + ry * mm, person)
        if dt:
            c.drawCentredString(80 * mm, y0 + ry * mm, dt)

    # Графа 2: Децимальное обозначение документа (МК.741121.001.00.001)
    draw_fitted_string(c, 145 * mm, y0 + 45.5 * mm, designation, "ArialRus-Bold", 12.0, 8.0, 114 * mm, align="center")
    draw_fitted_string(
        c, 145 * mm, y0 + 41.2 * mm,
        f"Децимальный шифр ЕСКД (ГОСТ 2.201-80) | Заказ в произв.: № {order_code}",
        "ArialRus", 6.0, 4.8, 114 * mm, align="center"
    )

    # Графа 1: Наименование изделия и детали (ширина ячейки 70 мм: x = 85..155 мм, центр 120 мм)
    draw_fitted_string(c, 120 * mm, y0 + 33.8 * mm, doc_title, "ArialRus", 7.4, 5.2, 66 * mm, align="center")
    draw_fitted_string(c, 120 * mm, y0 + 25.0 * mm, sub_title, "ArialRus-Bold", 8.6, 5.2, 66 * mm, align="center")
    draw_fitted_string(
        c, 120 * mm, y0 + 17.5 * mm,
        "Типовая конструкция (присадка и габариты инвариантны к цвету)",
        "ArialRus", 5.8, 4.5, 66 * mm, align="center"
    )

    # Графа 3: Обозначение материала детали (ширина ячейки 70 мм: x = 85..155 мм)
    mat_lines = material_text.split("\n")
    draw_fitted_string(c, 120 * mm, y0 + 9.2 * mm, mat_lines[0], "ArialRus-Bold", 7.0, 4.8, 66 * mm, align="center")
    if len(mat_lines) > 1:
        draw_fitted_string(c, 120 * mm, y0 + 3.5 * mm, mat_lines[1], "ArialRus", 6.0, 4.5, 66 * mm, align="center")

    # Графы 4, 5, 6: Лит., Масса, Масштаб
    c.setFont("ArialRus", 5.5)
    c.drawCentredString(162.5 * mm, y0 + 36.2 * mm, "Лит.")
    c.drawCentredString(178.5 * mm, y0 + 36.2 * mm, "Масса")
    c.drawCentredString(196.0 * mm, y0 + 36.2 * mm, "Масштаб")
    c.setFont("ArialRus-Bold", 8.2)
    c.drawCentredString(162.5 * mm, y0 + 26.0 * mm, "С")
    c.drawCentredString(178.5 * mm, y0 + 26.0 * mm, mass_str)
    c.drawCentredString(196.0 * mm, y0 + 26.0 * mm, scale_str)

    # Графы 7, 8: Лист / Листов
    c.setFont("ArialRus", 6.0)
    c.drawString(156.5 * mm, y0 + 16.3 * mm, f"Лист {sheet_no}")
    c.drawString(176.5 * mm, y0 + 16.3 * mm, f"Листов {total_sheets}")

    # Графа 9 (155..205 мм, ширина 50 мм): Предприятие / Штрихкод ЧПУ (строго внутри ячейки без выхода за рамку!)
    if barcode_str:
        bw = 0.145 * mm
        bc = code128.Code128(barcode_str, barHeight=6.2 * mm, barWidth=bw, quiet=False)
        if bc.width > 45.0 * mm:
            bw = bw * (45.0 * mm / bc.width)
            bc = code128.Code128(barcode_str, barHeight=6.2 * mm, barWidth=bw, quiet=False)
        bc_x = 155 * mm + (50 * mm - bc.width) * 0.5
        bc.drawOn(c, bc_x, y0 + 5.5 * mm)
        bc_lbl = f"УП ЧПУ: {mpr_file}" if mpr_file else f"Штрихкод: {barcode_str} (без ЧПУ)"
        draw_fitted_string(c, 180 * mm, y0 + 1.8 * mm, bc_lbl, "ArialRus-Bold", 5.5, 4.3, 47 * mm, align="center")
    else:
        c.setFont("ArialRus-Bold", 6.8)
        c.drawCentredString(180 * mm, y0 + 8.5 * mm, "БАЗИС -> Cut Rite V9")
        c.setFont("ArialRus", 5.8)
        c.drawCentredString(180 * mm, y0 + 3.5 * mm, "HOMAG Sawteq B-200 + WoodWOP")

    # Верхняя перевёрнутая рамка обозначения по ГОСТ 2.104-2006 (14 x 70 мм в левом верхнем углу)
    c.setLineWidth(0.6)
    c.rect(x0, y0 + fh - 14 * mm, 70 * mm, 14 * mm, stroke=1, fill=0)
    c.saveState()
    c.translate(x0 + 35 * mm, y0 + fh - 7 * mm)
    c.rotate(180)
    draw_fitted_string(c, 0, -2.5, designation, "ArialRus-Bold", 8.5, 6.0, 66 * mm, align="center")
    c.restoreState()

    c.restoreState()


def draw_specification_page(c, parts, furniture_bom, part_to_patterns, product_cipher, model_name, order_code, color_info, sheet_no, total_sheets):
    """Лист 1: Спецификация по ГОСТ 2.106-96 и сводная производственная ведомость заказа."""
    draw_gost_frame_and_stamp(
        c,
        designation=f"{product_cipher} СП",
        doc_title=f"Изделие: {model_name}",
        sub_title="Спецификация ГОСТ 2.106-96",
        material_text=color_info,
        scale_str="-",
        mass_str="-",
        sheet_no=sheet_no,
        total_sheets=total_sheets,
        order_code=order_code,
        compact=True,
    )

    y = 283 * mm
    draw_fitted_string(
        c, 22 * mm, y,
        f"СПЕЦИФИКАЦИЯ ПО ГОСТ 2.106-96: {product_cipher} — Изделие «{model_name}» (Заказ № {order_code})",
        "ArialRus-Bold", 10.2, 7.5, 181 * mm
    )
    y -= 4.8 * mm
    draw_fitted_string(
        c, 22 * mm, y,
        f"Исполнение материалов заказа: {color_info.replace(chr(10), ' | ')} | Децимальный шифр ЧПУ инвариантен к цвету!",
        "ArialRus", 6.2, 4.8, 181 * mm
    )
    y -= 5.0 * mm

    # Раздел 1: Документация и Сборочные единицы
    c.setFont("ArialRus-Bold", 7.6)
    c.drawString(22 * mm, y, "1. ДОКУМЕНТАЦИЯ И СБОРОЧНЫЕ ЕДИНИЦЫ (ГОСТ 2.102-2013 / ГОСТ 2.201-80):")
    y -= 4.0 * mm
    docs = [
        (f"{product_cipher} СБ", f"{model_name}. Сборочный чертёж (Вид спереди, Разрез А-А, Разрез Б-Б)", "Лист 2"),
        (f"{product_cipher} СХ", f"{model_name}. Схема сборки аксонометрическая (3D взрыв-схема + порядок сборки + крепёж)", "Лист 3"),
        (f"{product_cipher} КР", f"{model_name}. Карты раскроя плит (Cut Rite V9 -> HOMAG Sawteq B-200)", f"Лист {total_sheets}"),
        (f"{product_cipher}.01.000", "Корпус секретера (сборочная единица каркаса, поз. 1..9)", "1 компл."),
        (f"{product_cipher}.02.000", "Фасадная группа (створки распашные и дверь секретера откидная, поз. 10..12)", "1 компл."),
    ]
    for d_code, d_name, d_note in docs:
        c.setFont("ArialRus-Bold", 6.5)
        c.drawString(24 * mm, y, d_code)
        draw_fitted_string(c, 56 * mm, y, d_name, "ArialRus", 6.5, 5.0, 128 * mm)
        c.setFont("ArialRus", 6.5)
        c.drawRightString(203 * mm, y, d_note)
        y -= 3.7 * mm

    y -= 1.8 * mm
    # Раздел 2: Детали (таблица с децимальными шифрами, размерами, кромками и ЧПУ — без обрезки строк)
    c.setFont("ArialRus-Bold", 7.6)
    c.drawString(22 * mm, y, "2. ДЕТАЛИ (с привязкой размеров, кромок и программ присадки ЧПУ к децимальному шифру ГОСТ):")
    y -= 4.2 * mm

    headers = ["Поз", "Обозначение ГОСТ", "Наименование по ЕСКД", "Кол", "Материал заказа", "Пильный ДxШ", "Чистовой ДxШ", "Кромки L1/L2/W1/W2", "УП ЧПУ (.mpr)"]
    col_x = [21.2, 26.0, 50.8, 88.5, 93.0, 116.5, 130.0, 143.5, 177.5]
    col_w = [4.4,  24.4, 37.3, 4.2,  23.0, 13.1,  13.1,  33.5,  26.0]
    c.setLineWidth(0.5)
    c.line(21 * mm, y + 2.8 * mm, 204 * mm, y + 2.8 * mm)
    for hx, hw, ht in zip(col_x, col_w, headers):
        draw_fitted_string(c, hx * mm, y, ht, "ArialRus-Bold", 5.3, 4.3, hw * mm)
    c.line(21 * mm, y - 1.5 * mm, 204 * mm, y - 1.5 * mm)
    y -= 4.4 * mm

    part_row_step = min(4.1 * mm, max(2.6 * mm, (92 * mm) / max(len(parts), 1)))
    total_parts_qty = 0
    for p in parts:
        if y < 23 * mm:
            c.showPage()
            draw_gost_frame_and_stamp(
                c, f"{product_cipher} СП", f"Изделие: {model_name}", "Спецификация ГОСТ 2.106-96 (продолжение)",
                color_info, "-", "-", sheet_no, total_sheets, order_code, compact=True,
            )
            y = 280 * mm
        total_parts_qty += p["qty"]
        edges_txt = f"{p['e1'] or '-'}/{p['e2'] or '-'}/{p['e3'] or '-'}/{p['e4'] or '-'}"
        cnc_txt = p["mpr_file"] if p["mpr_file"] else "без присадки"
        draw_fitted_string(c, col_x[0] * mm, y, str(p["pos"]), "ArialRus-Bold", 5.4, 4.2, col_w[0] * mm)
        draw_fitted_string(c, col_x[1] * mm, y, p["designation"], "ArialRus-Bold", 5.3, 4.2, col_w[1] * mm)
        draw_fitted_string(c, col_x[2] * mm, y, p["name"], "ArialRus", 5.4, 4.1, col_w[2] * mm)
        draw_fitted_string(c, col_x[3] * mm, y, str(p["qty"]), "ArialRus-Bold", 5.4, 4.2, col_w[3] * mm)
        draw_fitted_string(c, col_x[4] * mm, y, p["mat"], "ArialRus", 5.3, 4.0, col_w[4] * mm)
        draw_fitted_string(c, col_x[5] * mm, y, f"{p['saw_L']:.1f}x{p['saw_W']:.1f}", "ArialRus", 5.2, 4.0, col_w[5] * mm)
        draw_fitted_string(c, col_x[6] * mm, y, f"{p['fin_L']:.1f}x{p['fin_W']:.1f}", "ArialRus", 5.2, 4.0, col_w[6] * mm)
        draw_fitted_string(c, col_x[7] * mm, y, edges_txt, "ArialRus", 5.1, 3.8, col_w[7] * mm)
        draw_fitted_string(c, col_x[8] * mm, y, cnc_txt, "ArialRus-Bold", 5.0, 3.9, col_w[8] * mm)

        c.setLineWidth(0.2)
        c.setStrokeColorRGB(0.75, 0.75, 0.75)
        c.line(21 * mm, y - 1.3 * mm, 204 * mm, y - 1.3 * mm)
        c.setStrokeColorRGB(0, 0, 0)
        y -= part_row_step

    c.setLineWidth(0.5)
    c.line(21 * mm, y + 2.5 * mm, 204 * mm, y + 2.5 * mm)
    c.setFont("ArialRus-Bold", 6.4)
    c.drawString(22 * mm, y - 1.0 * mm, f"Итого уникальных позиций деталей: {len(parts)} поз. | Общее количество деталей на изделие: {total_parts_qty} шт.")
    y -= 6.2 * mm

    if y < 45 * mm:
        c.showPage()
        draw_gost_frame_and_stamp(
            c, f"{product_cipher} СП", f"Изделие: {model_name}", "Спецификация ГОСТ 2.106-96 (фурнитура)",
            color_info, "-", "-", sheet_no, total_sheets, order_code, compact=True,
        )
        y = 280 * mm

    # Раздел 3: Стандартные изделия и фурнитура (из 3D модели — без обрезки строк)
    c.setFont("ArialRus-Bold", 7.6)
    c.drawString(22 * mm, y, "3. СТАНДАРТНЫЕ ИЗДЕЛИЯ И КРЕПЁЖНАЯ ФУРНИТУРА (спецификация крепежа из 3D-модели):")
    y -= 4.2 * mm

    f_headers = ["Поз.", "Обозначение / Код", "Наименование крепежа / фурнитуры по ГОСТ и каталогу", "Кол-во", "Примечание (назначение в узлах сборки)"]
    f_col_x = [21.5, 29.5, 56.0, 138.0, 149.5]
    f_col_w = [7.5,  26.0, 81.0, 11.0,  54.0]
    c.line(21 * mm, y + 2.8 * mm, 204 * mm, y + 2.8 * mm)
    for hx, hw, ht in zip(f_col_x, f_col_w, f_headers):
        draw_fitted_string(c, hx * mm, y, ht, "ArialRus-Bold", 5.8, 4.6, hw * mm)
    c.line(21 * mm, y - 1.5 * mm, 204 * mm, y - 1.5 * mm)
    y -= 4.2 * mm

    for f_idx, f_item in enumerate(furniture_bom, len(parts) + 1):
        if y < 23 * mm:
            break
        draw_fitted_string(c, f_col_x[0] * mm, y, str(f_idx), "ArialRus-Bold", 5.8, 4.8, f_col_w[0] * mm)
        draw_fitted_string(c, f_col_x[1] * mm, y, f_item["code"], "ArialRus-Bold", 5.8, 4.6, f_col_w[1] * mm)
        draw_fitted_string(c, f_col_x[2] * mm, y, f_item["title"], "ArialRus", 5.8, 4.5, f_col_w[2] * mm)
        draw_fitted_string(c, f_col_x[3] * mm, y, f"{f_item['qty']} шт.", "ArialRus-Bold", 5.8, 4.8, f_col_w[3] * mm)
        draw_fitted_string(c, f_col_x[4] * mm, y, f_item["note"], "ArialRus", 5.5, 4.4, f_col_w[4] * mm)
        c.setLineWidth(0.18)
        c.setStrokeColorRGB(0.80, 0.80, 0.80)
        c.line(21 * mm, y - 1.3 * mm, 204 * mm, y - 1.3 * mm)
        c.setStrokeColorRGB(0, 0, 0)
        y -= 3.9 * mm

    c.setLineWidth(0.5)
    c.line(21 * mm, y + 2.2 * mm, 204 * mm, y + 2.2 * mm)
    c.showPage()


def draw_assembly_drawing_sb(c, parts, raw_panels, product_cipher, model_name, order_code, color_info, sheet_no, total_sheets):
    """
    Лист 2: Сборочный чертёж изделия (СБ) по ГОСТ 2.109-73:
      - Главный вид (Вид спереди) с каркасом и контурами фасадов,
      - Разрез А-А (Вид сбоку) с высотными отметками полок и скосом под плинтус,
      - Сечение Б-Б (Горизонтальный разрез по нише секретера),
      - Выносные позиции Поз. 1..12 строго внутри рамки поля чертежа [20..205 мм].
    """
    total_mass = sum(p.get("mass_kg", 1.0) * p["qty"] for p in parts)
    draw_gost_frame_and_stamp(
        c,
        designation=f"{product_cipher} СБ",
        doc_title=f"Изделие: {model_name}",
        sub_title="Сборочный чертёж (СБ)",
        material_text=color_info,
        scale_str="1:15",
        mass_str=f"{total_mass:.1f} кг",
        sheet_no=sheet_no,
        total_sheets=total_sheets,
        order_code=order_code,
        compact=False,
    )

    bboxes = []
    for rp in raw_panels:
        wb = rp.get("world_bbox")
        if wb:
            bboxes.append({
                "pos": str(rp.get("pos", "1")),
                "name": rp.get("name", ""),
                "x0": wb[0], "y0": wb[1], "z0": wb[2],
                "x1": wb[3], "y1": wb[4], "z1": wb[5],
            })

    if not bboxes:
        bboxes = [
            {"pos": "1", "name": "Крышка верхняя", "x0": 0, "y0": 1684, "z0": 0, "x1": 800, "y1": 1700, "z1": 380},
            {"pos": "2", "name": "Боковина левая", "x0": 0, "y0": 0, "z0": 0, "x1": 16, "y1": 1684, "z1": 380},
            {"pos": "3", "name": "Боковина правая", "x0": 784, "y0": 0, "z0": 0, "x1": 800, "y1": 1684, "z1": 380},
            {"pos": "4", "name": "Горизонталь проходная", "x0": 16, "y0": 50, "z0": 0, "x1": 784, "y1": 66, "z1": 380},
            {"pos": "4", "name": "Горизонталь проходная", "x0": 16, "y0": 450, "z0": 0, "x1": 784, "y1": 466, "z1": 380},
            {"pos": "4", "name": "Горизонталь проходная", "x0": 16, "y0": 1250, "z0": 0, "x1": 784, "y1": 1266, "z1": 380},
            {"pos": "5", "name": "Горизонталь средняя", "x0": 16, "y0": 750, "z0": 0, "x1": 784, "y1": 766, "z1": 380},
            {"pos": "6", "name": "Полка съёмная", "x0": 18, "y0": 1460, "z0": 0, "x1": 782, "y1": 1476, "z1": 360},
            {"pos": "7", "name": "Стенка задняя", "x0": 0, "y0": 50, "z0": -3, "x1": 800, "y1": 1700, "z1": 0},
            {"pos": "8", "name": "Полка ниши секретера", "x0": 16, "y0": 1036, "z0": 0, "x1": 784, "y1": 1052, "z1": 280},
            {"pos": "9", "name": "Перегородка вертикальная", "x0": 216, "y0": 766, "z0": 0, "x1": 232, "y1": 1036, "z1": 280},
            {"pos": "9", "name": "Перегородка вертикальная", "x0": 432, "y0": 766, "z0": 0, "x1": 448, "y1": 1036, "z1": 280},
            {"pos": "10", "name": "Дверь нижняя левая", "x0": 2, "y0": 52, "z0": 380, "x1": 398, "y1": 464, "z1": 396},
            {"pos": "11", "name": "Дверь нижняя правая", "x0": 402, "y0": 52, "z0": 380, "x1": 798, "y1": 464, "z1": 396},
            {"pos": "12", "name": "Дверь секретера откидная", "x0": 2, "y0": 752, "z0": 380, "x1": 798, "y1": 1264, "z1": 396},
        ]

    W_tot = max(b["x1"] for b in bboxes) - min(b["x0"] for b in bboxes)
    H_tot = max(b["y1"] for b in bboxes) - min(b["y0"] for b in bboxes)
    D_tot = max(b["z1"] for b in bboxes) - min(b["z0"] for b in bboxes)

    sc = (1.0 / 15.0) * mm

    # --- 1. ГЛАВНЫЙ ВИД (ВИД СПЕРЕДИ, X-Y) ---
    # Смещаем ox1 = 45 мм, чтобы левые выноски Поз.1, 2, 6, 8, 9, 10 гарантированно лежали внутри поля [22..44 мм]
    ox1, oy1 = 45 * mm, 148 * mm
    c.setFont("ArialRus-Bold", 8.0)
    c.drawCentredString(ox1 + (W_tot * sc) * 0.5, oy1 + H_tot * sc + 10.5 * mm, "Главный вид (фасады показаны условно прозрачными)")

    for b in bboxes:
        if b["pos"] == "7":
            c.setStrokeColorRGB(0.55, 0.55, 0.55)
            c.setFillColorRGB(0.95, 0.95, 0.95)
            c.setLineWidth(0.4)
            c.rect(ox1 + b["x0"] * sc, oy1 + b["y0"] * sc, (b["x1"] - b["x0"]) * sc, (b["y1"] - b["y0"]) * sc, stroke=1, fill=1)

    for b in bboxes:
        if b["pos"] not in ("7", "10", "11", "12"):
            c.setStrokeColorRGB(0.05, 0.15, 0.35)
            c.setFillColorRGB(0.86, 0.92, 0.98)
            c.setLineWidth(0.65)
            c.rect(ox1 + b["x0"] * sc, oy1 + b["y0"] * sc, (b["x1"] - b["x0"]) * sc, (b["y1"] - b["y0"]) * sc, stroke=1, fill=1)

    for b in bboxes:
        if b["pos"] in ("10", "11", "12"):
            c.saveState()
            c.setDash([4, 2, 1, 2], 0)
            c.setStrokeColorRGB(0.65, 0.15, 0.05)
            c.setLineWidth(0.75)
            rx = ox1 + b["x0"] * sc
            ry = oy1 + b["y0"] * sc
            rw = (b["x1"] - b["x0"]) * sc
            rh = (b["y1"] - b["y0"]) * sc
            c.rect(rx, ry, rw, rh, stroke=1, fill=0)
            c.setLineWidth(0.35)
            if b["pos"] == "10":
                c.line(rx, ry, rx + rw, ry + rh * 0.5)
                c.line(rx + rw, ry + rh * 0.5, rx, ry + rh)
            elif b["pos"] == "11":
                c.line(rx + rw, ry, rx, ry + rh * 0.5)
                c.line(rx, ry + rh * 0.5, rx + rw, ry + rh)
            elif b["pos"] == "12":
                c.line(rx, ry, rx + rw * 0.5, ry + rh)
                c.line(rx + rw * 0.5, ry + rh, rx + rw, ry)
            c.restoreState()

    # Линии разрезов А-А и Б-Б
    c.saveState()
    c.setStrokeColorRGB(0, 0, 0)
    c.setLineWidth(0.8)
    ax_x = ox1 + 310 * sc
    c.line(ax_x, oy1 - 3.5 * mm, ax_x, oy1 + 2 * mm)
    c.line(ax_x, oy1 + H_tot * sc - 2 * mm, ax_x, oy1 + H_tot * sc + 3.5 * mm)
    c.setFont("ArialRus-Bold", 7.5)
    c.drawString(ax_x + 1.0 * mm, oy1 + H_tot * sc + 1.8 * mm, "А")
    c.drawString(ax_x + 1.0 * mm, oy1 - 3.5 * mm, "А")

    bx_y = oy1 + 935 * sc
    c.line(ox1 - 3.5 * mm, bx_y, ox1 + 2 * mm, bx_y)
    c.line(ox1 + W_tot * sc - 2 * mm, bx_y, ox1 + W_tot * sc + 3.5 * mm, bx_y)
    c.drawString(ox1 - 5.0 * mm, bx_y + 1.0 * mm, "Б")
    c.drawString(ox1 + W_tot * sc + 2.2 * mm, bx_y + 1.0 * mm, "Б")
    c.restoreState()

    # Размерные линии Главного вида
    draw_dim_line_h(c, ox1, ox1 + W_tot * sc, oy1 + H_tot * sc, oy1 + H_tot * sc + 5.2 * mm, f"{W_tot:.0f}")
    draw_dim_line_h(c, ox1 + 16 * sc, ox1 + (W_tot - 16) * sc, oy1, oy1 - 5.2 * mm, f"{W_tot - 32:.0f} (внутр.)")
    draw_dim_line_v(c, ox1, ox1 - 6.5 * mm, oy1, oy1 + H_tot * sc, f"{H_tot:.0f}")

    # Полки-выноски Поз. 1..12 строго по фактическим координатам панелей Секретер.b3d
    callouts_front = [
        # Левая сторона (tx = ox1 - 11.5 мм = 33.5 мм, полка до 22.5 мм > 20 мм)
        ("1", 240, 1692, ox1 - 11.5 * mm, oy1 + 1720 * sc),
        ("2", 8, 1575, ox1 - 11.5 * mm, oy1 + 1575 * sc),
        ("6", 200, 1468, ox1 - 11.5 * mm, oy1 + 1430 * sc),
        ("8", 120, 1044, ox1 - 11.5 * mm, oy1 + 1065 * sc),
        ("9", 224, 860, ox1 - 11.5 * mm, oy1 + 810 * sc),
        ("10", 160, 260, ox1 - 11.5 * mm, oy1 + 260 * sc),
        # Правая сторона (tx = ox1 + W_tot * sc + 4.5 мм)
        ("3", 792, 1560, ox1 + W_tot * sc + 4.5 * mm, oy1 + 1560 * sc),
        ("4", 580, 1258, ox1 + W_tot * sc + 4.5 * mm, oy1 + 1275 * sc),
        ("12", 680, 1100, ox1 + W_tot * sc + 4.5 * mm, oy1 + 1100 * sc),
        ("5", 580, 758, ox1 + W_tot * sc + 4.5 * mm, oy1 + 758 * sc),
        ("4", 580, 458, ox1 + W_tot * sc + 4.5 * mm, oy1 + 458 * sc),
        ("11", 640, 260, ox1 + W_tot * sc + 4.5 * mm, oy1 + 260 * sc),
        ("4", 580, 58, ox1 + W_tot * sc + 4.5 * mm, oy1 + 40 * sc),
    ]
    for pos_id, px_m, py_m, tx, ty in callouts_front:
        sub = f".00.{int(pos_id):03d}" if pos_id.isdigit() else ""
        draw_leader_callout(c, ox1 + px_m * sc, oy1 + py_m * sc, tx, ty, f"Поз.{pos_id}", sub)

    # --- 2. РАЗРЕЗ А-А (ВИД СБОКУ, Z-Y) ---
    ox2, oy2 = 146 * mm, 148 * mm
    c.setFillColorRGB(0, 0, 0)
    c.setFont("ArialRus-Bold", 8.0)
    c.drawCentredString(ox2 + (D_tot * sc) * 0.5, oy2 + H_tot * sc + 10.5 * mm, "Разрез А-А (профиль)")

    c.setStrokeColorRGB(0.2, 0.2, 0.2)
    c.setFillColorRGB(0.95, 0.95, 0.95)
    c.setLineWidth(0.6)
    p_side = c.beginPath()
    p_side.moveTo(ox2 + 50 * sc, oy2)
    p_side.lineTo(ox2 + 380 * sc, oy2)
    p_side.lineTo(ox2 + 380 * sc, oy2 + 1684 * sc)
    p_side.lineTo(ox2, oy2 + 1684 * sc)
    p_side.lineTo(ox2, oy2 + 50 * sc)
    p_side.close()
    c.drawPath(p_side, stroke=1, fill=1)

    for b in bboxes:
        if b["pos"] in ("2", "3"):
            continue
        z0_c = max(b["z0"], -3.0)
        z1_c = b["z1"]
        c.setStrokeColorRGB(0.05, 0.2, 0.45)
        c.setFillColorRGB(0.82, 0.90, 0.98 if b["pos"] not in ("10", "11", "12") else 0.78)
        c.setLineWidth(0.55)
        c.rect(ox2 + z0_c * sc, oy2 + b["y0"] * sc, max((z1_c - z0_c) * sc, 0.6 * mm), (b["y1"] - b["y0"]) * sc, stroke=1, fill=1)

    draw_dim_line_h(c, ox2, ox2 + 380 * sc, oy2 + H_tot * sc, oy2 + H_tot * sc + 5.2 * mm, "380 (корпус)")
    draw_dim_line_h(c, ox2 - 3 * sc, ox2 + 396 * sc, oy2, oy2 - 5.2 * mm, "399 (с фасадом и ДВП)")
    draw_leader_callout(c, ox2 - 1.5 * sc, oy2 + 1150 * sc, ox2 - 12 * mm, oy2 + 1150 * sc, "Поз.7", ".00.007 (ДВП)")

    elevs = [50, 450, 750, 1036, 1250, 1460, 1684]
    c.setFillColorRGB(0, 0, 0)
    c.setFont("ArialRus", 5.4)
    for el in elevs:
        ey = oy2 + el * sc
        c.setLineWidth(0.25)
        c.setStrokeColorRGB(0.4, 0.4, 0.4)
        c.line(ox2 + 396 * sc, ey, ox2 + 396 * sc + 13 * mm, ey)
        c.drawString(ox2 + 396 * sc + 1.5 * mm, ey + 0.6 * mm, f"H={el}")

    # --- 3. РАЗРЕЗ Б-Б (ГОРИЗОНТАЛЬНОЕ СЕЧЕНИЕ X-Z В МАСШТАБЕ 1:10 ПО НИШЕ СЕКРЕТЕРА) ---
    sc_plan = (1.0 / 10.0) * mm
    ox3, oy3 = 38 * mm, 76 * mm
    c.setFillColorRGB(0, 0, 0)
    c.setFont("ArialRus-Bold", 7.8)
    c.drawString(ox3 - 6 * mm, oy3 + 46.5 * mm, "Горизонтальный разрез Б-Б (М 1:10 — сечение по нише секретера)")

    # Контур нижней горизонтали Поз.5 (768х380)
    c.setStrokeColorRGB(0.15, 0.15, 0.15)
    c.setFillColorRGB(0.96, 0.96, 0.96)
    c.setLineWidth(0.6)
    c.rect(ox3 + 16 * sc_plan, oy3, 768 * sc_plan, 380 * sc_plan, stroke=1, fill=1)

    # Боковины левая Поз.2 и правая Поз.3 (16х380)
    c.setFillColorRGB(0.82, 0.90, 0.98)
    c.rect(ox3, oy3, 16 * sc_plan, 380 * sc_plan, stroke=1, fill=1)
    c.rect(ox3 + 784 * sc_plan, oy3, 16 * sc_plan, 380 * sc_plan, stroke=1, fill=1)

    # Стенка задняя ДВП Поз.7 (800х3)
    c.setFillColorRGB(0.75, 0.75, 0.75)
    c.rect(ox3, oy3 - 3 * sc_plan, 800 * sc_plan, 3 * sc_plan, stroke=1, fill=1)

    # Полка ниши секретера Поз.8 (768х280, z=0..280) и две вертикальные перегородки Поз.9 (x=216..232 и 432..448, z=0..280)
    c.setFillColorRGB(0.88, 0.95, 0.88)
    c.rect(ox3 + 16 * sc_plan, oy3, 768 * sc_plan, 280 * sc_plan, stroke=1, fill=1)
    c.setFillColorRGB(0.72, 0.86, 0.98)
    c.rect(ox3 + 216 * sc_plan, oy3, 16 * sc_plan, 280 * sc_plan, stroke=1, fill=1)
    c.rect(ox3 + 432 * sc_plan, oy3, 16 * sc_plan, 280 * sc_plan, stroke=1, fill=1)

    # Откидная дверь секретера Поз.12 (796х16, z=380..396)
    c.setFillColorRGB(0.98, 0.90, 0.84)
    c.rect(ox3 + 2 * sc_plan, oy3 + 380 * sc_plan, 796 * sc_plan, 16 * sc_plan, stroke=1, fill=1)

    draw_dim_line_h(c, ox3, ox3 + 800 * sc_plan, oy3, oy3 - 6 * mm, "800")
    draw_dim_line_h(c, ox3 + 16 * sc_plan, ox3 + 216 * sc_plan, oy3 + 396 * sc_plan, oy3 + 42.5 * mm, "200", font_size=5.6)
    draw_dim_line_h(c, ox3 + 232 * sc_plan, ox3 + 432 * sc_plan, oy3 + 396 * sc_plan, oy3 + 42.5 * mm, "200", font_size=5.6)
    draw_dim_line_h(c, ox3 + 448 * sc_plan, ox3 + 784 * sc_plan, oy3 + 396 * sc_plan, oy3 + 42.5 * mm, "336 (Поз.8,9)", font_size=5.6)
    draw_dim_line_v(c, ox3 + 800 * sc_plan, ox3 + 800 * sc_plan + 6.5 * mm, oy3, oy3 + 380 * sc_plan, "380")
    draw_dim_line_v(c, ox3, ox3 - 6.5 * mm, oy3, oy3 + 280 * sc_plan, "280 (Поз.8,9)")

    # Технические требования по ГОСТ 2.316-2008 справа от разреза Б-Б
    tx_tt = 131 * mm
    ty_tt = 122 * mm
    c.setFillColorRGB(0, 0, 0)
    c.setFont("ArialRus-Bold", 7.2)
    c.drawString(tx_tt, ty_tt, "ТЕХНИЧЕСКИЕ ТРЕБОВАНИЯ (ГОСТ 16371-2014):")
    tt_lines = [
        "1. Предельные отклонения габаритных размеров изделия ±1,5 мм.",
        "2. Детали поз. 1..12 изготавливать строго по рабочим чертежам",
        f"   {product_cipher}.00.001 .. {product_cipher}.00.012.",
        "3. Присадка и расстановка кромки привязаны к децимальному",
        "   шифру ЕСКД и не зависят от сменного декора ЛДСП/кромки.",
        "4. Зазор между фасадными дверями поз. 10, 11, 12 — 4,0 мм.",
        "5. Диагональ каркаса перед креплением стенки задней поз. 7",
        "   выверить с точностью не более 1,5 мм.",
    ]
    for idx_t, tl in enumerate(tt_lines, 1):
        draw_fitted_string(c, tx_tt, ty_tt - idx_t * 3.8 * mm, tl, "ArialRus", 6.0, 4.8, 72 * mm)

    c.showPage()


def draw_iso_box(c, x0, y0, z0, x1, y1, z1, proj_fn, fill_rgb=(0.88, 0.93, 0.99), stroke_rgb=(0.1, 0.2, 0.4), lw=0.55):
    """Рисует 3 видимые грани 3D параллелепипеда в изометрической проекции (спереди-справа-сверху)."""
    c.saveState()
    c.setStrokeColorRGB(*stroke_rgb)
    c.setLineWidth(lw)

    faces = [
        ([(x1, y0, z0), (x1, y0, z1), (x1, y1, z1), (x1, y1, z0)], tuple(max(v - 0.10, 0.0) for v in fill_rgb)),
        ([(x0, y1, z0), (x1, y1, z0), (x1, y1, z1), (x0, y1, z1)], tuple(min(v + 0.04, 1.0) for v in fill_rgb)),
        ([(x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)], fill_rgb),
    ]
    for pts_3d, f_col in faces:
        c.setFillColorRGB(*f_col)
        p = c.beginPath()
        px0, py0 = proj_fn(*pts_3d[0])
        p.moveTo(px0, py0)
        for pt in pts_3d[1:]:
            px, py = proj_fn(*pt)
            p.lineTo(px, py)
        p.close()
        c.drawPath(p, stroke=1, fill=1)
    c.restoreState()


def draw_assembly_scheme_sx(c, parts, raw_panels, furniture_bom, product_cipher, model_name, order_code, color_info, sheet_no, total_sheets):
    """
    Лист 3: Схема сборки монтажная (СХ) по ГОСТ 2.317-2011 / ГОСТ 2.109-73:
      - 3D аксонометрическая взрыв-схема (Exploded Isometric View) с разносом всех деталей,
      - Выноски номеров позиций и децимальных шифров ПОВЕРХ всех 3D-граней (без перекрытий!),
      - Пошаговая инструкция по сборке изделия + схемы узлов + сводная таблица крепежа и фурнитуры для сборки.
    """
    draw_gost_frame_and_stamp(
        c,
        designation=f"{product_cipher} СХ",
        doc_title=f"Изделие: {model_name}",
        sub_title="Схема сборки монтажная (3D взрыв-схема)",
        material_text=color_info,
        scale_str="1:20",
        mass_str="-",
        sheet_no=sheet_no,
        total_sheets=total_sheets,
        order_code=order_code,
        compact=False,
    )

    draw_fitted_string(
        c, 92 * mm, 285.0 * mm,
        f"АКСОНОМЕТРИЧЕСКАЯ СХЕМА СБОРКИ (ВЗРЫВ-СХЕМА 3D): {product_cipher} СХ",
        "ArialRus-Bold", 7.8, 6.0, 111 * mm
    )
    draw_fitted_string(
        c, 92 * mm, 280.5 * mm,
        "Детали показаны в изометрическом разносе вдоль осей X, Y, Z с выносками позиций и децимальных номеров.",
        "ArialRus", 6.0, 4.8, 111 * mm
    )

    ox_iso, oy_iso = 88 * mm, 154 * mm
    sc_iso = 0.044 * mm
    ang_x = math.radians(18.0)
    ang_z = math.radians(32.0)

    def proj(x, y, z):
        px = ox_iso + (x * math.cos(ang_x) + z * math.cos(ang_z)) * sc_iso
        py = oy_iso + (y + x * math.sin(ang_x) - z * math.sin(ang_z)) * sc_iso
        return px, py

    bboxes = []
    for rp in raw_panels:
        wb = rp.get("world_bbox")
        if wb:
            bboxes.append({
                "pos": str(rp.get("pos", "1")),
                "name": rp.get("name", ""),
                "x0": wb[0], "y0": wb[1], "z0": wb[2],
                "x1": wb[3], "y1": wb[4], "z1": wb[5],
            })
    if not bboxes:
        bboxes = [
            {"pos": "7", "name": "Стенка задняя", "x0": 0, "y0": 50, "z0": -3, "x1": 800, "y1": 1700, "z1": 0},
            {"pos": "2", "name": "Боковина левая", "x0": 0, "y0": 0, "z0": 0, "x1": 16, "y1": 1684, "z1": 380},
            {"pos": "4", "name": "Дно (Горизонталь)", "x0": 16, "y0": 50, "z0": 0, "x1": 784, "y1": 66, "z1": 380},
            {"pos": "4", "name": "Горизонталь", "x0": 16, "y0": 450, "z0": 0, "x1": 784, "y1": 466, "z1": 380},
            {"pos": "5", "name": "Горизонталь средняя", "x0": 16, "y0": 750, "z0": 0, "x1": 784, "y1": 766, "z1": 380},
            {"pos": "8", "name": "Полка ниши секретера", "x0": 16, "y0": 1036, "z0": 0, "x1": 784, "y1": 1052, "z1": 280},
            {"pos": "9", "name": "Перегородка", "x0": 216, "y0": 766, "z0": 0, "x1": 232, "y1": 1036, "z1": 280},
            {"pos": "9", "name": "Перегородка", "x0": 432, "y0": 766, "z0": 0, "x1": 448, "y1": 1036, "z1": 280},
            {"pos": "4", "name": "Горизонталь верхняя", "x0": 16, "y0": 1250, "z0": 0, "x1": 784, "y1": 1266, "z1": 380},
            {"pos": "6", "name": "Полка съёмная", "x0": 18, "y0": 1460, "z0": 0, "x1": 782, "y1": 1476, "z1": 360},
            {"pos": "3", "name": "Боковина правая", "x0": 784, "y0": 0, "z0": 0, "x1": 800, "y1": 1684, "z1": 380},
            {"pos": "1", "name": "Крышка верхняя", "x0": 0, "y0": 1684, "z0": 0, "x1": 800, "y1": 1700, "z1": 380},
            {"pos": "10", "name": "Дверь левая", "x0": 2, "y0": 52, "z0": 380, "x1": 398, "y1": 464, "z1": 396},
            {"pos": "11", "name": "Дверь правая", "x0": 402, "y0": 52, "z0": 380, "x1": 798, "y1": 464, "z1": 396},
            {"pos": "12", "name": "Дверь откидная", "x0": 2, "y0": 752, "z0": 380, "x1": 798, "y1": 1264, "z1": 396},
        ]

    def get_explode_offset(b):
        pos = b["pos"]
        if pos == "7":
            return (-160.0, 90.0, -340.0, (0.91, 0.91, 0.91), 0)
        if pos == "2":
            return (-380.0, 0.0, 0.0, (0.80, 0.89, 0.98), 1)
        if pos == "3":
            return (400.0, 0.0, 0.0, (0.80, 0.89, 0.98), 8)
        if pos == "1":
            return (0.0, 300.0, 0.0, (0.78, 0.88, 0.99), 9)
        if pos == "6":
            return (0.0, 0.0, 120.0, (0.90, 0.96, 0.88), 3)
        if pos == "8":
            return (-40.0, 0.0, 80.0, (0.88, 0.95, 0.88), 5)
        if pos == "9":
            return (40.0, 0.0, 80.0, (0.76, 0.88, 0.96), 6)
        if pos in ("10", "11", "12"):
            return (0.0, -40.0 if pos != "12" else 20.0, 500.0, (0.98, 0.89, 0.80), 10 + int(pos))
        return (0.0, 0.0, 0.0, (0.86, 0.92, 0.98), 4)

    enriched = []
    for b in bboxes:
        dx, dy, dz, col, z_ord = get_explode_offset(b)
        enriched.append((z_ord, b["y0"], dx, dy, dz, col, b))
    enriched.sort(key=lambda item: (item[0], item[1]))

    # Проход 1: Пунктирные траектории сборки от разнесённых деталей к каркасу
    c.saveState()
    c.setDash(2, 2)
    c.setStrokeColorRGB(0.45, 0.45, 0.45)
    c.setLineWidth(0.4)
    for _, _, dx, dy, dz, _, b in enriched:
        if abs(dx) + abs(dy) + abs(dz) > 10:
            cx = 0.5 * (b["x0"] + b["x1"])
            cy = 0.5 * (b["y0"] + b["y1"])
            cz = 0.5 * (b["z0"] + b["z1"])
            p_orig = proj(cx, cy, cz)
            p_exp = proj(cx + dx, cy + dy, cz + dz)
            c.line(p_orig[0], p_orig[1], p_exp[0], p_exp[1])
    c.restoreState()

    # Проход 2: Рисуем ВСЕ 3D изометрические блоки (от задних к передним)
    callout_items = []
    for _, _, dx, dy, dz, col, b in enriched:
        x0, y0, z0 = b["x0"] + dx, b["y0"] + dy, b["z0"] + dz
        x1, y1, z1 = b["x1"] + dx, b["y1"] + dy, b["z1"] + dz
        draw_iso_box(c, x0, y0, z0, x1, y1, z1, proj, fill_rgb=col)

        pos = b["pos"]
        cx = 0.5 * (x0 + x1)
        cy = 0.5 * (y0 + y1)
        cz = 0.5 * (z0 + z1)
        # Индивидуальные выноски для частично перекрытых в изометрии панелей
        if pos == "7":
            ax, ay = proj(x0 + 140, y1 - 120, z1)
            bx, by = ax - 14 * mm, ay + 6 * mm
        elif pos == "3":
            ax, ay = proj(cx, y0 + 1350, cz)
            bx, by = ax + 11 * mm, ay + 3 * mm
        elif pos == "2":
            ax, ay = proj(cx, y0 + 850, cz)
            bx, by = ax - 11 * mm, ay
        elif pos == "5":
            ax, ay = proj(x0 + 110, cy, z1)
            bx, by = ax - 16 * mm, ay - 2.5 * mm
        elif pos == "8":
            ax, ay = proj(x0 + 120, cy, z1)
            bx, by = ax - 14 * mm, ay + 4.5 * mm
        elif pos == "6":
            ax, ay = proj(cx + 120, cy, cz)
            bx, by = ax + 7 * mm, ay + 2.5 * mm
        elif pos == "4" and b["y0"] > 1000:
            ax, ay = proj(cx - 120, cy, cz)
            bx, by = ax - 4 * mm, ay - 1.5 * mm
        else:
            ax, ay = proj(cx, cy, cz)
            bx, by = ax, ay
        callout_items.append((pos, ax, ay, bx, by))

    # Проход 3: Рисуем ВСЕ кружки позиций и децимальные шифры ПОВЕРХ всех 3D-деталей с защитой от наложений 2D-боксов
    labeled_positions = set()
    placed_badges = []
    for pos, ax, ay, bx, by in callout_items:
        show_sub = pos not in labeled_positions
        for _ in range(12):
            collision = False
            for pbx, pby, p_sub in placed_badges:
                min_dx = 8.8 * mm if (show_sub or p_sub) else 6.0 * mm
                min_dy = 8.2 * mm if (show_sub or p_sub) else 5.8 * mm
                if abs(bx - pbx) < min_dx and abs(by - pby) < min_dy:
                    collision = True
                    bx += 4.5 * mm if bx >= pbx else -4.5 * mm
                    by += 3.2 * mm if by >= pby else -3.2 * mm
                    break
            if not collision:
                break
        placed_badges.append((bx, by, show_sub))

        c.saveState()
        if math.hypot(bx - ax, by - ay) > 2.8 * mm:
            c.setStrokeColorRGB(0.15, 0.15, 0.15)
            c.setFillColorRGB(0.15, 0.15, 0.15)
            c.setLineWidth(0.45)
            c.circle(ax, ay, 0.65 * mm, stroke=1, fill=1)
            c.line(ax, ay, bx, by)

        # Белая подложка под децимальный номер .00.XXX, чтобы линии граней не мешали чтению
        if show_sub:
            labeled_positions.add(pos)
            sub_txt = f".00.{int(pos):03d}" if pos.isdigit() else pos
            c.setFillColorRGB(1.0, 1.0, 1.0)
            c.rect(bx - 4.0 * mm, by - 5.2 * mm, 8.0 * mm, 2.5 * mm, stroke=0, fill=1)

        c.setFillColorRGB(1.0, 1.0, 0.86)
        c.setStrokeColorRGB(0.1, 0.1, 0.1)
        c.setLineWidth(0.55)
        c.circle(bx, by, 2.4 * mm, stroke=1, fill=1)
        c.setFillColorRGB(0, 0, 0)
        c.setFont("ArialRus-Bold", 6.5)
        c.drawCentredString(bx, by - 0.8 * mm, pos)
        if show_sub:
            c.setFont("ArialRus-Bold", 5.0)
            c.drawCentredString(bx, by - 4.6 * mm, sub_txt)
        c.restoreState()

    # --- НИЖНЯЯ ЗОНА ЛИСТА 3 (y: 60..130 мм): ПОРЯДОК СБОРКИ + УЗЛЫ + ТАБЛИЦА КРЕПЕЖА ---
    box_top = 130 * mm
    c.setStrokeColorRGB(0.2, 0.2, 0.2)
    c.setLineWidth(0.6)
    c.line(20 * mm, box_top, 205 * mm, box_top)
    c.line(118 * mm, 60 * mm, 118 * mm, box_top)

    c.setFillColorRGB(0, 0, 0)
    c.setFont("ArialRus-Bold", 7.2)
    c.drawString(22 * mm, box_top - 4.3 * mm, "ПОРЯДОК СБОРКИ ИЗДЕЛИЯ (ТЕХНОЛОГИЧЕСКАЯ КАРТА):")

    steps = [
        ("Этап 1. Подготовка и комплектация фурнитуры:",
         "Разложить детали поз. 1..12 по шифрам ГОСТ на этикетках. Вкрутить штоки эксцентриков (28 шт.) "
         "и установить шканты Ø8х30 (32 шт.) в пласть боковин поз. 2, 3, крышки поз. 1 и горизонтали поз. 5."),
        ("Этап 2. Сборка внутренней секции секретера:",
         "Соединить перегородки вертикальные поз. 9 (.00.009) с полкой ниши поз. 8 (.00.008) и горизонталью "
         "средней поз. 5 (.00.005) на эксцентриковые стяжки Ø15 и шканты Ø8х30."),
        ("Этап 3. Сборка основного каркаса:",
         "Соединить боковину левую поз. 2 (.00.002) с тремя проходными горизонталями поз. 4 (.00.004) "
         "и секцией секретера (поз. 5, 8, 9). Установить боковину правую поз. 3 (.00.003) и затянуть стяжки."),
        ("Этап 4. Установка крышки и выверка диагоналей:",
         "Установить крышку верхнюю поз. 1 (.00.001) на штоки и шканты. Выверить диагонали каркаса "
         "(допуск ±1,5 мм) и закрепить стенку заднюю поз. 7 (.00.007) гвоздями 1,0х16 с шагом 150 мм."),
        ("Этап 5. Навеска фасадов и регулировка механизмов:",
         "Установить петли Ø35 (6 шт.) в глухие отверстия Ø35х12 дверей поз. 10, 11, 12. Навесить двери "
         "поз. 10, 11 и откидную дверь поз. 12 на газ-лифты Compact, установить полку поз. 6 и ручки L=128."),
    ]
    sy = box_top - 8.4 * mm
    for st_title, st_body in steps:
        c.setFont("ArialRus-Bold", 5.8)
        c.drawString(22 * mm, sy, st_title)
        sy -= 2.7 * mm
        c.setFont("ArialRus", 5.1)
        for wline in wrap_text_lines(c, st_body, "ArialRus", 5.1, 93 * mm):
            c.drawString(23.2 * mm, sy, wline)
            sy -= 2.5 * mm
        sy -= 0.7 * mm

    # Правая колонка нижней зоны (x: 118..205 мм):
    # 1) Верхняя часть (y: 100..130 мм): Узлы крепления фурнитуры (Minifix Ø15 и Петля Ø35)
    ux = 120 * mm
    uy = box_top - 4.3 * mm
    c.setFont("ArialRus-Bold", 6.8)
    c.drawString(ux, uy, "УЗЛЫ КРЕПЛЕНИЯ (I — Стяжка Minifix Ø15, II — Петля Ø35):")

    # Мини-схема Узла I (слева)
    c.setStrokeColorRGB(0.1, 0.2, 0.4)
    c.setFillColorRGB(0.90, 0.94, 0.99)
    c.setLineWidth(0.5)
    c.rect(ux + 1 * mm, uy - 21 * mm, 7 * mm, 14 * mm, stroke=1, fill=1)
    c.rect(ux + 8 * mm, uy - 16 * mm, 20 * mm, 7 * mm, stroke=1, fill=1)
    c.setFillColorRGB(0.85, 0.2, 0.1)
    c.circle(ux + 15 * mm, uy - 13.5 * mm, 1.6 * mm, stroke=1, fill=1)
    c.rect(ux + 5 * mm, uy - 13.0 * mm, 10 * mm, 1.0 * mm, stroke=1, fill=1)
    c.setFillColorRGB(0.65, 0.45, 0.2)
    c.rect(ux + 4.5 * mm, uy - 10.5 * mm, 8.5 * mm, 1.3 * mm, stroke=1, fill=1)
    c.setFillColorRGB(0, 0, 0)
    c.setFont("ArialRus", 4.7)
    c.drawString(ux + 1 * mm, uy - 6.0 * mm, "Узел I: Эксцентрик Ø15х13 + шкант Ø8х30")
    c.drawString(ux + 29 * mm, uy - 10.5 * mm, "Пласть: Ø15х13")
    c.drawString(ux + 29 * mm, uy - 13.5 * mm, "Шток: Ø5 / Ø8х15")
    c.drawString(ux + 29 * mm, uy - 16.5 * mm, "Торец: Ø8х15+Ø7х34")

    # Мини-схема Узла II (справа)
    ux2 = 166 * mm
    c.setFillColorRGB(0.98, 0.91, 0.84)
    c.rect(ux2, uy - 19 * mm, 20 * mm, 7 * mm, stroke=1, fill=1)
    c.setFillColorRGB(0.75, 0.82, 0.90)
    c.rect(ux2 + 5 * mm, uy - 16.5 * mm, 9 * mm, 4.5 * mm, stroke=1, fill=1)
    c.setFillColorRGB(0, 0, 0)
    c.drawString(ux2, uy - 6.0 * mm, "Узел II: Петля Ø35х12")
    c.drawString(ux2 + 21 * mm, uy - 11.5 * mm, "Чашка Ø35")
    c.drawString(ux2 + 21 * mm, uy - 14.5 * mm, "C=21,5 мм")
    c.drawString(ux2 + 21 * mm, uy - 17.5 * mm, "Ручка L=128")

    # 2) Нижняя часть правой колонки (y: 60..102 мм): ТАБЛИЦА КРЕПЕЖА И ФУРНИТУРЫ ДЛЯ СБОРКИ
    ty_f = 101.5 * mm
    c.setStrokeColorRGB(0.2, 0.2, 0.2)
    c.setLineWidth(0.5)
    c.line(118 * mm, ty_f + 3.2 * mm, 205 * mm, ty_f + 3.2 * mm)
    c.setFont("ArialRus-Bold", 6.2)
    c.drawString(ux, ty_f - 0.5 * mm, "ТАБЛИЦА КРЕПЕЖА И ФУРНИТУРЫ ДЛЯ СБОРКИ:")
    ty_f -= 4.0 * mm
    c.line(118 * mm, ty_f + 2.3 * mm, 205 * mm, ty_f + 2.3 * mm)
    c.setFont("ArialRus-Bold", 4.8)
    c.drawString(119.5 * mm, ty_f, "Поз.")
    c.drawString(126.0 * mm, ty_f, "Код / ГОСТ")
    c.drawString(145.5 * mm, ty_f, "Наименование крепежа / фурнитуры")
    c.drawRightString(203.5 * mm, ty_f, "Кол.")
    c.line(118 * mm, ty_f - 1.1 * mm, 205 * mm, ty_f - 1.1 * mm)
    ty_f -= 3.5 * mm

    for f_idx, f_item in enumerate(furniture_bom, len(parts) + 1):
        if ty_f < 61.2 * mm:
            break
        c.setFont("ArialRus-Bold", 4.7)
        c.drawString(119.5 * mm, ty_f, str(f_idx))
        draw_fitted_string(c, 126.0 * mm, ty_f, f_item["code"], "ArialRus-Bold", 4.7, 3.9, 18.5 * mm)
        draw_fitted_string(c, 145.5 * mm, ty_f, f_item["title"], "ArialRus", 4.7, 3.8, 48.0 * mm)
        c.setFont("ArialRus-Bold", 4.8)
        c.drawRightString(203.5 * mm, ty_f, f"{f_item['qty']} шт.")
        ty_f -= 3.2 * mm

    c.showPage()


def draw_cutting_cards_pages(c, saw_cards, parts, product_cipher, model_name, order_code, color_info, start_sheet, total_sheets):
    """Карты раскроя плит (Cut Rite V9 -> Sawteq B-200) в рамке ГОСТ."""
    if not saw_cards:
        return start_sheet

    part_by_line = {p["line_no"]: p for p in parts}
    sheet_no = start_sheet

    draw_gost_frame_and_stamp(
        c,
        designation=f"{product_cipher} КР",
        doc_title=f"Изделие: {model_name}",
        sub_title="Карты раскроя плит (Sawteq B-200)",
        material_text=color_info,
        scale_str="-",
        mass_str="-",
        sheet_no=sheet_no,
        total_sheets=total_sheets,
        order_code=order_code,
        compact=True,
    )

    c.setFillColorRGB(0, 0, 0)
    c.setFont("ArialRus-Bold", 10.2)
    c.drawString(24 * mm, 283 * mm, f"КАРТЫ РАСКРОЯ ПЛИТ (Cut Rite V9 → HOMAG Sawteq B-200): Заказ № {order_code}")
    c.setFont("ArialRus", 7.0)
    c.drawString(
        24 * mm, 278.5 * mm,
        "Фактическая раскладка заготовок (голубой) и деловых остатков X1..Xn (зелёный пунктир) с децимальными шифрами."
    )

    cur_top = 271 * mm
    for idx_c, card in enumerate(saw_cards):
        if cur_top < 120 * mm:
            c.showPage()
            sheet_no += 1
            draw_gost_frame_and_stamp(
                c, f"{product_cipher} КР", f"Изделие: {model_name}", "Карты раскроя плит",
                color_info, "-", "-", sheet_no, total_sheets, order_code, compact=True,
            )
            cur_top = 280 * mm

        bL, bW = card["board_L"], card["board_W"]
        kerf, trim = card["kerf"], card["trim"]
        c.setFillColorRGB(0, 0, 0)
        draw_fitted_string(
            c, 24 * mm, cur_top,
            f"Карта №{card['ptn_no']} — Материал заказа: {card['mat_name']} [{card['mat_code']}] | "
            f"Плита: {bL:.0f} x {bW:.0f} мм (Листов: {card['qty']} шт.)",
            "ArialRus-Bold", 8.4, 6.5, 178 * mm
        )
        c.setFont("ArialRus", 7.0)
        c.drawString(
            24 * mm, cur_top - 4.0 * mm,
            f"Отход: {card['waste_pct']:.1f}% | КИМ: {100.0 - card['waste_pct']:.1f}% | "
            f"Пропил пилы: {kerf:.1f} мм | Обпил по периметру: {trim:.0f} мм | Цикл: {card['cut_time']}"
        )

        box_x, box_y, box_w, box_h = 24 * mm, cur_top - 102 * mm, 176 * mm, 94 * mm
        sc = min(box_w / max(bL, 1.0), box_h / max(bW, 1.0))
        dw, dh = bL * sc, bW * sc
        ox = box_x + (box_w - dw) * 0.5
        oy = box_y + (box_h - dh) * 0.5

        c.setStrokeColorRGB(0.2, 0.2, 0.2)
        c.setFillColorRGB(0.93, 0.93, 0.93)
        c.setLineWidth(0.9)
        c.rect(ox, oy, dw, dh, stroke=1, fill=1)

        cur_y = trim
        for strip in card["strips"]:
            strip_w = 0.0
            for tok in strip:
                if tok.isdigit() and int(tok) in part_by_line:
                    strip_w = max(strip_w, part_by_line[int(tok)]["saw_W"])
                elif tok in card["offcuts"]:
                    strip_w = max(strip_w, card["offcuts"][tok]["W"])
            if strip_w <= 0:
                continue

            c.setStrokeColorRGB(0.55, 0.55, 0.55)
            c.setLineWidth(0.45)
            c.line(ox, oy + (cur_y + strip_w) * sc, ox + dw, oy + (cur_y + strip_w) * sc)

            cur_x = trim
            for tok in strip:
                if tok.isdigit() and int(tok) in part_by_line:
                    pt = part_by_line[int(tok)]
                    pL, pW = pt["saw_L"], pt["saw_W"]
                    rx, ry, rw, rh = ox + cur_x * sc, oy + cur_y * sc, pL * sc, pW * sc
                    c.setStrokeColorRGB(0.05, 0.25, 0.55)
                    c.setFillColorRGB(0.85, 0.93, 1.0)
                    c.setLineWidth(0.65)
                    c.rect(rx, ry, rw, rh, stroke=1, fill=1)

                    c.setFillColorRGB(0, 0, 0)
                    short_name = pt["name"].split("(")[0].strip()
                    if rw < 22 * mm:
                        pos_num = int(pt["pos"]) if str(pt["pos"]).isdigit() else 0
                        label1 = f"Поз.{pt['pos']}"
                        label2 = f".00.{pos_num:03d}"
                        label3 = f"({pL:.0f}x{pW:.0f})"
                        draw_fitted_string(c, rx + rw * 0.5, ry + rh * 0.5 + 2.2 * mm, label1, "ArialRus-Bold", 5.2, 3.5, rw - 1.0 * mm, align="center")
                        draw_fitted_string(c, rx + rw * 0.5, ry + rh * 0.5 - 0.5 * mm, label2, "ArialRus-Bold", 4.6, 3.2, rw - 1.0 * mm, align="center")
                        draw_fitted_string(c, rx + rw * 0.5, ry + rh * 0.5 - 3.0 * mm, label3, "ArialRus", 4.3, 3.0, rw - 1.0 * mm, align="center")
                    elif rh > 6.5 * mm:
                        label1 = f"Поз.{pt['pos']} {short_name}"
                        label2 = f"{pt['designation']} ({pL:.0f}x{pW:.0f})"
                        draw_fitted_string(c, rx + rw * 0.5, ry + rh * 0.5 + 1.0 * mm, label1, "ArialRus-Bold", 5.6, 3.2, rw - 1.4 * mm, align="center")
                        draw_fitted_string(c, rx + rw * 0.5, ry + rh * 0.5 - 2.0 * mm, label2, "ArialRus", 5.0, 3.0, rw - 1.4 * mm, align="center")
                    else:
                        draw_fitted_string(c, rx + rw * 0.5, ry + rh * 0.5 - 1.0 * mm, f"Поз.{pt['pos']} ({pL:.0f}x{pW:.0f})", "ArialRus-Bold", 5.0, 3.2, rw - 1.2 * mm, align="center")
                    cur_x += pL + kerf
                elif tok in card["offcuts"]:
                    oc = card["offcuts"][tok]
                    oL, oW = oc["L"], oc["W"]
                    rx, ry, rw, rh = ox + cur_x * sc, oy + cur_y * sc, oL * sc, oW * sc
                    c.saveState()
                    c.setDash(3, 2)
                    c.setStrokeColorRGB(0.1, 0.55, 0.2)
                    c.setFillColorRGB(0.90, 0.98, 0.90)
                    c.setLineWidth(0.65)
                    c.rect(rx, ry, rw, rh, stroke=1, fill=1)
                    c.restoreState()
                    c.setFillColorRGB(0.05, 0.4, 0.1)
                    draw_fitted_string(c, rx + rw * 0.5, ry + rh * 0.5 + 0.8 * mm, f"Остаток {tok}", "ArialRus-Bold", 5.5, 3.8, rw - 1.4 * mm, align="center")
                    draw_fitted_string(c, rx + rw * 0.5, ry + rh * 0.5 - 2.0 * mm, f"{oL:.0f}x{oW:.0f}", "ArialRus", 5.0, 3.6, rw - 1.4 * mm, align="center")
                    cur_x += oL + kerf
            cur_y += strip_w + kerf

        cur_top -= 112 * mm

    c.showPage()
    return sheet_no + 1


def draw_detail_drawings_gost(c, parts, product_cipher, model_name, order_code, start_sheet, total_sheets):
    """
    Генерирует рабочие чертежи деталей по ГОСТ 2.109-73 и ГОСТ 2.104-2006 (Форма 1)
    на ВСЕ 12 позиций изделия (Листы 4..15).
    """
    sheet_no = start_sheet
    for p in parts:
        fin_L, fin_W, thick = max(p["fin_L"], 1.0), max(p["fin_W"], 1.0), p["thick"]
        # Область главного вида детали (44..160 мм по X, чтобы слева и справа было свободно для W1/W2, размеров и сечения)
        box_w, box_h = 116 * mm, 80 * mm
        raw_sc = min((box_w / mm) / fin_L, (box_h / mm) / fin_W)
        gost_scales = [(1.0, "1:1"), (0.5, "1:2"), (0.25, "1:4"), (0.2, "1:5"), (0.1, "1:10"), (1.0 / 15.0, "1:15")]
        scale_str = "1:10"
        for s_val, s_lbl in gost_scales:
            if raw_sc >= s_val * 0.85:
                scale_str = s_lbl
                break

        mat_std = "ГОСТ 32289-2013 (ЛДСП)" if thick >= 8.0 else "ГОСТ 4598-2018 (ДВП/ХДФ)"
        mat_stamp = f"{p['mat']} S={thick:.0f} мм\n{mat_std} | Пил.: {p['saw_L']:.1f}x{p['saw_W']:.1f} мм"

        draw_gost_frame_and_stamp(
            c,
            designation=p["designation"],
            doc_title=f"{model_name} ({product_cipher})",
            sub_title=f"Поз. {p['pos']}. {p['name']} ({p['qty']} шт.)",
            material_text=mat_stamp,
            scale_str=scale_str,
            mass_str=f"{p.get('mass_kg', 1.0):.2f} кг",
            sheet_no=sheet_no,
            total_sheets=total_sheets,
            order_code=order_code,
            barcode_str=p["barcode"],
            mpr_file=p.get("mpr_file", ""),
            compact=False,
        )

        # Заголовок рабочего чертежа в верхнем поле (справа от перевернутого штампа ГОСТ 20..90 мм, внутри 92..203 мм)
        c.setFillColorRGB(0, 0, 0)
        draw_fitted_string(
            c, 92 * mm, 285.5 * mm,
            f"РАБОЧИЙ ЧЕРТЁЖ ДЕТАЛИ ПО ГОСТ: {p['designation']} — {p['name']}",
            "ArialRus-Bold", 7.6, 5.5, 111 * mm
        )
        draw_fitted_string(
            c, 92 * mm, 280.8 * mm,
            f"Поз. {p['pos']} | Кол-во: {p['qty']} шт. | "
            f"Чистовой: {fin_L:.1f}x{fin_W:.1f}x{thick:.0f} мм | Пильный: {p['saw_L']:.1f}x{p['saw_W']:.1f} мм",
            "ArialRus", 6.1, 4.8, 111 * mm
        )

        # --- ГЛАВНЫЙ ВИД ДЕТАЛИ (рабочая пласть Z = S) + СЕЧЕНИЕ ТОРЦА ---
        scale = min(box_w / fin_L, box_h / fin_W)
        dw, dh = fin_L * scale, fin_W * scale
        ox = 44 * mm + (box_w - dw) * 0.5
        oy = 172 * mm + (box_h - dh) * 0.5

        c.saveState()
        c.setDash(2, 2)
        c.setStrokeColorRGB(0.6, 0.6, 0.6)
        c.setLineWidth(0.5)
        c.rect(ox, oy, dw, dh, stroke=1, fill=0)
        c.restoreState()

        c.setFillColorRGB(0.97, 0.98, 1.0)
        c.setStrokeColorRGB(0.1, 0.1, 0.1)
        c.setLineWidth(1.1)
        if p.get("contour"):
            c.rect(ox, oy, dw, dh, stroke=0, fill=1)
            for s in p["contour"]:
                if s.get("type") == "arc":
                    cx_a, cy_a = s.get("cx", 0.0), s.get("cy", 0.0)
                    r_a = math.hypot(s["x1"] - cx_a, s["y1"] - cy_a)
                    a1 = math.atan2(s["y1"] - cy_a, s["x1"] - cx_a)
                    a2 = math.atan2(s["y2"] - cy_a, s["x2"] - cx_a)
                    da = a2 - a1
                    if s.get("dir", 1) >= 0:
                        if da <= 0:
                            da += 2 * math.pi
                    else:
                        if da >= 0:
                            da -= 2 * math.pi
                    n_steps = 24
                    prev_x, prev_y = ox + s["x1"] * scale, oy + s["y1"] * scale
                    for st_i in range(1, n_steps + 1):
                        ang_i = a1 + da * (st_i / n_steps)
                        nx = ox + (cx_a + r_a * math.cos(ang_i)) * scale
                        ny = oy + (cy_a + r_a * math.sin(ang_i)) * scale
                        c.line(prev_x, prev_y, nx, ny)
                        prev_x, prev_y = nx, ny
                else:
                    c.line(ox + s["x1"] * scale, oy + s["y1"] * scale, ox + s["x2"] * scale, oy + s["y2"] * scale)
        else:
            c.rect(ox, oy, dw, dh, stroke=1, fill=1)

        # Отрисовка пазов (cuts), если есть
        if p.get("cuts"):
            c.saveState()
            c.setDash(3, 1.5)
            c.setStrokeColorRGB(0.75, 0.35, 0.05)
            c.setLineWidth(1.3)
            for c_seg in p["cuts"]:
                c.line(
                    ox + c_seg["x1"] * scale,
                    oy + c_seg["y1"] * scale,
                    ox + c_seg["x2"] * scale,
                    oy + c_seg["y2"] * scale,
                )
            c.restoreState()

        # Выделение облицованных кромок по ГОСТ (L1, L2, W1, W2 по фактическим сегментам контура и скос)
        c.saveState()
        c.setLineWidth(2.4)
        cont_segs = p.get("contour", [])
        tol_e = 1.5

        def draw_side_edge_highlight(side_name, rgb_col):
            c.setStrokeColorRGB(*rgb_col)
            matched_seg = False
            for s in cont_segs:
                if s.get("type", "line") != "line":
                    continue
                if side_name == "L1" and abs(s["y1"]) < tol_e and abs(s["y2"]) < tol_e:
                    c.line(ox + s["x1"] * scale, oy, ox + s["x2"] * scale, oy)
                    matched_seg = True
                elif side_name == "L2" and abs(s["y1"] - fin_W) < tol_e and abs(s["y2"] - fin_W) < tol_e:
                    c.line(ox + s["x1"] * scale, oy + dh, ox + s["x2"] * scale, oy + dh)
                    matched_seg = True
                elif side_name == "W1" and abs(s["x1"]) < tol_e and abs(s["x2"]) < tol_e:
                    c.line(ox, oy + s["y1"] * scale, ox, oy + s["y2"] * scale)
                    matched_seg = True
                elif side_name == "W2" and abs(s["x1"] - fin_L) < tol_e and abs(s["x2"] - fin_L) < tol_e:
                    c.line(ox + dw, oy + s["y1"] * scale, ox + dw, oy + s["y2"] * scale)
                    matched_seg = True
            if not matched_seg:
                if side_name == "L1":
                    c.line(ox, oy, ox + dw, oy)
                elif side_name == "L2":
                    c.line(ox, oy + dh, ox + dw, oy + dh)
                elif side_name == "W1":
                    c.line(ox, oy, ox, oy + dh)
                elif side_name == "W2":
                    c.line(ox + dw, oy, ox + dw, oy + dh)

        if p["e1"]:
            draw_side_edge_highlight("L1", (0.80, 0.12, 0.08 if p.get("e1_th", 2.0) >= 1.5 else 0.55))
        if p["e2"]:
            draw_side_edge_highlight("L2", (0.80, 0.12, 0.08 if p.get("e2_th", 2.0) >= 1.5 else 0.55))
        if p["e3"]:
            draw_side_edge_highlight("W1", (0.08, 0.45, 0.15 if p.get("e3_th", 0.4) < 1.5 else 0.80))
        if p["e4"]:
            draw_side_edge_highlight("W2", (0.08, 0.45, 0.15 if p.get("e4_th", 0.4) < 1.5 else 0.80))
        for seg_idx, ext_info in p.get("extra_edges", []):
            if 0 <= seg_idx < len(cont_segs):
                s = cont_segs[seg_idx]
                c.setStrokeColorRGB(0.08, 0.45, 0.15)
                c.line(ox + s["x1"] * scale, oy + s["y1"] * scale, ox + s["x2"] * scale, oy + s["y2"] * scale)
        c.restoreState()

        # Условный знак направления текстуры вдоль оси L (выбираем свободную от отверстий зону вблизи центра)
        c.saveState()
        c.setStrokeColorRGB(0.35, 0.35, 0.35)
        c.setFillColorRGB(0.35, 0.35, 0.35)
        c.setLineWidth(0.45)
        grain_cands = [
            (ox + dw * 0.50, oy + dh * 0.50),
            (ox + dw * 0.36, oy + dh * 0.50),
            (ox + dw * 0.64, oy + dh * 0.50),
            (ox + dw * 0.50, oy + dh * 0.62),
        ]
        hole_pts = [(ox + h["x"] * scale, oy + h["y"] * scale) for h in p["holes"]]
        if hole_pts:
            tx_mid, ty_mid = max(
                grain_cands,
                key=lambda gc: min(math.hypot((gc[0] - hp[0]) * 0.45, gc[1] - hp[1]) for hp in hole_pts)
            )
        else:
            tx_mid, ty_mid = grain_cands[0]
        c.line(tx_mid - 14 * mm, ty_mid, tx_mid + 14 * mm, ty_mid)
        c.line(tx_mid + 11 * mm, ty_mid - 1.2 * mm, tx_mid + 14 * mm, ty_mid)
        c.line(tx_mid + 11 * mm, ty_mid + 1.2 * mm, tx_mid + 14 * mm, ty_mid)
        c.setFont("ArialRus", 5.3)
        c.drawCentredString(tx_mid, ty_mid + 1.4 * mm, "Направление текстуры (вдоль L)")
        c.restoreState()

        # Подписи кромок L1, L2 (горизонтально) и W1, W2 (вертикально вдоль торцов — с авто-умещением в высоту dh!)
        c.setFillColorRGB(0, 0, 0)
        c.setFont("ArialRus-Bold", 6.3)
        c.drawCentredString(ox + dw * 0.5, oy - 3.6 * mm, f"L1 (Y=0): {p['e1'] or 'без кромки'} (Sкр={p.get('e1_th',0):.1f} мм)")
        c.drawCentredString(ox + dw * 0.5, oy + dh + 1.8 * mm, f"L2 (Y={fin_W:.0f}): {p['e2'] or 'без кромки'}")

        w1_txt = f"W1 (X=0): {p['e3'] or 'без кромки'}" if dh >= 34 * mm else f"W1: {p['e3'] or '-'}"
        w2_txt = f"W2 (X={fin_L:.0f}): {p['e4'] or 'без кромки'}" if dh >= 34 * mm else f"W2: {p['e4'] or '-'}"

        c.saveState()
        c.translate(ox - 2.6 * mm, oy + dh * 0.5)
        c.rotate(90)
        draw_fitted_string(c, 0, 0, w1_txt, "ArialRus-Bold", 6.0, 4.6, max(dh - 8 * mm, 12 * mm), align="center")
        c.restoreState()

        c.saveState()
        c.translate(ox + dw + 3.6 * mm, oy + dh * 0.5)
        c.rotate(90)
        draw_fitted_string(c, 0, 0, w2_txt, "ArialRus-Bold", 6.0, 4.6, max(dh - 10 * mm, 12 * mm), align="center")
        c.restoreState()

        # ГОСТ Габаритные размерные линии детали (слева от W1 на ox - 10.5 мм >= 33.5 мм, строго внутри рамки 20 мм!)
        draw_dim_line_h(c, ox, ox + dw, oy, oy - 8.2 * mm, f"{fin_L:.1f} (Пил. {p['saw_L']:.1f})")
        draw_dim_line_v(c, ox, ox - 10.5 * mm, oy, oy + dh, f"{fin_W:.1f} (Пил. {p['saw_W']:.1f})")

        # Размерные привязки крайних отверстий по X и Y
        xs_dim = sorted({round(h["x"], 1) for h in p["holes"] if 2.0 < h["x"] < fin_L - 2.0})
        ys_dim = sorted({round(h["y"], 1) for h in p["holes"] if 2.0 < h["y"] < fin_W - 2.0})
        if xs_dim:
            draw_dim_line_h(c, ox, ox + xs_dim[0] * scale, oy + dh, oy + dh + 6.2 * mm, f"{xs_dim[0]:.1f}", font_size=5.4)
            if len(xs_dim) > 1 and abs(xs_dim[-1] - xs_dim[0]) > 25:
                draw_dim_line_h(c, ox, ox + xs_dim[-1] * scale, oy + dh, oy + dh + 10.5 * mm, f"{xs_dim[-1]:.1f}", font_size=5.4)
        if ys_dim:
            draw_dim_line_v(c, ox + dw, ox + dw + 9.0 * mm, oy, oy + ys_dim[0] * scale, f"{ys_dim[0]:.1f}", font_size=5.4)
            if len(ys_dim) > 1 and abs(ys_dim[-1] - ys_dim[0]) > 20:
                draw_dim_line_v(c, ox + dw, ox + dw + 14.5 * mm, oy, oy + ys_dim[-1] * scale, f"{ys_dim[-1]:.1f}", font_size=5.4)

        # Проекция правого торца (Вид сбоку — толщина S, правее размерных цепочек Y)
        th_draw = max(thick * scale, 3.2 * mm)
        tx_view = ox + dw + (20.0 * mm if ys_dim else 9.0 * mm)
        c.setStrokeColorRGB(0.15, 0.15, 0.15)
        c.setFillColorRGB(0.90, 0.90, 0.90)
        c.setLineWidth(0.7)
        c.rect(tx_view, oy, th_draw, dh, stroke=1, fill=1)
        draw_dim_line_h(c, tx_view, tx_view + th_draw, oy + dh, oy + dh + 4.5 * mm, f"S={thick:.0f}", font_size=5.5)

        # Выноска скоса под плинтус (вне зоны отверстий и размерных линий Y справа)
        for cs in p.get("chamfers", []):
            cx1, cy1, cx2, cy2 = cs["x1"], cs["y1"], cs["x2"], cs["y2"]
            mx = ox + 0.5 * (cx1 + cx2) * scale
            my = oy + 0.5 * (cy1 + cy2) * scale
            ly = oy + dh + 2.2 * mm
            chamf_lbl = f"Скос {abs(cx2-cx1):.0f}x{abs(cy2-cy1):.0f} мм (ЧПУ фрез.)"
            c.saveState()
            c.setStrokeColorRGB(0.70, 0.10, 0.10)
            c.setFillColorRGB(0.70, 0.10, 0.10)
            c.setLineWidth(0.45)
            c.circle(mx, my, 0.6 * mm, stroke=1, fill=1)
            c.setFont("ArialRus-Bold", 5.6)
            if 0.5 * (cx1 + cx2) > fin_L * 0.5:
                lx = ox + min(cx1, cx2) * scale - 5 * mm
                c.line(mx, my, lx, ly)
                c.drawRightString(lx - 1.0 * mm, ly - 0.5 * mm, chamf_lbl)
            else:
                lx = ox + max(cx1, cx2) * scale + 5 * mm
                c.line(mx, my, lx, ly)
                c.drawString(lx + 1.0 * mm, ly - 0.5 * mm, chamf_lbl)
            c.restoreState()

        # Отрисовка всех отверстий присадки + неперекрывающаяся расстановка номеров #1..#N
        hole_screen_pts = []
        for h_idx, h in enumerate(p["holes"], 1):
            hx = ox + h["x"] * scale
            hy = oy + h["y"] * scale
            rad = max(min(h["diameter"] * scale * 0.5, 4.8 * mm), 1.05 * mm)
            hole_screen_pts.append((h_idx, hx, hy, rad, h))
            if h["type"] == "Пласть":
                c.setStrokeColorRGB(0.0, 0.25, 0.72)
                c.setLineWidth(0.6)
                c.circle(hx, hy, rad, stroke=1, fill=0)
                c.line(hx - rad - 0.7 * mm, hy, hx + rad + 0.7 * mm, hy)
                c.line(hx, hy - rad - 0.7 * mm, hx, hy + rad + 0.7 * mm)
            else:
                c.setStrokeColorRGB(0.82, 0.10, 0.10)
                c.setFillColorRGB(0.82, 0.10, 0.10)
                c.setLineWidth(0.65)
                c.circle(hx, hy, rad, stroke=1, fill=0)
                depth_px = min(h["depth"] * scale, 7.5 * mm)
                c.line(hx, hy, hx + h["dx"] * depth_px, hy + h["dy"] * depth_px)
                c.circle(tx_view + th_draw * 0.5, hy, 0.85 * mm, stroke=1, fill=1)

        # Умная расстановка номеров отверстий без наложений друг на друга и на соседние отверстия
        c.setFillColorRGB(0, 0, 0)
        c.setFont("ArialRus-Bold", 4.9)
        placed_lbls = []
        cand_angles = [135, -135, 35, -35, 85, -85, 180, 0]
        for h_idx, hx, hy, rad, h in hole_screen_pts:
            lbl = str(h_idx)
            lw_px = c.stringWidth(lbl, "ArialRus-Bold", 4.9)
            best_pos = (hx + rad + 0.5 * mm, hy + 0.3 * mm)
            best_score = -1e9

            angles = [90, -90, 45, -45, 135, -135] if h["diameter"] >= 20.0 else cand_angles
            dist = (rad + 1.3 * mm) if h["diameter"] >= 20.0 else (rad + 1.5 * mm)

            for ang_deg in angles:
                ang = math.radians(ang_deg)
                cx_l = hx + math.cos(ang) * dist
                cy_l = hy + math.sin(ang) * dist
                score = 0.0
                # Сильный штраф за выход в зону боковых подписей W1 / W2 за пределами торцов детали
                if cx_l < ox + 1.2 * mm or cx_l > ox + dw - 1.2 * mm:
                    score -= 35.0
                if cy_l < oy + 1.2 * mm or cy_l > oy + dh - 1.2 * mm:
                    score -= 12.0
                for o_idx, ox_h, oy_h, orad, _ in hole_screen_pts:
                    if o_idx == h_idx:
                        continue
                    d_h = (math.hypot(cx_l - ox_h, cy_l - oy_h) - orad) / mm
                    if d_h < 1.8:
                        score -= (2.5 - d_h) * 28.0
                for plx, ply in placed_lbls:
                    d_l = math.hypot(cx_l - plx, cy_l - ply) / mm
                    if d_l < 3.0:
                        score -= (3.2 - d_l) * 38.0
                if score > best_score:
                    best_score = score
                    best_pos = (cx_l - lw_px * 0.5, cy_l - 0.6 * mm)

            placed_lbls.append((best_pos[0] + lw_px * 0.5, best_pos[1] + 0.6 * mm))
            c.drawString(best_pos[0], best_pos[1], lbl)

        # --- ТАБЛИЦА ОБЛИЦОВКИ КРОМОК ДЕТАЛИ ---
        ty_edge = 154 * mm
        c.setStrokeColorRGB(0, 0, 0)
        c.setFillColorRGB(0, 0, 0)
        c.setLineWidth(0.5)
        c.line(20 * mm, ty_edge + 4 * mm, 205 * mm, ty_edge + 4 * mm)
        draw_fitted_string(
            c, 22.5 * mm, ty_edge,
            f"КРОМКИ ({p['designation']}): "
            f"L1(Y=0): {p['e1'] or 'нет'} ({p.get('e1_th',0):.1f}мм) | "
            f"L2(Y={fin_W:.0f}): {p['e2'] or 'нет'} ({p.get('e2_th',0):.1f}мм) | "
            f"W1(X=0): {p['e3'] or 'нет'} ({p.get('e3_th',0):.1f}мм) | "
            f"W2(X={fin_L:.0f}): {p['e4'] or 'нет'} ({p.get('e4_th',0):.1f}мм)",
            "ArialRus-Bold", 5.8, 4.6, 180 * mm
        )
        c.line(20 * mm, ty_edge - 2 * mm, 205 * mm, ty_edge - 2 * mm)

        # --- ТАБЛИЦА КООРДИНАТ СВЕРЛОВКИ И ФРЕЗЕРОВАНИЯ ЧПУ (y: 62..148 мм) ---
        ty = 147 * mm
        c.setFont("ArialRus-Bold", 7.0)
        if p["holes"] or p.get("chamfers") or p.get("cuts"):
            draw_fitted_string(
                c, 22.5 * mm, ty,
                f"ТАБЛИЦА КООРДИНАТ ОТВЕРСТИЙ И ОБРАБОТКИ ЧПУ (база X=0, Y=0 левый передний угол L1/W1 | УП: {p['mpr_file']}):",
                "ArialRus-Bold", 7.0, 5.5, 180 * mm
            )
            ty -= 4.2 * mm
            op_rows = []
            for h_idx, h in enumerate(p["holes"], 1):
                if h["type"] == "Пласть":
                    is_thru = h["depth"] >= thick - 0.2
                    bm_lbl = "LSL скв." if is_thru else ("LS верх" if h.get("cnc_top", True) else "LSU низ")
                else:
                    bm_lbl = f"Торец Z={h['z']:.1f}"
                op_rows.append(
                    f"#{h_idx:02d} [{h['type'][:2]}] Ø{h['diameter']:.1f}x{h['depth']:.0f} X={h['x']:.1f} Y={h['y']:.1f} ({bm_lbl})"
                )
            for ch_i, ch_s in enumerate(p.get("chamfers", []), 1):
                op_rows.append(
                    f"[Фрез.{ch_i}] Скос X={ch_s['x1']:.1f}..{ch_s['x2']:.1f} Y={ch_s['y1']:.1f}..{ch_s['y2']:.1f} (Nuten скв.)"
                )
            for ct_i, ct_s in enumerate(p.get("cuts", []), 1):
                op_rows.append(
                    f"[Паз {ct_i}] B={ct_s.get('width',4):.1f}x{ct_s.get('depth',8):.1f} X={ct_s['x1']:.1f}..{ct_s['x2']:.1f} Y={ct_s['y1']:.1f}..{ct_s['y2']:.1f}"
                )

            n_ops = len(op_rows)
            cols = 4 if n_ops > 54 else (3 if n_ops > 34 else 2)
            rows_per_col = max(math.ceil(n_ops / cols), 1)
            col_w = (180 * mm) / cols
            row_step = min(3.7 * mm, (82 * mm) / max(rows_per_col, 1))

            for op_idx, op_txt in enumerate(op_rows):
                c_idx = op_idx // rows_per_col
                r_idx = op_idx % rows_per_col
                hx_txt = 22.5 * mm + c_idx * col_w
                hy_txt = ty - r_idx * row_step
                if hy_txt < 61.5 * mm:
                    continue
                draw_fitted_string(c, hx_txt, hy_txt, op_txt, "ArialRus", 5.8, 3.8, col_w - 2.0 * mm)
        else:
            c.drawString(22.5 * mm, ty, "Сверловка и фрезерование на ЧПУ не требуются (деталь изготавливается в размер на пильном центре Sawteq B-200).")

        c.showPage()
        sheet_no += 1
    return sheet_no


def generate_full_gost_album_pdf(
    parts,
    raw_panels,
    furniture_bom,
    part_to_patterns,
    saw_cards,
    product_cipher,
    model_name,
    order_code,
    color_info,
    pdf_path,
):
    """
    Генерирует полный комплект КД по ГОСТ / ЕСКД:
      - Лист 1 (СП): Спецификация ГОСТ 2.106-96 + производственная ведомость заказа
      - Лист 2 (СБ): Сборочный чертёж по ГОСТ 2.109-73 (3 вида с размерами и позициями)
      - Лист 3 (СХ): Схема сборки по ГОСТ 2.317-2011 (3D аксонометрическая взрыв-схема + инструкция + таблица крепежа)
      - Листы 4..15: Рабочие чертежи деталей по ГОСТ 2.109-73 / ГОСТ 2.104-2006 (Форма 1) на ВСЕ 12 позиций
      - Лист 16 (КР): Карты раскроя плит (Cut Rite V9 -> Sawteq B-200)
    """
    c = canvas.Canvas(str(pdf_path), pagesize=A4)
    n_cut_pages = max(math.ceil(len(saw_cards) / 2), 1) if saw_cards else 0
    total_sheets = 3 + len(parts) + n_cut_pages

    # 1. Лист 1: Спецификация ГОСТ 2.106-96
    draw_specification_page(
        c, parts, furniture_bom, part_to_patterns, product_cipher, model_name, order_code, color_info, 1, total_sheets
    )

    # 2. Лист 2: Сборочный чертёж (СБ)
    draw_assembly_drawing_sb(
        c, parts, raw_panels, product_cipher, model_name, order_code, color_info, 2, total_sheets
    )

    # 3. Лист 3: Схема сборки аксонометрическая (СХ) + Таблица крепежа/фурнитуры
    draw_assembly_scheme_sx(
        c, parts, raw_panels, furniture_bom, product_cipher, model_name, order_code, color_info, 3, total_sheets
    )

    # 4. Листы 4..15: Рабочие чертежи по ГОСТ на все детали (Поз. 1..12)
    next_sheet = draw_detail_drawings_gost(
        c, parts, product_cipher, model_name, order_code, 4, total_sheets
    )

    # 5. Лист 16: Карты раскроя плит
    draw_cutting_cards_pages(
        c, saw_cards, parts, product_cipher, model_name, order_code, color_info, next_sheet, total_sheets
    )

    c.save()
    return total_sheets
