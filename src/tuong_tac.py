"""Hộp thông báo cá nhân và đánh giá từ đơn đã hoàn thành."""

from contextlib import closing

from db import get_db_connection


def canh_bao_ton_thap(cursor, san_pham_id, truoc, sau):
    """Gửi một lần khi sản phẩm vừa đi từ trên 5 xuống còn 5 hoặc ít hơn."""
    if not (truoc > 5 >= sau):
        return
    cursor.execute(
        """INSERT INTO thong_bao (users_id, loai_thong_bao, tieu_de, noi_dung, doi_tuong_id)
           SELECT u.users_id, 'sap_het_hang', 'Cảnh báo tồn kho',
                  CONCAT(sp.ma_san_pham, ' – ', sp.ten_san_pham, ': còn ', %s, ' sản phẩm.'), sp.san_pham_id
           FROM users u CROSS JOIN san_pham sp
           WHERE u.phan_quyen = 'admin' AND sp.san_pham_id = %s""", (sau, san_pham_id),
    )


def dem_thong_bao_moi(users_id):
    with closing(get_db_connection()) as conn, conn.cursor() as cur:
        cur.execute("SELECT COUNT(*) AS tong FROM thong_bao WHERE users_id = %s AND COALESCE(da_doc, 0) = 0", (users_id,))
        return cur.fetchone()["tong"]


def lay_thong_bao(users_id, trang, moi_trang=20):
    with closing(get_db_connection()) as conn, conn.cursor() as cur:
        cur.execute(
            """SELECT thong_bao_id, tieu_de, noi_dung, da_doc, created_at, loai_thong_bao, doi_tuong_id
               FROM thong_bao WHERE users_id = %s ORDER BY created_at DESC, thong_bao_id DESC
               LIMIT %s OFFSET %s""",
            (users_id, moi_trang + 1, (trang - 1) * moi_trang),
        )
        dong = cur.fetchall()
        return dong[:moi_trang], len(dong) > moi_trang


def doc_thong_bao(users_id, thong_bao_id=None):
    with closing(get_db_connection()) as conn, conn.cursor() as cur:
        dong = None
        if thong_bao_id is not None:
            cur.execute(
                """SELECT loai_thong_bao, doi_tuong_id FROM thong_bao
                   WHERE users_id = %s AND thong_bao_id = %s FOR UPDATE""", (users_id, thong_bao_id),
            )
            dong = cur.fetchone()
            if dong is None:
                return None
            cur.execute("UPDATE thong_bao SET da_doc = 1 WHERE users_id = %s AND thong_bao_id = %s", (users_id, thong_bao_id))
        else:
            cur.execute("UPDATE thong_bao SET da_doc = 1 WHERE users_id = %s AND COALESCE(da_doc, 0) = 0", (users_id,))
        conn.commit()
        return dong


_DA_MUA = """SELECT 1 FROM don_hang d
    JOIN chi_tiet_don_hang ct ON ct.don_hang_id = d.don_hang_id
    WHERE d.users_id = %s AND ct.san_pham_id = %s AND d.trang_thai_don_hang = 'hoan_thanh'"""


def lay_danh_gia(san_pham_id, users_id=None):
    with closing(get_db_connection()) as conn, conn.cursor() as cur:
        cur.execute("SELECT COUNT(*) AS tong, AVG(so_sao) AS trung_binh FROM danh_gia WHERE san_pham_id = %s", (san_pham_id,))
        thong_ke = cur.fetchone()
        cur.execute(
            """SELECT dg.so_sao, dg.noi_dung, dg.created_at, u.ho_ten
               FROM danh_gia dg JOIN users u ON u.users_id = dg.users_id
               WHERE dg.san_pham_id = %s ORDER BY dg.created_at DESC, dg.danh_gia_id DESC LIMIT 20""", (san_pham_id,),
        )
        danh_sach = cur.fetchall()
        da_gui = co_the_gui = False
        if users_id:
            cur.execute("SELECT 1 FROM danh_gia WHERE users_id = %s AND san_pham_id = %s", (users_id, san_pham_id))
            da_gui = cur.fetchone() is not None
            if not da_gui:
                cur.execute(_DA_MUA + " LIMIT 1", (users_id, san_pham_id))
                co_the_gui = cur.fetchone() is not None
        return thong_ke, danh_sach, da_gui, co_the_gui


def tao_danh_gia(users_id, san_pham_id, so_sao, noi_dung):
    # Điều kiện mua hàng được kiểm tra trong cùng câu ghi; UNIQUE chống gửi trùng.
    with closing(get_db_connection()) as conn, conn.cursor() as cur:
        cur.execute(
            """INSERT INTO danh_gia (users_id, san_pham_id, so_sao, noi_dung)
               SELECT %s, %s, %s, %s WHERE EXISTS (""" + _DA_MUA + ")",
            (users_id, san_pham_id, so_sao, noi_dung, users_id, san_pham_id),
        )
        da_tao = cur.rowcount == 1
        conn.commit()
        return da_tao
