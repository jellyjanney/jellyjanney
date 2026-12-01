# Apply BLOP Character Bible head signatures to the three characters whose sheet art differs:
# Nisa -> coffee bean, Maprang -> soap bubbles, Kant -> mini heart.
from PIL import Image, ImageDraw
import math
K=4
def rot(pts,cx,cy,deg):
    a=math.radians(deg);c,s=math.cos(a),math.sin(a)
    return [(cx+(x-cx)*c-(y-cy)*s, cy+(x-cx)*s+(y-cy)*c) for x,y in pts]
def patch(im,box,fn):
    x0,y0,x1,y1=box; w,h=x1-x0,y1-y0
    p=Image.new('RGBA',(w*K,h*K),(0,0,0,0)); d=ImageDraw.Draw(p)
    fn(d,lambda x,y:((x-x0)*K,(y-y0)*K))
    p=p.resize((w,h),Image.LANCZOS)
    base=im.crop(box).convert('RGBA'); base.alpha_composite(p); im.paste(base.convert('RGB'),(x0,y0))
def bean(d,T):
    cx,cy=T(172,134)
    pts=[(cx+26*K*math.cos(t),cy+34*K*math.sin(t)) for t in [i*math.pi/60 for i in range(120)]]
    d.polygon(rot(pts,cx,cy,28),fill=(112,68,48,255))
    hl=[(cx-6*K+17*K*math.cos(t),cy-9*K+24*K*math.sin(t)) for t in [i*math.pi/60 for i in range(120)]]
    d.polygon(rot(hl,cx,cy,28),fill=(138,88,62,255))
    line=[(cx+ (4*K*math.sin(u*math.pi*1.6))*1.0, cy+(-30*K+60*K*u)) for u in [i/40 for i in range(41)]]
    d.line(rot(line,cx,cy,28),fill=(244,222,196,255),width=int(4.5*K),joint='curve')
def bubbles(d,T):
    for (x,y,r) in [(874,628,26),(906,600,15),(846,604,11)]:
        cx,cy=T(x,y);R=r*K
        d.ellipse((cx-R,cy-R,cx+R,cy+R),fill=(196,232,238,255),outline=(118,190,206,255),width=int(2.6*K))
        d.ellipse((cx-R*.55,cy-R*.62,cx-R*.12,cy-R*.3),fill=(255,255,255,235))
def heart(d,T):
    cx,cy=T(1117,632); s=1.9*K
    pts=[(cx+s*16*math.sin(t)**3, cy-s*(13*math.cos(t)-5*math.cos(2*t)-2*math.cos(3*t)-math.cos(4*t))) for t in [i*math.pi/90 for i in range(181)]]
    d.polygon(pts,fill=(244,138,176,255),outline=(222,106,150,255))
    d.ellipse((cx-s*10,cy-s*9,cx-s*4,cy-s*4),fill=(255,214,230,255))
def apply_edits(im):
    d=ImageDraw.Draw(im); bg=(253,250,245)
    d.pieslice((172-33,134-33,172+33,134+33),0,360,fill=bg)                      # remove red ball (keeps stick below)
    d.rectangle((120,100,230,157),fill=bg) if False else None
    d.ellipse((875-33,637-33,875+33,637+33),fill=bg); d.rectangle((830,600,925,655),fill=bg)
    d.ellipse((1117-30,637-30,1117+30,637+30),fill=bg); d.rectangle((1136,615,1212,659),fill=bg); d.rectangle((1215,620,1265,668),fill=bg)
    # put back stick stubs that the paint may have clipped: re-run is unnecessary, signatures overlap them
    patch(im,(120,95,230,175),bean)
    patch(im,(830,585,935,672),bubbles)
    patch(im,(1075,590,1165,665),heart)

def paper_fix(a,x0,y0):
    """Force the white paper held by Puifai to stay opaque (its margin is almost the background colour)."""
    from PIL import ImageDraw, ImageChops
    m=Image.new('L',a.size,0)
    ImageDraw.Draw(m).polygon([(x-x0,y-y0) for x,y in [(481,772),(565,783),(550,896),(482,892),(472,843)]],fill=255)
    return ImageChops.lighter(a,m)
