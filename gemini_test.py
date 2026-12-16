"""Experimental anonymous Gemini web UI test; no baseline writes."""
import base64, io, random, time, re
from urllib.parse import urlsplit
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo
from PIL import Image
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
        data = page.screenshot(timeout=10000, animations='disabled')
        send_photo(data, f'GEMINI DEBUG – {stage}')
    except Exception as exc:
        print(f'DEBUG: không gửi được ảnh ({type(exc).__name__}): {str(exc)[:300]}', flush=True)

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
            stage = '04 - Nhập câu lệnh'
            editor.fill(prompt)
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
