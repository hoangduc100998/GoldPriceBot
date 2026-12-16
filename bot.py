import os, re, json, unicodedata, sys
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo
import requests
from bs4 import BeautifulSoup

SOURCES = [
    ('ngoc_thinh', 'Ngọc Thịnh',
     'https://ngocthinh-jewelry.vn/pages/bang-gia-vang',
     ['Vàng 9999 (nhẫn tròn)', 'Vàng 98 (nhẫn tròn)',
      'Vàng 96 (nhẫn tròn)', 'Vàng trang sức 24K 98',
      'Vàng tây 610', 'Vàng trắng 10K 417', 'Bạc trang sức']),

    ('vang_tru', 'Hiệu Vàng Trữ',
     'https://hieuvangtru.vn/',
     ['Vàng 9999', 'Vàng 98%', 'Vàng Nữ trang 98%']),

    ('ngoc_diep', 'Ngọc Diệp',
     'https://hieuvangngocdiep.vn/',
     ['Vàng 9999', 'Vàng 98', 'Vàng 96',
      'Nữ Trang 98', 'Vàng 610']),

    ('kkvh', 'Kim Khánh Việt Hùng',
     'https://kimkhanhviethung.vn/tra-cuu-gia-vang.html',
     ['Vàng 999.9', 'Vàng Nhẫn Khâu 98',
      'Vàng Nhẫn Khâu 97 (Quảng Nam)',
      'Vàng Nhẫn Khâu 96', 'Nữ trang 980']),
    ('phu_loc', 'Hiệu Vàng Phú Lộc', 'https://phulocjdn.com/',
     ['Vàng 999.9', 'Vàng 980', 'Vàng 960', 'Vàng Nữ Trang 980', 'Vàng 610']),
    ('vinh_diep_huy', 'Vĩnh Diệp Huy', 'https://vinhdiephuy.vn/',
     ['Vàng ép vỉ 9999', 'Vàng nhẫn 9999', 'Vàng nhẫn 98', 'Vàng nhẫn 96', 'Nữ trang 980', 'Vàng tây 610'])
]

STATE = Path('last_prices.json')


def norm(s):
    s = unicodedata.normalize('NFC', s).casefold().strip()
    return re.sub(r'\s+', '', s)


def price(s):
    s = re.sub(r'\s+', '', s).rstrip('đĐ₫')

    if not re.fullmatch(r'(?:\d+|\d{1,3}(?:[.,]\d{3})+)', s):
        raise ValueError('Giá không hợp lệ')

    n = int(re.sub(r'[.,]', '', s))

    if not 0 < n < 100_000_000:
        raise ValueError('Giá ngoài phạm vi')

    return n


# GOLDPRICEBOT V1.2 - doc rieng bang gia Ngoc Thinh
def parse_ngoc_thinh(html, source):
    _, _, _, labels = source
    soup = BeautifulSoup(html, 'html.parser')
    text = unicodedata.normalize('NFC', soup.get_text(' ', strip=True))
    text = re.sub(r'\s+', ' ', text)
    header = re.compile(r'Loại\s+vàng\s+Mua\s+vào\s+Bán\s+ra', re.I)
    amount = r'(\d{1,3}(?:[.,]\d{3})+|\d+)(?:\s*[đĐ₫])?'
    pattern = r'\s*'.join(
        re.escape(label) + r'\s+' + amount + r'\s+' + amount
        for label in labels
    )
    candidates = []
    for h in header.finditer(text):
        match = re.match(r'\s*' + pattern, text[h.end():], re.I)
        if not match:
            continue
        values = match.groups()
        found = {}
        for i, label in enumerate(labels):
            buy, sell = price(values[2*i]), price(values[2*i+1])
            if buy > sell:
                raise ValueError('Ngọc Thịnh: Cặp giá bất thường')
            found[label] = [buy, sell]
        candidates.append(found)
    if not candidates:
        raise ValueError('Ngọc Thịnh: Không đọc đủ 7 cặp giá')
    if any(c != candidates[0] for c in candidates):
        raise ValueError('Ngọc Thịnh: Hai bảng giá không khớp')
    updated = re.search(
        r'CẬP NHẬT LÚC\s*:?\s*(\d{1,2}:\d{2}(?::\d{2})?\s+\d{1,2}/\d{1,2}/\d{4})',
        text, re.I
    )
    return {
        'prices': candidates[0],
        'updated': updated.group(1) if updated else 'Website không hiển thị thời gian',
        'checked': datetime.now(ZoneInfo('Asia/Ho_Chi_Minh')).isoformat(timespec='seconds')
    }


