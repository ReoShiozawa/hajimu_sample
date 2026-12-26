"""はじむ物理工房のデッキ印刷とスクリーン札。画像はすべてオリジナルの図形・文字。
生成済みのPNG/OBJを同梱するので制作ツールやフォントは起動時に不要。
"""
from pathlib import Path
from itertools import product, combinations
import math
from PIL import Image, ImageDraw, ImageFont
OUT=Path(__file__).resolve().parents[1]/"assets/render"
OUT.mkdir(parents=True,exist_ok=True)
def font(px,bold=False,mono=False):
    files=([Path('/System/Library/Fonts/ヒラギノ角ゴシック W6.ttc')] if bold else [Path('/System/Library/Fonts/ヒラギノ角ゴシック W3.ttc')])
    if mono: files=[Path('/System/Library/Fonts/Menlo.ttc')]+files
    files+=list(Path('/usr/share/fonts').rglob('NotoSansCJK-Regular.ttc'))
    for p in files:
        if p.exists(): return ImageFont.truetype(str(p),px)
    raise RuntimeError('日本語対応フォントを指定してください')
def text(d,pos,t,size,col=(232,238,239),bold=False,mono=False):d.text(pos,t,font=font(size,bold,mono),fill=col,anchor='lm')
navy=(17,35,44); teal=(122,218,201); ivory=(237,234,216); muted=(166,187,190)
def panel(w,h):
    im=Image.new('RGB',(w,h),navy);d=ImageDraw.Draw(im); d.rectangle((0,0,w-1,h-1),outline=(78,106,115),width=2);return im,d
# 明るい中心から縁の背景色までなじませる、スタジオ用の無限床。
# 位置の手掛かりは下の工作台だけに残し、視点を回転しても地平線が折れない。
background=Image.new('RGB',(320,320))
for y in range(320):
    for x in range(320):
        u=(x+0.5)/160-1;v=(y+0.5)/160-1
        pool=math.exp(-6.4*(u+0.12)**2-5.9*(v-0.15)**2)
        taper=max(0,min(1,(1-max(abs(u),abs(v)))*6))
        contact=math.exp(-230*(u*u+2*v*v))
        background.putpixel((x,y),tuple(round(c+pool*taper*k-contact*j) for c,k,j in [(19,46,26),(30,56,32),(38,53,32)]))
background.save(OUT/'studio.png',optimize=True)
# 右上の計器は実値から桁画像を組む（APIのない動的な文字描画の代わり）。
for i in range(10):
    im=Image.new('RGB',(40,54),navy); d=ImageDraw.Draw(im)
    text(d,(6,27),str(i),34,ivory,True,True); im.save(OUT/f'num-{i}.png',optimize=True)
for key,name in [('ball','球'),('box','箱'),('capsule','カプセル')]:
    im,d=panel(408,76)
    text(d,(17,38),'選択中',24,teal,True); text(d,(126,38),name,31,ivory,True)
    im.save(OUT/f'select-{key}.png',optimize=True)
for key,label,value in [('earth','地球','9.81'),('moon','月','1.62'),('jupiter','木星','24.79'),('zero','無重力','0.00')]:
    im,d=panel(380,54)
    text(d,(11,27),'G',22,teal,True,True); text(d,(48,27),label,23,ivory,True)
    text(d,(145,27),value+' m/s²',21,muted,False,True)
    im.save(OUT/f'gravity-{key}.png',optimize=True)
for key,label in [('laps','回収数'),('bodies','剛体数')]:
    im=Image.new('RGB',(112,54),navy);d=ImageDraw.Draw(im)
    text(d,(10,27),label,22,muted,True); im.save(OUT/f'{key}.png',optimize=True)
for key,label in [('speed-1','1.00×'),('speed-25','0.25×'),('speed-50','0.50×')]:
    im,d=panel(156,66);text(d,(17,33),label,29,ivory,True,True)
    im.save(OUT/f'{key}.png',optimize=True)

