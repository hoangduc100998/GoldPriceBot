"""Experimental anonymous Gemini web UI test; no baseline writes."""
import base64, io, random, time, re, tempfile
from urllib.parse import urlsplit
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo
from PIL import Image, ImageOps
from playwright.sync_api import sync_playwright
from bot import SOURCES, send_photo, fetch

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

def snapshot(page, stage):
    print(f'DEBUG: {stage}', flush=True)
    try:
        url = urlsplit(page.url)
        print(f'DEBUG: host={url.hostname}; path={url.path}', flush=True)
        data = page.screenshot(timeout=10000, animations='allow')
        send_photo(data, f'GEMINI DEBUG – {stage}')
    except Exception as exc:
        print(f'DEBUG: không gửi được ảnh ({type(exc).__name__}): {str(exc)[:300]}', flush=True)

# Inspect visible progress indicators around the attachment, not the whole page.
ATTACHMENT_STATUS = r"""img => {
  const r = img.getBoundingClientRect();
  const visible = e => {
    const b=e.getBoundingClientRect();
    if (!b.width || !b.height) return false;
    for (let n=e; n; n=n.parentElement || n.getRootNode()?.host) {
      const s=getComputedStyle(n);
      if (s.display==='none' || s.visibility==='hidden' || s.visibility==='collapse' || Number(s.opacity)<=0.01 || s.contentVisibility==='hidden' || n.hidden) return false;
    }
    return true;
  };
  const overlap = e => { const b=e.getBoundingClientRect();
    return b.left<r.right && b.right>r.left && b.top<r.bottom && b.bottom>r.top; };
  const selector = '[role=progressbar], [aria-busy=true], mat-spinner, mat-progress-spinner, [class*=spinner i], [class*=loading i], [class*=progress i], [class*=loader i], svg, circle';
  const found = [...document.querySelectorAll(selector)].filter(e => {
    if (!visible(e) || !overlap(e)) return false;
    // Ignore static class names; retain explicit busy state and running animations.
    if (!e.matches('[aria-busy=true], [role=progressbar]') && !e.getAnimations({subtree:true}).some(a=>a.playState==='running')) return false;
    const b=e.getBoundingClientRect();
    if (b.width>r.width*1.2 || b.height>r.height*1.2) return false;
    if (e.matches('svg,circle')) {
      return e.getAnimations({subtree:true}).some(a=>a.playState==='running') ||
        !!e.querySelector('animate,animateTransform') ||
        getComputedStyle(e).animationName!=='none';
    }
    return true;
  });
  return {loaded:visible(img) && img.complete && img.naturalWidth>0,
    indicators:found.map(e=>e.tagName+':'+String(e.getAttribute('class')||'').slice(0,100))};
}"""

def wait_attachment(page, preview, pending):
    deadline = time.monotonic()+120
    quiet = None
    next_log = 0
    while time.monotonic()<deadline:
        if urlsplit(page.url).hostname == 'accounts.google.com':
            raise RuntimeError('Gemini yêu cầu đăng nhập')
        status = preview.first.evaluate(ATTACHMENT_STATUS, timeout=5000)
        active = sum(1 for req in pending if (urlsplit(req.url).hostname or '').startswith(('gemini','upload','content')))
        now = time.monotonic()
        if now>=next_log:
            print(f'DEBUG UPLOAD: {status}; active={active}', flush=True)
            next_log=now+5
        send_ready = any(b.is_visible() and b.is_enabled() and b.get_attribute('aria-busy') != 'true' and b.get_attribute('aria-disabled') != 'true' for b in page.locator('button[aria-label*="Send" i]:not([aria-label*="cancel" i]), button[aria-label*="Gửi" i]:not([aria-label*="hủy" i]), button.send-button, button[data-test-id="send-button"]').all())
        if status['loaded'] and not status['indicators'] and not active and send_ready:
            quiet = quiet if quiet is not None else now
            if now-quiet>=5:
                return
        else:
            quiet=None
        page.wait_for_timeout(500)
    raise RuntimeError('Ảnh chưa sẵn sàng sau 120 giây; không nhấn gửi')

def optimize_jpg(template, target):
    with Image.open(template) as source:
        im = ImageOps.exif_transpose(source).convert('RGB')
    im.thumbnail((2048, 2048), Image.Resampling.LANCZOS)
    while True:
        for quality in (92, 88, 84, 80, 76):
            im.save(target, format='JPEG', quality=quality, optimize=True, subsampling=0)
            if target.stat().st_size <= 500_000:
                print(f'DEBUG JPG: {template.name}: {template.stat().st_size} -> {target.stat().st_size} bytes; {im.size}; quality={quality}', flush=True)
                return
        if max(im.size) <= 1024:
            raise RuntimeError('Không thể tối ưu JPG dưới 500 KB mà giữ độ phân giải tối thiểu')
        im.thumbnail((max(1024, int(max(im.size)*0.85)),)*2, Image.Resampling.LANCZOS)

