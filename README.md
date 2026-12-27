# Thuthu — nhật ký và bản nháp kinh doanh

Trên Xiaomi, `thuthu-daily.timer` chạy dịch vụ người dùng systemd lúc 08:00 giờ Việt Nam mỗi ngày. `Persistent=true` cho phép chạy bù sau khi bật máy. Mỗi lượt qua 9Router nhận sứ mệnh, tổng thu chi năm và tối đa năm mục nhật ký gần nhất, không nhận mã giao dịch. Phiên nhật ký có thể chọn tra cứu bốn nguồn tài liệu định sẵn, không tự bán hàng. Công cụ Telegram chỉ dành cho chủ tài khoản. Người vận hành duyệt mọi bước công khai, liên hệ, giao dịch. Không ghi bí mật hay dữ liệu khách hàng vào nhật ký.

## Kiểm tra

```sh
ssh thuthu.dainn.online
cd ~/thuthu-day-zero
python3 -I dayzero.py status
python3 -I dayzero.py journal
python3 -I dayzero.py progress
systemctl --user list-timers --all thuthu-daily.timer
systemctl --user status thuthu-daily.service --no-pager
```

Dịch vụ `oneshot` thường ở trạng thái `inactive` giữa hai phiên; xem `Result` và thời điểm chạy. `python3 -I dayzero.py verify-router` kiểm tra xác thực và model qua `127.0.0.1:20128` mà không gọi suy luận. Lịch tự động không chuyển sang tài khoản CLI khác nếu thiếu cấu hình 9Router. Không sao chép hay chia sẻ tệp `.router.json`.

## Telegram riêng

Dùng @BotFather để thu hồi token đã lộ (`/revoke`), lấy token mới của bot riêng và giữ kín. Từ PowerShell trên máy cá nhân, chạy:

```sh
ssh -t thuthu.dainn.online "cd ~/thuthu-day-zero && python3 -I telegram_bot.py setup"
```

Nhập token ở lời nhắc ẩn. Chép chính xác dòng `/start MÃ` từ cửa sổ SSH sang cuộc trò chuyện riêng với bot trong vòng 5 phút, không gửi vào nhóm. Quay lại SSH và chỉ nhập `y` nếu chính bạn vừa nhắn tin ghép. Lệnh bật `thuthu-telegram.service` sau khi xác nhận. Không cần mở cổng hay cấu hình webhook. Nếu bot đã có webhook hoặc tiến trình khác đọc tin nhắn, dùng bot riêng.

- `/help`, `/status`, `/progress`, `/journal`, `/support`: trợ giúp, trạng thái, sổ tổng hợp, nhật ký mới nhất và đề xuất chi phí mới nhất. Đây là các truy vấn không gọi mô hình.
- `/note nội dung`: lưu ghi chú vào PostgreSQL. Năm ghi chú gần nhất được gửi kèm trong phiên hằng ngày. Không xác nhận thanh toán hoặc ghi sổ qua Telegram.
- Nhắn văn bản thông thường để hỏi Thuthu. Mỗi câu hỏi có thể phát sinh phí riêng qua 9Router (ngoài suất nhật ký hằng ngày). Bot gửi câu hỏi, tối đa bốn lượt chat gần đây, hai mục nhật ký và tổng hợp thu chi qua 9Router. `/forget` xóa ngữ cảnh chat cục bộ, không xóa ghi chú hay dữ liệu trên Telegram/nhà cung cấp.
- Khi có đề xuất chi phí mới đúng định dạng trong nhật ký, bot có thể nhắn riêng ước tính, mục đích và phương án miễn phí. Không có chức năng thu tiền, liên kết thanh toán hay tự chi. Hãy tự xác minh trước khi ra quyết định. Không nhắn thông tin ngân hàng, tài liệu riêng, khóa hoặc OTP; chat bot Telegram không mã hóa đầu cuối.
- Kiểm tra: `systemctl --user status thuthu-telegram.service --no-pager`. Tắt bot: `systemctl --user disable --now thuthu-telegram.service`. Không chia sẻ tệp `~/.config/thuthu-telegram/config.json` vì có token và lịch sử ngắn. Tạm dừng Day Zero ngăn suy luận và thông báo mới nhưng vẫn để các lệnh đọc hoạt động.

## Công cụ Telegram cho chủ tài khoản

Gửi `/tools` để xem danh sách. `/ls`, `/read tên.txt` và `/write tên.txt nội dung` thao tác với thư mục `workspace` riêng. `/bash lệnh` chạy Bash offline; đọc workspace qua `/work`, chỉ ghi tạm vào `/tmp`. `/web python|postgres|sqlite|telegram` đọc một trang tài liệu công khai đã định sẵn. `/toolchat yêu cầu` gọi mô hình để chọn đúng một thao tác liệt kê, đọc, ghi hoặc tra tài liệu; không tự chạy Bash. `/claude câu hỏi` gọi một tiến trình Claude CLI một lượt qua 9Router, không gọi đệ quy. Cả hai lệnh dùng mô hình có thể phát sinh phí. Phiên hằng ngày không tự gọi các công cụ Telegram.

Không đưa bí mật vào workspace. `/read`, `/toolchat` và `/bash` có thể trả nội dung workspace qua Telegram; lệnh xem tệp không truy cập cấu hình hệ thống. Android chưa có phiên ADB kết nối; không có lệnh điều khiển cho cài đặt này.

