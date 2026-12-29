"""Render six MuJoCo traces side by side. No simulation or audio is generated here.

Run with Python 3.10+ and numpy, Pillow, imageio-ffmpeg.
    python replay.py --results ../results
The XML supplies initial positions and projected tooth profiles. Every dynamic
sample is taken directly from a 5 ms CSV row. The only additional state is
the XML pose at t=0. Speed is 1/5 real time, with a hold after each trial.
"""
from __future__ import annotations
import argparse
from functools import lru_cache
from pathlib import Path
import math
import xml.etree.ElementTree as ET

import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent
W, H, S = 1536, 944, 2
FPS = 40
CASES = ('drop', 'missing', 'blocked')
NAMES = ('Aligned idler', 'No idler', 'Idler offset by 4.5°')
TEETH = (20, 40, 60)
INK = '#152c3c'
GREY = '#47606c'
RULE = '#c5cfd1'
FAINT = '#d8dfdf'
BG = '#f7f8f6'
BLUE, AMBER, GREEN = COLORS = ('#246fb9', '#d78b1d', '#087e70')
LIGHT = ('#5998d9', '#edaf50', '#40a795')
DARK = ('#174f89', '#9e5911', '#066356')
PITCH = 3.54
DRIVE = 36  # 180 ms at the saved sample rate
END = 196   # 980 ms
COLS = (30, 522, 1014)
PW = 492

@lru_cache(None)
def font(px, style):
    candidates = {
        'b': ('segoeuib.ttf', 'DejaVuSans-Bold.ttf', 'Arial Bold.ttf'),
        'r': ('segoeui.ttf', 'DejaVuSans.ttf', 'Arial.ttf'),
        'm': ('consolab.ttf', 'DejaVuSansMono-Bold.ttf', 'Courier New Bold.ttf')
    }
    for file in candidates[style]:
        try:
            return ImageFont.truetype(file, round(px*S))
        except OSError:
            pass
    raise RuntimeError('Install Segoe UI + Consolas, DejaVu Sans + Mono or Arial + Courier New.')

def label(d, x, y, text, px=21, color=INK, style='r', anchor='lm'):
    d.text((round(S*x), round(S*y)), text, font=font(px,style), fill=color, anchor=anchor)

def rect(d, x, y, w, h, fill):
    d.rectangle(tuple(round(S*z) for z in (x,y,x+w,y+h)), fill=fill)

def line(d, a,b,c,e,color=RULE,width=1):
    d.line(tuple(round(S*z) for z in (a,b,c,e)), fill=color, width=round(width*S))

def box(x,y,r):
    return tuple(round(S*z) for z in (x-r,y-r,x+r,y+r))

def disk(d,x,y,r,fill,edge=None,width=1):
    d.ellipse(box(x,y,r), fill=fill,outline=edge,width=round(S*width))

def hull(vertices):
    # Orthographic projection commutes with taking a convex hull.
    pts = sorted(set(map(tuple,vertices[:,:2])))
    def chain(order):
        out = []
        for p in order:
            while len(out)>=2:
                a,b = out[-2:]
                if (b[0]-a[0])*(p[1]-a[1]) > (b[1]-a[1])*(p[0]-a[0]):
                    break
                out.pop()
            out.append(p)
        return out[:-1]
    return np.array(chain(pts)+chain(pts[::-1]))

def load(base, case, sign):
    stem = base / f'{case}_{sign:+d}_100us'
    root = ET.parse(stem.with_suffix('.xml')).getroot()
    csv = np.genfromtxt(stem.with_suffix('.csv'), delimiter=',', names=True)
    assert np.allclose(csv['time_s'], .005*np.arange(1,END+1), atol=1e-9, rtol=0)
    assert math.isclose(float(root.find('option').get('timestep')),1e-4)
    t = np.zeros(END+1, dtype=csv.dtype)
    t[1:] = csv
    teeth, centers = [], []
    for i, n in enumerate(TEETH):
        body = root.find(f"worldbody/body[@name='g{i}']")
        if body is None:
            assert case=='missing' and i==1
            centers.append(30)
            teeth.append(None)
            continue
        x,_,z = np.fromstring(body.get('pos'), sep=' ')*1000
        centers.append(x)
        if i==1:
            t['height_mm'][0] = z
        mesh = root.find(f"asset/mesh[@name='tooth{i}']")
        vec = np.fromstring(mesh.get('vertex'), sep=' ').reshape((-1,3))
        shape = hull(vec)
        angles = np.array([float(g.get('euler').split()[2]) for g in body.findall("geom[@type='mesh']")])
        assert len(angles)==n
        teeth.append((shape[:,0]+1j*shape[:,1])[None,:]*np.exp(1j*angles[:,None]))
    assert np.allclose(centers, (0,30,80), atol=.001)
    return t, teeth, centers

