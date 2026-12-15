"""UNSEEN SACH science animation engine: 25 parameterized procedural scene types (skia) + FFmpeg/ASS output."""
import math, random, subprocess, os
from pathlib import Path
try: import skia  # render-only dependency (GitHub Actions); dashboard host imports names only
except ImportError: skia = None

W, H, CX, CY = 1080, 1920, 540, 860
KINDS = ['anatomy','brain','heart','digestive','lungs','skeleton','muscle','skin','teeth','microbe','cell','medical','organs',
         'micro','chemistry','physics','mechanics','engineering','space','earth','ocean','animal','psychology','everyday','process']
INFO = {'anatomy':'full human body hologram with organs','brain':'brain with firing neurons','heart':'beating heart and blood flow',
 'digestive':'stomach and intestines digesting food','lungs':'breathing lungs, oxygen in','skeleton':'bones, spine, ribcage x-ray',
 'muscle':'muscle contraction and fibers','skin':'skin cross-section layers','teeth':'tooth layers, enamel, nerve, bacteria',
 'microbe':'viruses and bacteria','cell':'cell interior and rotating DNA helix','medical':'ECG monitor, pills, medical scan',
 'organs':'kidneys filtering blood, liver','micro':'microscope view of tiny life','chemistry':'3D molecules reacting',
 'physics':'waves, light, forces','mechanics':'gears and pistons','engineering':'blueprint cross-section structure',
 'space':'planets, stars, orbit','earth':'earth layers cutaway, magma','ocean':'underwater, light rays, fish',
 'animal':'insect/animal close-up','psychology':'mind, thoughts, emotions','everyday':'electricity, bulb, household mechanism',
 'process':'step-by-step scientific process flow'}
CAMERAS = ['pushIn','pullOut','panLeft','panRight','rise','drift','orbit']
PAL = {'anatomy':('#03101f','#06263f','#4fd8ff'),'brain':('#12051f','#2a0b3d','#ff7ad9'),'heart':('#1a0306','#3b0a12','#ff3b4e'),
 'digestive':('#170c03','#3a1d08','#ffb347'),'lungs':('#04121a','#0c2f3d','#7fe7ff'),'skeleton':('#05080f','#141c2e','#e8f1ff'),
 'muscle':('#160404','#3a0d0d','#ff6b5b'),'skin':('#160b07','#3a2216','#ffc4a3'),'teeth':('#06101a','#14283a','#f4fbff'),
 'microbe':('#02140c','#06301f','#5dff9e'),'cell':('#020c1a','#07244a','#57c7ff'),'medical':('#020d10','#062a30','#36ffcb'),
 'organs':('#14040a','#33101e','#ff8fa8'),'micro':('#04150f','#0b3326','#b4ff6e'),'chemistry':('#07051a','#1b1450','#9d8cff'),
 'physics':('#030916','#0b1f45','#5aa9ff'),'mechanics':('#0d0d10','#25262d','#ffb02e'),'engineering':('#03122b','#0a2a5c','#8fd1ff'),
 'space':('#000004','#060b24','#ffd27a'),'earth':('#0d0503','#2a0f05','#ff7a2e'),'ocean':('#001a2e','#00405f','#7ff0ff'),
 'animal':('#0a1405','#203a10','#ffd23f'),'psychology':('#0c0418','#26104a','#c08bff'),'everyday':('#0b0a05','#26220f','#ffe066'),
 'process':('#04101a','#0e2a40','#4ff0c8')}

def C(h, a=1.0):
    h = h.lstrip('#'); return skia.ColorSetARGB(max(0, min(255, int(a*255))), int(h[0:2],16), int(h[2:4],16), int(h[4:6],16))
def shade(h, f):
    h = h.lstrip('#'); v = [int(h[i:i+2],16) for i in (0,2,4)]
    v = [min(255, int(x*f)) if f <= 1 else min(255, int(x+(255-x)*(f-1))) for x in v]; return '#%02x%02x%02x' % tuple(v)
def P(col='#ffffff', a=1.0, stroke=0, blur=0, shader=None):
    p = skia.Paint(AntiAlias=True)
    if shader is not None: p.setShader(shader)
    else: p.setColor(C(col, a))
    if stroke:
        p.setStyle(skia.Paint.kStroke_Style); p.setStrokeWidth(stroke); p.setStrokeCap(skia.Paint.kRound_Cap); p.setStrokeJoin(skia.Paint.kRound_Join)
    if blur: p.setMaskFilter(skia.MaskFilter.MakeBlur(skia.kNormal_BlurStyle, blur))
    return p
def cols(c): return [C(*x) if isinstance(x, tuple) else C(x) for x in c]
def radial(x, y, r, c, pos=None): return skia.GradientShader.MakeRadial(skia.Point(x, y), max(1, r), cols(c), pos)
def linear(x0, y0, x1, y1, c, pos=None): return skia.GradientShader.MakeLinear([skia.Point(x0, y0), skia.Point(x1, y1)], cols(c), pos)
def glow(c, x, y, r, col, a=0.8): c.drawCircle(x, y, r, P(shader=radial(x, y, r, [(col, a), (col, a*0.35), (col, 0)], [0, 0.4, 1])))
def sphere(c, x, y, r, col, a=1.0):
    c.drawCircle(x, y, r, P(shader=radial(x-r*.35, y-r*.4, r*1.5, [(shade(col,1.6), a), (col, a), (shade(col,.25), a)], [0, .4, 1])))
def spline(pts, close=False):
    p = skia.Path(); n = len(pts)
    if n < 2: return p
    p.moveTo(*pts[0]); rng = range(n if close else n-1)
    for i in rng:
        p0, p1, p2, p3 = pts[(i-1) % n if close else max(i-1, 0)], pts[i], pts[(i+1) % n], pts[(i+2) % n if close else min(i+2, n-1)]
        p.cubicTo(p1[0]+(p2[0]-p0[0])/6, p1[1]+(p2[1]-p0[1])/6, p2[0]-(p3[0]-p1[0])/6, p2[1]-(p3[1]-p1[1])/6, p2[0], p2[1])
    if close: p.close()
    return p
def blob(x, y, rx, ry, t, n=10, amp=.07, seed=0):
    return spline([(x+math.cos(a)*rx*(1+amp*math.sin(3*a+t+seed)), y+math.sin(a)*ry*(1+amp*math.cos(2*a+t*1.3+seed)))
                   for a in [i*2*math.pi/n for i in range(n)]], True)
