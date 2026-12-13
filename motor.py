from concurrent.futures import ThreadPoolExecutor
from threading import Lock
import os
from signal_cache import cached
from refine import refine
from pathlib import Path
from datetime import datetime
from fractions import Fraction
from tempfile import mkdtemp

import av
import numpy as np

from languages import translate
import som
from cena import signature, compare, verify
from resolve_xml import probe, projects

EXT = {".mov", ".mp4", ".avi", ".mkv", ".mts", ".m4v", ".ts"}


def groups(hd):
    # Merge only sequential camera chapters with contiguous timestamps.
    result = []
    previous_end = None
    for p in sorted(hd):
        with av.open(str(p)) as source:
            stamp = source.metadata.get("creation_time")
        start = datetime.fromisoformat(stamp).timestamp() if stamp else None
        previous = result[-1][-1] if result else None
        if (previous and previous_end and start and abs(start-previous_end)<1.1
                and p.parent==previous.parent and p.stem.startswith("DJI_")
                and p.stem[4:].isdigit() and previous.stem[4:].isdigit()
                and int(p.stem[4:])==int(previous.stem[4:])+1):
            result[-1].append(p)
        else:
            result.append([p])
        previous_end = start+float(Fraction(probe(p)[0]["duration"])) if start else None
    return result


def run(hd,dvr,destination,progress=print,mode="PiP",ratio="1:1",camera="DVR",language="pt"):
    def tr(text):
        return translate(language,text)
    probe.cache_clear()
    hd,dvr = set(map(Path,hd)),set(map(Path,dvr))
    if not hd or not dvr or hd & dvr:
        raise ValueError(tr("Escolha arquivos diferentes para a câmera e os óculos."))
    done=0
    lock=Lock()
    def read(p, secondary=False):
        nonlocal done
        with lock:
            done+=1
            progress(f"{done}/{len(hd)+len(dvr)}  •  {p.name}")
        if camera=="Stickcam":
            return cached(p,"audio",lambda: som.sound(p,language))
        return cached(p,"scene",lambda: signature(p,language,accelerate=secondary))

    sources=[]
    # Decode DVR on the GPU alongside CPU decoding of DJI proxies.
    workers = 2 if camera=="DVR" and (os.cpu_count() or 1)>=8 else 1
    order = sorted(dvr,key=lambda p:p.stat().st_size,reverse=True)
    with ThreadPoolExecutor(max_workers=workers) as pool:
        second={d:pool.submit(read,d,True) for d in order}
        try:
            for group in groups(hd):
                if camera=="Stickcam":
                    sources.append((group,np.concatenate([read(p) for p in group])))
                    continue
                proxies=[p.with_suffix(".LRF") for p in group]
                sources.append((group,np.vstack([read(q if q.exists() else p)
                                                 for p,q in zip(group,proxies)])))
        except Exception:
            for task in second.values():
                task.cancel()
            raise
    jobs=[]
    used=set()
    for d in sorted(second):
        y=second[d].result()
        matches=[]
        for group,x in sources:
            if camera=="Stickcam":
                fit=som.match(x,y)
                if fit:
                    matches.append((group,fit))
                continue
            result=compare(x,y)
            if result and result[0]>=.24 and result[1]>=.10:
                fit=verify(x,y,result[2])
                if fit:
                    matches.append((group,fit))
        if len(matches)!=1:
            continue
        group,fit=matches[0]
        if camera=="DVR":
            progress(("Checking originals: " if language=="en" else "Conferindo originais: ")+d.name)
            fit=refine(group,d,fit)
        a,b=max(0,fit["lag"]),max(0,-fit["lag"])
        duration=lambda p: float(Fraction(probe(p)[0]["duration"]))
        n=min(sum(int(duration(p)*60) for p in group)-a,int(duration(d)*60/fit["rate"])-b)
        if n<=0:
            continue
        jobs.append(dict(folder=f"{tr('Voo')}_{len(jobs)+1:03}",frames=n,tracks={
            "HD":dict(files=list(map(str,group)),skip=a),
            "DVR":dict(files=[str(d)],skip=b,fit=fit)}))
        used.update([*group,d])
    if not jobs:
        if camera=="Stickcam":
            raise ValueError(tr("Nenhum áudio em comum confirmado. Use gravações com pelo menos 10 segundos de som compartilhado."))
        raise ValueError(tr("Nenhum par confirmado. Use vídeos com pelo menos 45 segundos de cenas em comum."))
    out=Path(mkdtemp(prefix="FlightSync_",dir=destination))
    projects(out,jobs,mode,ratio,camera,language)
    lines=[f"{camera} | {tr(mode)} | {ratio}"]
    for job in jobs:
        tracks=job["tracks"]
        fit=tracks["DVR"]["fit"]
        lines.append(job["folder"]+"   "+" + ".join(Path(f).name for t in tracks.values() for f in t["files"]))
        if "verified" not in fit:
            lines.append(f"Audio offset: {fit['lag']/60:.3f} s." if language=="en" else f"Sincronização por áudio. Diferença de {fit['lag']/60:.3f} s.")
            continue
        last=fit["verified"][-1]/60
        lines.append(f"Last visual match at {last:.1f} s on the action camera. Check the remaining footage." if language=="en" else f"Última confirmação na câmera aos {last:.1f} s. Confira o restante.")
    lines.append(tr("Sem par confirmado:"))
    lines.extend(p.name for p in sorted((hd|dvr)-used))
    (out/tr("Resumo.txt")).write_text("\n".join(lines),encoding="utf-8-sig")
    return out,len(jobs),len((hd|dvr)-used)
