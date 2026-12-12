"""Create original raster fixtures once, before measuring the candidate engine."""
from pathlib import Path
import hashlib,json
from PIL import Image,ImageDraw
root=Path('datasets/phase12_2')
root.mkdir(exist_ok=False)
rows=[]
for j in range(4):
 for k,category in enumerate('solid multicolor straight curved pointed variable outline lettering islands holes gradient tiny fragmented illustration rounded asymmetric'.split()):
  name=f'{category}-{j}'
  size=(100+8*j,56+4*j) if k!=11 else (10+j,6+j)
  w,h=size
  im=Image.new('RGBA',size)
  d=ImageDraw.Draw(im)
  a=(20+j*22,60,150,255);b=(230,120,30,255)
  if k==0:d.rectangle((0,0,w-1,h-1),a)
  if k==1:
   d.rectangle((0,0,w-1,h-1),a);d.rectangle((w//2+j,0,w-1,h-1),b)
  if k in [2,6,14,15]:
   t=[12+j,3,16+j,14+j][[2,6,14,15].index(k)]
   d.rounded_rectangle((0,4,w-1,3+t),radius=t//2 if k>=14 else 0,fill=a)
   if k==15:d.rectangle((0,4,w//3,3+t),a)
  if k==3:d.arc((2,3,w-3,h*2-12),185+j*2,355-j*2,fill=a,width=10+j)
  if k in [4,5]:d.polygon([(0,8),(w-1,14 if k==4 else 11),(w-1,14 if k==4 else 18+j),(0,23+j)],a)
  if k==7:
   d.rectangle((3,5,18+j,h-5),a);d.rectangle((30,5,w-5,h-5),a);d.rectangle((42,14,w-16,h-15),(0,0,0,0))
  if k==8:
   for x in range(0,w-20,33+j):d.rectangle((x,8,x+20,h-8),a)
  if k==9:d.rectangle((0,0,w-1,h-1),a);d.ellipse((w//3,14,w*2//3,h-15),(0,0,0,0))
  if k==10:
   for x in range(w):d.line((x,0,x,h),(x*200//w,85,170,255))
  if k==11:d.rectangle((0,0,w-1,h-1),a);d.rectangle((3,1,5,3),b)
  if k==12:
   d.rectangle((0,0,w,h),a)
   for x in range(2,w,9+j):d.line((x,1,w-x,h-1),b,2)
   im=im.convert('RGB')
  if k==13:
   for x in range(5,w-10,21):d.polygon([(x,h-5),(x+10,5+(x%13)),(x+19,h-5)],a if x%2 else b)
  path=root/(name+('.jpg' if k==12 else '.png'));im.save(path,quality=45)
  rows.append(dict(id=name,path=path.name,source='Original StitchAI geometric drawing, scripts/freeze122.py',license='Project-owned internal evaluation',split='locked' if j==3 else 'development',category=category,sha256=hashlib.sha256(path.read_bytes()).hexdigest(),size_px=size,colors=len(Image.open(path).getcolors(65536)),config=dict(width_mm=[24,27,32,28][j],size=192),criteria='Preserve foreground, holes and components. Require complete validated strict export or explicit rejection.',reference_digitization=False))
assert len(set(r['sha256'] for r in rows))==64
for f,items in [('dataset_manifest',rows),('locked_evaluation_manifest',rows[-16:])]:
 p=root/(f+'.json');p.write_text(json.dumps(items,indent=2)+'\n');print(f,hashlib.sha256(p.read_bytes()).hexdigest())