def parse_new_shop(html, source):
    key, name, _, labels = source
    soup = BeautifulSoup(html, 'html.parser')
    text = unicodedata.normalize('NFC', soup.get_text(' ', strip=True))
    text = re.sub(r'\s+', ' ', text)
    amount = r'(\d{1,3}(?:[.,]\d{3})+|\d+)(?:\s*[đĐ₫])?'
    suffix = r'(?:\s*(?:không đổi|tăng|giảm|[↑↓↗↘▲▼🔺🔻]))*'
    prefix = r'(?:Hiệu\s+Vàng\s+Phú\s+Lộc\s+)?' if key == 'phu_loc' else ''
    pattern = r'\s*'.join(prefix + re.escape(label) + r'\s+' + amount + suffix + r'\s+' + amount + suffix for label in labels)
    candidates = []
    for h in re.finditer(r'Loại\s+vàng\s+Mua\s+vào\s+Bán\s+ra', text, re.I):
        m = re.match(r'\s*' + pattern + r'(?![\d.,])', text[h.end():], re.I)
        if not m:
            continue
        values = m.groups()
        found = {label: [price(values[2*i]), price(values[2*i+1])] for i, label in enumerate(labels)}
        if any(a > b for a, b in found.values()):
            raise ValueError('Cặp giá bất thường')
        candidates.append(found)
    if not candidates or any(c != candidates[0] for c in candidates):
        raise ValueError('Không tìm được bảng đầy đủ, nhất quán')
    updated = re.search(r'Cập nhật(?: lúc)?\s*:?\s*(\d{1,2}:\d{2}(?::\d{2})?\s+\d{1,2}/\d{1,2}/\d{4})', text, re.I)
    if not updated:
        raise ValueError('Không tìm thấy thời gian cập nhật')
    return {'prices': candidates[0], 'updated': updated.group(1), 'checked': datetime.now(ZoneInfo('Asia/Ho_Chi_Minh')).isoformat(timespec='seconds')}


def parse_vinh_diep_huy(html, source):
    _, _, _, labels = source
    soup = BeautifulSoup(html, 'html.parser')
    expected = {norm(label): label for label in labels}
    candidates = []
    def cell_price(cell):
        text = unicodedata.normalize('NFC', cell.get_text(' ', strip=True))
        amount = r'(?:\d{1,3}(?:[.,]\d{3})+|\d+)'
        arrows = r'[↑↓↗↘▲▼🔺🔻⬆⬇−–—=\ufe0f]'
        m = re.fullmatch(
            rf'\s*({amount})(?:\s*[đĐ₫])?'
            rf'(?:\s*{arrows})*'
            rf'(?:\s*(?:không đổi|(?:tăng|giảm)\s*{amount}(?:\s*[đĐ₫])?))?'
            rf'(?:\s*{arrows})*\s*', text, re.I)
        if not m:
            raise ValueError('Ô giá Vĩnh Diệp Huy không hợp lệ')
        return price(m.group(1))
    for table in soup.find_all('table'):
        found = {}
        indexes = None
        bad = False
        for row in table.find_all('tr'):
            cells = row.find_all(['th', 'td'], recursive=False)
            names = [norm(c.get_text(' ', strip=True)) for c in cells]
            if all(x in names for x in ('loạivàng', 'muavào', 'bánra')):
                indexes = [names.index(x) for x in ('loạivàng', 'muavào', 'bánra')]
                continue
            if indexes is None or len(cells) <= max(indexes):
                continue
            label = expected.get(names[indexes[0]])
            if label is None:
                continue
            try:
                pair = [cell_price(cells[i]) for i in indexes[1:]]
                if pair[0] > pair[1] or (label in found and found[label] != pair):
                    raise ValueError('Cặp giá bất thường')
                found[label] = pair
            except ValueError:
                bad = True
        if not bad and set(found) == set(labels):
            candidates.append({label: found[label] for label in labels})
    if not candidates or any(c != candidates[0] for c in candidates):
        raise ValueError('Vĩnh Diệp Huy: Không đọc đủ 6 cặp giá nhất quán')
    text = unicodedata.normalize('NFC', soup.get_text(' ', strip=True))
    updated = re.findall(r'Cập nhật(?: lúc)?\s*:?\s*(\d{1,2}:\d{2}(?::\d{2})?\s+\d{1,2}/\d{1,2}/\d{4})', text, re.I)
    if not updated or len(set(updated)) != 1:
        raise ValueError('Vĩnh Diệp Huy: Thời gian cập nhật thiếu hoặc không nhất quán')
    return {'prices': candidates[0], 'updated': updated[0], 'checked': datetime.now(ZoneInfo('Asia/Ho_Chi_Minh')).isoformat(timespec='seconds')}