def rot3(x, y, z, ax, ay):
    x, z = x*math.cos(ay)+z*math.sin(ay), -x*math.sin(ay)+z*math.cos(ay)
    y, z = y*math.cos(ax)-z*math.sin(ax), y*math.sin(ax)+z*math.cos(ax); return x, y, z
def proj(x, y, z, cx=CX, cy=CY, f=1200.0): s = f/(f+z); return cx+x*s, cy+y*s, s
def along(pts, u):
    seg = [math.dist(pts[i], pts[i+1]) for i in range(len(pts)-1)]; L = sum(seg) or 1; d = (u % 1)*L
    for i, s in enumerate(seg):
        if d <= s: f = d/(s or 1); return pts[i][0]+(pts[i+1][0]-pts[i][0])*f, pts[i][1]+(pts[i+1][1]-pts[i][1])*f
        d -= s
    return pts[-1]
def flow(c, pts, n, t, speed, col, r=7, a=.9):
    for i in range(n):
        x, y = along(pts, i/n+t*speed); glow(c, x, y, r*2.6, col, a*.5); c.drawCircle(x, y, r*.55, P('#ffffff', a))
def tree(c, x, y, ang, ln, d, w, col, a, t, wob=.06):
    if d == 0 or ln < 4: return
    x2, y2 = x+math.cos(ang)*ln, y+math.sin(ang)*ln; c.drawLine(x, y, x2, y2, P(col, a, stroke=w))
    for s in (-1, 1): tree(c, x2, y2, ang+s*(.45+wob*math.sin(t+d)), ln*.72, d-1, w*.7, col, a, t, wob)
def dust(c, R, t, col, n=40):
    for i in range(n):
        x = (R.random()*W + t*(8+R.random()*20)) % W; y = (R.random()*H - t*(10+R.random()*25)) % H; r = 2+R.random()*5
        c.drawCircle(x, y, r, P(col, .1+.14*R.random()))
def ring_pts(x, y, rx, ry, n=48): return [(x+math.cos(i*2*math.pi/n)*rx, y+math.sin(i*2*math.pi/n)*ry) for i in range(n+1)]

# ---------------------------------------------------------------- 25 scenes: f(c, t, k, R, a) where a = accent colour
def s_anatomy(c, t, k, R, a):
    g = P(a, .22); s = P(a, .85, stroke=5, blur=1.5)
    body = skia.Path(); body.addCircle(540, 420, 78); c.drawPath(body, g); c.drawPath(body, s)
    torso = spline([(440,540),(640,540),(690,620),(660,1000),(600,1080),(480,1080),(420,1000),(390,620)], True); c.drawPath(torso, g); c.drawPath(torso, s)
    for x0, y0, x1, y1 in [(400,600,300,900),(300,900,270,1130),(680,600,780,900),(780,900,810,1130),(490,1080,470,1400),(470,1400,460,1640),(590,1080,610,1400),(610,1400,620,1640)]:
        c.drawLine(x0, y0, x1, y1, P(a, .22, stroke=46)); c.drawLine(x0, y0, x1, y1, P(a, .7, stroke=3))
    beat = .5+.5*math.sin(t*7)**8
    for (x, y, r, col) in [(540,415,46,'#ff7ad9'),(570,700,34+8*beat,'#ff3b4e'),(495,690,46,'#7fe7ff'),(605,690,46,'#7fe7ff'),(520,850,48,'#ffb347'),(560,960,44,'#ff9a5b')]:
        glow(c, x, y, r*2.2, col, .55); sphere(c, x, y, r*.6, col, .8)
    sy = 330+((t*320) % 1400); c.drawRect(skia.Rect.MakeXYWH(250, sy-3, 580, 6), P(a, .9, blur=4)); glow(c, 540, sy, 300, a, .15)
def s_brain(c, t, k, R, a):
    for side in (-1, 1):
        lobe = blob(540+side*120, 760, 190, 230, t*.4, 12, .05, side); c.drawPath(lobe, P(shader=radial(540+side*90, 700, 300, [shade(a,1.4), shade(a,.55), shade(a,.25)])))
        for i in range(7):
            y = 600+i*45; c.drawPath(spline([(540+side*(30+j*36), y+20*math.sin(j*1.7+i)) for j in range(8)]), P(shade(a,.35), .7, stroke=6))
    rr = random.Random(7); nodes = [(rr.uniform(-330, 330), rr.uniform(-330, 330), rr.uniform(-200, 200)) for _ in range(34)]
    pts = [proj(*rot3(x, y, z, .2, t*.35), cy=760) for x, y, z in nodes]
    for i, p in enumerate(pts):
        for j in range(i+1, len(pts)):
            q = pts[j]
            if math.dist(p[:2], q[:2]) < 170:
                c.drawLine(p[0], p[1], q[0], q[1], P(a, .35*p[2], stroke=2.5))
                u = (t*.8+i*.13) % 1; glow(c, p[0]+(q[0]-p[0])*u, p[1]+(q[1]-p[1])*u, 16, '#ffffff', .7)
        glow(c, p[0], p[1], 28*p[2], a, .8); c.drawCircle(p[0], p[1], 6*p[2], P('#ffffff'))
def s_heart(c, t, k, R, a):
    b = 1+.08*math.sin(t*6.5)**6
    for i, path in enumerate([[(200,300),(380,500),(470,700)],[(880,280),(700,500),(610,700)],[(470,1000),(380,1250),(250,1500)],[(610,1000),(720,1250),(850,1500)]]):
        col = '#ff3b4e' if i % 2 == 0 else '#4a7dff'; c.drawPath(spline(path), P(shade(col,.6), .9, stroke=60)); c.drawPath(spline(path), P(col, .5, stroke=36))
        flow(c, [path[0], path[1], path[2]] if i < 2 else [path[2], path[1], path[0]], 7, t, .35, col, 9)
    c.save(); c.translate(540, 820); c.scale(b, b)
    hp = spline([(0,-80),(110,-200),(240,-110),(220,60),(0,260),(-220,60),(-240,-110),(-110,-200)], True)
    glow(c, 0, 0, 420, a, .35*b); c.drawPath(hp, P(shader=radial(-60, -90, 380, ['#ff8a8a', a, '#4a0610'])))
    c.drawPath(spline([(-40,-120),(10,40),(60,160)]), P('#5c0a14', .7, stroke=10)); c.restore()
