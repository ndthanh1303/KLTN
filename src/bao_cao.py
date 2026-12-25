"""Báo cáo bán hàng: đếm theo ngày đặt, ghi nhận doanh thu theo ngày hoàn thành."""
import re
from calendar import monthrange
from contextlib import closing
from datetime import date
from decimal import Decimal

from db import get_db_connection


def _dich_thang(ngay, buoc):
    nam, thang = divmod(ngay.year * 12 + ngay.month - 1 + buoc, 12)
    return date(nam, thang + 1, 1)


def lay_bao_cao(thang=None):
    with closing(get_db_connection()) as conn, conn.cursor() as cur:
        cur.execute("SELECT CURRENT_DATE AS hom_nay")
        nay = cur.fetchone()["hom_nay"]
        if thang is None:
            dau = nay.replace(day=1)
        else:
            if not re.fullmatch(r"[0-9]{4}-(0[1-9]|1[0-2])", thang) or not 1001 <= int(thang[:4]) <= 9998:
                raise ValueError("Tháng không hợp lệ.")
            dau = date.fromisoformat(thang + "-01")
            if dau > nay:
                raise ValueError("Vui lòng chọn tháng hiện tại hoặc tháng trước.")
        cuoi = _dich_thang(dau, 1)
        cur.execute("""SELECT DATE(created_at) AS ngay, COUNT(*) AS sl FROM don_hang
                       WHERE created_at >= %s AND created_at < %s GROUP BY DATE(created_at)""", (dau, cuoi))
        so_don = {r["ngay"]: r["sl"] for r in cur.fetchall()}
        # Lấy thêm tháng nền để tính % cho cả tháng đầu tiên trên biểu đồ.
        cur.execute("""SELECT DATE(hoan_thanh_at) AS ngay, SUM(tam_tinh - giam_gia) AS tien
                       FROM don_hang WHERE trang_thai_don_hang = 'hoan_thanh'
                       AND trang_thai_thanh_toan <> 'hoan_tien'
                       AND hoan_thanh_at >= %s AND hoan_thanh_at < %s
                       GROUP BY DATE(hoan_thanh_at)""", (_dich_thang(dau, -12), cuoi))
        tien_ngay = {r["ngay"]: Decimal(r["tien"]) for r in cur.fetchall()}
        cur.execute("""SELECT COUNT(*) AS sl FROM don_hang WHERE trang_thai_don_hang = 'hoan_thanh'
                       AND trang_thai_thanh_toan <> 'hoan_tien' AND hoan_thanh_at IS NULL""")
        thieu_moc = cur.fetchone()["sl"]
        # Cùng kỳ hoàn thành và quy tắc loại hoàn tiền với doanh thu.
        cur.execute("""SELECT sp.ma_san_pham, sp.ten_san_pham, SUM(ct.so_luong) AS so_luong_ban
                       FROM don_hang d JOIN chi_tiet_don_hang ct ON ct.don_hang_id = d.don_hang_id
                       JOIN san_pham sp ON sp.san_pham_id = ct.san_pham_id
                       WHERE d.trang_thai_don_hang = 'hoan_thanh'
                         AND d.trang_thai_thanh_toan <> 'hoan_tien'
                         AND d.hoan_thanh_at >= %s AND d.hoan_thanh_at < %s
                       GROUP BY sp.san_pham_id, sp.ma_san_pham, sp.ten_san_pham
                       ORDER BY so_luong_ban DESC, sp.san_pham_id ASC LIMIT 5""", (dau, cuoi))
        ban_chay = cur.fetchall()

    tong = {}
    for ngay, tien in tien_ngay.items():
        key = ngay.replace(day=1)
        tong[key] = tong.get(key, 0) + tien
    cac_thang = []
    for i in range(-11, 1):
        m = _dich_thang(dau, i)
        tien = tong.get(m, Decimal(0))
        truoc = tong.get(_dich_thang(m, -1), Decimal(0))
        pct = (tien - truoc) * 100 / truoc if truoc else None
        cac_thang.append({"thang": m, "tien": tien, "pct": pct})
    muc = max([abs(r["pct"]) for r in cac_thang if r["pct"] is not None] + [Decimal(1)])
    for r in cac_thang:
        r["rong"] = round(abs(r["pct"] or 0) * 100 / muc, 3)
    so_ngay = nay.day if dau == nay.replace(day=1) else monthrange(dau.year, dau.month)[1]
    ngay = [{"ngay": dau.replace(day=i), "don": so_don.get(dau.replace(day=i), 0),
                 "tien": tien_ngay.get(dau.replace(day=i), 0)} for i in range(1, so_ngay + 1)]
    return {"dau": dau, "nay": nay, "ngay": ngay, "thang": cac_thang, "don": sum(so_don.values()),
                "tien": cac_thang[-1]["tien"], "thieu_moc": thieu_moc, "ban_chay": ban_chay}
