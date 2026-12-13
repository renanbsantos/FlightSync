"""Check scene matches against full-rate original footage on both cameras."""
from concurrent.futures import ThreadPoolExecutor
from fractions import Fraction

import av
from av.codec.hwaccel import HWAccel
from av.video.reformatter import VideoReformatter
import numpy as np

from resolve_xml import probe
from signal_cache import cached


def _window(path, center, hw):
    rows = []
    with av.open(str(path), hwaccel=hw) as media:
        stream = media.streams.video[0]
        base = stream.start_time or 0
        media.seek(base + int(max(0, center-2)/stream.time_base), stream=stream)
        scaler = VideoReformatter()
        for frame in media.decode(video=0):
            if frame.pts is None:
                continue
            delta = float((frame.pts-base)*stream.time_base)-center
            if delta < -2:
                continue
            if delta >= 2:
                break
            image = scaler.reformat(frame,width=64,height=48,format="gray",threads=1)
            crop = image.to_ndarray()[6:-6,8:-8]
            grid = crop.reshape(6,6,8,6).mean((1,3)).ravel()
            rows.append(np.r_[delta,(grid-grid.mean())/(grid.std()+10)])
    return np.asarray(rows, dtype=float).reshape(-1,49)


def window(path, center):
    def decode():
        for device in ("cuda", "d3d11va", None):
            try:
                hw = HWAccel(device,allow_software_fallback=False) if device else None
                data = _window(path,center,hw)
                if len(data):
                    return data
            except (av.error.FFmpegError, OSError, RuntimeError, ValueError, NotImplementedError):
                continue
        return np.empty((0,49))
    return cached(path,("original",center),decode)


def correction(x,y,rate):
    x = x[np.abs(x[:,0])<1.5]
    if min(len(x),len(y))<40 or np.ptp(x[:,0])<2.8 or np.ptp(y[:,0])<3.8:
        return None
    u = x[:,1:]-x[:,1:].mean(0)
    scores = []
    for lag in range(-15,16):
        times = x[:,0]*rate + lag/60
        idx = np.searchsorted((y[1:,0]+y[:-1,0])/2,times)
        v = y[idx,1:]
        v = v-v.mean(0)
        scores.append((u*v).sum()/np.sqrt((u*u).sum()*(v*v).sum()+1e-9))
    k = int(np.argmax(scores))
    if scores[k]<.30 or k in (0,30) or scores[k]-max(scores[0],scores[-1])<.05:
        return None
    return k-15


def refine(group,dvr,fit):
    lengths = [float(Fraction(probe(p)[0]["duration"])) for p in group]
    verified = fit["verified"]
    points = np.unique(np.linspace(0,len(verified)-1,min(6,len(verified)),dtype=int))
    checks = []
    with ThreadPoolExecutor(1) as pool:
        for i in points:
            at = verified[i]
            local = at/60
            for p,duration in zip(group,lengths):
                if local < duration:
                    break
                local -= duration
            if not 2 < local < duration-2:
                continue
            task = pool.submit(window,dvr,(at-fit["lag"])*fit["rate"]/60)
            shift = correction(window(p,local),task.result(),fit["rate"])
            if shift is not None:
                checks.append((at,shift))
    if len(checks)<3:
        return fit
    t,delta = np.array(checks).T
    keep = np.abs(delta-np.median(delta))<=3
    if keep.sum()<3:
        return fit
    slope, intercept = 0.,np.median(delta[keep])
    if np.ptp(t[keep])>=90*60 and keep.sum()>=4:
        slope, intercept = np.polyfit(t[keep],delta[keep],1)
    rate = float(fit["rate"]+slope)
    lag = round((fit["lag"]*fit["rate"]-intercept)/rate)
    if abs(rate-1)>.003 or abs(lag-fit["lag"])>12:
        return fit
    return dict(fit,lag=lag,rate=rate,checks=checks)
