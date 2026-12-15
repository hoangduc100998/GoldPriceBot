# GoldPriceBot V1.0
Theo dõi 4 nguồn, 20 cặp giá, lịch phút 07 và 37 mỗi giờ. Không gửi nếu giá không đổi. Lần đầu chỉ tạo mốc từ website. Giá lỗi không ghi đè mốc. Một nguồn lỗi không ngăn nguồn khác chạy.

## Cài đặt
1. Tạo bot bằng @BotFather, /newbot, giữ token riêng. Mở bot mới và gửi /start.
2. Tạo repository GitHub (khuyến nghị Private). Giải nén ZIP, đưa toàn bộ nội dung thư mục lên repo, kể cả `.github/workflows/monitor.yml`. Nếu giao diện upload bỏ qua thư mục ẩn, dùng Git hoặc tạo file workflow bằng Add file > Create new file.
3. Settings > Secrets and variables > Actions > New repository secret. Tạo TELEGRAM_BOT_TOKEN và TELEGRAM_CHAT_ID. Để lấy chat ID, chạy `python get_chat_id.py` trên máy cá nhân sau khi cài requests; nhập token khi được hỏi, không chia sẻ token.
4. Settings > Actions > General > Workflow permissions: cho phép Read and write permissions nếu cần. Workflow cần quyền ghi file mốc vào nhánh mặc định; tránh quy tắc bảo vệ nhánh cấm bot push.
5. Actions > GoldPriceBot > Run workflow > test-telegram. Kiểm tra Telegram nhận tin thử.
6. Chạy dry-run, mở log Check prices, kiểm tra đủ 4 nguồn và 20 cặp. Nếu lỗi, không coi nguồn đó đã được xác minh.
7. Chạy monitor để tạo mốc ban đầu. Kiểm tra last_prices.json được commit. Lịch tự động chạy tiếp.

## Phạm vi
Ngọc Thịnh 7 cặp; Vàng Trữ 3 cặp (cột bán trước mua); Ngọc Diệp 5 cặp; Kim Khánh Việt Hùng đúng 5 dòng đến Nữ trang 980, bỏ giá quy đổi. Mã kiểm tra nhãn và tiêu đề cột, không lấy theo vị trí mù. Vàng Trữ dùng Chromium nhấn Bảng giá; các nguồn khác ưu tiên HTML, có fallback Chromium.

## Lưu ý
GitHub Actions có thể chạy trễ hoặc bỏ lượt; không phải thời gian thực. Repo private có hạn mức phút chạy tùy gói, 48 lượt/ngày có thể vượt hạn mức. Repo public có thể bị tắt lịch sau thời gian không hoạt động. Không đưa token vào repo. Nếu Telegram gửi thành công nhưng git push thất bại, lần sau có thể gửi lại. Không hỗ trợ lệnh Telegram tương tác liên tục. Dữ liệu website chỉ tham khảo. Chưa kiểm thử live từ GitHub; đặc biệt Vàng Trữ cần xác nhận selector/HTML thực tế. Nếu website đổi cấu trúc, xem log và sửa parser. Không dùng giá trong ảnh làm mốc.