def parse(html, source):
    key, name, url, labels = source

    if key == 'vinh_diep_huy':
        return parse_vinh_diep_huy(html, source)

    if key == 'phu_loc':
        return parse_new_shop(html, source)

    if key == 'ngoc_thinh':
        return parse_ngoc_thinh(html, source)

    soup = BeautifulSoup(html, 'html.parser')
    expected = {norm(x): x for x in labels}
    candidates = []

    for table in soup.find_all('table'):
        found = {}
        buy = sell = None
        bad = False

        for tr in table.find_all('tr'):
            cells = [
                c.get_text(' ', strip=True)
                for c in tr.find_all(
                    ['td', 'th'], recursive=False
                )
            ]

            ns = [norm(c) for c in cells]

            if 'muavào' in ns and 'bánra' in ns:
                buy = ns.index('muavào')
                sell = ns.index('bánra')
                continue

            if not cells or buy is None:
                continue

            label = norm(cells[0])

            if key == 'ngoc_diep':
                label = label.removeprefix(
                    norm('Hiệu Vàng Ngọc Diệp')
                )

            if label not in expected:
                continue

            try:
                pair = [
                    price(cells[buy]),
                    price(cells[sell])
                ]

                if pair[0] > pair[1]:
                    raise ValueError('Cặp giá bất thường')

                if label in found and found[label] != pair:
                    raise ValueError('Cặp giá bất thường')

                found[label] = pair

            except (ValueError, IndexError):
                bad = True

        if not bad and set(found) == set(expected):
            candidates.append({
                x: found[norm(x)] for x in labels
            })

    if not candidates or any(
        c != candidates[0] for c in candidates
    ):
        raise ValueError(
            'Không tìm được bảng đầy đủ, nhất quán'
        )

    text = soup.get_text(' ', strip=True)

    date = r'\d{1,2}/\d{1,2}/\d{4}'
    time = r'\d{1,2}:\d{2}(?::\d{2})?'

    pattern = (
        rf'(?:cập nhật lúc|ngày cập nhật\s*:|bảng giá ngày)'
        rf'\s*({time}\s+{date}|{date}(?:\s+{time})?)'
    )

    match = re.search(pattern, text, re.I)

    return {
        'prices': candidates[0],
        'updated': (
            match.group(1) if match
            else 'Website không hiển thị thời gian'
        ),
        'checked': datetime.now(
            ZoneInfo('Asia/Ho_Chi_Minh')
        ).isoformat(timespec='seconds')
    }


# GOLDPRICEBOT V1.1
# TU DONG DONG QUANG CAO NGOC THINH

def close_ngoc_thinh_popup(page):

    print('Ngọc Thịnh: Đang kiểm tra quảng cáo...')

    selectors = [
        '[aria-label="Close"]',
        '[aria-label="Đóng"]',
        '[data-dismiss="modal"]',
        '[data-bs-dismiss="modal"]',
        '.modal .close',
        '.modal-close',
        '.popup-close',
        '.close-popup',
        '.popup_close',
        '.fancybox-close',
        '.fancybox-close-small',
        '.mfp-close',
        '#popup-close',
        '#close-popup',
        '[class*="popup"] [class*="close"]',
        '[class*="modal"] [class*="close"]'
    ]

    for frame in page.frames:

        # Tim nut X, x hoac dau nhan
        try:
            items = frame.get_by_text(
                re.compile(r'^\s*[Xx×✕✖]\s*$')
            ).all()

            for item in items:
                if item.is_visible():
                    try:
                        item.click(timeout=1500)
                        page.wait_for_timeout(700)

                        print(
                            'Ngọc Thịnh: Đã nhấn nút X '
                            'đóng quảng cáo'
                        )
                        return True

                    except Exception:
                        continue

        except Exception:
            pass

        # Tim nut dong bang CSS selector
        for selector in selectors:
            try:
                items = frame.locator(selector).all()

                for item in items:
                    if item.is_visible():
                        try:
                            item.click(timeout=1500)
                            page.wait_for_timeout(700)

                            print(
                                'Ngọc Thịnh: Đã nhấn nút '
                                f'đóng quảng cáo: {selector}'
                            )
                            return True

                        except Exception:
                            continue

            except Exception:
                continue

    print('Ngọc Thịnh: Không tìm thấy nút đóng quảng cáo')
    return False


