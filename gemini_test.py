"""Experimental anonymous Gemini web UI test; no baseline writes."""
import base64, io, random, time, re
from urllib.parse import urlsplit
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo
from PIL import Image
from playwright.sync_api import sync_playwright
from bot import SOURCES, send_photo

ROOT = Path(__file__).resolve().parent

def prompt_for(now, prices):
    original = f"giúp tôi tạo một ảnh mới rõ nét hơn ảnh gốc, thay đổi 10:41 AM thành {now.strftime('%I:%M %p').lstrip('0')}. Tiếp tục, thay đổi 29/08/2026 thành {now:%d/%m/%Y}. Sau đó hãy giúp tôi thay đổi các giá mua vào và bán ra từ ảnh chụp màn hình lên tivi, lưu ý giữ nguyên như ảnh gốc, mua vào màu đỏ và bán ra màu xanh như ảnh gốc, lưu ý giữa các số là dấu , chứ không phải dấu . và không được tự ý thay đổi. BÊN GIÁ BÁN RA LÀ MÀU XANH LÁ CÂY CHỨ KHÔNG PHẢI MÀU XANH DƯƠNG NHƯ ẢNH Ở TRÊN, TẠO LẠI ẢNH MỚI ĐI"


    labels = [
        ('Vàng 9999 (nhẫn tròn)', 'Vàng 9999'),
        ('Vàng 98 (nhẫn tròn)', 'Vàng 980'),
        ('Vàng 96 (nhẫn tròn)', 'Vàng 960'),
        ('Vàng trang sức 24K 98', 'Vàng 980 Nữ trang'),
        ('Vàng tây 610', 'Vàng 610'),
        ('Vàng trắng 10K 417', 'Vàng Trắng 10K'),
        ('Bạc trang sức', 'Bạc Trang Sức'),
    ]
    if set(prices) != {key for key, _ in labels}:
        raise ValueError('Bảng giá không đủ hoặc không đúng 7 loại vàng')
    lines = []
    for key, label in labels:
        buy, sell = prices[key]
        if not all(type(n) is int and n > 0 for n in (buy, sell)) or buy > sell:
            raise ValueError(f'Giá không hợp lệ: {key}')
        lines.append(f'- {label}: Mua vào {buy:,} – Bán ra {sell:,}.')
    return original + '\n\nThay đổi chính xác giá mua vào và bán ra theo bảng giá sau:\n' + '\n'.join(lines) + (
        f"\n\nThay đổi cả ngày và giờ ở góc dưới bên phải màn hình tivi thành {now.strftime('%I:%M %p').lstrip('0')} và {now:%d/%m/%Y}. "
        'Không thay đổi vị trí, kích thước, màu sắc bảng giá, logo, góc chụp, người và khung cảnh xung quanh. Chỉ thay đổi những số liệu được yêu cầu.'
    )

def capture_prices(source, target):
    from bot import close_ngoc_thinh_popup, parse_ngoc_thinh
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        try:
            page = browser.new_page(locale='vi-VN', viewport={'width':1366,'height':1000}, timezone_id='Asia/Ho_Chi_Minh')
            page.goto(source[2], wait_until='domcontentloaded', timeout=45000)
            page.wait_for_timeout(3000)
            if not close_ngoc_thinh_popup(page):
                page.wait_for_timeout(2000)
                close_ngoc_thinh_popup(page)
            page.wait_for_timeout(2000)
            new = parse_ngoc_thinh(page.content(), source)
            # Find a visible DOM container containing all seven labels and prices.
            labels = list(new['prices'])
            box = page.evaluate('''({labels, prices}) => {
              const norm = s => s.normalize('NFC').replace(/\s+/g,' ').trim().toLowerCase();
              const candidates = [...document.querySelectorAll('body *')].filter(e => {
                const r=e.getBoundingClientRect(), t=norm(e.innerText||'');
                return r.width>200 && r.height>100 && r.width<=innerWidth && r.height<1800 && labels.every(l=>t.includes(norm(l))) && t.includes('mua vào') && t.includes('bán ra') && prices.every(n=>t.replace(/[.,\s]/g,'').includes(String(n))) && getComputedStyle(e).visibility==='visible';
              }).sort((a,b)=>{const x=a.getBoundingClientRect(),y=b.getBoundingClientRect();return x.width*x.height-y.width*y.height});
              if(!candidates.length)return false;
              candidates[0].setAttribute('data-gold-test-capture','1');return true;
            }''', {'labels':labels,'prices':[n for pair in new['prices'].values() for n in pair]})
            if not box: raise RuntimeError('Không tìm thấy vùng bảng giá để chụp')
            page.locator('[data-gold-test-capture="1"]').screenshot(path=str(target), timeout=15000)
            return new
        finally: browser.close()

