"""Calibrate inventory slots from a local opt-in Tab capture, or replay a session."""
import argparse
from datetime import datetime
import json
from pathlib import Path

from PIL import Image
from aura.perception.equipment import EquipmentReader, default_layout


def replay(folder, profile, player=None):
    reader = None
    calibration = json.loads(profile.read_bytes()).get("calibration",{}) if profile else {}
    if not player and calibration.get("session")==folder.name:
        player=calibration["player"]
    rows = []
    start = None
    for path in sorted(folder.glob("*.webp")):
        meta=json.loads(path.with_suffix(".json").read_bytes())
        if meta["source"]!="foreground_deadlock" or meta["session"]!=folder.name:
            raise ValueError("Mismatched session metadata")
        if reader is None:
            reader=EquipmentReader(player or meta["hero"],profile)
        stamp=datetime.fromisoformat(meta["utc"]).timestamp()
        if start is None:
            start=stamp
        now=stamp-start
        if rows and now-rows[-1]["seconds"]>1.2:
            reader.clear()
        with Image.open(path) as image:
            reader.observe(image,meta.get("tab_held",False),now,meta["frame"])
        latest = reader.previous
        hits = list(latest[2].values()) if latest and latest[1]==now else []
        rows.append(dict(detections=hits,frame=meta["frame"],seconds=now,tab=meta.get("tab_held"),
                         confirmed=reader.snapshot(now)))
    if not rows:
        raise ValueError("No saved frames")
    out=Path("data/validation/perception")/datetime.now().strftime("equipment-%Y%m%d-%H%M%S.json")
    out.parent.mkdir(parents=True,exist_ok=True)
    out.write_text(json.dumps(dict(session=folder.name,player=reader.player,recorded_hero=meta["hero"],frames=rows),indent=2))
    print(out, len(rows),"frames,",sum(bool(r["confirmed"]) for r in rows),"with cached detections")


def calibrate(path, profile):
    import tkinter as tk
    from tkinter import messagebox, ttk
    from PIL import ImageTk
    if profile.exists():
        raise FileExistsError("Choose a fresh profile file")
    image=Image.open(path).convert("RGB")
    layout=default_layout()
    if list(image.size)!=layout["size"]:
        layout.update(size=list(image.size),hud=[])
    window=tk.Tk()
    window.title("AURA | Scoreboard calibration")
    scale=min(1,(window.winfo_screenwidth()-90)/image.width,(window.winfo_screenheight()-200)/image.height)
    photo=ImageTk.PhotoImage(image.resize(tuple(round(n*scale) for n in image.size)))
    canvas=tk.Canvas(window,width=photo.width(),height=photo.height(),highlightthickness=0)
    canvas.pack()
    canvas.create_image(0,0,anchor="nw",image=photo)
    mode=tk.StringVar(value="A")
    status=tk.StringVar()
    actions=[]
    points=[]
    def refresh():
        canvas.delete("region")
        layout["board"]=[]
        for kind,box in actions:
            if kind in ("A","B"):
                layout["board"].append(dict(side=kind,portrait=box,slots=[]))
            else:
                layout["board"][-1]["slots"].append(box)
            canvas.create_rectangle(*(n*scale for n in box),outline="#ffcf61" if kind!="slot" else "#45ffe5",tags="region")
        status.set(f"{len(layout['board'])} portraits. Drag a portrait on side A or B, then draw its item slots. Repeat for each hero.")
    def press(event):
        points[:]=[event.x,event.y]
    def release(event):
        if not points or (not actions and mode.get()=="slot"):
            return
        x,y=points
        box=[round(n/scale) for n in (min(x,event.x),min(y,event.y),max(x,event.x),max(y,event.y))]
        if not (0<=box[0]<box[2]-5<image.width-4 and 0<=box[1]<box[3]-5<image.height-4):
            return
        actions.append((mode.get(),box))
        mode.set("slot")
        refresh()
    def undo():
        if actions:
            mode.set(actions.pop()[0])
            refresh()
    def save():
        if (set(r["side"] for r in layout["board"])!={"A","B"}
                or not all(r["slots"] for r in layout["board"])):
            messagebox.showerror("Incomplete","Add both sides and at least one slot per portrait.")
            return
        profile.parent.mkdir(parents=True,exist_ok=True)
        with profile.open("x") as f:
            json.dump(layout,f,indent=2)
        window.destroy()
    canvas.bind("<Button-1>",press)
    canvas.bind("<ButtonRelease-1>",release)
    ttk.Label(window,textvariable=status).pack()
    bar=ttk.Frame(window)
    bar.pack()
    for kind,label in (("A","Side A portrait"),("B","Side B portrait"),("slot","Item slot")):
        ttk.Radiobutton(bar,text=label,variable=mode,value=kind).pack(side="left")
    ttk.Button(bar,text="Undo",command=undo).pack(side="left")
    ttk.Button(bar,text="Save profile",command=save).pack(side="left")
    refresh()
    window.mainloop()


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("mode",choices=["calibrate","replay"])
    parser.add_argument("source",type=Path)
    parser.add_argument("--profile",type=Path)
    parser.add_argument("--player-hero",help="Override incorrect capture metadata during replay")
    args=parser.parse_args()
    if args.mode=="calibrate" and not args.profile:
        parser.error("Provide --profile for the new layout")
    if args.mode=="calibrate":
        calibrate(args.source,args.profile)
    else:
        replay(args.source,args.profile,args.player_hero)
