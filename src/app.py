import os
import time
from datetime import timedelta
from functools import wraps
from secrets import token_hex

import pymysql
from flask import (
    Flask,
    abort,
    flash,
    g,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from flask_wtf import FlaskForm
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer
from wtforms import SelectField, TextAreaField
from wtforms.validators import InputRequired, Length

from anh_cloudinary import (
    GIOI_HAN_FORM_ANH,
    GIOI_HAN_MOI_ANH,
    GIOI_HAN_TONG_ANH,
    SO_ANH_MOI_TOI_DA,
    anh_tu_bieu_mau,
)
from bao_cao import lay_bao_cao

# db.py đọc .env khi được import.
from db import (
    lay_chi_tiet_san_pham,
    lay_du_lieu_trang_chu,
    lay_gio_hang,
    lay_thong_ke_quan_tri,
)
from mua_hang import (
    TRANG_THAI_DON,
    CapNhatGioHangForm,
    ChonGioHangForm,
    DatHangForm,
    LoiMuaHang,
    MuaHangForm,
    XoaGioHangForm,
    lay_chi_tiet_don_mua,
    lay_don_mua,
    lay_du_lieu_dat_hang,
    lay_thong_tin_nhan_hang,
    tao_don_hang,
    thay_doi_gio_hang,
    xoa_san_pham_gio_hang,
)
from quan_tri import (
    CHUYEN_TRANG_THAI_DON,
    DU_LIEU_QUAN_TRI,
    MODULE_ADMIN,
    NHOM_MODULE_ADMIN,
    LoiQuanTri,
    cap_nhat_ton_quan_tri,
    cap_nhat_trang_thai_don_quan_tri,
    lay_ban_ghi_quan_tri,
    lay_chi_tiet_don_quan_tri,
    lay_danh_sach_quan_tri,
    lay_tuy_chon_san_pham,
    luu_nhom_san_pham,
    luu_san_pham_quan_tri,
    xoa_ban_ghi_quan_tri,
)
from quan_tri_form import (
    DieuChinhKhoForm,
    NhomSanPhamForm,
    SanPhamQuanTriForm,
    TrangThaiDonForm,
    XoaDuLieuForm,
    url_anh_hop_le,
)
from tai_khoan import (
    DangKyForm,
    DangNhapAdminForm,
    DangNhapForm,
    DangXuatForm,
    DoiMatKhauForm,
    EmailDaTonTai,
    LoiCauHinhAdmin,
    LoiThongTinTaiKhoan,
    ThongTinTaiKhoanForm,
    doi_mat_khau_ca_nhan,
    lay_thong_tin_ca_nhan,
    luu_thong_tin_ca_nhan,
    tao_tai_khoan,
    tim_tai_khoan_theo_id,
    xac_thuc_quan_tri,
    xac_thuc_tai_khoan,
)
from tuong_tac import (
    dem_thong_bao_moi,
    doc_thong_bao,
    lay_danh_gia,
    lay_thong_bao,
    tao_danh_gia,
)

app = Flask(__name__)
app.config["PHI_VAN_CHUYEN"] = "0"  # Tạm tính 0 đồng; chỉnh theo chính sách cửa hàng.

app.config["SECRET_KEY"] = os.environ["SECRET_KEY"]
app.config["SESSION_COOKIE_HTTPONLY"] = True # Ngăn JavaScript trong trang đọc cookie phiên đăng nhập.
app.config["SESSION_COOKIE_SAMESITE"] = "Lax" # Hạn chế gửi cookie khi yêu cầu đến từ website khác, giúp giảm nguy cơ CSRF.
app.config["PERMANENT_SESSION_LIFETIME"] = timedelta(days=7)  # Áp dụng khi chọn ghi nhớ đăng nhập.
app.config["ADMIN_USER_ID"] = None  # Một admin: tự nhận; nhiều admin: điền users_id của tài khoản dùng tên admin.


@app.route("/")
def trang_chu():
    return render_template(
        "home.html",
        home_data=lay_du_lieu_trang_chu(),
    )

def dich_den_sau_dang_nhap():
    """Chỉ cho chuyển tới các trang nội bộ nằm trong danh sách cho phép."""
    dich_den = {
        "gio_hang": "gio_hang", "dat_hang": "dat_hang",
        "don_mua": "don_mua", "mua_hang": "gio_hang", "thong_bao": "thong_bao_ca_nhan", "tai_khoan": "thong_tin_tai_khoan",
    }
    return url_for(dich_den.get(request.args.get("next"), "trang_chu"))

@app.route("/dangky", methods=["GET", "POST"])
def dangky():
    if session.get("users_id"):
        return redirect(dich_den_sau_dang_nhap())

    form = DangKyForm()
    if form.validate_on_submit():
        try:
            tao_tai_khoan(
                form.ho_ten.data,
                form.email.data,
                form.so_dien_thoai.data,
                form.mat_khau.data,
            )
        except EmailDaTonTai:
            form.email.errors.append("Email này đã được đăng ký.")
        except pymysql.MySQLError:
            app.logger.exception("Lỗi database khi đăng ký.")
            flash("Không thể tạo tài khoản. Vui lòng thử lại.", "error")
        else:
            flash("Đăng ký thành công! Vui lòng đăng nhập.", "success")
            next_page = request.args.get("next")
            if next_page not in ("gio_hang", "dat_hang", "don_mua", "mua_hang"):
                next_page = None
            return redirect(url_for("dangnhap", next=next_page))

    return render_template("dangky.html", form=form)


@app.route("/dangnhap", methods=["GET", "POST"])
def dangnhap():
    if session.get("users_id"):
        return redirect(dich_den_sau_dang_nhap())
    
    form = DangNhapForm()
    if form.validate_on_submit():
        try:
            user = xac_thuc_tai_khoan(form.email.data, form.mat_khau.data)
        except pymysql.MySQLError:
            app.logger.exception("Lỗi database khi đăng nhập.")
            flash("Không thể đăng nhập lúc này. Vui lòng thử lại.", "error")
        else:
            if user:
                y_dinh = session.get("y_dinh_mua") if request.args.get("next") == "mua_hang" else None
                session.clear()
                session["users_id"] = user["users_id"]
                session["ho_ten"] = user["ho_ten"]
                session["phan_quyen"] = user["phan_quyen"]
                flash("Đăng nhập thành công.", "success")
                if y_dinh:
                    return redirect(_tiep_tuc_mua_sau_dang_nhap(user["users_id"], y_dinh), code=303)
                return redirect(dich_den_sau_dang_nhap())

            flash("Email hoặc mật khẩu không đúng.", "error")

    return render_template("dangnhap.html", form=form)

@app.context_processor
def cung_cap_form_dangxuat():
    # Cung cấp form có token CSRF cho các template.
    so_moi = 0
    if session.get("users_id") and request.endpoint not in {"dangnhap", "dangky", "admin_dangnhap"}:
        try:
            so_moi = dem_thong_bao_moi(session["users_id"])
        except pymysql.MySQLError:
            app.logger.warning("Không tải được số thông báo chưa đọc.")
    return {
        "so_thong_bao_moi": so_moi,
        "form_doc_thong_bao": FlaskForm(),
        "form_dangxuat": DangXuatForm(),
        "form_mua_hang": MuaHangForm(),
        "trang_thai_don": TRANG_THAI_DON,
    }


@app.route("/dangxuat", methods=["POST"])
def dangxuat():
    form = DangXuatForm()

    if not form.validate_on_submit():
        abort(
            400,
            description="Yêu cầu đăng xuất không hợp lệ. Hãy tải lại trang.",
        )

    session.clear()  # Xóa thông tin đăng nhập trong session.
    flash("Bạn đã đăng xuất.", "success")

    return redirect(url_for("dangnhap"))  # Chuyển tới trang đăng nhập.


@app.route("/tai-khoan", methods=["GET", "POST"])
def thong_tin_tai_khoan():
    users_id = session.get("users_id")
    if not users_id:
        return redirect(url_for("dangnhap", next="tai_khoan"), code=303)
    try:
        tai_khoan = lay_thong_tin_ca_nhan(users_id)
    except pymysql.MySQLError:
        app.logger.exception("Lỗi đọc hồ sơ cá nhân.")
        abort(503, description="Không thể tải thông tin tài khoản. Vui lòng thử lại sau.")
    if tai_khoan is None:
        session.clear()
        return redirect(url_for("dangnhap", next="tai_khoan"), code=303)
    form = ThongTinTaiKhoanForm(data=tai_khoan)
    form.email_ban_dau = tai_khoan["email"]
    status = 200
    if form.validate_on_submit():
        try:
            da_luu = luu_thong_tin_ca_nhan(
                users_id, form.ho_ten.data, form.email.data,
                form.so_dien_thoai.data, form.mat_khau_hien_tai.data,
            )
        except LoiThongTinTaiKhoan as error:
            getattr(form, error.field).errors.append(str(error))
            status = 422
        except pymysql.MySQLError:
            app.logger.exception("Lỗi lưu hồ sơ cá nhân.")
            flash("Chưa thể lưu thông tin. Vui lòng thử lại.", "error")
            status = 503
        else:
            if not da_luu:
                session.clear()
                return redirect(url_for("dangnhap", next="tai_khoan"), code=303)
            session["ho_ten"] = form.ho_ten.data
            if "email" in session:
                session["email"] = form.email.data
            flash("Đã cập nhật thông tin cá nhân.", "success")
            return redirect(url_for("thong_tin_tai_khoan"), code=303)
    elif request.method == "POST":
        _kiem_tra_csrf(form)
        status = 422
    response = app.make_response((render_template("thong_tin_tai_khoan.html", form=form, tai_khoan=tai_khoan, form_mat_khau=DoiMatKhauForm(prefix="doi-")), status))
    response.headers["Cache-Control"] = "no-store, max-age=0"
    return response


@app.post("/tai-khoan/doi-mat-khau")
def doi_mat_khau():
    users_id = session.get("users_id")
    if not users_id:
        return redirect(url_for("dangnhap", next="tai_khoan"), code=303)
    try:
        tai_khoan = lay_thong_tin_ca_nhan(users_id)
    except pymysql.MySQLError:
        abort(503, description="Không thể tải thông tin tài khoản.")
    if tai_khoan is None:
        session.clear()
        return redirect(url_for("dangnhap"), code=303)
    form_mat_khau = DoiMatKhauForm(prefix="doi-")
    status = 422
    if form_mat_khau.validate_on_submit():
        try:
            da_luu = doi_mat_khau_ca_nhan(
                users_id, form_mat_khau.mat_khau_hien_tai.data, form_mat_khau.mat_khau_moi.data,
            )
        except LoiThongTinTaiKhoan as error:
            getattr(form_mat_khau, error.field).errors.append(str(error))
        except pymysql.MySQLError:
            app.logger.exception("Lỗi đổi mật khẩu.")
            flash("Chưa thể đổi mật khẩu. Vui lòng thử lại.", "error")
            status = 503
        else:
            session.clear()
            if da_luu:
                flash("Đổi mật khẩu thành công. Vui lòng đăng nhập lại.", "success")
            return redirect(url_for("dangnhap"), code=303)
    else:
        _kiem_tra_csrf(form_mat_khau)
    # Không nạp lại dữ liệu POST đổi mật khẩu vào form hồ sơ.
    form = ThongTinTaiKhoanForm(formdata=None, data=tai_khoan)
    response = app.make_response((render_template(
        "thong_tin_tai_khoan.html", form=form, tai_khoan=tai_khoan, form_mat_khau=form_mat_khau,
    ), status))
    response.headers["Cache-Control"] = "no-store, max-age=0"
    return response


@app.route("/san-pham/<int:san_pham_id>")
def chi_tiet_san_pham(san_pham_id):
    san_pham = lay_chi_tiet_san_pham(san_pham_id)
    if san_pham is None:
        abort(404)  # ID không tồn tại trong database.
    thong_ke, danh_sach, da_gui, co_the_gui = _doc_du_lieu_admin(
        lay_danh_gia, san_pham_id, session.get("users_id"),
    )
    return render_template(
        "chi_tiet_san_pham.html", san_pham=san_pham, thong_ke_danh_gia=thong_ke,
        danh_sach_danh_gia=danh_sach, da_danh_gia=da_gui,
        form_danh_gia=DanhGiaForm() if co_the_gui else None,
    )

@app.route("/gio-hang")
def gio_hang():
    users_id = session.get("users_id")
    if not users_id:
        return redirect(url_for("dangnhap", next="gio_hang"))

    try:
        du_lieu_gio_hang = lay_gio_hang(users_id)
    except pymysql.MySQLError:
        app.logger.exception("Lỗi database khi tải giỏ hàng.")
        abort(503, description="Không thể tải giỏ hàng. Vui lòng thử lại sau.")

    return render_template(
        "gio_hang.html",
        gio_hang=du_lieu_gio_hang,
        san_pham_duoc_chon=session.get("chon_gio_hang"),
    )

def _kiem_tra_csrf(form):
    if form.csrf_token.errors:
        abort(400, description="Phiên biểu mẫu đã hết hạn. Vui lòng tải lại trang.")


def _mua_ngay_ve_gio_hang(users_id, san_pham_id, so_luong):
    """Lưu số lượng muốn mua và chỉ tích sản phẩm này trong giỏ."""
    thay_doi_gio_hang(users_id, san_pham_id, so_luong, tao_neu_chua_co=True)
    session["chon_gio_hang"] = [san_pham_id]
    session.pop("chon_dat_hang", None)
    flash("Đã chọn sản phẩm trong giỏ hàng. Vui lòng kiểm tra số lượng trước khi đặt hàng.", "success")
    return url_for("gio_hang")


def _tiep_tuc_mua_sau_dang_nhap(users_id, y_dinh):
    """Chỉ gọi sau POST đăng nhập thành công để hoàn tất thao tác khách đã chọn."""
    if (not isinstance(y_dinh, dict) or type(y_dinh.get("luc_tao")) is not int
            or not 0 <= time.time() - y_dinh["luc_tao"] <= 1800):
        flash("Yêu cầu mua đã hết hạn. Vui lòng chọn lại sản phẩm.", "error")
        return url_for("trang_chu")
    pid, qty = y_dinh.get("san_pham_id"), y_dinh.get("so_luong")
    if type(pid) is not int or type(qty) is not int or pid < 1 or qty < 1:
        return url_for("trang_chu")
    if y_dinh.get("hanh_dong") not in ("them", "mua_ngay"):
        return url_for("trang_chu")
    try:
        if y_dinh["hanh_dong"] == "mua_ngay":
            return _mua_ngay_ve_gio_hang(users_id, pid, qty)
        thay_doi_gio_hang(users_id, pid, qty, cong_them=True)
    except LoiMuaHang as error:
        flash(str(error), "error")
    except pymysql.MySQLError:
        app.logger.exception("Lỗi thêm vào giỏ sau đăng nhập.")
        flash("Không thể thêm sản phẩm lúc này. Vui lòng thử lại.", "error")
    else:
        flash("Đã thêm sản phẩm vào giỏ hàng thành công.", "cart_success")
    if y_dinh.get("noi_ve") == "trang_chu":
        return url_for("trang_chu")
    return url_for("chi_tiet_san_pham", san_pham_id=pid)


@app.route("/san-pham/<int:san_pham_id>/mua", methods=["POST"])
def mua_san_pham(san_pham_id):
    form = MuaHangForm()
    if not form.validate_on_submit():
        _kiem_tra_csrf(form)
        flash("Vui lòng chọn thao tác mua và nhập số lượng nguyên dương.", "error")
        return redirect(url_for("chi_tiet_san_pham", san_pham_id=san_pham_id), code=303)
    if not session.get("users_id"):
        # Chỉ giữ ý định trong session; chưa thay đổi database khi chưa đăng nhập.
        session["y_dinh_mua"] = {
            "san_pham_id": san_pham_id, "so_luong": form.so_luong.data,
            "hanh_dong": form.hanh_dong.data, "noi_ve": form.noi_ve.data,
            "luc_tao": int(time.time()),
        }
        flash("Vui lòng đăng nhập để tiếp tục mua hàng.", "info")
        return redirect(url_for("dangnhap", next="mua_hang"), code=303)
    try:
        if form.hanh_dong.data == "mua_ngay":
            return redirect(
                _mua_ngay_ve_gio_hang(session["users_id"], san_pham_id, form.so_luong.data),
                code=303,
            )
        thay_doi_gio_hang(session["users_id"], san_pham_id, form.so_luong.data, cong_them=True)
    except LoiMuaHang as error:
        flash(str(error), "error")
    except pymysql.MySQLError:
        app.logger.exception("Lỗi thêm sản phẩm vào giỏ.")
        flash("Không thể thêm sản phẩm lúc này. Vui lòng thử lại.", "error")
    else:
        flash("Đã thêm sản phẩm vào giỏ hàng thành công.", "cart_success")
    if form.noi_ve.data == "trang_chu":
        return redirect(url_for("trang_chu"), code=303)
    return redirect(url_for("chi_tiet_san_pham", san_pham_id=san_pham_id), code=303)


@app.route("/gio-hang/<int:san_pham_id>/cap-nhat", methods=["POST"])
def cap_nhat_gio_hang(san_pham_id):
    if not session.get("users_id"):
        return redirect(url_for("dangnhap", next="gio_hang"), code=303)
    form = CapNhatGioHangForm()
    if not form.validate_on_submit():
        _kiem_tra_csrf(form)
        flash("Số lượng phải là số nguyên dương.", "error")
    else:
        try:
            thay_doi_gio_hang(session["users_id"], san_pham_id, form.so_luong.data)
        except LoiMuaHang as error:
            flash(str(error), "error")
        except pymysql.MySQLError:
            app.logger.exception("Lỗi cập nhật giỏ.")
            flash("Không thể cập nhật giỏ hàng. Vui lòng thử lại.", "error")
        else:
            flash("Đã cập nhật số lượng.", "success")
    return redirect(url_for("gio_hang"), code=303)


@app.route("/gio-hang/<int:san_pham_id>/xoa", methods=["POST"])
def xoa_khoi_gio_hang(san_pham_id):
    if not session.get("users_id"):
        return redirect(url_for("dangnhap", next="gio_hang"), code=303)
    form = XoaGioHangForm()
    if not form.validate_on_submit():
        _kiem_tra_csrf(form)
        abort(400)
    try:
        xoa_san_pham_gio_hang(session["users_id"], san_pham_id)
    except LoiMuaHang as error:
        flash(str(error), "error")
    except pymysql.MySQLError:
        app.logger.exception("Lỗi xóa sản phẩm trong giỏ.")
        flash("Không thể xóa sản phẩm. Vui lòng thử lại.", "error")
    else:
        flash("Đã xóa sản phẩm khỏi giỏ hàng.", "success")
    return redirect(url_for("gio_hang"), code=303)


@app.route("/dat-hang/chon", methods=["POST"])
def chon_san_pham_dat_hang():
    if not session.get("users_id"):
        return redirect(url_for("dangnhap", next="gio_hang"), code=303)
    form = ChonGioHangForm()
    try:
        san_pham = lay_gio_hang(session["users_id"])["san_pham"]
    except pymysql.MySQLError:
        app.logger.exception("Lỗi đọc sản phẩm được chọn.")
        abort(503, description="Không thể đọc giỏ hàng. Vui lòng thử lại sau.")
    form.san_pham_id.choices = [(sp["san_pham_id"], sp["ten_san_pham"]) for sp in san_pham]
    if not form.validate_on_submit():
        _kiem_tra_csrf(form)
        flash("Vui lòng chọn sản phẩm đang có trong giỏ hàng của bạn.", "error")
        return redirect(url_for("gio_hang"), code=303)
    session["chon_dat_hang"] = {"nguon": "gio_hang", "ids": sorted(set(form.san_pham_id.data))}
    session["chon_gio_hang"] = session["chon_dat_hang"]["ids"]
    return redirect(url_for("dat_hang"), code=303)


def _bo_ky_dat_hang():
    return URLSafeTimedSerializer(app.config["SECRET_KEY"], salt="dat-hang-v1")


@app.route("/dat-hang", methods=["GET", "POST"])
def dat_hang():
    users_id = session.get("users_id")
    if not users_id:
        return redirect(url_for("dangnhap", next="dat_hang"), code=303)
    form = DatHangForm()
    phi = app.config["PHI_VAN_CHUYEN"]
    if request.method == "POST":
        hop_le = form.validate_on_submit()
        _kiem_tra_csrf(form)
        if hop_le:
            try:
                xac_nhan = _bo_ky_dat_hang().loads(form.xac_nhan.data, max_age=1800)
                if not isinstance(xac_nhan, dict):
                    raise LoiMuaHang("Phiên đặt hàng không hợp lệ.")
                don_hang_id = tao_don_hang(users_id, form.data, xac_nhan, phi)
            except (BadSignature, SignatureExpired):
                flash("Phiên đặt hàng đã hết hạn hoặc không hợp lệ. Vui lòng kiểm tra lại đơn.", "error")
                return redirect(url_for("dat_hang"), code=303)
            except LoiMuaHang as error:
                flash(str(error), "error")
            except pymysql.MySQLError:
                app.logger.exception("Lỗi lưu đơn hàng.")
                abort(503, description="Không thể hoàn tất đặt hàng. Vui lòng thử lại sau.")
            else:
                session.pop("chon_dat_hang", None)
                flash("Đặt hàng thành công! Cửa hàng sẽ xử lý đơn của bạn.", "success")
                return redirect(url_for("chi_tiet_don_mua", don_hang_id=don_hang_id), code=303)

    lua_chon = session.get("chon_dat_hang", {"nguon": "gio_hang"})
    try:
        du_lieu = lay_du_lieu_dat_hang(users_id, lua_chon, phi)
        if request.method == "GET":
            nguoi_nhan = lay_thong_tin_nhan_hang(users_id)
            form.ten_nguoi_nhan.data = nguoi_nhan.get("ho_ten", session.get("ho_ten", ""))
            form.so_dien_thoai.data = nguoi_nhan.get("so_dien_thoai", "")
    except LoiMuaHang as error:
        flash(str(error), "error")
        if lua_chon.get("nguon") == "mua_ngay":
            return redirect(url_for("chi_tiet_san_pham", san_pham_id=lua_chon["san_pham_id"]))
        return redirect(url_for("gio_hang"))
    except pymysql.MySQLError:
        app.logger.exception("Lỗi tải trang đặt hàng.")
        abort(503, description="Không thể tải trang đặt hàng. Vui lòng thử lại sau.")

    # Giá được ký để khách xác nhận đúng số tiền đã xem; backend vẫn đọc lại DB khi lưu.
    form.xac_nhan.data = _bo_ky_dat_hang().dumps({
        "users_id": users_id, "ma_don_hang": "DH" + token_hex(12),
        "nguon": du_lieu["nguon"], "phi_van_chuyen": str(du_lieu["phi_van_chuyen"]),
        "san_pham": [{"id": sp["san_pham_id"], "so_luong": sp["so_luong"], "gia": str(sp["gia_ban"])}
                     for sp in du_lieu["san_pham"]],
    })
    return render_template("dat_hang.html", form=form, dat_hang=du_lieu)


@app.route("/don-mua")
def don_mua():
    if not session.get("users_id"):
        return redirect(url_for("dangnhap", next="don_mua"))
    try:
        danh_sach = lay_don_mua(session["users_id"])
    except pymysql.MySQLError:
        app.logger.exception("Lỗi đọc đơn mua.")
        abort(503, description="Không thể tải đơn mua. Vui lòng thử lại sau.")
    return render_template("don_mua.html", danh_sach_don=danh_sach)


@app.route("/don-mua/<int:don_hang_id>")
def chi_tiet_don_mua(don_hang_id):
    if not session.get("users_id"):
        return redirect(url_for("dangnhap", next="don_mua"))
    try:
        don = lay_chi_tiet_don_mua(session["users_id"], don_hang_id)
    except pymysql.MySQLError:
        app.logger.exception("Lỗi đọc chi tiết đơn mua.")
        abort(503, description="Không thể tải đơn mua. Vui lòng thử lại sau.")
    if don is None:
        abort(404)
    return render_template("chi_tiet_don_hang.html", don_hang=don)


class DanhGiaForm(FlaskForm):
    so_sao = SelectField("Số sao", coerce=int, choices=[(i, f"{i} / 5 sao") for i in range(5, 0, -1)], validators=[InputRequired()])
    noi_dung = TextAreaField("Nhận xét (không bắt buộc)", filters=[lambda v: (v or "").strip()], validators=[Length(max=1000)])


@app.post("/san-pham/<int:san_pham_id>/danh-gia")
def gui_danh_gia(san_pham_id):
    users_id = session.get("users_id")
    if not users_id:
        return redirect(url_for("dangnhap", next="don_mua"), code=303)
    form = DanhGiaForm()
    if not form.validate_on_submit():
        _kiem_tra_csrf(form)
        flash("Hãy chọn từ 1 đến 5 sao và nhập tối đa 1.000 ký tự.", "error")
    else:
        try:
            da_tao = tao_danh_gia(users_id, san_pham_id, form.so_sao.data, form.noi_dung.data or None)
        except pymysql.IntegrityError as loi:
            if loi.args[0] != 1062:
                abort(503, description="Không thể lưu đánh giá.")
            flash("Bạn đã đánh giá sản phẩm này.", "info")
        except pymysql.MySQLError:
            app.logger.exception("Không thể lưu đánh giá.")
            abort(503, description="Không thể lưu đánh giá.")
        else:
            if not da_tao:
                abort(403, description="Chỉ khách có đơn đã hoàn thành mới được đánh giá sản phẩm.")
            flash("Đã gửi đánh giá của bạn.", "success")
    return redirect(url_for("chi_tiet_san_pham", san_pham_id=san_pham_id, _anchor="danh-gia"), code=303)


@app.get("/thong-bao")
def thong_bao_ca_nhan():
    users_id = session.get("users_id")
    if not users_id:
        return redirect(url_for("dangnhap", next="thong_bao"))
    trang = max(1, min(request.args.get("page", 1, type=int), 100000))
    dong, co_tiep = _doc_du_lieu_admin(lay_thong_bao, users_id, trang)
    return render_template("thong_bao.html", danh_sach=dong, trang=trang, co_tiep=co_tiep)


def _mo_thong_bao(users_id, thong_bao_id, admin=False):
    if not FlaskForm().validate_on_submit():
        abort(400, description="Phiên biểu mẫu đã hết hạn. Vui lòng tải lại trang.")
    dong = _doc_du_lieu_admin(doc_thong_bao, users_id, thong_bao_id)
    if thong_bao_id is not None and dong is None:
        abort(404)
    if dong and dong["doi_tuong_id"]:
        loai = dong["loai_thong_bao"]
        if admin and loai == "don_hang_moi":
            return redirect(url_for("admin_chi_tiet_don_hang", don_hang_id=dong["doi_tuong_id"]), code=303)
        if admin and loai == "sap_het_hang":
            return redirect(url_for("admin_cap_nhat_ton_kho", san_pham_id=dong["doi_tuong_id"]), code=303)
        if not admin and loai in {"dang_chuan_bi", "xac_nhan_don", "dang_giao", "hoan_thanh", "huy_don"}:
            return redirect(url_for("chi_tiet_don_mua", don_hang_id=dong["doi_tuong_id"]), code=303)
    dich = url_for("admin_module", ma_module="thong-bao") if admin else url_for("thong_bao_ca_nhan")
    return redirect(dich, code=303)


@app.post("/thong-bao/doc", defaults={"thong_bao_id": None})
@app.post("/thong-bao/<int:thong_bao_id>/doc")
def doc_thong_bao_ca_nhan(thong_bao_id):
    if not session.get("users_id"):
        return redirect(url_for("dangnhap", next="thong_bao"), code=303)
    return _mo_thong_bao(session["users_id"], thong_bao_id)


def _tai_khoan_hien_tai():
    """Lấy quyền mới nhất, kể cả khi tài khoản đã bị đổi quyền hoặc xóa."""
    if not session.get("users_id"):
        return None
    try:
        return tim_tai_khoan_theo_id(session["users_id"])
    except pymysql.MySQLError:
        app.logger.exception("Không thể kiểm tra quyền quản trị.")
        abort(503, description="Không thể kiểm tra tài khoản. Vui lòng thử lại sau.")


def yeu_cau_admin(view):
    """Dùng lại decorator này cho mọi route quản trị được bổ sung sau này."""
    @wraps(view)
    def wrapper(*args, **kwargs):
        user = _tai_khoan_hien_tai()
        if user is None:
            if session.get("users_id"):
                session.clear()
                flash("Phiên đăng nhập không còn hợp lệ. Vui lòng đăng nhập lại.", "error")
            return redirect(url_for("admin_dangnhap"), code=303)
        if user["phan_quyen"] != "admin":
            session["phan_quyen"] = user["phan_quyen"]
            flash("Vui lòng đăng nhập bằng tài khoản quản trị.", "info")
            return redirect(url_for("admin_dangnhap"), code=303)
        g.quan_tri_vien = user
        return view(*args, **kwargs)
    return wrapper


@app.post("/admin/thong-bao/doc", defaults={"thong_bao_id": None})
@app.post("/admin/thong-bao/<int:thong_bao_id>/doc")
@yeu_cau_admin
def admin_doc_thong_bao(thong_bao_id):
    return _mo_thong_bao(g.quan_tri_vien["users_id"], thong_bao_id, admin=True)


@app.after_request
def khong_luu_cache_trang_admin(response):
    # Hạn chế hiển thị lại nội dung quản trị đã lưu khi bấm Quay lại sau đăng xuất.
    if request.path == "/admin" or request.path.startswith("/admin/"):
        response.headers["Cache-Control"] = "no-store, max-age=0"
    if request.path == "/thong-bao":
        response.headers["Cache-Control"] = "no-store, max-age=0"
    return response


@app.route("/admin/dangnhap", methods=["GET", "POST"])
@app.route("/admin/login", methods=["GET", "POST"])
def admin_dangnhap():
    if request.method == "GET":
        user_hien_tai = _tai_khoan_hien_tai()
        if user_hien_tai and user_hien_tai["phan_quyen"] == "admin":
            return redirect(url_for("admin_trang_chu"), code=303)

    form = DangNhapAdminForm()
    status = 200
    if form.validate_on_submit():
        try:
            user = xac_thuc_quan_tri(
                form.ten_dang_nhap.data, form.mat_khau.data,
                users_id=app.config["ADMIN_USER_ID"],
            )
        except LoiCauHinhAdmin:
            app.logger.exception("Cần kiểm tra cấu hình ADMIN_USER_ID.")
            flash("Chưa thể đăng nhập quản trị. Vui lòng kiểm tra cấu hình tài khoản quản trị.", "error")
            status = 503
        except pymysql.MySQLError:
            app.logger.exception("Lỗi database khi đăng nhập quản trị.")
            flash("Không thể đăng nhập lúc này. Vui lòng thử lại.", "error")
            status = 503
        else:
            if user and user["phan_quyen"] == "admin":
                session.clear()  # Xóa thông tin tài khoản/giỏ đang chọn của phiên trước.
                session["users_id"] = user["users_id"]
                session["ho_ten"] = user["ho_ten"]
                session["phan_quyen"] = user["phan_quyen"]
                session.permanent = bool(form.ghi_nho.data)
                flash("Đăng nhập quản trị thành công.", "success")
                return redirect(url_for("admin_trang_chu"), code=303)
            flash("Tên đăng nhập hoặc mật khẩu không đúng.", "error")
    elif request.method == "POST" and form.csrf_token.errors:
        flash("Biểu mẫu không hợp lệ hoặc đã hết hạn. Vui lòng tải lại trang.", "error")
        status = 400

    return render_template("admin/dangnhap.html", form=form), status


@app.route("/admin", strict_slashes=False)
@yeu_cau_admin
def admin_trang_chu():
    try:
        tong_quan = lay_thong_ke_quan_tri()
    except pymysql.MySQLError:
        app.logger.exception("Lỗi tải dữ liệu tổng quan quản trị.")
        abort(503, description="Không thể tải dữ liệu quản trị. Vui lòng thử lại sau.")
    return render_template(
        "admin/trang_chu.html", tong_quan=tong_quan,
        nhom_module_admin=NHOM_MODULE_ADMIN, module_hien_tai="tong-quan",
    )


@yeu_cau_admin
def admin_module(ma_module):
    # Chỉ mở các module trong danh sách cố định, dùng chung khung giao diện.
    if ma_module not in MODULE_ADMIN:
        abort(404)
    try:
        if ma_module == "bao-cao":
            try:
                bao_cao = lay_bao_cao(request.args.get("thang"))
            except ValueError as loi:
                abort(400, description=str(loi))
            return render_template("admin/bao_cao.html", bc=bao_cao,
                                   nhom_module_admin=NHOM_MODULE_ADMIN, module_hien_tai=ma_module)
        du_lieu = lay_danh_sach_quan_tri(
            ma_module, g.quan_tri_vien["users_id"],
            tu_khoa=request.args.get("q", ""), trang=request.args.get("page", "1"),
        )
    except pymysql.MySQLError:
        app.logger.exception("Lỗi đọc danh sách quản trị: %s", ma_module)
        abort(503, description="Không thể tải dữ liệu. Vui lòng thử lại sau.")
    return render_template(
        "admin/module.html", du_lieu=du_lieu,
        nhom_module_admin=NHOM_MODULE_ADMIN, module_hien_tai=ma_module,
        muc_ghi=DU_LIEU_QUAN_TRI.get(ma_module), url_anh_hop_le=url_anh_hop_le,
    )


# Đăng ký đúng các module đã khai báo; không chiếm đường dẫn login/logout.
for _ma_module in MODULE_ADMIN:
    app.add_url_rule(
        "/admin/" + _ma_module, endpoint="admin_module", view_func=admin_module,
        defaults={"ma_module": _ma_module},
    )


def _doc_du_lieu_admin(ham, *args):
    try:
        return ham(*args)
    except LoiQuanTri as error:
        abort(error.ma_http, description=str(error))
    except pymysql.MySQLError:
        app.logger.exception("Lỗi đọc dữ liệu quản trị.")
        abort(503, description="Không thể tải dữ liệu quản trị. Vui lòng thử lại sau.")


def _luu_form_admin(form, ham_luu, url_thanh_cong, thong_bao):
    """Mọi thay đổi đều qua POST, kiểm tra CSRF và chuyển trang sau khi lưu."""
    if request.method != "POST":
        return None, 200
    if not form.validate_on_submit():
        _kiem_tra_csrf(form)
        return None, 422
    try:
        ham_luu()
    except LoiQuanTri as error:
        if error.ma_http == 404:
            abort(404, description=str(error))
        flash(str(error), "error")
        return None, error.ma_http
    except pymysql.MySQLError:
        app.logger.exception("Lỗi lưu dữ liệu quản trị.")
        flash("Không thể lưu dữ liệu. Vui lòng kiểm tra và thử lại.", "error")
        return None, 503
    flash(thong_bao, "success")
    return redirect(url_thanh_cong, code=303), 200


def _hien_thi_form_admin(ma_module, form, tieu_de, status, **context):
    return render_template(
        "admin/bieu_mau.html", form=form, tieu_de=tieu_de, tieu_de_module=MODULE_ADMIN[ma_module]["tieu_de"],
        nhom_module_admin=NHOM_MODULE_ADMIN, module_hien_tai=ma_module, **context,
    ), status


@app.route("/admin/<ma_module>/them", defaults={"ban_ghi_id": None}, methods=["GET", "POST"])
@app.route("/admin/<ma_module>/<int:ban_ghi_id>/sua", methods=["GET", "POST"])
@yeu_cau_admin
def admin_luu_du_lieu(ma_module, ban_ghi_id):
    if ma_module not in DU_LIEU_QUAN_TRI:
        abort(404)
    if request.method == "POST":
        request.max_content_length = GIOI_HAN_FORM_ANH
        request.max_form_parts = 80
    _, _, cot_ten, nhan = DU_LIEU_QUAN_TRI[ma_module]
    cu = _doc_du_lieu_admin(lay_ban_ghi_quan_tri, ma_module, ban_ghi_id) if ban_ghi_id is not None else {}
    nhieu_anh = ma_module == "san-pham"
    chua_co_danh_muc = False
    if nhieu_anh:
        danh_muc, thuong_hieu = _doc_du_lieu_admin(lay_tuy_chon_san_pham)
        anh = cu.get("hinh_anh", [])
        data = dict(cu, hinh_anh="\n".join(r["url_anh"] for r in anh), thuong_hieu_id=cu.get("thuong_hieu_id") or 0)
        form = SanPhamQuanTriForm(data=data)
        form.danh_muc_id.choices = [(0, "Chọn danh mục")] + danh_muc
        form.thuong_hieu_id.choices = [(0, "Không gán thương hiệu")] + thuong_hieu
        chua_co_danh_muc = not danh_muc
        urls_cu = form.danh_sach_anh()
    else:
        form = NhomSanPhamForm(data={"ten": cu.get(cot_ten), "hinh_anh": cu.get("hinh_anh")})
        form.ten.label.text = f"Tên {nhan}"
        urls_cu = [form.hinh_anh.data] if form.hinh_anh.data else []

    ds_tep = [tep for tep in request.files.getlist("tep_anh") if tep.filename] if request.method == "POST" else []

    def luu():
        # Chỉ gọi Cloudinary sau khi form và CSRF đã qua kiểm tra.
        with anh_tu_bieu_mau(ma_module, ds_tep, urls_cu, request.form.get("anh_dai_dien_moi", "")) as (urls, public_ids):
            if nhieu_anh:
                luu_san_pham_quan_tri(ban_ghi_id, form.data, urls, public_ids=public_ids)
            else:
                luu_nhom_san_pham(ma_module, ban_ghi_id, form.ten.data, urls[0] if urls else None)

    hanh_dong = "Thêm" if ban_ghi_id is None else "Sửa"
    response, status = _luu_form_admin(
        form, luu, url_for("admin_module", ma_module=ma_module), f"{hanh_dong} {nhan} thành công.",
    )
    if response is not None:
        return response
    return _hien_thi_form_admin(
        ma_module, form, f"{hanh_dong} {nhan}", status,
        chua_co_danh_muc=chua_co_danh_muc, chon_lai_anh=bool(ds_tep),
        anh_xem_truoc=[url for url in urls_cu if url_anh_hop_le(url)],
        cau_hinh_anh={
            "nhieu_anh": nhieu_anh,
            "so_anh": SO_ANH_MOI_TOI_DA if nhieu_anh else 1,
            "moi_anh": GIOI_HAN_MOI_ANH,
            "tong_anh": GIOI_HAN_TONG_ANH,
        },
    )


@app.route("/admin/<ma_module>/<int:ban_ghi_id>/xoa", methods=["GET", "POST"])
@yeu_cau_admin
def admin_xoa_du_lieu(ma_module, ban_ghi_id):
    if ma_module not in DU_LIEU_QUAN_TRI:
        abort(404)
    _, _, cot_ten, nhan = DU_LIEU_QUAN_TRI[ma_module]
    ban_ghi = _doc_du_lieu_admin(lay_ban_ghi_quan_tri, ma_module, ban_ghi_id)
    form = XoaDuLieuForm()
    response, status = _luu_form_admin(
        form, lambda: xoa_ban_ghi_quan_tri(ma_module, ban_ghi_id),
        url_for("admin_module", ma_module=ma_module), f"Đã xóa {nhan}.",
    )
    if response is not None:
        return response
    return _hien_thi_form_admin(ma_module, form, f"Xóa {nhan}", status, ten_ban_ghi_xoa=ban_ghi[cot_ten])


@app.route("/admin/don-hang/<int:don_hang_id>", methods=["GET", "POST"])
@yeu_cau_admin
def admin_chi_tiet_don_hang(don_hang_id):
    don = _doc_du_lieu_admin(lay_chi_tiet_don_quan_tri, don_hang_id)
    trang_thai = don["trang_thai_don_hang"]
    cac_buoc = CHUYEN_TRANG_THAI_DON.get(trang_thai, ())
    form = TrangThaiDonForm(trang_thai_cu=trang_thai)
    form.trang_thai_moi.choices = [("", "Chọn trạng thái mới")] + [(ma, TRANG_THAI_DON[ma]) for ma in cac_buoc]
    response, status = _luu_form_admin(
        form, lambda: cap_nhat_trang_thai_don_quan_tri(
            don_hang_id, form.trang_thai_cu.data, form.trang_thai_moi.data, g.quan_tri_vien["users_id"],
        ), url_for("admin_chi_tiet_don_hang", don_hang_id=don_hang_id), "Đã cập nhật trạng thái đơn hàng.",
    )
    if response is not None:
        return response
    return render_template(
        "admin/don_hang.html", don=don, form=form, cac_buoc=cac_buoc,
        nhom_module_admin=NHOM_MODULE_ADMIN, module_hien_tai="don-hang",
    ), status


@app.route("/admin/ton-kho/<int:san_pham_id>", methods=["GET", "POST"])
@yeu_cau_admin
def admin_cap_nhat_ton_kho(san_pham_id):
    sp = _doc_du_lieu_admin(lay_ban_ghi_quan_tri, "san-pham", san_pham_id)
    form = DieuChinhKhoForm(ton_truoc=sp["so_luong_ton"])
    response, status = _luu_form_admin(
        form, lambda: cap_nhat_ton_quan_tri(
            san_pham_id, form.loai.data, form.so_luong.data, form.ton_truoc.data,
            form.ghi_chu.data, g.quan_tri_vien["users_id"],
        ), url_for("admin_cap_nhat_ton_kho", san_pham_id=san_pham_id), "Đã cập nhật tồn kho và ghi lịch sử.",
    )
    if response is not None:
        return response
    return _hien_thi_form_admin("ton-kho", form, "Cập nhật tồn kho", status, san_pham_ton=sp)


@app.route("/admin/dangxuat", methods=["POST"])
@app.route("/admin/logout", methods=["POST"])
def admin_dangxuat():
    form = DangXuatForm()
    if not form.validate_on_submit():
        abort(400, description="Yêu cầu đăng xuất không hợp lệ. Vui lòng tải lại trang.")
    session.clear()
    flash("Bạn đã đăng xuất khỏi trang quản trị.", "success")
    return redirect(url_for("admin_dangnhap"), code=303)


if __name__ == "__main__":
    app.run(debug=True)
