-- Chạy một lần trên CSDL hiện có, trước khi chạy phiên bản ứng dụng mới.
USE sanitary_store;
ALTER TABLE don_hang
    ADD COLUMN hoan_thanh_at DATETIME NULL,
    ADD INDEX idx_don_hoan_thanh_at (hoan_thanh_at),
    ADD INDEX idx_don_created_at (created_at);

-- Chỉ phục hồi mốc hoàn thành nếu có thông báo tương ứng của khách.
UPDATE don_hang d
JOIN (
    SELECT users_id, doi_tuong_id, MIN(created_at) AS luc
    FROM thong_bao WHERE loai_thong_bao = 'hoan_thanh'
    GROUP BY users_id, doi_tuong_id
) t ON t.users_id = d.users_id AND t.doi_tuong_id = d.don_hang_id
SET d.hoan_thanh_at = t.luc
WHERE d.trang_thai_don_hang = 'hoan_thanh'
  AND d.hoan_thanh_at IS NULL AND t.luc >= d.created_at;