def fetch(source):

    key, name, url, labels = source

    # Ngoc Thinh va Vang Tru su dung trinh duyet
    if key not in ('vang_tru', 'ngoc_thinh', 'phu_loc', 'vinh_diep_huy'):
        try:
            r = requests.get(
                url,
                timeout=25,
                headers={
                    'User-Agent': 'Mozilla/5.0',
                    'Cache-Control': 'no-cache'
                }
            )

            r.raise_for_status()
            return parse(r.content, source)

        except (requests.RequestException, ValueError):
            pass

    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:

        browser = p.chromium.launch(headless=True)

        try:
            page = browser.new_page(
                locale='vi-VN',
                timezone_id='Asia/Ho_Chi_Minh',
                viewport={
                    'width': 1366,
                    'height': 900
                }
            )

            print(f'{name}: Đang mở website...')

            page.goto(
                url,
                wait_until='domcontentloaded',
                timeout=45000
            )

            # Xu ly quang cao Ngoc Thinh
            if key == 'ngoc_thinh':

                page.wait_for_timeout(3000)

                closed = close_ngoc_thinh_popup(page)

                if not closed:
                    page.wait_for_timeout(2000)
                    close_ngoc_thinh_popup(page)

                page.wait_for_timeout(2000)

            # Mo bang gia Vang Tru va Ngoc Diep
            if key in ('vang_tru', 'ngoc_diep', 'phu_loc'):

                for item in page.get_by_text(
                    re.compile(
                        r'^Bảng giá(?: vàng)?$',
                        re.I
                    )
                ).all():

                    if item.is_visible():
                        try:
                            item.click(timeout=3000)
                            break
                        except Exception:
                            continue

            # Doc bang gia, thu lai neu chua tai xong
            last_error = ''

            for attempt in range(12):

                try:
                    result = parse(page.content(), source)

                    print(
                        f'{name}: Đọc thành công '
                        f'{len(result["prices"])} cặp giá'
                    )

                    return result

                except ValueError as e:

                    last_error = str(e)

                    if key == 'ngoc_thinh' and attempt == 3:
                        close_ngoc_thinh_popup(page)

                    page.wait_for_timeout(1500)

            raise ValueError(
                'Không đọc được bảng sau khi mở trình duyệt: '
                + last_error
            )

        finally:
            browser.close()


def fetch_with_retry(source, attempts=3):
    import time
    for attempt in range(1, attempts + 1):
        try:
            result = fetch(source)
            if set(result['prices']) != set(source[3]):
                raise ValueError('Thiếu loại vàng')
            return result
        except Exception as e:
            print(f'{source[1]}: Lần {attempt}/{attempts} thất bại ({type(e).__name__})', flush=True)
            if attempt == attempts:
                raise
            time.sleep(3)


def fmt(n):
    return f'{n:,}'


def message(source, old, new):

    _, name, url, _ = source

    lines = [
        f'🔔 GIÁ VÀNG THAY ĐỔI – {name.upper()}',
        f'Cập nhật: {new["updated"]}',
        'Đơn vị: VNĐ/chỉ',
        ''
    ]

    for label, pair in new['prices'].items():

        for i, side in enumerate(['Mua vào', 'Bán ra']):

            prev = old['prices'][label][i]
            delta = pair[i] - prev

            if delta:

                icon = '🔺' if delta > 0 else '🔻'

                lines.append(
                    f'{icon} {label} – {side}: '
                    f'{fmt(prev)} → {fmt(pair[i])} '
                    f'({delta:+,}đ)'
                )

    lines += [
        '',
        '📋 BẢNG GIÁ MỚI (Mua / Bán)'
    ]

    lines += [
        f'{label}: {fmt(pair[0])} / {fmt(pair[1])}'
        for label, pair in new['prices'].items()
    ]

    return '\n'.join(lines + ['', url])