def s_digestive(c, t, k, R, a):
    st = blob(470, 620, 200, 140, t*.8, 10, .06); c.drawPath(st, P(shader=radial(420, 560, 320, ['#ffcf8a', a, '#5a2a05']))); c.drawPath(st, P('#ffe2b8', .6, stroke=4))
    for i in range(10): glow(c, 420+70*math.sin(i*2.3+t), 640-((t*90+i*40) % 160), 10, '#fff7b0', .7)
    pts = []
    for i in range(9):
        y = 860+i*70; xs = [330, 750] if i % 2 == 0 else [750, 330]; pts += [(xs[0], y), (xs[1], y)]
    c.drawPath(spline(pts), P('#7a3010', .95, stroke=58)); c.drawPath(spline(pts), P('#ff9a5b', .8, stroke=40))
    flow(c, pts, 16, t, .06, '#ffe066', 8)
def s_lungs(c, t, k, R, a):
    br = 1+.07*math.sin(t*1.8)
    for side in (-1, 1):
        c.save(); c.translate(540+side*170, 860); c.scale(br, br)
        lung = blob(0, 0, 150, 300, t*.6, 10, .05, side); c.drawPath(lung, P(shader=radial(-side*40, -100, 380, ['#ffd1dc', '#ff8fa8', '#5e1528'])))
        c.restore(); tree(c, 540+side*20, 620, math.pi/2+side*.5, 120, 6, 16, '#ffe9ee', .55, t)
    c.drawLine(540, 380, 540, 620, P('#ffe9ee', .8, stroke=34))
    for i in range(14):
        u = (t*.25+i/14) % 1; x = 540+(R.random()-.5)*40; y = 300+u*600
        c.drawCircle(x+60*math.sin(i+t), y, 9, P(a, .9*(1-u), blur=2))
def s_skeleton(c, t, k, R, a):
    glow(c, 540, 860, 700, a, .08); bone = P('#f2f6ff', .92); ln = P(a, .55, stroke=3, blur=2)
    sk = blob(540, 380, 110, 130, 0, 8, .02); c.drawPath(sk, bone); c.drawCircle(500, 380, 22, P('#05080f')); c.drawCircle(580, 380, 22, P('#05080f'))
    for i in range(18):
        y = 520+i*44; w = 34-abs(i-9)*1.2; c.drawRRect(skia.RRect.MakeRectXY(skia.Rect.MakeXYWH(540-w/2, y, w, 32), 10, 10), bone)
    ay = t*.8
    for i in range(10):
        y = 560+i*42; rx = 210-abs(i-3)*14
        pts = [proj(*rot3(math.cos(th)*rx, 0, math.sin(th)*rx*.45, 0, ay), cy=y) for th in [j*math.pi/20 for j in range(41)]]
        for j in range(len(pts)-1):
            if pts[j][2] > .97 or j % 2: c.drawLine(pts[j][0], pts[j][1], pts[j+1][0], pts[j+1][1], P('#f2f6ff', .4+.5*pts[j][2], stroke=10))
    c.drawPath(spline([(400,1260),(540,1220),(680,1260),(620,1340),(460,1340)], True), bone); c.drawPath(sk, ln)
def s_muscle(c, t, k, R, a):
    fl = .5+.5*math.sin(t*2.2); ex, ey = 560, 1180; hx, hy = ex+330*math.cos(-1.2-.9*fl), ey+330*math.sin(-1.2-.9*fl)
    c.drawLine(380, 620, ex, ey, P('#e8e2d6', 1, stroke=46)); c.drawLine(ex, ey, hx, hy, P('#e8e2d6', 1, stroke=40)); sphere(c, ex, ey, 34, '#d8d0c0'); sphere(c, hx, hy, 50, '#e8c4a8')
    m = blob(430, 930, 110+45*fl, 230-35*fl, t, 10, .04); c.save(); c.translate(430, 930); c.rotate(-18); c.translate(-430, -930)
    c.drawPath(m, P(shader=radial(400, 920, 300, ['#ff9e8f', a, '#5a0d0d'])))
    for i in range(9): c.drawLine(350+i*18, 740+20*fl, 350+i*18, 1120-20*fl, P('#ffd6cf', .25, stroke=3))
    c.restore()
    for i in range(12): glow(c, 430+150*math.cos(i+t*2), 930+200*math.sin(i*1.7+t*2), 16, '#ffe066', .7*fl)
def s_skin(c, t, k, R, a):
    layers = [(560,'#ffc4a3',150),(710,'#e88f7a',380),(1090,'#f7d77a',300)]
    for y, col, h in layers:
        top = [(x, y+18*math.sin(x/90+t)) for x in range(-40, 1121, 60)]; pth = spline(top); pth.lineTo(1120, y+h+40); pth.lineTo(-40, y+h+40); pth.close()
        c.drawPath(pth, P(shader=linear(0, y, 0, y+h, [shade(col,1.15), shade(col,.75)])))
    for i in range(5):
        x = 150+i*200; c.drawLine(x, 560, x+20, 300-40*math.sin(t+i), P('#3a2216', 1, stroke=7)); c.drawOval(skia.Rect.MakeXYWH(x-25, 820, 50, 120), P('#9b5a46', .9))
    for i in range(16):
        x = (i*73) % 1080; c.drawCircle(x, 1250+30*math.sin(i), 34, P('#fff1b8', .55))
    for i in range(8): u = (t*.5+i/8) % 1; c.drawCircle(300+i*60, 900-u*360, 8, P(a, 1-u))
def s_teeth(c, t, k, R, a):
    tooth = spline([(380,520),(540,470),(700,520),(730,760),(660,900),(640,1350),(570,1380),(540,1050),(510,1380),(440,1350),(420,900),(350,760)], True)
    c.drawPath(tooth, P(shader=radial(470, 560, 600, ['#ffffff', '#e8f1f8', '#9fb6c6'])))
    dent = spline([(420,580),(540,545),(660,580),(670,760),(610,880),(580,1300),(540,1000),(500,1300),(470,880),(410,760)], True); c.drawPath(dent, P('#f3dfb0', .95))
    pulp = spline([(480,640),(540,620),(600,640),(590,800),(560,1200),(540,960),(520,1200),(490,800)], True); c.drawPath(pulp, P('#ff7a8a', .9))
    for i in range(6): u = (t*.4+i/6) % 1; c.drawCircle(540, 640+u*560, 7, P('#fff07a', .9*(1-u), blur=3))
    for i in range(7):
        x = 380+i*55+20*math.sin(t*2+i); y = 470-30*math.sin(t*3+i); c.drawRRect(skia.RRect.MakeRectXY(skia.Rect.MakeXYWH(x, y-40, 30, 70), 15, 15), P('#5dff9e', .85))
