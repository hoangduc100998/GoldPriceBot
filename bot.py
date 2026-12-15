import os, re, json, unicodedata, sys
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo
import requests
from bs4 import BeautifulSoup

SOURCES = [
('ngoc_thinh','Ngọc Thịnh','https://ngocthinh-jewelry.vn/pages/bang-gia-vang',['Vàng 9999 (nhẫn tròn)','Vàng 98 (nhẫn tròn)','Vàng 96 (nhẫn tròn)','Vàng trang sức 24K 98','Vàng tây 610','Vàng trắng 10K 417','Bạc trang sức']),
('vang_tru','Hiệu Vàng Trữ','https://hieuvangtru.vn/',['Vàng 9999','Vàng 98%','Vàng Nữ trang 98%']),
('ngoc_diep','Ngọc Diệp','https://hieuvangngocdiep.vn/',['Vàng 9999','Vàng 98','Vàng 96','Nữ Trang 98','Vàng 610']),
('kkvh','Kim Khánh Việt Hùng','https://kimkhanhviethung.vn/tra-cuu-gia-vang.html',['Vàng 999.9','Vàng Nhẫn Khâu 98','Vàng Nhẫn Khâu 97 (Quảng Nam)','Vàng Nhẫn Khâu 96','Nữ trang 980'])]
STATE=Path('last_prices.json')
def norm(s):
    s=unicodedata.normalize('NFC',s).casefold().strip()
    return re.sub(r'\s+','',s)
def price(s):
    s=re.sub(r'\s+','',s).rstrip('đĐ₫')
    if not re.fullmatch(r'(?:\d+|\d{1,3}(?:[.,]\d{3})+)',s): raise ValueError('Giá không hợp lệ')
    n=int(re.sub(r'[.,]','',s))
    if not 0<n<100_000_000: raise ValueError('Giá ngoài phạm vi')
    return n

def parse(html,source):
    key,name,url,labels=source
    soup=BeautifulSoup(html,'html.parser')
    expected={norm(x):x for x in labels}
    candidates=[]
    for table in soup.find_all('table'):
        found={}; buy=sell=None; bad=False
        for tr in table.find_all('tr'):
            cells=[c.get_text(' ',strip=True) for c in tr.find_all(['td','th'],recursive=False)]
            ns=[norm(c) for c in cells]
            if 'muavào' in ns and 'bánra' in ns:
                buy,sell=ns.index('muavào'),ns.index('bánra'); continue
            if not cells or buy is None: continue
            label=norm(cells[0])
            if key=='ngoc_diep': label=label.removeprefix(norm('Hiệu Vàng Ngọc Diệp'))
            if label not in expected: continue
            try:
                pair=[price(cells[buy]),price(cells[sell])]
                if pair[0]>pair[1] or (label in found and found[label]!=pair): raise ValueError('Cặp giá bất thường')
                found[label]=pair
            except (ValueError,IndexError): bad=True
        if not bad and set(found)==set(expected): candidates.append({x:found[norm(x)] for x in labels})
    if not candidates or any(c!=candidates[0] for c in candidates): raise ValueError('Không tìm được bảng đầy đủ, nhất quán')
    text=soup.get_text(' ',strip=True)
    date=r'\d{1,2}/\d{1,2}/\d{4}'; time=r'\d{1,2}:\d{2}(?::\d{2})?'
    pattern=rf'(?:cập nhật lúc|ngày cập nhật\s*:|bảng giá ngày)\s*({time}\s+{date}|{date}(?:\s+{time})?)'
    match=re.search(pattern,text,re.I)
    return {'prices':candidates[0],'updated':match.group(1) if match else 'Website không hiển thị thời gian','checked':datetime.now(ZoneInfo('Asia/Ho_Chi_Minh')).isoformat(timespec='seconds')}

def fetch(source):
    key,name,url,labels=source
    if key!='vang_tru':
        try:
            r=requests.get(url,timeout=25,headers={'User-Agent':'Mozilla/5.0','Cache-Control':'no-cache'}); r.raise_for_status()
            return parse(r.content,source)
        except (requests.RequestException,ValueError): pass
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        browser=p.chromium.launch(headless=True)
        try:
            page=browser.new_page(locale='vi-VN',timezone_id='Asia/Ho_Chi_Minh')
            page.goto(url,wait_until='domcontentloaded',timeout=45000)
            if key in ('vang_tru','ngoc_diep'):
                for item in page.get_by_text(re.compile(r'^Bảng giá(?: vàng)?$',re.I)).all():
                    if item.is_visible():
                        try: item.click(timeout=3000); break
                        except Exception: continue
            for _ in range(12):
                try: return parse(page.content(),source)
                except ValueError: page.wait_for_timeout(1500)
            raise ValueError('Không đọc được bảng sau khi mở trình duyệt')
        finally: browser.close()

def fmt(n): return f'{n:,}'
def message(source,old,new):
    _,name,url,_=source
    lines=[f'🔔 GIÁ VÀNG THAY ĐỔI – {name.upper()}',f'Cập nhật: {new["updated"]}', 'Đơn vị: VNĐ/chỉ','']
    for label,pair in new['prices'].items():
        for i,side in enumerate(['Mua vào','Bán ra']):
            prev=old['prices'][label][i]; delta=pair[i]-prev
            if delta: lines.append(f'{"🔺" if delta>0 else "🔻"} {label} – {side}: {fmt(prev)} → {fmt(pair[i])} ({delta:+,}đ)')
    lines+=['','📋 BẢNG GIÁ MỚI (Mua / Bán)']
    lines += [f'{label}: {fmt(pair[0])} / {fmt(pair[1])}' for label,pair in new['prices'].items()]
    return '\n'.join(lines+['',url])
def send(text):
    token=os.environ['TELEGRAM_BOT_TOKEN']; chat=os.environ['TELEGRAM_CHAT_ID']
    try:
        r=requests.post(f'https://api.telegram.org/bot{token}/sendMessage',json={'chat_id':chat,'text':text,'link_preview_options':{'is_disabled':True}},timeout=25)
        if not r.ok or not r.json().get('ok'): raise RuntimeError('Telegram từ chối thông báo')
    except requests.RequestException: raise RuntimeError('Lỗi kết nối Telegram') from None

def save(state):
    tmp=STATE.with_suffix('.tmp'); tmp.write_text(json.dumps(state,ensure_ascii=False,indent=2)+'\n',encoding='utf-8'); tmp.replace(STATE)
def main():
    if '--test-telegram' in sys.argv: send('✅ GoldPriceBot: kết nối Telegram thành công.'); return 0
    dry='--dry-run' in sys.argv
    state=json.loads(STATE.read_text(encoding='utf-8')) if STATE.exists() else {}
    errors=0
    for source in SOURCES:
        key,name,_,_=source
        try:
            new=fetch(source); old=state.get(key)
            if dry: print(name,json.dumps(new,ensure_ascii=False)); continue
            if old and old['prices']!=new['prices']: send(message(source,old,new)); print(name,': đã gửi thay đổi')
            elif not old: print(name,': tạo mốc ban đầu')
            else: print(name,': không đổi')
            if not old or old['prices']!=new['prices']: state[key]=new; save(state)
        except Exception as e:
            errors+=1; print(f'::error::{name}: {type(e).__name__}: {str(e)[:200]}')
    return int(errors>0)
if __name__=='__main__': sys.exit(main())
