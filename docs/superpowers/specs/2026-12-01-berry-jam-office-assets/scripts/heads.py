from PIL import Image, ImageDraw, ImageFilter, ImageChops
SRC='/root/.claude/uploads/041b05d8-6465-5768-b601-e1d320d13f49/f576b09f-image.png'
im=Image.open(SRC).convert('RGB'); bg=(253,250,245); d=ImageDraw.Draw(im)
for r in [(195,38,335,135),(475,35,625,138),(765,58,900,125),(1005,55,1148,160),(1265,48,1402,150),
          (95,515,240,602),(360,520,500,600),(615,515,760,610),(860,525,990,600),(1100,530,1228,605),(1325,530,1448,610)]:
    d.rectangle(r,fill=bg)
from edits import apply_edits
apply_edits(im)
chars={'nisa':((80,100,390,505),'#ffd5d8'),'metha':((370,95,655,505),'#dcdce6'),'mekhala':((655,120,925,505),'#fff0b8'),'sairung':((925,150,1205,510),'#e6dcff'),'peach':((1180,125,1465,505),'#d6e0ff'),
 'tonkla':((10,585,315,970),'#c9f0e4'),'puifai':((320,595,563,965),'#ffd9ea'),'omsin':((565,590,835,970),'#e2d6ff'),'maprang':((810,572,1055,975),'#d5f0e6'),'kan':((1050,605,1305,965),'#d9defc'),'beem':((1295,615,1535,965),'#f8e6cf')}
M=(255,0,255)
for k,((x0,y0,x1,y1),pc) in chars.items():
    TH=8 if k in ('maprang','puifai') else 24
    c=im.crop((x0,y0,x1,y1)); m=c.copy(); w,h=m.size
    ImageDraw.floodfill(m,(0,0),M,thresh=TH)
    for p in [(w-1,0),(0,h-1),(w-1,h-1),(w//2,0),(w//2,h-1)]:
        if m.getpixel(p)!=M: ImageDraw.floodfill(m,p,M,thresh=TH)
    mask=Image.new('L',(w,h),0); mp=mask.load(); mx=m.load()
    for y in range(h):
        for x in range(w):
            if mx[x,y]!=M: mp[x,y]=255
    import numpy as np
    from collections import deque
    arr=np.array(mask)>0; lab=np.zeros(arr.shape,int); n=0; areas={}
    for y0 in range(h):
        for x0 in range(w):
            if arr[y0,x0] and lab[y0,x0]==0:
                n+=1; q=deque([(y0,x0)]); lab[y0,x0]=n; cnt=0
                while q:
                    y,x=q.popleft(); cnt+=1
                    for dy,dx in ((1,0),(-1,0),(0,1),(0,-1)):
                        yy,xx=y+dy,x+dx
                        if 0<=yy<h and 0<=xx<w and arr[yy,xx] and lab[yy,xx]==0: lab[yy,xx]=n; q.append((yy,xx))
                areas[n]=cnt
    big=max(areas,key=areas.get)
    keep=[i for i,v in areas.items() if i==big or v>=1100]
    a=Image.fromarray((np.isin(lab,keep)*255).astype('uint8'))
    a=a.filter(ImageFilter.MinFilter(3)).filter(ImageFilter.GaussianBlur(1.0))   # trim cream fringe, soften edge
    from edits import paper_fix
    if k=='puifai': a=paper_fix(a,x0,y0)
    out=c.convert('RGBA'); out.putalpha(a); out=out.crop(a.getbbox())
    ow,oh=out.size
    head=out.crop((0,0,ow,int(oh*0.70)))                                       # head + accessories only
    hb=head.getchannel('A').getbbox(); head=head.crop(hb)
    N=320; R=N//2-6; cy=N//2+8
    # head fits ~80% of circle width, bottom edge sits at circle bottom
    tw=int(N*0.92); s=tw/head.size[0]; head=head.resize((tw,int(head.size[1]*s)),Image.LANCZOS)
    if head.size[1]>N*0.9: s=N*0.9/head.size[1]; head=head.resize((int(head.size[0]*s),int(N*0.9)),Image.LANCZOS)
    canvas=Image.new('RGBA',(N,N),(0,0,0,0)); cd=ImageDraw.Draw(canvas)
    cd.ellipse((N//2-R,cy-R,N//2+R,cy+R),fill=pc)
    layer=Image.new('RGBA',(N,N),(0,0,0,0))
    layer.paste(head,((N-head.size[0])//2,cy+R-head.size[1]-2),head)
    clip=Image.new('L',(N,N),0); cl=ImageDraw.Draw(clip)
    cl.ellipse((N//2-R,cy-R,N//2+R,cy+R),fill=255); cl.rectangle((0,0,N,cy),fill=255)   # accessories may pop above the circle
    layer.putalpha(ImageChops.multiply(layer.getchannel('A'),clip))
    canvas=Image.alpha_composite(canvas,layer)
    ring=Image.new('RGBA',(N,N),(0,0,0,0)); ImageDraw.Draw(ring).ellipse((N//2-R,cy-R,N//2+R,cy+R),outline=(255,255,255,255),width=5)
    canvas=Image.alpha_composite(canvas,ring)
    canvas=canvas.resize((160,160),Image.LANCZOS); canvas.save(f'heads/{k}.png',optimize=True)
s=Image.new('RGB',(11*170,170),(250,244,246)); x=5
import glob
for k in chars:
    i=Image.open(f'heads/{k}.png'); s.paste(i,(x,5),i); x+=170
s.save('heads_sheet.png')