def s_microbe(c, t, k, R, a):
    rr = random.Random(3)
    for i in range(5):
        x = 200+rr.random()*680+40*math.sin(t*.7+i); y = 450+rr.random()*900+40*math.cos(t*.6+i); r = 70+rr.random()*60; col = ['#5dff9e','#ff5d8f','#ffd23f'][i % 3]
        for j in range(16):
            sx, sy, sz = rot3(math.cos(j*.39)*r*1.45, math.sin(j*.39)*r*1.45, 0, 0, 0)
            ang = j*.39+t*.5; ex, ey = x+math.cos(ang)*r*1.45, y+math.sin(ang)*r*1.45
            c.drawLine(x+math.cos(ang)*r, y+math.sin(ang)*r, ex, ey, P(col, .9, stroke=5)); c.drawCircle(ex, ey, 9, P(shade(col,1.3)))
        sphere(c, x, y, r, col)
    for i in range(4):
        x = 150+i*250; y = 1450+50*math.sin(t+i); c.save(); c.translate(x, y); c.rotate(20*math.sin(t*.8+i))
        c.drawPath(spline([(70+j*14, 30*math.sin(j*.9-t*6)) for j in range(9)]), P('#b4ff6e', .7, stroke=4))
        c.drawRRect(skia.RRect.MakeRectXY(skia.Rect.MakeXYWH(-80, -28, 160, 56), 28, 28), P(shader=linear(0, -28, 0, 28, ['#d6ffb0', '#3f8a1f']))); c.restore()
def s_cell(c, t, k, R, a):
    cell = blob(540, 760, 380, 330, t*.5, 14, .04); c.drawPath(cell, P(shader=radial(540, 760, 420, [(a,.08), (a,.25), (a,.5)]))); c.drawPath(cell, P(a, .9, stroke=8, blur=1))
    sphere(c, 540, 740, 120, '#7a5cff'); glow(c, 540, 740, 200, '#a58cff', .3)
    for i in range(5):
        x = 540+250*math.cos(i*1.25+t*.2); y = 760+200*math.sin(i*1.25+t*.2); c.save(); c.translate(x, y); c.rotate(i*40+t*10)
        c.drawOval(skia.Rect.MakeXYWH(-55, -25, 110, 50), P('#ff9a5b', .95)); c.drawPath(spline([(-40, 0), (-20, -14), (0, 14), (20, -14), (40, 0)]), P('#7a3010', .9, stroke=4)); c.restore()
    pts = []
    for i in range(40):
        y = (i-20)*20; th = i*.38+t*1.4
        p1 = proj(*rot3(math.cos(th)*90, y, math.sin(th)*90, 0, 0), cy=1380); p2 = proj(*rot3(-math.cos(th)*90, y, -math.sin(th)*90, 0, 0), cy=1380)
        c.save(); c.translate(0, 0); pts.append((p1, p2, i)); c.restore()
    for p1, p2, i in sorted(pts, key=lambda q: q[0][2]+q[1][2]):
        c.drawLine(p1[0]*.0+540+(p1[0]-540), p1[1]*1, p2[0], p2[1], P(['#ff5d8f', '#5dff9e', '#ffd23f', '#57c7ff'][i % 4], .8, stroke=6))
        sphere(c, p1[0], p1[1], 12*p1[2], a); sphere(c, p2[0], p2[1], 12*p2[2], '#ff7ad9')
def s_medical(c, t, k, R, a):
    c.drawRRect(skia.RRect.MakeRectXY(skia.Rect.MakeXYWH(120, 420, 840, 520), 40, 40), P('#04191c', .95)); c.drawRRect(skia.RRect.MakeRectXY(skia.Rect.MakeXYWH(120, 420, 840, 520), 40, 40), P(a, .6, stroke=4))
    for gx in range(160, 960, 50): c.drawLine(gx, 450, gx, 910, P(a, .08, stroke=1))
    pts = []
    for x in range(160, 921, 6):
        ph = ((x-160)/250-t*1.2) % 1; y = 680-(-220 if .42 < ph < .45 else 260 if .45 <= ph < .48 else 0)*(1 if .42 < ph < .48 else 0)+18*math.sin(ph*40)*(ph < .3)
        pts.append((x, y))
    c.drawPath(spline(pts), P(a, .35, stroke=14, blur=6)); c.drawPath(spline(pts), P('#d6fff4', 1, stroke=4))
    for i in range(5):
        x, y, z = rot3(-300+i*150, 0, 0, t*.6+i, t*.9+i); px, py, s = proj(x, y*.2+60*math.sin(t+i), z, cy=1320); s *= 1.6
        c.save(); c.translate(px, py); c.rotate(30*i+t*40); c.drawRRect(skia.RRect.MakeRectXY(skia.Rect.MakeXYWH(-60*s, -26*s, 60*s, 52*s), 26*s, 26*s), P('#ff5d6b'))
        c.drawRRect(skia.RRect.MakeRectXY(skia.Rect.MakeXYWH(0, -26*s, 60*s, 52*s), 26*s, 26*s), P('#f4fbff')); c.restore()
def s_organs(c, t, k, R, a):
    for side in (-1, 1):
        kid = spline([(540+side*120, 640), (540+side*260, 600), (540+side*320, 820), (540+side*250, 1080), (540+side*140, 1040), (540+side*170, 840)], True)
        c.drawPath(kid, P(shader=radial(540+side*220, 760, 320, ['#ffb0c0', a, '#5e1528'])))
        c.drawLine(540+side*160, 850, 540+side*40, 860, P('#ff3b4e', .9, stroke=22)); flow(c, [(540+side*40, 860), (540+side*160, 850), (540+side*230, 760), (540+side*230, 960)], 6, t, .4, '#ff6b7a', 7)
    c.drawLine(540, 400, 540, 1500, P('#ff3b4e', .9, stroke=34)); flow(c, [(540, 400), (540, 1500)], 10, t, .25, '#ffd0d6', 8)
    for side in (-1, 1): c.drawPath(spline([(540+side*230, 1080), (540+side*120, 1300), (540+side*30, 1480)]), P('#ffe066', .8, stroke=10))
    glow(c, 540, 1500, 120, '#ffe066', .5)
