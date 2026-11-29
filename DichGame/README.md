# Dịch Game (Windows 10/11)

## Cài đặt (làm 1 lần)
1. Cài Python 3.10 trở lên từ https://www.python.org/downloads/ (tick "Add python.exe to PATH").
2. Cài Tesseract OCR (bản Windows của UB Mannheim): https://github.com/UB-Mannheim/tesseract/wiki
   Giữ thư mục cài mặc định. Game tiếng Nhật/Hàn/Trung: khi cài, tick thêm gói ngôn ngữ tương ứng
   trong "Additional language data".
   Game đã có tiếng Việt (chọn "Tiếng Việt (chỉ đọc)"): tick thêm gói Vietnamese.
3. Bấm đúp `chay.bat`. Lần đầu sẽ tải thư viện.

Nếu app báo thiếu Tesseract dù đã cài: bấm OK và chọn file `tesseract.exe`.

Phụ đề tự bám theo chữ: chọn vùng đủ rộng để bao mọi chỗ chữ có thể xuất hiện, bản dịch hiện ngay
trên chữ gốc. Vùng càng rộng thì đọc càng chậm và dễ đọc nhầm hình nền.
Cỡ chữ phụ đề tự khớp (gần đúng) với chữ gốc; bỏ tick "Cỡ phụ đề bằng chữ gốc" để tự chỉnh.
Phụ đề được ẩn khỏi ảnh chụp màn hình, nên muốn chụp lại phụ đề hãy dùng điện thoại.

## Dịch từng ô chữ (menu, bảng chọn, mô tả)
Nếu chọn vùng cao hơn 320 pixel, app tự chuyển sang chế độ này.

1. "Chế độ": chọn **Dịch từng ô chữ**.
2. "Cửa sổ game": mở game trước, rồi chọn tên cửa sổ game. (Hoặc bấm F8 chọn vùng.)
3. Bấm F9, chuyển sang cửa sổ game. Bản dịch phủ lên từng ô chữ.

Chế độ này nặng máy hơn. Chữ quá nhỏ, chữ cách điệu hoặc một từ đơn lẻ có thể bị bỏ sót.
Giọng đọc đọc các ô mới xuất hiện; bấm F7 để tắt.

## Cách dùng
1. Mở game ở chế độ **cửa sổ** hoặc **borderless** (fullscreen độc quyền sẽ che phụ đề).
2. Bấm F8, kéo chuột quanh khung lời thoại.
3. Bấm F9 để chạy hoặc dừng. F10 để quét lại. F7 bật/tắt giọng đọc.

Chơi PS/Switch: cần capture card, mở cửa sổ xem hình trên PC (ví dụ OBS), rồi chọn vùng trên cửa sổ đó.

## Bộ đọc chữ
App ưu tiên OCR có sẵn của Windows (cần Python 3.11 trở lên, `chay.bat` tự cài thư viện). Không dùng
được thì tự quay về Tesseract. Dòng trạng thái ở chế độ từng ô chữ cho biết đang dùng bộ nào.

## Phông chữ
Chọn ở "Phông phụ đề". Muốn phông đẹp hơn: tải **Be Vietnam Pro** tại
https://fonts.google.com/specimen/Be+Vietnam+Pro , giải nén, chọn các file `.ttf`, bấm chuột phải
"Install", rồi mở lại app và chọn "Be Vietnam Pro SemiBold".

## Dịch bằng AI (Gemini)
1. Lấy API key tại https://aistudio.google.com/apikey
2. Trong app: "Cách dịch" chọn "AI Gemini", dán key, ghi tên game (không bắt buộc).
3. AI nhớ vài câu trước để xưng hô nhất quán. Nếu AI lỗi hoặc hết hạn mức, app tạm dùng Google Dịch
   và báo ở dòng trạng thái.

- Hạn mức miễn phí và giá do Google quy định, xem https://ai.google.dev/gemini-api/docs/pricing
- Ở gói miễn phí, Google có thể dùng nội dung gửi lên để cải thiện sản phẩm.
- API key được lưu dạng chữ thường trong file `.dichgame.json` ở thư mục người dùng. Đừng chia sẻ file này.

## Lưu ý
- Cần mạng để dịch và đọc.
- Dịch dùng địa chỉ Google Dịch miễn phí, không chính thức: có thể bị giới hạn hoặc ngừng hoạt động.
- Giọng đọc dùng thư viện edge-tts (dịch vụ giọng đọc của Microsoft Edge, không chính thức).
- Chữ trong vùng chọn được gửi lên Google (dịch) và Microsoft (đọc). Đừng chọn vùng có thông tin riêng tư.
- OCR sai nhiều: chọn vùng sát chữ hơn, tăng cỡ chữ trong game, hoặc bật "Lọc chữ sáng".
- Nếu phụ đề bị đọc lại vào vùng quét (Windows cũ), kéo vùng đọc cách đáy khung thoại một chút.