def snapshot(page, stage):
    print(f'DEBUG: {stage}', flush=True)
    try:
        url = urlsplit(page.url)
        print(f'DEBUG: host={url.hostname}; path={url.path}', flush=True)
        data = page.screenshot(timeout=10000, animations='disabled')
        send_photo(data, f'GEMINI DEBUG – {stage}')
    except Exception as exc:
        print(f'DEBUG: không gửi được ảnh ({type(exc).__name__})', flush=True)

def generate(template, price_screen, prompt):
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
                    chooser.value.set_files([str(template), str(price_screen)])
                else: upload.set_input_files([str(template), str(price_screen)])
            else: upload.set_input_files([str(template), str(price_screen)])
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
            deadline = time.monotonic()+60
            while time.monotonic()<deadline:
                for img in page.locator('model-response img, [data-message-author-role="assistant"] img, generated-image img').all():
                    info = img.evaluate('(e)=>({src:e.currentSrc||e.src,w:e.naturalWidth,h:e.naturalHeight})')
                    if info['src'] in before or min(info['w'],info['h'])<512: continue
                    try:
                        encoded = img.evaluate('''async e=>{const r=await fetch(e.currentSrc||e.src);if(!r.ok)throw Error('image fetch');const b=await r.blob();return await new Promise((ok,no)=>{const f=new FileReader();f.onload=()=>ok(f.result.split(',')[1]);f.onerror=no;f.readAsDataURL(b)})}''')
                        im=Image.open(io.BytesIO(base64.b64decode(encoded))).convert('RGB')
                        out=io.BytesIO(); im.save(out,format='PNG'); return out.getvalue()
                    except Exception: continue
                page.wait_for_timeout(min(5000, max(0, int((deadline-time.monotonic())*1000))))
            raise RuntimeError('Không tìm thấy ảnh kết quả Gemini trong 60 giây')
        except Exception as exc:
            print(f'::error::Gemini lỗi tại {stage} ({type(exc).__name__})', flush=True)
            snapshot(page, 'LỖI - ' + stage)
            raise
        finally:
            browser.close()

def main():
    print('GoldPriceBot V1.5.3 – Gemini Debug', flush=True)
    source=next(s for s in SOURCES if s[0]=='ngoc_thinh')
    price_screen = ROOT / 'ngoc_thinh_live.png'
    new=capture_prices(source, price_screen)
    if set(new['prices'])!=set(source[3]): raise ValueError('Thiếu 7 cặp giá')
    template=random.choice(sorted((ROOT/'templates').glob('NT[1-6].webp')))
    now=datetime.now(ZoneInfo('Asia/Ho_Chi_Minh'))
    print(f'TEST Gemini: {template.name}; {now.isoformat()}',flush=True)
    data=generate(template,price_screen,prompt_for(now,new['prices']))
    caption='TEST GEMINI – Ngọc Thịnh (CHƯA xác minh ảnh, không dùng đăng tin)\nẢnh minh họa AI. Giá đối chiếu từ website (mua/bán):\n'+'\n'.join(f'{k}: {v[0]:,} / {v[1]:,}' for k,v in new['prices'].items())+'\n'+source[2]
    send_photo(data,caption)
    print('Đã gửi ảnh thử nghiệm; không lưu baseline.',flush=True)

if __name__=='__main__':
    try: main()
    except Exception as e:
        print(f'::error::Gemini test thất bại ({type(e).__name__}). Xem giai đoạn lỗi và ảnh DEBUG trên Telegram. Nếu Gemini yêu cầu đăng nhập hoặc chặn truy cập, không tìm cách vượt qua.',flush=True)
        raise SystemExit(1) from None