def s_micro(c, t, k, R, a):
    rr = random.Random(11)
    for i in range(26):
        x = (rr.random()*1000+t*(10+rr.random()*25)) % 1080; y = 400+rr.random()*1000+30*math.sin(t+i); r = 20+rr.random()*60; d = rr.random()
        col = ['#b4ff6e', '#6effd8', '#ffe66e'][i % 3]; c.drawPath(blob(x, y, r, r*(.6+d*.6), t+i, 8, .1, i), P(col, .25+.5*d, blur=(1-d)*12))
        c.drawCircle(x, y, r*.25, P(shade(col,.5), .6*d, blur=(1-d)*10))
    lens = skia.Path(); lens.addRect(skia.Rect.MakeWH(W, H)); lens.addCircle(540, 900, 470); lens.setFillType(skia.PathFillType.kEvenOdd)
    c.drawPath(lens, P('#000000', .92)); c.drawCircle(540, 900, 470, P(a, .5, stroke=10, blur=4))
def s_chemistry(c, t, k, R, a):
    mix = min(1, max(0, (k-.35)*3)); atoms = []
    for m, (ox, col) in enumerate([(-230, '#ff5d6b'), (230, '#57c7ff')]):
        d = ox*(1-mix*.8)
        for j, (x, y, z) in enumerate([(0,0,0),(200,130,90),(-200,130,-90),(0,-220,70)]):
            atoms.append((rot3(x+d*1.3, y, z, t*.4, t*.7+m), col if j else shade(col,.6), 100 if j == 0 else 66, m))
    sc = [(proj(x, y, z), col, r, m) for (x, y, z), col, r, m in atoms]
    for i in range(0, len(sc), 4):
        for j in range(1, 4): c.drawLine(sc[i][0][0], sc[i][0][1], sc[i+j][0][0], sc[i+j][0][1], P('#e8ecff', .7, stroke=22*sc[i][0][2]))
    for (px, py, s), col, r, m in sorted(sc, key=lambda q: -q[0][2]): sphere(c, px, py, r*s, col)
    if .3 < k < .6: glow(c, 540, 860, 520*math.sin((k-.3)/.3*math.pi), '#ffffff', .6)
    for i in range(20): u = (t*.3+i/20) % 1; c.drawCircle(300+i*25, 1500-u*300, 6+i % 4, P(a, .7*(1-u)))
def s_physics(c, t, k, R, a):
    for src in (380, 700):
        for i in range(10):
            r = ((t*120+i*70) % 700); c.drawCircle(src, 600, r, P(a, .5*(1-r/700), stroke=4))
        glow(c, src, 600, 40, '#ffffff', .9)
    tri = skia.Path(); tri.moveTo(540, 1050); tri.lineTo(700, 1350); tri.lineTo(380, 1350); tri.close(); c.drawPath(tri, P('#cfe6ff', .25)); c.drawPath(tri, P('#e8f4ff', .8, stroke=4))
    c.drawLine(100, 1250, 470, 1220, P('#ffffff', .9, stroke=8, blur=2))
    for i, col in enumerate(['#ff3b3b', '#ff9a2e', '#ffe63b', '#4dff6e', '#3bb0ff', '#7a5cff']):
        c.drawLine(610, 1210+i*6, 1000, 1150+i*40+10*math.sin(t*2), P(col, .8, stroke=10, blur=1.5))
    ang = .5*math.sin(t*2.2); bx, by = 540+math.sin(ang)*260, 1500+math.cos(ang)*260
    c.drawLine(540, 1500, bx, by, P('#e8ecff', .8, stroke=4)); sphere(c, bx, by, 34, a)
def gear(c, x, y, r, n, ang, col):
    pth = skia.Path()
    for i in range(n*2):
        a0 = ang+i*math.pi/n; rr = r if i % 2 == 0 else r*.84
        for da in (-.32, .32): px, py = x+math.cos(a0+da*math.pi/n)*rr, y+math.sin(a0+da*math.pi/n)*rr; (pth.lineTo if pth.countPoints() else pth.moveTo)(px, py)
    pth.close(); c.drawPath(pth, P(shader=radial(x-r*.3, y-r*.3, r*1.4, [shade(col,1.5), col, shade(col,.4)]))); c.drawCircle(x, y, r*.25, P('#151518'))
def s_mechanics(c, t, k, R, a):
    gear(c, 400, 700, 180, 14, t*.8, a); gear(c, 665, 820, 120, 10, -t*.8*14/10+.15, '#c9ccd6'); gear(c, 760, 560, 80, 7, t*.8*14/7, '#ffcf6e')
    py = 1250+90*math.sin(t*3); c.drawRect(skia.Rect.MakeXYWH(420, 1050, 240, 480), P('#2a2c34')); c.drawRect(skia.Rect.MakeXYWH(420, 1050, 240, 480), P(a, .6, stroke=4))
    c.drawRect(skia.Rect.MakeXYWH(430, py-60, 220, 120), P(shader=linear(0, py-60, 0, py+60, ['#e8eaf0', '#6a6e7a'])))
    c.drawLine(540, py, 400+150*math.cos(t*3), 870+60*math.sin(t*3), P('#c9ccd6', .9, stroke=18))
def s_engineering(c, t, k, R, a):
    for gx in range(0, W, 60): c.drawLine(gx, 0, gx, H, P(a, .07, stroke=1))
    for gy in range(0, H, 60): c.drawLine(0, gy, W, gy, P(a, .07, stroke=1))
    rev = min(1, k*1.6+.15); segs = [(140,1400,940,1400),(220,1400,220,700),(860,1400,860,700),(220,700,540,420),(540,420,860,700),(220,700,860,700),(220,1050,860,1050)]
    for i in range(7): segs.append((220+i*91, 1400, 220+(i+1)*91, 700 if i % 2 == 0 else 1050))
    for i, (x0, y0, x1, y1) in enumerate(segs):
        f = max(0, min(1, rev*len(segs)-i)); c.drawLine(x0, y0, x0+(x1-x0)*f, y0+(y1-y0)*f, P('#e8f4ff', .9, stroke=6)); c.drawLine(x0, y0, x0+(x1-x0)*f, y0+(y1-y0)*f, P(a, .4, stroke=16, blur=6))
    for i in range(14): x, y = along([(220, 700), (540, 420), (860, 700), (860, 1400)], t*.2+i/14); glow(c, x, y, 22, '#ffb02e', .7)
