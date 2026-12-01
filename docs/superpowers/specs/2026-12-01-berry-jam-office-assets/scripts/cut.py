from PIL import Image, ImageDraw
import sys
OUT='/tmp/claude-0/-home-user-jellyjanney/041b05d8-6465-5768-b601-e1d320d13f49/scratchpad/sprites/'
im=Image.open('/root/.claude/uploads/041b05d8-6465-5768-b601-e1d320d13f49/f576b09f-image.png').convert('RGB')
bg=(253,250,245)
d=ImageDraw.Draw(im)
for r in [(195,38,335,135),(475,35,625,138),(765,58,900,125),(1005,55,1148,160),(1265,48,1402,150),
          (95,515,240,602),(360,520,500,600),(615,515,760,610),(860,525,990,600),(1100,530,1228,605),(1325,530,1448,610)]:
    d.rectangle(r,fill=bg)
from edits import apply_edits
apply_edits(im)
chars={'nisa':(80,100,390,505),'metha':(370,95,655,505),'mekhala':(655,120,925,505),'sairung':(925,150,1205,510),'peach':(1180,125,1465,505),
 'tonkla':(10,585,315,970),'puifai':(320,595,563,965),'omsin':(565,590,835,970),'maprang':(810,572,1055,975),'kan':(1050,605,1305,965),'beem':(1295,615,1535,965)}
for k,(x0,y0,x1,y1) in chars.items():
    TH=8 if k in ('maprang','puifai') else 24
    c=im.crop((x0,y0,x1,y1))
    m=c.copy()
    M=(255,0,255)
    ImageDraw.floodfill(m,(0,0),M,thresh=TH)
    w,h=m.size
    for p in [(w-1,0),(0,h-1),(w-1,h-1),(w//2,0),(w//2,h-1)]:
        if m.getpixel(p)!=M: ImageDraw.floodfill(m,p,M,thresh=TH)
    mask=Image.new('L',(w,h),0)
    mp=mask.load(); mpx=m.load()
    for y in range(h):
        for x in range(w):
            if mpx[x,y]!=M: mp[x,y]=255
    ImageDraw.floodfill(mask,(w//2,int(h*0.6)),128)
    mp=mask.load()
    a=Image.new('L',(w,h),0); ap=a.load()
    for y in range(h):
        for x in range(w):
            if mp[x,y]==128: ap[x,y]=255
    from edits import paper_fix
    if k=='puifai': a=paper_fix(a,x0,y0)
    out=c.convert('RGBA'); out.putalpha(a)
    bb=a.getbbox(); out=out.crop(bb)
    s=240/out.size[1]
    out=out.resize((max(1,int(out.size[0]*s)),240),Image.LANCZOS)
    out.save(OUT+k+'.png',optimize=True)
    print(k,out.size)
