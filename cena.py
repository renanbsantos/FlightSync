import numpy as np
import av
from av.codec.hwaccel import HWAccel, hwdevices_available


def signature(path,language="pt",accelerate=False):
    if accelerate:
        devices = hwdevices_available()
        for device in ("cuda", "d3d11va"):
            if device not in devices:
                continue
            try:
                hardware = HWAccel(device, allow_software_fallback=False)
                return _decode(path, language, hardware)
            except (av.error.FFmpegError, OSError, RuntimeError, ValueError, NotImplementedError):
                # Restart from frame zero if hardware decoding fails midstream.
                continue
    return _decode(path, language, None)


def _decode(path, language, hardware):
    scaler = av.video.reformatter.VideoReformatter()
    values=[]
    with av.open(str(path), hwaccel=hardware) as container:
        stream=container.streams.video[0]
        if hardware is None:
            stream.codec_context.thread_type="AUTO"
        target=0
        origin=None
        for frame in container.decode(stream):
            if frame.time is None:
                continue
            if origin is None:
                origin=frame.time
            if frame.time-origin+0.001 < target/15:
                continue
            small=scaler.reformat(frame,width=32,height=24,format="gray",threads=1)
            values.append(small.to_ndarray())
            target+=1
    if not values:
        raise ValueError(f"No frames in {path}" if language=="en" else f"Sem imagens em {path}")
    frames=np.array(values,dtype=float)
    x = frames[:,3:21,4:28].reshape(-1,6,3,8,3).mean((2,4)).reshape(-1,48)
    x = (x-x.mean(1,keepdims=True))/(x.std(1,keepdims=True)+10)
    return x

def compare(x,y):
    n,m = len(x),len(y)
    if min(n,m)<225: return
    size = 1 << (n+m-2).bit_length()
    x = x-x.mean(0)
    y = y-y.mean(0)
    cross = np.fft.irfft((np.fft.rfft(x,size,axis=0)*np.fft.rfft(y[::-1],size,axis=0)).sum(1),size)
    minimum = max(225,min(n,m)//2)
    lags = np.arange(minimum-m,n-minimum+1)
    a,b = np.maximum(lags,0),np.maximum(-lags,0)
    length = np.minimum(n-a,m-b)
    def energy(z,i):
        s = np.r_[0.,(z*z).sum(1).cumsum()]
        return s[i+length]-s[i]
    score = cross[lags+m-1]/np.sqrt(energy(x,a)*energy(y,b)+1e-7)
    k = score.argmax()
    return round(float(score[k]),3),round(float(score[k]-score[abs(lags-lags[k])>15].max(initial=0)),3),int(lags[k])*4

def verify(x, y, lag):
    # Estimate camera clock drift from independent windows.
    positions = []
    for start in range(max(0,lag//4), min(len(x),len(y)+lag//4)-224,225):
        at = start-lag//4
        lo,hi = max(0,at-20),min(len(y),at+245)
        result = compare(x[start:start+225],y[lo:hi])
        if not result:
            continue
        score, gap, shift = result
        delta = shift+4*(start-lo)
        if score>.22 and abs(delta-lag)<30:
            positions.append(((start+112)*4,delta))
    if len(positions)<3:
        return None
    times, offsets = np.array(positions).T
    slope, intercept = np.polyfit(times,offsets,1)
    keep = abs(offsets-(slope*times+intercept))<=5
    if keep.sum()<3:
        return None
    slope, intercept = np.polyfit(times[keep],offsets[keep],1)
    if abs(slope)>.003:
        return None
    # offsets = HD-DVR = slope*HD+intercept, so DVR = (HD-intercept/rate)*rate,
    # the form used by refine and the timeline export.
    rate = 1-slope
    return dict(lag=round(float(intercept/rate)), rate=float(rate),
                verified=[int(t) for t in times[keep]])