def s_space(c, t, k, R, a):
    rr = random.Random(5)
    for i in range(160): x = (rr.random()*W - t*rr.random()*14) % W; c.drawCircle(x, rr.random()*H, rr.random()*2.4, P('#ffffff', .3+.7*rr.random()))
    glow(c, 160, 360, 420, '#ffb347', .55); sphere(c, 160, 360, 90, '#ffd27a')
    c.save(); c.translate(560, 920); c.rotate(-18)
    c.drawOval(skia.Rect.MakeXYWH(-420, -70, 840, 140), P('#e8c48a', .55, stroke=26)); sphere(c, 0, 0, 230, '#d9893b')
    for i in range(5): c.drawOval(skia.Rect.MakeXYWH(-225, -170+i*70+10*math.sin(t+i), 450, 26), P('#8a4a1b', .35))
    front = skia.Path(); front.addArc(skia.Rect.MakeXYWH(-420, -70, 840, 140), 0, 180); c.drawPath(front, P('#f5dcae', .75, stroke=26)); c.restore()
    mx, my = 560+380*math.cos(t*.6), 920+120*math.sin(t*.6); sphere(c, mx, my, 40, '#c9ccd6')
def s_earth(c, t, k, R, a):
    c.save(); c.translate(540, 880); c.rotate(t*4)
    for r, col in [(400, '#3a7bd5'), (370, '#8a5a2b'), (330, '#ff7a2e'), (200, '#ffb02e'), (100, '#fff1a8')]:
        c.drawCircle(0, 0, r, P(shader=radial(-r*.3, -r*.3, r*1.5, [shade(col,1.4), col, shade(col,.45)])))
    cut = skia.Path(); cut.moveTo(0, 0); cut.arcTo(skia.Rect.MakeXYWH(-410, -410, 820, 820), -20, 110, False); cut.close()
    c.drawPath(cut, P('#2a0f05', .0)); c.restore()
    for i in range(18): u = (t*.25+i/18) % 1; ang = i*.35; glow(c, 540+math.cos(ang)*(110+u*220), 880+math.sin(ang)*(110+u*220), 18, '#ffcf6e', .6*(1-u))
    glow(c, 540, 880, 160, '#fff1a8', .5)
def s_ocean(c, t, k, R, a):
    for i in range(6):
        x = 120+i*170+40*math.sin(t*.5+i); ray = skia.Path(); ray.moveTo(x, 0); ray.lineTo(x+120, 0); ray.lineTo(x+260, 1900); ray.lineTo(x+60, 1900); ray.close()
        c.drawPath(ray, P(shader=linear(0, 0, 0, 1900, [(a, .22), (a, 0)])))
    rr = random.Random(9)
    for i in range(7):
        x = (rr.random()*1200+t*(60+rr.random()*60)*(1 if i % 2 else -1)) % 1300-110; y = 600+rr.random()*900; s = .6+rr.random()*.8; d = 1 if i % 2 else -1
        c.save(); c.translate(x, y); c.scale(s*d, s); fish = spline([(-90, 0), (-20, -45), (60, -20), (90, 0), (60, 20), (-20, 45)], True); c.drawPath(fish, P(shader=linear(0, -45, 0, 45, ['#bff6ff', '#2a8fb0'])))
        tail = skia.Path(); tail.moveTo(-80, 0); tail.lineTo(-140, -40+10*math.sin(t*8+i)); tail.lineTo(-140, 40+10*math.sin(t*8+i)); tail.close(); c.drawPath(tail, P('#2a8fb0')); c.restore()
    for i in range(24): u = (t*.2+rr.random()) % 1; c.drawCircle(rr.random()*W, H-u*H, 5+rr.random()*10, P('#e8fdff', .5*(1-u), stroke=2))
def s_animal(c, t, k, R, a):
    for i in range(5): c.drawPath(blob(300+i*130, 1450, 70, 40, i, 6, .1), P('#ff7ad9', .8)); c.drawLine(300+i*130, 1490, 300+i*130, 1700, P('#3f8a1f', .9, stroke=10))
    bx, by = 540+220*math.sin(t*.8), 820+120*math.sin(t*1.6); c.save(); c.translate(bx, by); c.rotate(10*math.sin(t*1.6))
    flap = math.sin(t*40)
    for side in (-1, 1): c.drawOval(skia.Rect.MakeXYWH(-80+side*70-60, -170-flap*30, 120, 200), P('#e8f6ff', .45)); c.drawOval(skia.Rect.MakeXYWH(-80+side*70-60, -170-flap*30, 120, 200), P('#ffffff', .6, stroke=3))
    c.drawOval(skia.Rect.MakeXYWH(-160, -80, 320, 160), P(shader=linear(-160, 0, 160, 0, ['#2a1a05', a, '#2a1a05', a, '#2a1a05', a], [0, .2, .4, .6, .8, 1])))
    c.drawCircle(170, -10, 70, P('#2a1a05')); c.drawCircle(200, -30, 22, P('#ffffff', .9)); c.drawLine(190, -70, 250, -150, P('#2a1a05', 1, stroke=6)); c.restore()
def s_psychology(c, t, k, R, a):
    head = spline([(380,1300),(360,1050),(300,950),(330,820),(320,640),(420,480),(600,440),(760,520),(820,700),(800,900),(720,1050),(720,1300)])
    c.drawPath(head, P(a, .7, stroke=8, blur=2)); glow(c, 600, 720, 360, a, .2)
    for i in range(6):
        ang = t*.6+i*1.05; x, y = 590+150*math.cos(ang), 720+120*math.sin(ang*1.3); col = ['#ff5d8f', '#ffd23f', '#57c7ff', '#5dff9e', '#c08bff', '#ff9a5b'][i]
        c.drawPath(blob(x, y, 60, 50, t*2+i, 8, .15, i), P(col, .55, blur=6))
    rr = random.Random(2); pts = [(rr.uniform(430, 760), rr.uniform(540, 920)) for _ in range(14)]
    for i, p in enumerate(pts):
        q = pts[(i*5) % 14]; c.drawLine(p[0], p[1], q[0], q[1], P('#ffffff', .2, stroke=2)); glow(c, p[0], p[1], 14+8*math.sin(t*3+i), '#ffffff', .8)