for i,(name,en) in enumerate([('回廊のマーブル','MARBLE RUN'),('ドミノ連鎖','DOMINO FIELD'),('振り子とばね','OSCILLATIONS'),('自由工作台','OPEN BENCH')],1):
    im,d=panel(676,168)
    d.rectangle((0,0,10,168),fill=teal);text(d,(34,31),'KINETIC ATELIER',22,teal,True,True)
    text(d,(32,86),name,51,ivory,True);text(d,(35,137),en,18,muted,False,True)
    d.line((526,29,526,139),fill=(68,100,108),width=2);text(d,(551,42),'SCENE',17,muted,False,True)
    text(d,(550,100),f'0{i}',54,ivory,True,True)
    im.save(OUT/f'scene-{i}.png',optimize=True)
for status,title,col in [('run','LIVE',teal),('pause','PAUSED',(247,177,92))]:
    im,d=panel(228,66)
    if status=='run': d.ellipse((18,24,37,43),fill=col)
    else:
        d.rectangle((18,22,24,44),fill=col);d.rectangle((30,22,36,44),fill=col)
    text(d,(57,33),title,29,col,True,True);im.save(OUT/f'{status}.png',optimize=True)
im,d=panel(1020,78)
for x,k,desc in [(22,'1–4','実験台'),(231,'T','作動'),(406,'SPACE','停止・再生'),(711,'H','操作ガイド')]:
    width=[88,51,116,50][[22,231,406,711].index(x)]
    d.rounded_rectangle((x,15,x+width,63),radius=7,outline=(112,144,150),width=2)
    text(d,(x+11,39),k,24,ivory,True,True);text(d,(x+width+14,39),desc,22,muted)
im.save(OUT/'controls.png',optimize=True)
im,d=panel(1100,704)
d.rectangle((0,0,1100,9),fill=teal);text(d,(44,54),'KINETIC ATELIER   /   FIELD MANUAL',24,teal,True,True);text(d,(42,123),'操作ガイド',55,ivory,True)
d.line((44,172,1056,172),fill=(68,100,108),width=2)
items=[('実験','1–4','実験台を切り替える','T / R','作動させる ／ 初期化','SPACE / Y','一時停止 ／ 1刻み進む'),('視点','左ドラッグ','視点を回す','ホイール','近づく・遠ざかる','右ドラッグ / WASD','注視点を移動'),('工作','B / N / C','球 ／ 箱 ／ カプセルを追加','クリック / Tab','選ぶ ／ 選択を送る','Shift＋ドラッグ','選択した物体を移動'),('調整','I / X','選んだ物体を弾く ／ 削除','G / V','重力 ／ 再生速度を変える','F / L','選択に注目 ／ 描画品質')]
for j,it in enumerate(items):
    x=44+(j%2)*530;y=215+(j//2)*218
    text(d,(x,y),it[0],28,teal,True)
    for i in range(3):
        yy=y+48+43*i;text(d,(x,yy),it[1+i*2],22,ivory,True);text(d,(x+227,yy),it[2+i*2],21,muted)
text(d,(44,668),'H で閉じる',23,teal,True);im.save(OUT/'manual.png',optimize=True)
# 作業台の印刷: フィジックスと一致する16×10 m、主目盛1 m、副目盛0.25 m。
w,h=1600,1000; im=Image.new('RGB',(w,h),(189,196,181));d=ImageDraw.Draw(im)
for i in range(0,w,25):d.line((i,0,i,h), fill=(141,156,150) if i%100==0 else (176,186,173),width=2 if i%100==0 else 1)
for i in range(0,h,25):d.line((0,i,w,i), fill=(141,156,150) if i%100==0 else (176,186,173),width=2 if i%100==0 else 1)
d.rectangle((8,8,w-9,h-9),outline=(90,111,107),width=3)
for x in range(50,1580,25):d.line((x,12,x,13+(11 if x%100==0 else 6)),fill=(71,98,97),width=2)
for z in range(50,980,25):d.line((12,z,13+(11 if z%100==0 else 6),z),fill=(71,98,97),width=2)
for xx,yy in [(50,50),(1550,50),(50,950),(1550,950),(800,500)]:
    d.ellipse((xx-11,yy-11,xx+11,yy+11),outline=(96,117,110),width=2)
    d.line((xx-20,yy,xx+20,yy),fill=(96,117,110),width=2);d.line((xx,yy-20,xx,yy+20),fill=(96,117,110),width=2)
d.rectangle((62,904,560,973),fill=(189,196,181))
text(d,(73,925),'KINETIC ATELIER',29,(67,90,87),True,True)
text(d,(74,957),'MECHANICS   /   TEST SURFACE     16 × 10 m',15,(79,103,98),False,True)
d.rectangle((1162,909,1495,965),fill=(189,196,181))
text(d,(1170,931),'HAJIMU  /  3D',27,(67,90,87),True,True)
im.transpose(Image.Transpose.FLIP_TOP_BOTTOM).save(OUT/'deck.png',optimize=True)
# 円形の接地影はテクスチャでなく実行中にリング状の濃淡をネイティブ描画。
# 角が光を拾うよう、立方体は26面の面取り済み単位メッシュを組み立てる。
def makebox():
    H,T=.5,.48
    faces=[]
    for a in range(3):
        for sn in [-1,1]:
            vs=[]
            for u,v in [(-T,-T),(T,-T),(T,T),(-T,T)]:
                p=[0.,0.,0.];p[a]=sn*H;p[(a+1)%3]=u;p[(a+2)%3]=v;vs.append(p)
            faces.append(vs)
    for a,b in combinations(range(3),2):
        c=3-a-b
        for sa,sb in product([-1,1],repeat=2):
            vs=[]
            for x,y,z in [(H,T,-T),(T,H,-T),(T,H,T),(H,T,T)]:
                p=[0.,0.,0.];p[a]=sa*x;p[b]=sb*y;p[c]=z;vs.append(p)
            faces.append(vs)
    for sg in product([-1,1],repeat=3):
        faces.append([tuple((H if a==k else T)*sg[a] for a in range(3)) for k in range(3)])
    out=['# Original chamfered unit workshop block; six faces, twelve edges, eight corners.','vt 0 0','vt 1 0','vt 1 1','vt 0 1'];vbase=0
    for n,vs in enumerate(faces,1):
        def normal():
            a=[vs[1][k]-vs[0][k] for k in range(3)];b=[vs[2][k]-vs[0][k] for k in range(3)];r=[a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]];l=math.sqrt(sum(c*c for c in r));return [c/l for c in r]
        N=normal()
        if sum(N[k]*sum(v[k] for v in vs) for k in range(3))<0:vs.reverse();N=normal()
        out.append('vn '+' '.join(f'{v:.8f}' for v in N))
        out += ['v '+' '.join(str(float(x)) for x in v) for v in vs]
        for i in range(1,len(vs)-1):
            out.append('f '+' '.join(f'{vbase+k+1}/{k+1}/{n}' for k in (0,i,i+1)))
        vbase+=len(vs)
    (OUT/'bevel.obj').write_text('\n'.join(out)+'\n')