def send(text):

    token = os.environ['TELEGRAM_BOT_TOKEN']
    chat = os.environ['TELEGRAM_CHAT_ID']

    try:

        r = requests.post(
            f'https://api.telegram.org/bot{token}/sendMessage',
            json={
                'chat_id': chat,
                'text': text,
                'link_preview_options': {
                    'is_disabled': True
                }
            },
            timeout=25
        )

        if not r.ok or not r.json().get('ok'):
            raise RuntimeError(
                'Telegram từ chối thông báo'
            )

    except requests.RequestException:
        raise RuntimeError(
            'Lỗi kết nối Telegram'
        ) from None


def send_photo(data, caption):
    token = os.environ['TELEGRAM_BOT_TOKEN']
    try:
        r = requests.post(f'https://api.telegram.org/bot{token}/sendPhoto', data={'chat_id': os.environ['TELEGRAM_CHAT_ID'], 'caption': caption}, files={'photo': ('bang-gia.png', data, 'image/png')}, timeout=45)
        if not r.ok or not r.json().get('ok'):
            raise RuntimeError('Telegram từ chối ảnh')
    except requests.RequestException:
        raise RuntimeError('Lỗi kết nối Telegram') from None


def save(state):

    tmp = STATE.with_suffix('.tmp')

    tmp.write_text(
        json.dumps(
            state,
            ensure_ascii=False,
            indent=2
        ) + '\n',
        encoding='utf-8'
    )

    tmp.replace(STATE)


def main():

    if '--test-telegram' in sys.argv:

        send(
            '✅ GoldPriceBot: kết nối Telegram thành công.'
        )

        return 0

    if '--test-images' in sys.argv:
        from price_image import render
        errors = 0
        sent = 0
        print('GoldPriceBot V1.4.2: thử nghiệm gửi ảnh', flush=True)
        for source in SOURCES:
            key, name, url, labels = source
            if key not in ('ngoc_thinh', 'vang_tru'):
                continue
            try:
                new = fetch_with_retry(source)
                data, _ = render(key, new, labels)
                send_photo(data, f"TEST – {name}\nNguồn: {url}\nẢnh minh họa từ mẫu; giá lấy từ website.")
                sent += 1
                print(f'{name}: Đã gửi ảnh Telegram', flush=True)
            except Exception as e:
                errors += 1
                print(f'::error::{name}: {type(e).__name__}: {str(e)[:200]}', flush=True)
        print(f'Tổng kết thử ảnh: {sent}/2 ảnh đã gửi; {errors} nguồn lỗi. Không lưu baseline.', flush=True)
        return int(errors > 0)

    dry = '--dry-run' in sys.argv

    state = (
        json.loads(
            STATE.read_text(encoding='utf-8')
        )
        if STATE.exists()
        else {}
    )

    errors = 0
    total = 0
    print("GoldPriceBot V1.4.2: bắt đầu kiểm tra 6 tiệm vàng", flush=True)

    for source in SOURCES:

        key, name, _, _ = source

        try:

            new = fetch(source)
            if set(new["prices"]) != set(source[3]):
                raise ValueError("Thiếu loại vàng")
            total += len(new["prices"])
            print(f"{name}: Xác nhận {len(new['prices'])} cặp giá")
            old = state.get(key)

            if dry:

                print(
                    name,
                    json.dumps(
                        new,
                        ensure_ascii=False
                    )
                )

                continue

            if old and old['prices'] != new['prices']:

                if key in ('ngoc_thinh', 'vang_tru'):
                    from price_image import render
                    data, idx = render(key, new, source[3], old.get('image_index'))
                    send_photo(data, f"{name} – Bảng giá cập nhật\nNguồn: {source[2]}\nẢnh minh họa từ mẫu; giá lấy từ website.")
                    new['image_index'] = idx
                else:
                    send(message(source, old, new))
                print(name, ': đã gửi thay đổi')

            elif not old:

                print(name, ': tạo mốc ban đầu')

            else:

                print(name, ': không đổi')

            if not old or old['prices'] != new['prices']:

                state[key] = new
                save(state)

        except Exception as e:

            errors += 1

            print(
                f'::error::{name}: '
                f'{type(e).__name__}: '
                f'{str(e)[:200]}'
            )

    print(f"Tổng kết: {total}/31 cặp giá; {errors} nguồn lỗi", flush=True)
    return int(errors > 0 or total != 31)


if __name__ == '__main__':
    sys.exit(main())
