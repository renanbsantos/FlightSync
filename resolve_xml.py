from layouts import SIZES, MODES, geometry
"""Side-by-side FCPXML timelines, no media copies.

Resolve model, measured on imported timelines: on the 60 fps timeline every clip
is conformed to its nominal rate (29.97 -> 30, 59.94 -> 60) and plays frame for
frame, so a 29.97 fps clip shows one source frame per two timeline frames and runs
0.1 % faster than real time. Resolve also turns FCPXML times into source frames at
that nominal rate, timecode included. Source positions below are therefore written
as (timecode frames + frame index) / nominal rate, and the DVR follows the action
camera's real time through short normal-speed runs.
"""
from dataclasses import dataclass
from pathlib import Path
from functools import lru_cache
from fractions import Fraction
import re
import av
import xml.etree.ElementTree as ET

add = ET.SubElement


def timecode(text, rate):
    """Frame count of an embedded "HH:MM:SS:FF" timecode (0 without one).

    Cameras such as GoPro store a time-of-day timecode. Resolve links FCPXML clips
    through it, so source times must include it."""
    found = re.fullmatch(r"(\d+):(\d+):(\d+)([:;.,])(\d+)", (text or "").strip())
    if not found or not rate:
        return 0
    h, m, s, separator, f = found.groups()
    h, m, s, f = map(int, (h, m, s, f))
    nominal = round(Fraction(str(rate)))
    frames = ((h*60+m)*60+s)*nominal+f
    if separator in ";," and nominal in (30, 60):
        minutes = h*60+m
        frames -= nominal//15*(minutes-minutes//10)
    return frames


@lru_cache(None)
def probe(path):
    with av.open(str(path)) as source:
        v=source.streams.video[0]
        duration = v.duration*v.time_base if v.duration else Fraction(source.duration,av.time_base)
        rate = v.average_rate or v.guessed_rate
        tags = [v.metadata.get("timecode"), *(s.metadata.get("timecode") for s in source.streams),
                source.metadata.get("timecode")]
        video=dict(width=v.width,height=v.height,duration=str(duration),
                   r_frame_rate=str(rate),frames=str(v.frames or 0),
                   timecode=str(timecode(next((t for t in tags if t), None), rate)))
        audio=None
        if source.streams.audio:
            a=source.streams.audio[0]
            audio=dict(channels=a.channels,sample_rate=str(a.rate))
        return video,audio


def time(frames):
    return str(Fraction(frames,60))+"s"


@dataclass
class Source:
    path: str
    video: dict
    audio: dict
    fps: Fraction       # real frame rate
    nominal: int        # rate Resolve conforms the clip to
    seconds: Fraction   # real duration
    frames: int
    tc: int             # timecode of the first frame, in frames

    def at(self, index):
        """FCPXML source time of a frame index, as Resolve reads it."""
        return str(Fraction(self.tc+index, self.nominal))+"s"


def source(path):
    video, audio = probe(path)
    fps = Fraction(video["r_frame_rate"])
    seconds = Fraction(video["duration"])
    frames = int(video.get("frames") or 0) or int(seconds*fps)
    frames = min(frames, int(seconds*fps+Fraction(1,2)))
    return Source(str(path), video, audio, fps, max(1, round(fps)), seconds, frames,
                  int(video.get("timecode") or 0))


@dataclass
class Clip:
    source: Source
    start: int      # timeline frame within the job
    index: int      # first source frame
    length: int     # timeline frames
    real: Fraction  # real seconds of the file's first frame within the camera's recording

    def shown(self, t):
        """Source frame shown at timeline frame t (fractional for clips below 60 fps)."""
        return self.index + Fraction((t-self.start)*self.source.nominal, 60)