makebox()
(OUT/'card.obj').write_text('# Native UI plate, one face pointing +Z.\nv -0.5 -0.5 0\nv 0.5 -0.5 0\nv 0.5 0.5 0\nv -0.5 0.5 0\nvt 0 0\nvt 1 0\nvt 1 1\nvt 0 1\nvn 0 0 1\nf 1/1/1 2/2/1 3/3/1\nf 1/1/1 3/3/1 4/4/1\n')
# 外側に揃えた面の向きと滑らかな法線を持つ、半径0.5の計測球。
def sphere():
    level,segs=16,32; o=['# Original lathed sphere, unit diameter.']
    for j in range(level+1):
        p=j*math.pi/level
        for i in range(segs+1):
            t=i*2*math.pi/segs
            n=(math.sin(p)*math.cos(t),math.cos(p),math.sin(p)*math.sin(t))
            o+=['v '+' '.join(f'{v/2:.8f}' for v in n),'vn '+' '.join(f'{v:.8f}' for v in n),f'vt {i/segs:.6f} {1-j/level:.6f}']
    def face(a,b,c):return 'f '+' '.join(f'{v}/{v}/{v}' for v in (a,b,c))
    for j in range(level):
        for i in range(segs):
            a=1+j*(segs+1)+i;b=a+segs+1
            if j: o.append(face(a,a+1,b))
            if j<level-1:o.append(face(a+1,b+1,b))
    (OUT/'orb.obj').write_text('\n'.join(o)+'\n')
sphere()
