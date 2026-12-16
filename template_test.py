from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo
from PIL import Image, ImageDraw, ImageFont
from io import BytesIO
import sys
ROOT=Path(__file__).resolve().parent
LABELS=['Vàng 9999 (nhẫn tròn)','Vàng 98 (nhẫn tròn)','Vàng 96 (nhẫn tròn)','Vàng trang sức 24K 98','Vàng tây 610','Vàng trắng 10K 417','Bạc trang sức']
def render(prices, now):
    if set(prices)!=set(LABELS): raise ValueError('Thiếu hoặc thừa loại vàng')
    im=Image.open(ROOT/'templates/NT4_clean.png').convert('RGB'); s=im.width/1000; d=ImageDraw.Draw(im)
    def put(x,y,value,size,color,face):
        f=ImageFont.truetype('Liberation'+face+'.ttf',round(size*s)); d.text((round(x*s),round(y*s)),value,font=f,fill=color,anchor='mm')
    clock=now.strftime('%I:%M %p').lstrip('0'); date=now.strftime('%d/%m/%Y')
    put(242,208,clock,18,'#e8f3ee','Sans-Bold'); put(476,205,date,18,'#e8f3ee','Sans-Bold')
    for i,key in enumerate(LABELS):
        buy,sell=prices[key]
        if not all(type(v) is int and 0<v<100000000 for v in (buy,sell)) or buy>sell: raise ValueError(key)
        put(481,267+32.5*i,f'{buy:,}',25,'#ad3218','Serif-Bold'); put(732,263+32.5*i,f'{sell:,}',25,'#397f24','Serif-Bold')
    put(836,489,clock,7,'#53647f','Sans-Regular'); put(836,498,date,7,'#53647f','Sans-Regular')
    out=BytesIO(); im.save(out,format='PNG'); return out.getvalue()
if __name__=='__main__':
    now=datetime.now(ZoneInfo('Asia/Ho_Chi_Minh'))
    if '--sample' in sys.argv:
        prices=dict(zip(LABELS,[(11780000,11900000),(11530000,11670000),(11280000,11440000),(11530000,11770000),(7230000,7580000),(5080000,5420000),(100000,200000)])); (ROOT/'preview.png').write_bytes(render(prices,now))
    else:
        from bot import SOURCES,fetch,send_photo
        source=next(s for s in SOURCES if s[0]=='ngoc_thinh'); data=fetch(source); now=datetime.now(ZoneInfo('Asia/Ho_Chi_Minh')); send_photo(render(data['prices'],now),'TEST V2 – Ngọc Thịnh | Ảnh minh họa cập nhật từ website. Giờ tạo ảnh: '+now.strftime('%H:%M %d/%m/%Y')+'\nhttps://ngocthinh-jewelry.vn/pages/bang-gia-vang')