def generate(template, prompt):
    with tempfile.TemporaryDirectory() as tmp:
        jpg = Path(tmp) / 'ngoc-thinh.jpg'
        optimize_jpg(template, jpg)
        return generate_jpg(jpg, prompt)

def generate_jpg(template, prompt):
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page(locale='vi-VN', viewport={'width':1440,'height':1000})
        pending = set()
        def request_started(req):
            if req.resource_type in ('xhr', 'fetch'):
                pending.add(req)
        def request_done(req):
            pending.discard(req)
        def request_failed(req):
            request_done(req)
            print(f'DEBUG NETWORK: failed {req.method} {urlsplit(req.url).hostname} {req.resource_type}', flush=True)
        def response_received(resp):
            if resp.request.resource_type in ('xhr', 'fetch') or resp.status >= 400:
                print(f'DEBUG HTTP: {resp.status} {resp.request.method} {urlsplit(resp.url).hostname} {resp.request.resource_type}', flush=True)
        page.on('request', request_started)
        page.on('requestfinished', request_done)
        page.on('requestfailed', request_failed)
        page.on('response', response_received)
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
                    with page.expect_file_chooser(timeout=15000) as chooser:
                        page.get_by_text(re.compile(r'^(Upload files|Tải tệp lên|Tải lên tệp)$',re.I)).first.click(timeout=10000)
                    chooser.value.set_files(str(template))
                else: upload.set_input_files(str(template))
            else: upload.set_input_files(str(template))
            stage = '03b - Chờ ảnh đính kèm sẵn sàng'
            # Preview is not proof of server upload. Require a visible preview
            # and no visible upload progress before submitting.
            preview = page.locator('img[src^="blob:"]:visible, img[src^="data:image/"]:visible, [class*="attachment"] img:visible, [class*="preview"] img:visible')
            preview.first.wait_for(state='visible', timeout=30000)
            stage = '03c - Chờ vòng tròn tải ảnh biến mất'
            snapshot(page, '03c - Bắt đầu kiểm tra tải ảnh')
            stage = '04 - Nhập câu lệnh'
            editor.fill(prompt)
            stage = '03c - Kiểm tra ảnh và nút gửi'
            wait_attachment(page, preview, pending)
            snapshot(page, '03c - Ảnh sẵn sàng')
            stage = '04b - Kiểm tra sẵn sàng gửi'
            # Prefer explicit send semantics; never click an arbitrary blue button.
            selectors = [
                'button.send-button',
                'button[data-test-id="send-button"]',
                'button[aria-label*="Send" i]:not([aria-label*="cancel" i])',
                'button[aria-label*="Gửi" i]:not([aria-label*="hủy" i])',
                'button[mattooltip*="Send" i]:not([mattooltip*="cancel" i])',
                'button[mattooltip*="Gửi" i]:not([mattooltip*="hủy" i])',
                'button:has(mat-icon:text-is("arrow_upward"))',
            ]
            deadline = time.monotonic()+30
            send = None
            while time.monotonic()<deadline:
                for selector in selectors:
                    for candidate in page.locator(selector).all():
                        if not candidate.is_visible() or not candidate.is_enabled():
                            continue
                        meta = candidate.evaluate("e=>({label:e.getAttribute('aria-label')||'',title:e.getAttribute('title')||'',tip:e.getAttribute('mattooltip')||'',text:e.innerText||'',busy:e.getAttribute('aria-busy'),disabled:e.getAttribute('aria-disabled')})")
                        desc = ' '.join(str(v) for v in meta.values()).casefold()
                        if any(x in desc for x in ('cancel','hủy','huỷ','stop','dừng')) or meta['busy']=='true' or meta['disabled']=='true':
                            continue
                        send = candidate
                        print(f'DEBUG: Nút gửi: {selector}; {meta}', flush=True)
                        break
                    if send is not None: break
                if send is not None: break
                page.wait_for_timeout(1000)
            if send is None:
                print('DEBUG: Các nút đang hiển thị:', page.locator('button:visible').evaluate_all("els=>els.map(e=>({label:e.getAttribute('aria-label'),title:e.title,tip:e.getAttribute('mattooltip'),text:(e.innerText||'').slice(0,80),disabled:e.disabled,cls:String(e.className).slice(0,150)}))"), flush=True)
                raise RuntimeError('Không nhận diện được nút gửi khả dụng')
            snapshot(page, stage)
            stage = '04c - Kiểm tra lại ảnh trước khi gửi'
            wait_attachment(page, preview, pending)
            stage = '05 - Gửi yêu cầu'
            before = set(page.locator('img').evaluate_all('(els)=>els.map(e=>e.currentSrc||e.src)'))
            if not send.is_visible() or not send.is_enabled():
                raise RuntimeError('Nút gửi không còn sẵn sàng')
            send.click(timeout=10000)
            stage = '05b/06 - Tiếp nhận và chờ ảnh'
            started = time.monotonic()
            deadline = started + 180
            checkpoints = iter((10, 20, 30, 60, 120, 180))
            checkpoint = next(checkpoints, None)
            accepted = False
            debug_frames = []
            while time.monotonic() < deadline:
                if urlsplit(page.url).hostname == 'accounts.google.com':
                    raise RuntimeError('Gemini yêu cầu đăng nhập')
                if not accepted and page.locator('user-query:visible, [data-message-author-role="user"]:visible, model-response:visible').count():
                    accepted = True
                    print('DEBUG: Đã thấy cuộc trò chuyện', flush=True)
                elapsed = time.monotonic() - started
                if checkpoint is not None and elapsed >= checkpoint:
                    print(f'DEBUG: {checkpoint}s; accepted={accepted}; pending={len(pending)}', flush=True)
                    try:
                        debug_frames.append((checkpoint, page.screenshot(timeout=1000, animations='allow')))
                    except Exception:
                        pass
                    checkpoint = next(checkpoints, None)
                for img in page.locator('model-response img, [data-message-author-role="assistant"] img, generated-image img').all():
                    info = img.evaluate('(e)=>({src:e.currentSrc||e.src,w:e.naturalWidth,h:e.naturalHeight})')
                    if info['src'] in before or min(info['w'],info['h'])<512: continue
                    try:
                        encoded = img.evaluate('''async e=>{const r=await fetch(e.currentSrc||e.src);if(!r.ok)throw Error('image fetch');const b=await r.blob();return await new Promise((ok,no)=>{const f=new FileReader();f.onload=()=>ok(f.result.split(',')[1]);f.onerror=no;f.readAsDataURL(b)})}''')
                        im=Image.open(io.BytesIO(base64.b64decode(encoded))).convert('RGB')
                        out=io.BytesIO(); im.save(out,format='PNG'); return out.getvalue()
                    except Exception: continue
                page.wait_for_timeout(min(5000, max(0, int((deadline-time.monotonic())*1000))))
            try:
                debug_frames.append((180, page.screenshot(timeout=2000, animations='allow')))
            except Exception:
                pass
            for seconds, frame in debug_frames:
                try:
                    send_photo(frame, f'GEMINI DEBUG – Sau {seconds} giây')
                except Exception as exc:
                    print(f'DEBUG: gửi ảnh lỗi {type(exc).__name__}', flush=True)
            raise RuntimeError(f'Không tìm thấy ảnh trong 180 giây; accepted={accepted}; pending={len(pending)}')
        except Exception as exc:
            print(f'::error::Gemini lỗi tại {stage} ({type(exc).__name__}): {str(exc)[:300]}', flush=True)
            snapshot(page, 'LỖI - ' + stage)
            raise
        finally:
            browser.close()