def positions(x, centers):
    return [x+PW/2+(mm-50)*PITCH for mm in centers]

def gear(d, x, y, i, projected, angle):
    r = TEETH[i]*PITCH/2
    color = COLORS[i]
    if projected is None:
        for deg in range(0,360,10):
            d.arc(box(x,y,r), deg, deg+5, RULE, width=2*S)
        for off in (-1,1):
            line(d,x-7,y-off*7,x+7,y+off*7,RULE,2)
        return
    pixels = projected*(PITCH*S*complex(math.cos(angle), math.sin(angle)))
    points = np.stack((S*x+pixels.real,S*y-pixels.imag),axis=-1).round().astype(int)
    for tooth in points.tolist():
        d.polygon([tuple(p) for p in tooth], fill=color)
    disk(d,x,y,r-.8*PITCH,color)
    disk(d,x,y,r*.79,None,LIGHT[i],1.25)
    disk(d,x,y,r*.74,None,DARK[i],1)
    ux,uy = math.cos(angle),-math.sin(angle)
    tip = .68*r
    line(d,x,y,x+tip*ux,y+tip*uy,'#ffffff',5)
    disk(d,x+tip*ux,y+tip*uy,3.6,'white')
    disk(d,x,y,10.5,DARK[i],'#ffffff',2)
    disk(d,x,y,3,'#ffffff')

