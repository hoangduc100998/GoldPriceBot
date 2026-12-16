"""Experimental anonymous Gemini web UI test; no baseline writes."""
import base64, io, random, time, re
from urllib.parse import urlsplit
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo
from PIL import Image
from playwright.sync_api import sync_playwright
from bot import SOURCES, fetch_with_retry, send_photo

ROOT = Path(__file__).resolve().parent

def prompt_for(new, now):
    rows = '\n'.join(f'{label}: Mua vào {buy:,}; Bán ra {sell:,}' for label,(buy,sell) in new['prices'].items())
    return f'''Giúp tôi tạo một ảnh mới rõ nét hơn ảnh gốc. Thay đổi giờ trên TV thành {now.strftime('%I:%M %p').lstrip('0')}, ngày thành {now:%d/%m/%Y}. Cập nhật cả đồng hồ và ngày góc dưới bên phải TV. Thay đổi các giá mua vào và bán ra trên TV theo đúng bảng sau (VNĐ/chỉ):
{rows}
Giữ nguyên bố cục, góc chụp, logo, kích thước TV, người và nền ảnh gốc. Chỉ thay đổi số liệu, ngày giờ. Mua vào màu đỏ, bán ra màu xanh lá cây, KHÔNG phải xanh dương. Dùng dấu phẩy, không dùng dấu chấm. Không tự ý thay đổi số liệu, không chồng chữ. Thêm chú thích rõ ràng bên dưới ảnh: Ảnh minh họa cập nhật từ website. Hãy xuất ảnh, không chỉ trả lời bằng văn bản.'''

def snapshot(page, stage):
    print(f'DEBUG: {stage}', flush=True)
    try:
        url = urlsplit(page.url)
        print(f'DEBUG: host={url.hostname}; path={url.path}', flush=True)
        data = page.screenshot(timeout=10000, animations='disabled')
        send_photo(data, f'GEMINI DEBUG – {stage}')
    except Exception as exc:
        print(f'DEBUG: không gửi được ảnh ({type(exc).__name__})', flush=True)

def generate(template, prompt):
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page(locale='vi-VN', viewport={'width':1440,'height':1000})
        stage = '01 - Mở Gemini'
        try:
            page.goto('https://gemini.google.com/app', wait_until='domcontentloaded', timeout=60000)
            page.wait_for_timeout(2000)
            snapshot(page, stage)
            stage = '02 - Tìm ô nhập câu lệnh'
            if urlsplit(page.url).hostname == 'accounts.google.com':
                raise RuntimeError('Gemini yêu cầu đăng nhập')
            editor = page.locator('rich-textarea [contenteditable=true], [role=textbox][contenteditable=true], textarea, [contenteditable=true]').first
            editor.wait_for(state='visible', timeout=30000)
            print(f'DEBUG: {stage} OK', flush=True)
            stage = '03 - Tải ảnh mẫu'
            upload = page.locator('input[type=file]').first
            if not upload.count():
                button = page.locator('button[aria-label*="Upload" i], button[aria-label*="Add files" i], button[aria-label*="Thêm tệp" i]').first
                button.click(timeout=10000)
                if not upload.count():
                    import re
                    with page.expect_file_chooser(timeout=15000) as chooser:
                        page.get_by_text(re.compile(r'^(Upload files|Tải tệp lên|Tải lên tệp)$',re.I)).first.click(timeout=10000)
                    chooser.value.set_files(str(template))
                else: upload.set_input_files(str(template))
            else: upload.set_input_files(str(template))
            page.wait_for_timeout(1500)
            snapshot(page, stage)
            stage = '04 - Nhập câu lệnh'
            editor.fill(prompt)
            page.wait_for_timeout(3000)
            snapshot(page, stage)
            stage = '05 - Gửi yêu cầu'
            before = set(page.locator('img').evaluate_all('(els)=>els.map(e=>e.currentSrc||e.src)'))
            import re
            send = page.get_by_role('button', name=re.compile(r'^(Send( message| prompt)?|Gửi( tin nhắn| lời nhắc)?)$',re.I)).first
            send.click(timeout=20000)
            page.wait_for_timeout(1500)
            snapshot(page, stage)
            stage = '06 - Chờ ảnh kết quả'
            deadline = time.monotonic()+180
            while time.monotonic()<deadline:
                for img in page.locator('model-response img, [data-message-author-role="assistant"] img, generated-image img').all():
                    info = img.evaluate('(e)=>({src:e.currentSrc||e.src,w:e.naturalWidth,h:e.naturalHeight})')
                    if info['src'] in before or min(info['w'],info['h'])<512: continue
                    try:
                        encoded = img.evaluate('''async e=>{const r=await fetch(e.currentSrc||e.src);if(!r.ok)throw Error('image fetch');const b=await r.blob();return await new Promise((ok,no)=>{const f=new FileReader();f.onload=()=>ok(f.result.split(',')[1]);f.onerror=no;f.readAsDataURL(b)})}''')
                        im=Image.open(io.BytesIO(base64.b64decode(encoded))).convert('RGB')
                        out=io.BytesIO(); im.save(out,format='PNG'); return out.getvalue()
                    except Exception: continue
                page.wait_for_timeout(3000)
            raise RuntimeError('Không tìm thấy ảnh kết quả Gemini trong 180 giây')
        except Exception as exc:
            print(f'::error::Gemini lỗi tại {stage} ({type(exc).__name__})', flush=True)
            snapshot(page, 'LỖI - ' + stage)
            raise
        finally:
            browser.close()

def main():
    print('GoldPriceBot V1.5.1 – Gemini Debug', flush=True)
    source=next(s for s in SOURCES if s[0]=='ngoc_thinh')
    new=fetch_with_retry(source)
    if set(new['prices'])!=set(source[3]): raise ValueError('Thiếu 7 cặp giá')
    template=random.choice(sorted((ROOT/'templates').glob('NT[1-6].webp')))
    now=datetime.now(ZoneInfo('Asia/Ho_Chi_Minh'))
    print(f'TEST Gemini: {template.name}; {now.isoformat()}',flush=True)
    data=generate(template,prompt_for(new,now))
    caption='TEST GEMINI – Ngọc Thịnh (CHƯA xác minh ảnh, không dùng đăng tin)\nẢnh minh họa AI. Giá đối chiếu từ website (mua/bán):\n'+'\n'.join(f'{k}: {v[0]:,} / {v[1]:,}' for k,v in new['prices'].items())+'\n'+source[2]
    send_photo(data,caption)
    print('Đã gửi ảnh thử nghiệm; không lưu baseline.',flush=True)

if __name__=='__main__':
    try: main()
    except Exception as e:
        print(f'::error::Gemini test thất bại ({type(e).__name__}). Xem giai đoạn lỗi và ảnh DEBUG trên Telegram. Nếu Gemini yêu cầu đăng nhập hoặc chặn truy cập, không tìm cách vượt qua.',flush=True)
        raise SystemExit(1) from None