def s_everyday(c, t, k, R, a):
    on = .6+.4*abs(math.sin(t*1.3)); wire = [(140, 1500), (140, 1200), (400, 1200), (400, 1050), (540, 1050)]
    c.drawPath(spline([(540, 1050), (680, 1050), (680, 1200), (940, 1200), (940, 1500), (140, 1500)]), P('#c97a3a', 1, stroke=14)); c.drawPath(spline(wire), P('#c97a3a', 1, stroke=14))
    flow(c, wire+[(680, 1050), (680, 1200), (940, 1200), (940, 1500), (140, 1500)], 18, t, .12, '#57c7ff', 6)
    glow(c, 540, 700, 520*on, a, .5*on); bulb = blob(540, 680, 200, 230, 0, 12, 0); c.drawPath(bulb, P(shader=radial(500, 620, 260, [('#ffffff', .9), (a, .6*on), (a, .15)])))
    c.drawPath(spline([(480, 900), (500, 640), (540, 720), (580, 640), (600, 900)]), P('#fff7d6', 1, stroke=6, blur=2)); c.drawRect(skia.Rect.MakeXYWH(460, 900, 160, 120), P('#9aa0aa'))
def s_process(c, t, k, R, a):
    pts = [(540, 420), (840, 720), (700, 1150), (380, 1150), (240, 720)]; act = int(k*5) % 5
    for i in range(5): c.drawPath(spline([pts[i], ((pts[i][0]+pts[(i+1) % 5][0])/2+(540-pts[i][0])*.1, (pts[i][1]+pts[(i+1) % 5][1])/2), pts[(i+1) % 5]]), P(a, .35, stroke=8))
    flow(c, pts+[pts[0]], 15, t, .1, a, 7)
    for i, (x, y) in enumerate(pts):
        on = i == act; glow(c, x, y, 150 if on else 90, a, .7 if on else .25); sphere(c, x, y, 70 if on else 55, a if on else shade(a, .45))
    glow(c, 540, 800, 160, '#ffffff', .25)

SCENES = {name: globals()['s_'+name] for name in KINDS}

def camera(c, mode, k, t):
    e = k*k*(3-2*k); z, dx, dy, r = 1.0, 0, 0, 0
    if mode == 'pushIn': z = 1+.14*e
    elif mode == 'pullOut': z = 1.14-.14*e
    elif mode == 'panLeft': dx, z = 70-140*e, 1.1
    elif mode == 'panRight': dx, z = -70+140*e, 1.1
    elif mode == 'rise': dy, z = 80-160*e, 1.08
    elif mode == 'orbit': r, z = -3+6*e, 1.08
    else: dx, dy, z = 25*math.sin(t*.5), 18*math.cos(t*.4), 1.06
    c.translate(CX, CY); c.scale(z, z); c.rotate(r); c.translate(-CX+dx, -CY+dy)

class Engine:
    def __init__(self, timeline, total, dp=None, seed=0):
        """timeline: [(start, end, kind, camera)]; total: video length incl. end card."""
        self.tl, self.total, self.seed = timeline, total, seed
        self.q = float(os.getenv('SCI_SCALE', '0.5')); self.surface = skia.Surface(int(W*self.q), int(H*self.q)); self.dp = None
        if dp and Path(dp).exists(): self.dp = skia.Image.MakeFromEncoded(skia.Data.MakeFromFileName(str(dp)))
        self.vig = P(shader=radial(CX, 900, 1250, [('#000000', 0), ('#000000', 0), ('#000000', .75)], [0, .55, 1]))
    def frame(self, tt, end_card):
        c = self.surface.getCanvas(); c.resetMatrix(); c.clear(C('#000000')); c.scale(self.q, self.q)
        idx = next((i for i, s in enumerate(self.tl) if s[0] <= tt < s[1]), len(self.tl)-1); st, en, kind, cam = self.tl[idx]
        top, bot, acc = PAL[kind]; k = max(0, min(1, (tt-st)/max(.01, en-st))); R = random.Random(self.seed*31+idx)
        c.drawRect(skia.Rect.MakeWH(W, H), P(shader=linear(0, 0, 0, H, [shade(bot, 1.15), top]))); glow(c, CX, 860, 900, acc, .12)
        dust(c, random.Random(idx), tt, acc)
        c.save(); camera(c, cam, k, tt)
        try: SCENES[kind](c, tt-st, k, R, acc)
        except Exception: pass
        c.restore(); c.drawRect(skia.Rect.MakeWH(W, H), self.vig)
        edge = min(tt-st, en-tt)
        if edge < .22 and idx > 0 and tt-st < .22: c.drawRect(skia.Rect.MakeWH(W, H), P('#ffffff', .35*(1-edge/.22)))
        if tt < .6: c.drawRect(skia.Rect.MakeWH(W, H), P('#000000', 1-tt/.6))
        if end_card is not None:
            f = min(1, end_card/.4); c.drawRect(skia.Rect.MakeWH(W, H), P('#000000', .84*f)); r = 170*(1+.04*math.sin(end_card*6))
            self.drawdp(c, CX, 820, r, f)
        elif self.dp: self.drawdp(c, 92, 190, 44, 1)
        return self.surface.makeImageSnapshot().tobytes()
    def drawdp(self, c, x, y, r, a):
        if not self.dp: glow(c, x, y, r*1.4, '#ffd23f', .6*a); return
        c.save(); clip = skia.Path(); clip.addCircle(x, y, r); c.clipPath(clip, doAntiAlias=True)
        c.drawImageRect(self.dp, skia.Rect.MakeXYWH(x-r, y-r, 2*r, 2*r), skia.SamplingOptions(skia.FilterMode.kLinear), P('#ffffff', a)); c.restore()
        c.drawCircle(x, y, r, P('#ffffff', .9*a, stroke=max(3, r*.06)))

# ---------------------------------------------------------------- subtitles (ASS, word-by-word, Devanagari-shaped by libass)
def _ts(s): s = max(0, s); return f'{int(s//3600)}:{int(s%3600//60):02d}:{s%60:05.2f}'
def _esc(s): return str(s).replace('\\', '').replace('{', '(').replace('}', ')').replace('\n', ' ')
def words_of(segments, words=None):
    if words: return [(float(w['start']), float(w['end']), str(w.get('word', '')).strip()) for w in words if str(w.get('word', '')).strip()]
    out = []
    for s in segments:
        ws = str(s['text']).split(); a, b = float(s['start']), float(s['end']); tot = sum(len(w) for w in ws) or 1; x = a
        for w in ws: d = (b-a)*len(w)/tot; out.append((x, x+d, w)); x += d
    return out