def elevation(d, xs, z):
    # Schematic blocks depict pitch diameters and 10 mm face widths.
    base = 580
    for h in (0,10):
        y = base-h*PITCH
        for x in np.arange(xs[0]-49,xs[2]+114,8):
            line(d,x,y,x+4,y,RULE,1)
    for i,(x,n) in enumerate(zip(xs,TEETH)):
        lift = z if i==1 else 0
        if lift is None:
            continue
        y = base-lift*PITCH
        w = PITCH*(n-.7)
        h = 10*PITCH
        top = base-(26 if i==1 else 13)*PITCH
        bot = base+8
        rect(d,x-5,top,10,bot-top,'#acbac0')
        rect(d,x-3,top,2,bot-top,'#dde3e3')
        rect(d,x-w/2,y-h,w,h,COLORS[i])
        rect(d,x-w/2,y-h,w,3,LIGHT[i])
        rect(d,x-w/2,y-3,w,3,DARK[i])
        for j in range(-n//2+2,n//2-1,3):
            k = x+j*PITCH
            line(d,k,y-h+4,k,y-4,LIGHT[i],1)
    if z is not None and z>1:
        y = base-z*PITCH
        x = xs[1]
        line(d,x-7,y+1,x+7,y+1,DARK[1],2)
        line(d,x,y+1,x,base,DARK[1],2)
        line(d,x-7,base,x+7,base,DARK[1],2)

def direction(d,x,y,sign):
    d.arc(box(x,y,14), (270 if sign>0 else -35), (575 if sign>0 else 270),
          BLUE, width=3*S)
    d.polygon([(S*(x+sign*a),S*(y+b)) for a,b in [(-7,-14),(3,-20),(3,-8)]],fill=BLUE)

def background():
    im = Image.new('RGB',(W*S,H*S), BG)
    d = ImageDraw.Draw(im)
    label(d,50,55,'How the idler changes torque transfer',43,INK,'b')
    for x,txt,color in zip((51,306,610),('Motor · 20 teeth','Guided idler · 40 teeth','Load · 60 teeth'),COLORS):
        disk(d,x+8,116,8,color)
        label(d,x+26,115,txt,23,GREY)
    line(d,50,155,W-50,155,INK,2)
    for i,x in enumerate(COLS):
        if i>0:
            line(d,x,182,x,764,RULE)
        label(d,x+23,203,chr(ord('A')+i),23,GREY,'m')
        label(d,x+62,200,NAMES[i],30,INK,'b')
        for u in range(20,476,18):
            for v in range(252,475,18):
                disk(d,x+u,v,1.1,FAINT)
        line(d,x+20,471,x+PW-20,471,FAINT)
        line(d,x+20,656,x+PW-20,656,RULE)
        label(d,x+24,687,'Output angle',22,GREY)
        label(d,x+PW-24,687,'Load work',22,GREY,'r','rm')
    line(d,50,788,W-50,788,INK,2)
    label(d,50,909,'MuJoCo  ·  100 µs steps  ·  Fixed shaft centers  ·  Idler slides axially  ·  Schematic side view  ·  Rounded values',20,GREY)
    line(d,1340,910,1340+PITCH*20,910,INK,2)
    for x in (1340,1340+PITCH*20):
        line(d,x,905,x,915,INK,2)
    label(d,1486,909,'20 mm',19,GREY,'r','rm')
    return im

def render(bg, runs, sign, k, still=False):
    im = bg.copy()
    d = ImageDraw.Draw(im)
    trial = 1 if sign==1 else 2
    header = ('Counterclockwise' if sign>0 else 'Clockwise')+' input'
    label(d,1486,54,header,29,BLUE,'b','rm')
    direction(d,round(1452-d.textlength(header,font=font(29,'b'))/S),56,sign)
    label(d,1486,115,('End of drive' if still else f'Independent run {trial} of 2    /    5× slow motion'),22,GREY,'r','rm')
    for i,x in enumerate(COLS):
        log,teeth,centers = runs[sign][i]
        row = log[k]
        z = None if i==1 else row['height_mm']
        xs = positions(x,centers)
        for j in (0,2,1):
            gear(d,xs[j],350,j,teeth[j],row[('input_rad','mid_rad','output_rad')[j]])
        elevation(d,xs,z)
        if z is None:
            status = 'Idler absent'
        elif k<DRIVE and z>.05 and not (i==2 and abs(z-10)<.005):
            status = f'Height above seat   {z:.1f} mm'
        elif z<.05:
            status = 'Seated   ·   0.0 mm'
        else:
            status = f'Blocked   ·   {z:.1f} mm above seat'
        label(d,x+PW/2,619,status,23,(GREEN if z is not None and z<.05 else DARK[1] if i==2 else GREY),'b','mm')
        a = math.degrees(row['output_rad']-log['output_rad'][min(k,DRIVE)])
        angle = f'{a:+.1f}°' if abs(a)>=.05 else '0.0°'
        work = row['load_J']*1000
        label(d,x+24,735,angle,38,INK,'m')
        label(d,x+PW-24,735,f'{work:.3f} mJ',38,GREEN if work>.0005 else INK,'m','rm')
    x0,x1 = 51,W-51
    now = x0+(x1-x0)*k/END
    start = x0+(x1-x0)*DRIVE/END
    rect(d,x0,823,x1-x0,6,FAINT)
    rect(d,x0,823,min(now,start)-x0,6,AMBER)
    if k>DRIVE:
        rect(d,start,823,now-start,6,BLUE)
    line(d,start,817,start,835,INK,2)
    disk(d,now,826,7,INK)
    label(d,x0,858,'Release',20,GREY,'b')
    label(d,start,858,'Drive starts at 180 ms',20,GREY,'b')
    label(d,x1,858,f'{5*k:03d} ms  /  980 ms',23,INK,'m','rm')
    return im.resize((W,H), Image.Resampling.LANCZOS)

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--results',type=Path,default=ROOT.parent/'results')
    p.add_argument('--out',type=Path,default=ROOT)
    p.add_argument('--still',action='store_true',help='Only write comparison.png')
    args = p.parse_args()
    args.out.mkdir(parents=True,exist_ok=True)
    runs = {s:[load(args.results,c,s) for c in CASES] for s in (1,-1)}
    bg = background()
    render(bg,runs,1,END,True).save(args.out/'comparison.png')
    if args.still:
        return
    import imageio_ffmpeg as ffmpeg
    writer = ffmpeg.write_frames(str(args.out/'replay.mp4'),(W,H),fps=FPS,
                                 codec='libx264',pix_fmt_out='yuv420p',quality=None,
                                 output_params=['-crf','16','-threads','4','-movflags','+faststart'])
    writer.send(None)
    try:
        for sign in (1,-1):
            for k in range(END+1):
                frame = render(bg,runs,sign,k).tobytes()
                writer.send(frame)
            for _ in range(FPS):
                writer.send(frame)
    finally:
        writer.close()

if __name__=='__main__':
    main()