def action_clips(files, skip, length):
    """Action camera clips for `length` timeline frames from `skip` sixtieths of real time."""
    clips, t, real = [], 0, Fraction(0)
    local = Fraction(skip, 60)
    for path in files:
        src = source(path)
        if local >= src.seconds:
            local -= src.seconds
            real += src.seconds
            continue
        index = max(0, round(local*src.fps))
        count = min(length-t, (src.frames-index)*60//src.nominal)
        if count <= 0:
            break
        clips.append(Clip(src, t, index, count, real))
        t += count
        real += src.seconds
        local = Fraction(0)
        if t == length:
            break
    return clips


def follow(sources, target, first, last):
    """Normal-speed runs of the second camera over timeline frames first..last-1.

    target(t) is the wanted position in real sixtieths of a second of the second
    camera. A run continues while the frame it shows stays within half a source frame
    of that position; it stops at the end of the footage."""
    bases, real = [], Fraction(0)
    for src in sources:
        bases.append(real)
        real += src.seconds
    runs, run = [], None
    for t in range(first, last):
        wanted = target(t)/60
        k = 0
        while k < len(sources)-1 and wanted >= bases[k+1]:
            k += 1
        src, base = sources[k], bases[k]
        exact = (wanted-base)*src.fps
        if exact >= src.frames-.5 and k == len(sources)-1:
            break
        if run and run.source is src:
            shown = run.shown(t)
            if abs(shown-exact) <= .5+1e-9 and shown < src.frames:
                run.length += 1
                continue
        run = Clip(src, t, min(max(0, round(exact)), src.frames-1), 1, base)
        runs.append(run)
    return runs


def plan(job):
    """Action camera clips and the second camera's runs, both in timeline frames."""
    hd, dvr = job["tracks"]["HD"], job["tracks"]["DVR"]
    fit = dvr.get("fit") or {}
    rate = fit.get("rate", 1)
    clips = action_clips(hd["files"], hd["skip"], job["frames"])
    second = [source(p) for p in dvr["files"]]
    length = sum(c.length for c in clips)
    owner = {}
    for c in clips:
        for t in range(c.start, c.start+c.length):
            owner[t] = c

    def target(t):
        c = owner[t]
        real = c.real + c.shown(t)/c.source.fps
        # DVR = (HD - lag) * rate; skip on each side already holds max(0, ±lag).
        return float((real*60 - hd["skip"] + dvr["skip"])*rate)

    runs = []
    for c in clips:
        part = follow(second, target, c.start, c.start+c.length)
        runs.extend((c, r) for r in part)
        if not part or part[-1].start+part[-1].length < c.start+c.length:
            length = part[-1].start+part[-1].length if part else c.start
            break
    # Trim both lanes to the shared length.
    clips = [c for c in clips if c.start < length]
    if clips:
        clips[-1].length = min(clips[-1].length, length-clips[-1].start)
    runs = [(c, r) for c, r in runs if r.start < length]
    if runs:
        last = runs[-1][1]
        last.length = min(last.length, length-last.start)
    return clips, runs, length


def segments(first, last, skip, rate, fps=60, limit=None):
    """Runs (timeline frame, source frame, timeline frames) for a single file whose
    wanted position at timeline frame t is (skip+t)*rate sixtieths of a second."""
    fps = Fraction(fps)
    frames = limit or 10**9
    src = Source("", {}, None, fps, max(1, round(fps)), frames/fps, frames, 0)
    runs = follow([src], lambda t: (skip+t)*rate, first, last)
    return [(r.start, r.index, r.length) for r in runs]


def write(folder, jobs, name, mode, ratio, language="pt"):
    xml = ET.Element("fcpxml",version="1.9")
    resources = add(xml,"resources")
    w,h=SIZES[ratio]
    add(resources,"format",id="r1",width=str(w),height=str(h),frameDuration="1/60s")
    project = add(add(add(xml,"library"),"event",name="FlightSync"),"project",name=name)
    total = sum(job["frames"] for job in jobs)+60*(len(jobs)-1)
    seq = add(project,"sequence",format="r1",duration=time(total),tcStart="0s",
              tcFormat="NDF",audioLayout="stereo",audioRate="48k")
    spine = add(seq,"spine")
    refs = {}

    def asset(src):
        if src.path not in refs:
            fmt = f"r{len(refs)*2+2}"
            refs[src.path] = f"r{len(refs)*2+3}"
            add(resources,"format",id=fmt,width=str(src.video["width"]),height=str(src.video["height"]),
                frameDuration=str(1/src.fps)+"s")
            item = add(resources,"asset",id=refs[src.path],name=Path(src.path).name,
                       start=src.at(0),duration=str(Fraction(src.frames,src.nominal))+"s",
                       hasVideo="1",format=fmt)
            if src.audio:
                item.attrib.update(hasAudio="1",audioSources="1",audioChannels=str(src.audio["channels"]),
                                   audioRate=src.audio["sample_rate"])
            add(item,"media-rep",kind="original-media",src=Path(src.path).as_uri())
        return refs[src.path]

    def place(clip, lane, src):
        placement = geometry(mode,ratio,lane,src.video)
        if placement:
            x,y,scale=placement
            add(clip,"adjust-conform",type="fit")
            add(clip,"adjust-transform",position=f"{x:.8f} {y:.8f}",
                scale=f"{scale:.9f} {scale:.9f}")
        if lane==2 and src.audio:
            add(clip,"adjust-volume",amount="-96dB")

    cursor = 0
    for index,job in enumerate(jobs):
        if index:
            add(spine,"gap",name="Interval" if language=="en" else "Intervalo",offset=time(cursor),start="0s",duration="1s")
            cursor += 60
        clips, runs, length = plan(job)
        if length < job["frames"]:
            raise ValueError(f"missing {job['frames']-length} frames" if language=="en" else f"faltam {job['frames']-length} quadros")
        parents = {}
        for c in clips:
            src = c.source
            parent = add(spine,"asset-clip",ref=asset(src),name=Path(src.path).name,
                         offset=time(cursor+c.start),start=src.at(c.index),duration=time(c.length))
            place(parent,1,src)
            parents[id(c)] = parent
        for c,r in runs:
            src = r.source
            # Connected clips are placed in the parent's source time.
            offset = Fraction(c.source.tc+c.index,c.source.nominal)+Fraction(r.start-c.start,60)
            child = add(parents[id(c)],"asset-clip",ref=asset(src),name=Path(src.path).name,lane="1",
                        offset=str(offset)+"s",start=src.at(r.index),duration=time(r.length))
            place(child,2,src)
        cursor += length
    ET.indent(xml)
    output = folder/(name+".fcpxml")
    output.write_bytes(b'<?xml version="1.0" encoding="UTF-8"?>\n<!DOCTYPE fcpxml>\n'+ET.tostring(xml,encoding="utf-8"))
    print(output)


def projects(folder,jobs,mode="PiP",ratio="1:1",camera="DVR",language="pt"):
    pairs = [dict(j) for j in jobs if "DVR" in j["tracks"]]
    for j in pairs:
        j["frames"] = plan(j)[2]
    pairs = [j for j in pairs if j["frames"] > 0]
    for layout in (MODES if mode=="Todos" else [mode]):
        label = "Side_by_Side" if language=="en" and layout=="Lado a lado" else MODES[layout]
        suffix=f"{label}_{ratio.replace(':','x')}_{camera}"
        write(folder,pairs,"FPV_"+suffix,layout,ratio,language)
        for j in pairs:
            (folder/j["folder"]).mkdir(exist_ok=True)
            write(folder/j["folder"],[j],j["folder"]+"_"+suffix,layout,ratio,language)