def ass(words, hook, labels, handle, end_at, total, font):
    head = ('[Script Info]\nScriptType: v4.00+\nPlayResX: 1080\nPlayResY: 1920\nWrapStyle: 2\n\n[V4+ Styles]\n'
        'Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\n'
        f'Style: Sub,{font},74,&H00FFFFFF,&H00FFFFFF,&H90000000,&H00000000,-1,0,0,0,100,100,0,0,3,16,0,2,70,70,420,1\n'
        f'Style: Hook,{font},92,&H00FFFFFF,&H00FFFFFF,&H00000000,&H64000000,-1,0,0,0,100,100,0,0,1,6,4,5,60,60,0,1\n'
        f'Style: Label,{font},50,&H00FFE0A0,&H00FFFFFF,&HB0201000,&H00000000,-1,0,0,0,100,100,1,0,3,14,0,8,80,80,300,1\n'
        f'Style: WM,{font},40,&H00FFFFFF,&H00FFFFFF,&H00000000,&H80000000,-1,0,0,0,100,100,0,0,1,3,2,4,150,40,0,1\n'
        f'Style: End,{font},70,&H00FFFFFF,&H00FFFFFF,&H00000000,&H80000000,-1,0,0,0,100,100,0,0,1,4,3,5,60,60,0,1\n\n'
        '[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n')
    ev = []; groups = []; cur = []
    for w in words:
        if cur and (len(cur) >= 5 or sum(len(x[2])+1 for x in cur)+len(w[2]) > 26 or w[0]-cur[-1][1] > .6): groups.append(cur); cur = []
        cur.append(w)
    if cur: groups.append(cur)
    for gi, g in enumerate(groups):
        nxt = groups[gi+1][0][0] if gi+1 < len(groups) else end_at
        for i, (a, b, _) in enumerate(g):
            nb = g[i+1][0] if i+1 < len(g) else min(b+.15, nxt)
            txt = ' '.join(('{\\c&H4EC1F2&}' if j == i else '{\\c&HFFFFFF&}' if j < i else '{\\c&HFFFFFF&\\alpha&H38&}')+_esc(x[2])+'{\\alpha&H00&}' for j, x in enumerate(g))
            ev.append(f'Dialogue: 1,{_ts(max(a, 2.85) if a < 2.85 and hook else a)},{_ts(min(nb, end_at))},Sub,,0,0,0,,{txt}')
    if hook:
        h = _esc(hook).split(); mid = (len(h)+1)//2
        ev.append(f'Dialogue: 2,{_ts(0.15)},{_ts(2.8)},Hook,,0,0,0,,{{\\pos(540,560)\\fad(150,250)\\c&H4EC1F2&}}{" ".join(h[:mid])}\\N{{\\c&HFFFFFF&}}{" ".join(h[mid:])}')
    for a, b, lab in labels:
        if lab: ev.append(f'Dialogue: 1,{_ts(max(a, 2.9))},{_ts(b)},Label,,0,0,0,,{{\\fad(200,200)}}{_esc(lab)[:28]}')
    ev.append(f'Dialogue: 0,{_ts(0)},{_ts(end_at)},WM,,0,0,0,,{{\\pos(150,190)\\an4}}@{_esc(handle)}')
    ev.append(f'Dialogue: 3,{_ts(end_at+.2)},{_ts(total)},End,,0,0,0,,{{\\pos(540,1110)\\fad(300,0)}}@{_esc(handle)}\\N{{\\fs52\\c&H4EC1F2&}}Follow karo - roz ek naya sach')
    return head+'\n'.join(ev)+'\n'

END = 2.5
def render(audio, transcript, plan, output, handle='unseensachh', dp=None, fps=30, duration=None):
    """Authorized/original audio + new science animation -> 1080x1920 MP4 with word subtitles, hook, watermark, end card."""
    folder = Path(output).parent; segs = transcript['segments']
    if not segs: raise ValueError('No renderable segments')
    dur = min(177-END, duration or float(segs[-1]['end'])); total = dur+END
    tl = []; prev = 0.0
    for i, s in enumerate(segs):
        sc = plan['scenes'].get(i) or {}; kind = sc.get('kind') if isinstance(sc, dict) else sc
        kind = kind if kind in SCENES else KINDS[(i*7+plan.get('style', 0)) % len(KINDS)]
        cam = sc.get('camera') if isinstance(sc, dict) and sc.get('camera') in CAMERAS else CAMERAS[(i+plan.get('style', 0)) % len(CAMERAS)]
        end = dur if i == len(segs)-1 else min(dur, float(segs[i+1]['start']))
        if end-prev < .4 and tl: tl[-1] = (tl[-1][0], end, tl[-1][2], tl[-1][3]); prev = end; continue
        while end-prev > 6.5: tl.append((prev, prev+4, kind, cam)); prev += 4; cam = CAMERAS[(CAMERAS.index(cam)+3) % len(CAMERAS)]
        tl.append((prev, end, kind, cam)); prev = end
        if prev >= dur: break
    tl[-1] = (tl[-1][0], total, tl[-1][2], tl[-1][3])
    labels = [(tl_s, tl_e, (plan['scenes'].get(i) or {}).get('label', '') if isinstance(plan['scenes'].get(i), dict) else '') for i, (tl_s, tl_e) in enumerate([(float(s['start']), float(s['end'])) for s in segs])]
    (folder/'subs.ass').write_text(ass(words_of(segs, transcript.get('words')), plan.get('hook', ''), labels, handle, dur, total, os.getenv('SUB_FONT', 'Noto Sans Devanagari')), encoding='utf-8')
    eng = Engine(tl, total, dp, plan.get('style', 0)); n = int(total*fps)
    cmd = ['ffmpeg', '-hide_banner', '-loglevel', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'bgra' if skia.kN32_ColorType == skia.kBGRA_8888_ColorType else 'rgba', '-s', f'{eng.surface.width()}x{eng.surface.height()}', '-r', str(fps), '-i', '-',
           '-i', str(Path(audio).resolve()), '-filter_complex', '[0:v]scale=1080:1920:flags=lanczos,ass=subs.ass,format=yuv420p[v];[1:a]apad[a]', '-map', '[v]', '-map', '[a]',
           '-t', f'{total:.2f}', '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '21', '-c:a', 'aac', '-b:a', '160k', '-movflags', '+faststart', str(Path(output).resolve())]
    pr = subprocess.Popen(cmd, stdin=subprocess.PIPE, cwd=folder)
    try:
        for f in range(n):
            tt = f/fps; pr.stdin.write(eng.frame(tt, tt-dur if tt >= dur else None))
        pr.stdin.close()
    except BrokenPipeError: pass
    if pr.wait(timeout=900) != 0: raise ValueError('Science render failed (ffmpeg)')
