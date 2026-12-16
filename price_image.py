from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo
import random
import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from io import BytesIO
ROOT=Path(__file__).parent/'templates'
# Coordinates on reference thumbnails, ordered TL, TR, BR, BL.
QUADS={1:(300,242,[(56,59),(246,57),(246,133),(56,134)]),2:(299,280,[(43,61),(247,59),(247,140),(43,141)]),3:(300,276,[(43,65),(260,63),(260,150),(43,152)]),4:(300,239,[(40,58),(258,57),(258,143),(40,144)]),5:(300,272,[(43,59),(257,58),(257,144),(43,145)]),6:(279,280,[(28,67),(252,71),(250,159),(27,156)])}
def font(size,serif=False):
    names=['LiberationSerif-Bold.ttf'] if serif else ['LiberationSans-Bold.ttf']
    for name in names:
        for folder in ('/usr/share/fonts/truetype/liberation','/usr/share/fonts/truetype/liberation2'):
            p=Path(folder)/name
            if p.exists(): return ImageFont.truetype(str(p),size)
    raise RuntimeError('Thiếu font Liberation')
def text(draw,box,value,color,size,serif=False,stroke=0):
    x,y,X,Y=box
    while size>8:
        f=font(size,serif); b=draw.textbbox((0,0),value,font=f,stroke_width=stroke)
        if b[2]-b[0]<=X-x-4 and b[3]-b[1]<=Y-y-2: break
        size-=1
    draw.text(((x+X)/2,(y+Y)/2),value,font=f,fill=color,anchor='mm',stroke_width=stroke,stroke_fill='black')
def render(key,new,labels,previous=None,now=None):
    now=now or datetime.now(ZoneInfo('Asia/Ho_Chi_Minh'))
    pairs=[new['prices'][l] for l in labels]
    if key=='vang_tru':
        im=Image.open(ROOT/'tru.webp').convert('RGB'); d=ImageDraw.Draw(im)
        period='SÁNG' if now.hour<12 else ('CHIỀU' if now.hour<18 else 'TỐI')
        # Repaint only the timestamp band and price interiors.
        d.rectangle((208,188,1336,300),fill='#e52608')
        text(d,(210,190,1334,298),f'LÚC {now.hour%12 or 12}H {period} NGÀY {now:%d/%m}','#fff600',100,stroke=5)
        for (y,Y), (buy,sell) in zip([(499,610),(628,746),(766,887)],pairs):
            for (x,X),v,c in [((704,1109),sell,'#079b0c'),((1125,1507),buy,'#e00000')]:
                d.rectangle((x,y,X,Y),fill='#fafafa');text(d,(x,y,X,Y),f'{v:,}',c,85)
        idx=None
    else:
        idx=random.choice([i for i in QUADS if i!=previous]); im=Image.open(ROOT/f'NT{idx}.webp').convert('RGB')
        tw,th,pts=QUADS[idx]; w,h=im.size
        src=np.float32([(x*w/tw,y*h/th) for x,y in pts]); dst=np.float32([(0,0),(1200,0),(1200,480),(0,480)])
        m=cv2.getPerspectiveTransform(src,dst); arr=np.array(im); flat=cv2.warpPerspective(arr,m,(1200,480)); patch=Image.fromarray(flat); d=ImageDraw.Draw(patch); mask=Image.new('L',patch.size); md=ImageDraw.Draw(mask)
        def replace(box,value,color,size,serif=False):
            x,y,X,Y=box; bg=tuple(int(v) for v in np.median(flat[y:Y,x:X].reshape(-1,3),axis=0)); d.rectangle(box,fill=bg);md.rectangle(box,fill=255);text(d,box,value,color,size,serif)
        replace((75,2,310,38),now.strftime('%I:%M %p').lstrip('0'),'white',34)
        replace((455,2,735,38),now.strftime('%d/%m/%Y'),'white',34)
        for i,(buy,sell) in enumerate(pairs):
            y=2*([63,64,58,62,63,60][idx-1]+i*[27,27,27,27,27,27][idx-1])-23
            for x,X,v,c in [(430,730,buy,'#a82c13'),(840,1140,sell,'#08752b')]: replace((x,y,X,y+46),f'{v:,}',c,43,True)
        inv=np.linalg.inv(m); warped=cv2.warpPerspective(np.array(patch),inv,(w,h)); alpha=cv2.warpPerspective(np.array(mask),inv,(w,h)); im=Image.composite(Image.fromarray(warped),im,Image.fromarray(alpha))
    buf=BytesIO();im.save(buf,format='PNG');return buf.getvalue(),idx
