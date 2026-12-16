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

