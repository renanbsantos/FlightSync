import os
import queue
import sys
import threading
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from pathlib import Path
from languages import LANGUAGES, translate, load_language, save_language
from layouts import SIZES, MODES, geometry
from motor import run, EXT


def timelines(out):
    """FCPXML files of a result, whole-session timelines first, then one per flight."""
    return sorted(Path(out).rglob("*.fcpxml"), key=lambda p: (len(p.relative_to(out).parts), str(p)))


def write_result(path, out, n, left):
    """Tell the Resolve script which timelines to import."""
    lines = [f"FILE {p}" for p in timelines(out)] + [f"DONE {n} {left} {out}"]
    Path(path).write_text("\n".join(lines)+"\n", encoding="utf-8")


def window(resolve_result=None):
    root=tk.Tk()
    root.title("FlightSync v0.3.1 Beta  •  DaVinci Resolve")
    root.geometry("716x680")
    root.minsize(655,635)
    style=ttk.Style()
    style.configure("TButton",padding=7,font=("Segoe UI",10))
    style.configure("TLabel",font=("Segoe UI",10))
    frame=ttk.Frame(root,padding=24)
    frame.pack(fill="both",expand=True)
    frame.columnconfigure(0,weight=1)
    language = load_language()
    def tr(text):
        return translate(language, text)

    header = ttk.Frame(frame)
    header.grid(sticky="ew")
    ttk.Label(header,text="FlightSync",font=("Segoe UI Semibold",23)).pack(side="left")
    picker = ttk.Combobox(header, name="language", state="readonly", values=tuple(LANGUAGES), width=18)
    picker.current(list(LANGUAGES.values()).index(language))
    picker.pack(side="right")
    ttk.Label(header,text="Idioma").pack(side="right",padx=8)
    layouts = (*MODES, "Todos")
    last_result = None
    ttk.Label(frame,text="Sincronize os voos e abra as duas câmeras no DaVinci Resolve.").grid(sticky="w",pady=(0,18))
    selections=[[],[]]
    buttons=[]
    paths=[tk.StringVar(value="Nenhum vídeo selecionado") for _ in selections]
    destination=tk.StringVar(value=str(Path.home()))
    status=tk.StringVar(value="Os vídeos ficam no computador. O cache local acelera as próximas análises.")
    events=queue.Queue()
    result=[None]

    def select(i,folder):
        if folder:
            path=filedialog.askdirectory()
            if not path:
                return
            files=[p for p in Path(path).iterdir() if p.suffix.lower() in EXT and p.is_file()]
        else:
            files=list(map(Path,filedialog.askopenfilenames(filetypes=[(tr("Vídeos")," ".join("*"+s for s in sorted(EXT)))])))
            if not files:
                return
        selections[i]=files
        refresh_path(i)
        start.configure(state="normal" if all(selections) else "disabled")

    for i,title in enumerate(("1   Câmera do drone","2   Segunda câmera")):
        row=ttk.Frame(frame)
        row.grid(sticky="ew",pady=8)
        row.columnconfigure(0,weight=1)
        ttk.Label(row,text=title,font=("Segoe UI Semibold",12)).grid(row=0,column=0,sticky="w")
        ttk.Label(row,textvariable=paths[i],width=36).grid(row=1,column=0,sticky="w")
        for k,label in enumerate(("Vídeos…","Pasta…")):
            button=ttk.Button(row,text=label,command=lambda i=i,k=k:select(i,k))
            button.grid(row=0,column=k+1,rowspan=2,padx=3)
            buttons.append(button)

    def output():
        path=filedialog.askdirectory()
        if path:
            destination.set(path)

    panel=ttk.LabelFrame(frame,text=" 3   Projeto ",padding=10)
    panel.grid(sticky="ew",pady=6)
    camera=tk.StringVar(value="DVR")
    mode=tk.StringVar(value="PiP")
    ratio=tk.StringVar(value="1:1")
    menus=[picker]
    for i,(title,var,values) in enumerate([
            ("Segunda câmera",camera,("DVR","Stickcam")),
            ("Layout",mode,(*MODES,"Todos")),("Formato",ratio,tuple(SIZES))]):
        ttk.Label(panel,text=title).grid(row=i,column=0,sticky="w",padx=8)
        box=ttk.Combobox(panel,textvariable=var,state="readonly",values=values,width=19)
        box.grid(row=i,column=1,pady=5,padx=8)
        menus.append(box)
    canvas=tk.Canvas(panel,width=205,height=112,bg="#162534",highlightthickness=0)
    canvas.grid(row=0,column=2,rowspan=3,padx=16)
    def selected_layout():
        return next((key for key in layouts if mode.get()==tr(key)), "PiP")

    def preview(*args):
        canvas.delete("all")
        w,h=SIZES[ratio.get()]
        factor=min(192/w,104/h)
        w,h=w*factor,h*factor
        cx,cy=102,56
        canvas.create_rectangle(cx-w/2,cy-h/2,cx+w/2,cy+h/2,fill="black",outline="")
        if selected_layout() in ("Todos","Só sincronizar"):
            text="4 layouts" if selected_layout()=="Todos" else tr("2 faixas")
            canvas.create_text(cx,cy,text=text,fill="white",font=("Segoe UI",8))
            return
        for lane,aspect,color in [(1,4/3,"#4686B0"),(2,16/9,"#F4B95D")]:
            x,y,scale=geometry(selected_layout(),ratio.get(),lane,dict(width=aspect,height=1))
            x,y=cx+x*h/100,cy-y*h/100
            a=min(w,h*aspect)*scale/2
            b=a/aspect
            canvas.create_rectangle(max(cx-w/2,x-a),max(cy-h/2,y-b),min(cx+w/2,x+a),min(cy+h/2,y+b),fill=color,outline="")
            if a>20 and b>7:
                canvas.create_text(x,y,text="Action" if lane==1 else camera.get(),fill="white" if lane==1 else "black",font=("Segoe UI",7))
    for var in (mode,ratio,camera):
        var.trace_add("write",preview)
    preview()
    row=ttk.Frame(frame)
    row.grid(sticky="ew",pady=10)
    ttk.Label(row,text="4   Salvar em",font=("Segoe UI Semibold",12)).pack(anchor="w")
    button=ttk.Button(row,text="Alterar…",command=output)
    button.pack(side="right")
    buttons.append(button)
    ttk.Entry(row,textvariable=destination,state="readonly").pack(side="left",fill="x",expand=True,padx=(0,8))
    bar=ttk.Progressbar(frame,mode="indeterminate")
    bar.grid(sticky="ew",pady=12)
    ttk.Label(frame,textvariable=status,wraplength=600).grid(sticky="w")
    controls=ttk.Frame(frame)
    controls.grid(sticky="ew",pady=14)

    def poll():
        nonlocal last_result
        while not events.empty():
            kind,value=events.get()
            if kind=="progress":
                status.set(value)
                continue
            bar.stop()
            for menu in menus:
                menu.configure(state="readonly")
            for b in buttons:
                b.configure(state="normal")
            if kind=="error":
                status.set(tr("Não foi possível concluir a análise."))
                messagebox.showerror("FlightSync",value)
            else:
                result[0],n,left=value
                last_result = (n,left)
                refresh_status()
                show.configure(state="normal")
                if resolve_result:
                    # Opened from the Resolve script: hand over the timelines and close.
                    write_result(resolve_result,result[0],n,left)
                    root.destroy()
                    return
                os.startfile(result[0])
            return
        root.after(150,poll)

    def launch():
        nonlocal last_result
        last_result = None
        for b in buttons+[show]:
            b.configure(state="disabled")
        bar.start()
        status.set(tr("Preparando análise…"))
        dest=destination.get()
        options = (selected_layout(),ratio.get(),camera.get(),language)
        for menu in menus:
            menu.configure(state="disabled")
        def work():
            try:
                events.put(("done",run(*selections,dest,lambda text: events.put(("progress",text)),*options)))
            except Exception as e:
                events.put(("error",str(e)))
        threading.Thread(target=work,daemon=True).start()
        poll()

    start=ttk.Button(controls,text="Criar projetos",command=launch,state="disabled")
    start.pack(side="left")
    buttons.append(start)
    show=ttk.Button(controls,text="Abrir resultado",command=lambda:os.startfile(result[0]),state="disabled")
    show.pack(side="left",padx=10)
    def refresh_path(i):
        files = selections[i]
        if files:
            label = "Videos" if language=="en" else "Vídeos"
            paths[i].set(f"{label}: {len(files)}  •  {files[0].parent.name}")
        else:
            paths[i].set(tr("Nenhum vídeo selecionado"))

    def refresh_status():
        if last_result is None:
            status.set(tr("Os vídeos ficam no computador. O cache local acelera as próximas análises."))
        else:
            n,left = last_result
            status.set(f"Flights: {n} • Unmatched files: {left}. Import the .fcpxml file into Resolve."
                       if language=="en" else f"Voos: {n} • Arquivos sem par: {left}. Importe o .fcpxml no Resolve.")

    def static_labels(parent):
        for child in parent.winfo_children():
            if isinstance(child,(ttk.Label,ttk.Button,ttk.LabelFrame)) and not (
                    "textvariable" in child.keys() and str(child.cget("textvariable"))):
                yield child,child.cget("text")
            yield from static_labels(child)

    labels = list(static_labels(frame))
    def change_language(event=None):
        nonlocal language
        layout = selected_layout()
        language = LANGUAGES[picker.get()]
        for widget,key in labels:
            widget.configure(text=tr(key))
        menus[2].configure(values=[tr(key) for key in layouts])
        mode.set(tr(layout))
        for i in range(2):
            refresh_path(i)
        refresh_status()
        if event is not None:
            save_language(language)

    picker.bind("<<ComboboxSelected>>",change_language)
    change_language()
    root.update_idletasks()
    root.minsize(max(655,root.winfo_reqwidth()),max(635,root.winfo_reqheight()+25))
    return root


