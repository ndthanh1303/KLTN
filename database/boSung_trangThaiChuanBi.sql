-- Chạy trên CSDL hiện có sau migration 001, trước khi khởi động Flask.
USE sanitary_store;
-- Thêm giá trị vào cuối ENUM để giữ thứ tự nội bộ của các giá trị cũ.
ALTER TABLE thong_bao MODIFY loai_thong_bao
    ENUM('don_hang_moi','xac_nhan_don','dang_giao','hoan_thanh','huy_don','sap_het_hang','dang_chuan_bi') NOT NULL;
ALTER TABLE don_hang MODIFY trang_thai_don_hang
    ENUM('cho_xu_ly','da_xac_nhan','dang_giao','hoan_thanh','huy_don','dang_chuan_bi') NOT NULL DEFAULT 'cho_xu_ly';
