#!/usr/bin/env python3
"""Cut pictures out of episode video, as listed in scripts/video.json.

VIDEO_BASE is an HTTP address serving the episode files (for example `rclone serve http`).
Results are recorded in src/data/art-video.json, which art.py lays over its own picks.
Name slugs to redo only those episodes."""
import concurrent.futures, json, os, pathlib, subprocess, sys, tempfile, urllib.parse
import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage
import strokes

ROOT = pathlib.Path(__file__).resolve().parent.parent
DONE = ROOT / 'src/data/art-video.json'


def deint(name):
    """DVD rips are interlaced, which leaves combed edges on stills."""
    return ['-vf', 'yadif=mode=send_frame'] if 'DVDRip' in name else []


def frame(base, cut, out):
    url = base.rstrip('/') + '/' + urllib.parse.quote(cut['file'])
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-ss', str(cut['time']), '-i', url, *deint(cut['file']), '-frames:v', '1', str(out)], check=True, timeout=300)
    img = Image.open(out).convert('RGBA')
    if cut.get('cut') == 'wall':
        return wall(img, cut['box'], 4 if max(cut['box'][2] - cut['box'][0], cut['box'][3] - cut['box'][1]) < 220 else 2, cut.get('loose', 34), cut.get('fill', False), cut.get('chalk', False))
    if 'polygon' in cut:
        mask = Image.new('L', img.size, 0)
        ImageDraw.Draw(mask).polygon([tuple(p) for p in cut['polygon']], fill=255)
        img.putalpha(mask)
    if 'box' in cut:  # otherwise the whole frame
        img = img.crop(cut['box'])
    mode = cut.get('cut')
    if mode == 'ink':
        a = np.array(img)
        a[..., 3] = np.where(a[..., :3].astype(int).sum(-1) < 330, 255, 0)
        img = Image.fromarray(a)
        bbox = img.getbbox()
        return img.crop(bbox) if bbox else img
    if mode == 'drawing':
        return lift(img, cut.get('speck'))
    if mode == 'line':
        # Small drawings from 480p video are enlarged first so the cut edge is smooth.
        img = img.resize((img.width * 4, img.height * 4), Image.BICUBIC)
    if mode in ('outline', 'line'):
        return outline(img, red=mode == 'outline')
    return scribble(img) if mode == 'scribble' else img


def outline(img, red=True):
    """Keep the one shape closed by a black (or, if asked, red) line, with everything inside it."""
    a = np.array(img)
    r, g, b = (a[..., i].astype(int) for i in range(3))
    ink = ((r + g + b) < 300) | (red & (r - g > 105) & (r - b > 90))
    shape = ndimage.binary_fill_holes(ndimage.binary_closing(np.pad(ink, 6), iterations=3))[6:-6, 6:-6]
    shape = ndimage.binary_opening(shape, iterations=3)  # crumbs of wall stripe
    labels, n = ndimage.label(shape)
    if n:
        shape = labels == 1 + np.argmax(ndimage.sum(shape, labels, range(1, n + 1)))
    a[..., 3] = np.where(shape, 255, 0)
    img = Image.fromarray(a)
    bbox = img.getbbox()
    return img.crop(bbox) if bbox else img


def scribble(img):
    """Keep red or purple crayon and drop the orange wall behind it."""
    a = np.array(img)
    r, g, b = (a[..., i].astype(int) for i in range(3))
    ink = ((r - g > 105) & (r - b > 90)) | (b - g > 12)
    a[..., 3] = np.where(ndimage.binary_closing(ink), 255, 0)
    img = Image.fromarray(a)
    bbox = img.getbbox()
    return img.crop(bbox) if bbox else img


def lift(img, speck=None):
    """Keep a black-and-white drawing and drop the colored wall behind it."""
    a = np.array(img)
    rgb = a[..., :3].astype(int)
    light = rgb.sum(-1) / 3
    spread = rgb.max(-1) - rgb.min(-1)
    ink = (light < 110) | ((spread < 45) & (light > 185))
    shape = ndimage.binary_fill_holes(ndimage.binary_closing(np.pad(ink, 4), iterations=1))[4:-4, 4:-4]
    labels, n = ndimage.label(shape)
    if n:
        sizes = ndimage.sum(shape, labels, range(1, n + 1))
        shape = np.isin(labels, 1 + np.flatnonzero(sizes > (speck or max(40, 0.04 * sizes.max()))))
    a[..., 3] = np.where(shape, 255, 0)
    img = Image.fromarray(a)
    bbox = img.getbbox()
    return img.crop(bbox) if bbox else img