def cli(argv):
    """Headless run for the Resolve panel. Progress and results go to a UTF-8 status file,
    because the windowed executable has no console."""
    import argparse
    parser = argparse.ArgumentParser(prog="FlightSync")
    parser.add_argument("--run", action="store_true")
    parser.add_argument("--hd", required=True)
    parser.add_argument("--dvr", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--status", required=True)
    # ASCII aliases, because the Resolve panel launches through the ANSI code page.
    aliases = {"Stack": "Empilhado", "Side": "Lado a lado", "Sync": "Só sincronizar", "All": "Todos"}
    parser.add_argument("--mode", default="PiP", type=lambda m: aliases.get(m, m),
                        choices=(*MODES, "Todos"))
    parser.add_argument("--ratio", default="1:1", choices=tuple(SIZES))
    parser.add_argument("--camera", default="DVR", choices=("DVR", "Stickcam"))
    parser.add_argument("--language", default="pt", choices=tuple(LANGUAGES.values()))
    args = parser.parse_args(argv)
    with open(args.status, "w", encoding="utf-8", newline="\n") as status:
        def say(kind, text=""):
            status.write(f"{kind} {text}".rstrip().replace("\n", " ")+"\n")
            status.flush()
        try:
            def videos(folder):
                path = Path(folder).resolve()
                files = [path] if path.is_file() else [p for p in path.iterdir() if p.is_file()]
                return [p for p in files if p.suffix.lower() in EXT]
            out, n, left = run(videos(args.hd), videos(args.dvr), str(Path(args.out).resolve()), lambda text: say("PROGRESS", text),
                               args.mode, args.ratio, args.camera, args.language)
            for path in timelines(out):
                say("FILE", path)
            say("DONE", f"{n} {left} {out}")
        except Exception as e:
            say("ERROR", e)
            return 1
    return 0


if __name__=="__main__":
    if "--run" in sys.argv:
        sys.exit(cli(sys.argv[1:]))
    # --resolve RESULT: opened by the Resolve script, which imports the timelines afterwards.
    target = sys.argv[sys.argv.index("--resolve")+1] if "--resolve" in sys.argv[:-1] else None
    gui=window(target)
    if target:
        gui.title(gui.title()+"  •  Resolve")
        gui.attributes("-topmost",True)
        gui.after(800,lambda: gui.attributes("-topmost",False))
    if "--check" in sys.argv:
        gui.withdraw()
        gui.update()
        gui.destroy()
    else:
        gui.mainloop()