## Phiên tự chủ trên Xiaomi

Không cần Telegram hoặc máy tính để kích hoạt. Mỗi ngày vào 08:00 giờ Việt Nam, systemd chạy một phiên. Sau mỗi lượt, Thuthu tự chọn kết thúc hoặc yêu cầu một bước cụ thể qua `FOLLOWUP:` để hoàn thiện bản mẫu, tra cứu tài liệu hay cải thiện chiến lược. Các lượt dùng Claude CLI qua 9Router và có thể phát sinh phí. Không có trần số lượt cố định trong phiên. Runner ngắt khi yêu cầu hoặc kết quả lặp lại, khi tạm dừng hoặc hết thời gian xử lý (185 giây cho phần suy luận và tra cứu; systemd kết thúc dịch vụ sau 240 giây). Đây không phải vòng lặp chạy 24/7.

Kết quả mới nhất được lưu dạng `draft-YYYY-MM-DD.md` theo ngày UTC trong workspace, đọc qua `/ls` và `/read`. Phiên sau có thể đọc tối đa 4.500 ký tự đầu của bản nháp gần nhất. Các tệp có tiền tố `draft-` và đuôi `.md` được xem như bản nháp; không đặt thông tin riêng vào đó. Workspace có 80 vị trí, 16 KB/tệp. Không chạy mã sản phẩm trên máy chủ. Bản sửa `plan(context)` chỉ được áp dụng nếu qua kiểm thử cô lập. `WEB python:`, `WEB postgres:`, `WEB sqlite:` và `WEB telegram:` ở đầu nội dung bước tiếp theo cho phép lấy trích đoạn tài liệu làm ngữ cảnh. Không có quyền tự đăng nội dung hay gửi tiền.

## Tạm dừng và tiếp tục

```sh
python3 -I dayzero.py pause
```

`pause` ngắt tiến trình suy luận đang chạy và chặn lượt tiếp theo dù timer vẫn bật. Không thu hồi được dữ liệu hay chi phí đã phát sinh. `python3 -I dayzero.py enable` cho phép chạy lại. Để tắt hẳn lịch, chạy `systemctl --user disable --now thuthu-daily.timer` sau khi tạm dừng. Để bật lại, chạy `systemctl --user enable --now thuthu-daily.timer` và `python3 -I dayzero.py enable`.

Một lần thử mỗi ngày UTC (đổi ngày lúc 07:00 Việt Nam), kể cả thất bại hoặc bị dừng. Thời gian chờ mô hình 150 giây. Không có ngưỡng USD riêng trên CLI; hạn mức và phí của 9Router hoặc nhà cung cấp vẫn áp dụng. `python3 -I dayzero.py run --approve-model` chạy tay, dùng chung suất với lịch.

## Tự cập nhật chiến lược

Thuthu có thể viết lại hàm Python `plan(context)` của mình. Bản hợp lệ được đánh phiên bản và tự dùng trong lượt sau mà không cần duyệt tay. Kết quả của hàm là gợi ý cho quy trình làm việc, không phải lệnh hệ thống. Mã chỉ chạy trong sandbox không có mạng, không thấy thư mục dự án hay khóa, với tập cú pháp giới hạn và kiểm thử đầu vào/đầu ra. Nếu bản đang dùng lỗi, runner thử bản trước rồi bản gốc. Scheduler, bí mật, runtime, sổ giao dịch và nút dừng không thuộc phạm vi tự sửa.

```sh
python3 -I dayzero.py show-strategy
python3 -I dayzero.py rollback-strategy
```

## Sổ thu chi

Mục tiêu 500.000.000 VND doanh thu thực nhận sau hoàn tiền mỗi năm dương lịch Việt Nam. Chi phí tách riêng, không tự nhập phí API; tổng chi phí chỉ gồm số tiền người vận hành đã nhập. Không coi dự báo và bản nháp là doanh thu. Chỉ nhập giao dịch thực tế, mỗi khoản có mã riêng không chứa thông tin cá nhân. Cú pháp:

```text
python3 -I dayzero.py record revenue SO_TIEN_VND MA_GIAO_DICH [--date YYYY-MM-DD]
python3 -I dayzero.py record refund SO_TIEN_VND MA_HOAN_TIEN [--date YYYY-MM-DD]
python3 -I dayzero.py record cost SO_TIEN_VND MA_CHI_PHI [--date YYYY-MM-DD]
```

Ngày mặc định là ngày hiện tại tại Việt Nam. Số tiền là số nguyên dương không có dấu tách. Không nhập ngày tương lai hoặc dùng lại mã giao dịch.

## Vận hành

PostgreSQL 16 dùng container `thuthu-day-zero-db` và volume `thuthu-day-zero-data`, không mở TCP. Container hiện tại đặt `--restart unless-stopped`. Nếu đã dừng thủ công, dùng `/home/docker-runtime/bin/docker start thuthu-day-zero-db`. Không tạo lại container hay xóa volume để khởi động; volume không thay thế sao lưu. `python3 -I test_offline.py` dùng CLI giả và schema thử riêng. Nhật ký Ngày 0 chạy qua cấu hình CLI trước khi bật 9Router.
