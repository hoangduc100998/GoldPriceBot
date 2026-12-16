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
    def clean(a,box,kind):
        x,y,X,Y=box; crop=a[y:Y,x:X]; r,g,b=crop.astype(float).transpose(2,0,1)
        if kind=='red': sel=(r>g*1.22)&(r>b*1.18)
        elif kind=='green': sel=(g>r*1.22)&(g>b*1.15)
        elif kind=='white': sel=(r>145)&(b>135)&(r>g*.75)
        elif kind=='clock': sel=(r<145)&(g<165)
        else: sel=((r<85)&(g<85)&(b<85))|((r>175)&(g>145)&(b<100))|((r>190)&(g>190)&(b>190))
        mask=cv2.dilate(sel.astype('uint8')*255,np.ones((5,5),np.uint8))
        a[y:Y,x:X]=cv2.inpaint(crop.copy(),mask,5,cv2.INPAINT_TELEA)
    def put(im,box,value,color,size,serif=False,stroke=0,condense=False):
        x,y,X,Y=box; f=font(size,serif); bb=f.getbbox(value,stroke_width=stroke); layer=Image.new('RGBA',(bb[2]-bb[0]+4,bb[3]-bb[1]+4)); d=ImageDraw.Draw(layer);d.text((2-bb[0],2-bb[1]),value,font=f,fill=color,stroke_width=stroke,stroke_fill='black')
        scale=min((X-x)/layer.width,(Y-y)/layer.height,1); ww=int(layer.width*scale); hh=int(layer.height*scale)
        if condense: ww=min(X-x,int(layer.width*.78)); hh=min(Y-y,layer.height)
        layer=layer.resize((max(1,ww),max(1,hh)),Image.Resampling.LANCZOS); im.paste(layer,(int((x+X-ww)/2),int((y+Y-hh)/2)),layer)
    if key=='vang_tru':
        a=np.array(Image.open(ROOT/'tru.webp').convert('RGB')); h,w=a.shape[:2]; assert (w,h)==(1536,1024)
        # Preserve the fixed words and the original decorative background.
        for box in [(414,190,554,307),(1090,190,1340,307)]: clean(a,box,'title')
        period='SÁNG' if now.hour<12 else ('TRƯA' if now.hour==12 else ('CHIỀU' if now.hour<18 else 'TỐI'))
        if period!='CHIỀU': clean(a,(560,175,1087,307),'title')
        for y,Y in [(510,612),(640,749),(777,885)]:
            clean(a,(720,y,1108,Y),'green');clean(a,(1135,y,1505,Y),'red')
        im=Image.fromarray(a)
        put(im,(420,192,553,306),f'{now.hour%12 or 12}h','#fff500',112,stroke=8,condense=True)
        put(im,(1094,192,1338,306),now.strftime('%d/%m'),'#fff500',112,stroke=8,condense=True)
        if period!='CHIỀU': put(im,(560,177,1087,307),period+' NGÀY','white',112,stroke=8,condense=True)
        for (y,Y),(buy,sell) in zip([(510,612),(640,749),(777,885)],pairs):
            put(im,(724,y,1105,Y),f'{sell:,}','#079b0c',88,condense=True);put(im,(1137,y,1504,Y),f'{buy:,}','#ed0000',88,condense=True)
        idx=None
    else:
        idx=random.choice([i for i in QUADS if i!=previous]); im=Image.open(ROOT/f'NT{idx}.webp').convert('RGB'); w,h=im.size
        tw,th,pts=QUADS[idx]; src=np.float32([(x*w/tw,y*h/th) for x,y in pts]); dst=np.float32([(0,0),(1200,0),(1200,480),(0,480)])
        m=cv2.getPerspectiveTransform(src,dst); arr=np.array(im); flat=cv2.warpPerspective(arr,m,(1200,540)); mask=np.zeros((540,1200),np.uint8); edits=[]
        def replace(box,value,color,size,kind,serif=False):
            clean(flat,box,kind); x,y,X,Y=box; mask[y:Y,x:X]=255; edits.append((box,value,color,size,serif))
        replace((85,4,275,43),now.strftime('%I:%M %p').lstrip('0'),'white',32,'white')
        replace((450,4,700,43),now.strftime('%d/%m/%Y'),'white',32,'white')
        for i,(buy,sell) in enumerate(pairs):
            y=round(([47,47,43,47,46,44][idx-1]+i*[20.2,20.3,20.1,20.3,20.1,20.1][idx-1])*1200/450)-23
            for x,X,v,c,k in [(430,730,buy,'#a82c13','red'),(840,1140,sell,'#08752b','green')]: replace((x,y,X,y+46),f'{v:,}',c,43,k,True)
        # Taskbar clock below the price grid; retain surrounding icons.
        replace((1090,485,1190,503),now.strftime('%I:%M %p').lstrip('0'),'#40516b',13,'clock')
        replace((1090,503,1190,521),now.strftime('%d/%m/%Y'),'#40516b',13,'clock')
        patch=Image.fromarray(flat)
        for box,value,color,size,serif in edits: put(patch,box,value,color,size,serif)
        inv=np.linalg.inv(m); warped=cv2.warpPerspective(np.array(patch),inv,(w,h)); alpha=cv2.warpPerspective(mask,inv,(w,h)); im=Image.composite(Image.fromarray(warped),im,Image.fromarray(alpha))
    buf=BytesIO();im.save(buf,format='PNG');return buf.getvalue(),idx