def main():
    print('GoldPriceBot V1.8 – Smart Upload Detection', flush=True)
    source=next(s for s in SOURCES if s[0]=='ngoc_thinh')
    new=fetch(source)
    if set(new['prices'])!=set(source[3]): raise ValueError('Thiếu 7 cặp giá')
    template=random.choice(sorted((ROOT/'templates').glob('NT[1-6].webp')))
    now=datetime.now(ZoneInfo('Asia/Ho_Chi_Minh'))
    print(f'TEST Gemini: {template.name}; {now.isoformat()}',flush=True)
    data=generate(template,prompt_for(now,new['prices']))
    caption='TEST GEMINI – Ngọc Thịnh (CHƯA xác minh ảnh, không dùng đăng tin)\nẢnh minh họa AI. Giá đối chiếu từ website (mua/bán):\n'+'\n'.join(f'{k}: {v[0]:,} / {v[1]:,}' for k,v in new['prices'].items())+'\n'+source[2]
    send_photo(data,caption)
    print('Đã gửi ảnh thử nghiệm; không lưu baseline.',flush=True)

if __name__=='__main__':
    try: main()
    except Exception as e:
        print(f'::error::Gemini test thất bại ({type(e).__name__}). Xem giai đoạn lỗi và ảnh DEBUG trên Telegram. Nếu Gemini yêu cầu đăng nhập hoặc chặn truy cập, không tìm cách vượt qua.',flush=True)
        raise SystemExit(1) from None