def wall(img, box, scale=4, loose=34, fill=False, chalk=False):
    """Drop whatever colors surround a drawing (striped wall, sky, paper) and keep its lines, white fill and crayon."""
    x0,y0,x1,y1=box;m=max(8,round(.24*max(x1-x0,y1-y0)));X0,Y0,X1,Y1=max(x0-m,0),max(y0-m,0),min(x1+m,img.width),min(y1+m,img.height)
    im=img.convert('RGB').crop((X0,Y0,X1,Y1));im=im.resize((im.width*scale,im.height*scale),Image.BICUBIC);a=np.asarray(im).astype(np.float32);H,W=a.shape[:2]
    b=max(3,int(m*scale*.3));ring=np.ones((H,W),bool);ring[b:-b,b:-b]=False
    if not ring.any(): return None
    # the few most common surround colors, found by greedy picking
    r=a[ring][::7];cols=[]
    left=r
    for _ in range(6):
        if len(left)<.04*len(r): break
        c=np.median(left[np.abs(left-left[len(left)//2]).max(1)<30],0) if not cols else left[np.argmax([(np.abs(left-p).max(1)<22).sum() for p in left[::max(1,len(left)//60)]])*max(1,len(left)//60)]
        near=np.abs(left-c).max(1)<26;c=left[near].mean(0) if near.any() else c;cols.append(c);left=left[np.abs(left-c).max(1)>=26]
    dark=bool(cols) and (np.abs(r-cols[0]).max(1)<40).mean()>.35   # a mostly dark surround really is the wall
    cols=[c for i,c in enumerate(cols) if (i==0 and dark) or not (c.sum()<230 or (c.min()>200 and c.max()-c.min()<26))]   # a line or white fill is never wall
    if not cols: return None
    d=np.min([np.sqrt(((a-c)**2).sum(-1)) for c in cols],0)
    # colors between two wall colors are wall too
    for i in range(len(cols)):
        for j in range(i):
            v=cols[j]-cols[i];t=np.clip(((a-cols[i])@v)/(v@v+1e-6),0,1);d=np.minimum(d,np.sqrt(((a-cols[i]-t[...,None]*v)**2).sum(-1)))
    solid=ndimage.binary_opening(d>loose,iterations=1);l,n=ndimage.label(solid,structure=np.ones((3,3)))
    if not n: return None
    size=ndimage.sum_labels(solid,l,np.arange(1,n+1));edge=set(np.unique(np.concatenate([l[0],l[-1],l[:,0],l[:,-1]])))
    ys=ndimage.find_objects(l);bx=((x0-X0)*scale,(y0-Y0)*scale,(x1-X0)*scale,(y1-Y0)*scale);keep=[];e=.2*max(bx[2]-bx[0],bx[3]-bx[1])
    for i in range(1,n+1):
        s=ys[i-1];cy,cx=(s[0].start+s[0].stop)/2,(s[1].start+s[1].stop)/2
        if i in edge or size[i-1]<14*scale or not(bx[0]-e<=cx<=bx[2]+e and bx[1]-e<=cy<=bx[3]+e): continue
        if np.percentile(d[s][l[s]==i],85)<64: continue   # faint wall texture
        keep.append(i)
    if not keep: return None
    k=np.isin(l,keep)
    if chalk:
        k=np.isin(l,[i for i in keep if np.median(a[ys[i-1]][l[ys[i-1]]==i].min(-1))>120])
        far=ndimage.distance_transform_edt(~k);rgb=np.repeat(np.where(far<1.2*scale,250.,30.)[...,None],3,2);alpha=np.clip(2.6*scale-far,0,1);yy,xx=np.nonzero(alpha)
        if not yy.size: return None
        return Image.fromarray(np.dstack([rgb,alpha*255]).astype(np.uint8)[yy.min():yy.max()+1,xx.min():xx.max()+1],'RGBA')
    if fill: k=ndimage.binary_fill_holes(k)
    core=ndimage.binary_erosion(k,iterations=scale//2+1)|(k&(a.sum(-1)<200));core=core if core.any() else k
    near=ndimage.distance_transform_edt(~core,return_distances=False,return_indices=True);inner=a[near[0],near[1]]
    dist=ndimage.distance_transform_edt(~k);alpha=np.where(k,np.clip(d/ (loose*2.4),0,1),0);alpha[core]=1;alpha=np.where(k&(ndimage.distance_transform_edt(k)>scale),1,alpha)
    rgb=np.where(core[...,None],a,inner*.75+np.minimum(a,inner)*.25)
    # pen lines pick up rainbow noise from the video: make the dark ones neutral again
    lum=rgb.mean(-1,keepdims=True);w=np.clip((150-ndimage.grey_erosion(lum[...,0],size=2*scale+1))/60,0,1)[...,None]*np.clip((235-lum)/60,0,1);sat=(rgb.max(-1)-rgb.min(-1))[...,None];w=w*np.clip((120-sat)/40,0,1);rgb=rgb*(1-.9*w)+lum*.9*w
    o=np.dstack([rgb,alpha*255]).clip(0,255).astype(np.uint8);yy,xx=np.nonzero(k);p=scale
    return Image.fromarray(o[max(yy.min()-p,0):yy.max()+p+1,max(xx.min()-p,0):xx.max()+p+1],'RGBA')


def lay_over(art):
    if DONE.exists():
        for slug, slots in json.loads(DONE.read_text()).items():
            entry = art.setdefault(slug, {'clues': [None, None, None]})
            for slot, pic in slots.items():
                if slot.startswith('clue'):
                    entry['clues'][int(slot[-1]) - 1] = pic
                else:
                    entry[slot] = pic
    return art


def make(job):
    base, tmp, n, slug, slot, cut = job
    out = pathlib.Path(tmp) / f'{n}.png'
    for _ in range(3):
        try:
            img = frame(base, cut, out)
            break
        except (subprocess.SubprocessError, OSError):
            img = None
    out.unlink(missing_ok=True)
    if img is None:
        return slug, slot, None
    folder = ROOT / 'public/art' / slug
    folder.mkdir(parents=True, exist_ok=True)
    if slot.startswith('clue') and not cut.get('photo'):
        src = f'/art/{slug}/{slot}.svg'
        try:
            w, h = strokes.draw(img, ROOT / ('public' + src), **{k: cut[k] for k in ('colors', 'chalk', 'white', 'crayon', 'crayons', 'ink', 'reach', 'close', 'smooth', 'erase') if k in cut})
        except ValueError:
            return slug, slot, None
    else:
        img.thumbnail((720, 720))
        w, h = img.size
        src = f'/art/{slug}/{slot}-video.webp'
        img.save(ROOT / ('public' + src), quality=86, method=6)
    pic = {'src': src, 'w': w, 'h': h, 'file': cut['file']}
    if slot.startswith('clue'):
        pic['color'] = True
    return slug, slot, pic


def main():
    base = os.environ['VIDEO_BASE']
    if not base.startswith(('http://', 'https://')):
        raise ValueError(f'VIDEO_BASE must be an http(s) URL: {base}')
    cuts = json.loads((ROOT / 'scripts/video.json').read_text())
    done = json.loads(DONE.read_text()) if DONE.exists() else {}
    # an argument is an episode, or episode/slot for one picture
    jobs = [(slug, slot, cut) for slug, _, only in (arg.partition('/') for arg in sys.argv[1:] or cuts)
            if slug in cuts for slot, cut in cuts[slug].items() if only in ('', slot)]
    (ROOT / '.cache').mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=ROOT / '.cache') as tmp, concurrent.futures.ProcessPoolExecutor(5) as pool:
        for slug, slot, pic in pool.map(make, [(base, tmp, n, *job) for n, job in enumerate(jobs)]):
            if pic:
                done.setdefault(slug, {})[slot] = pic
            else:
                print('could not cut', slug, slot)
    DONE.write_text(json.dumps(done, indent=1, ensure_ascii=False) + '\n')
    path = ROOT / 'src/data/art.json'
    path.write_text(json.dumps(lay_over(json.loads(path.read_text())), indent=1, ensure_ascii=False) + '\n')


if __name__ == '__main__':
    main()
