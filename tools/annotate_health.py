"""Local visual review of health labels. Enter saves and advances. Arrows browse."""
import argparse
import tkinter as tk
from tkinter import ttk, messagebox
from PIL import Image, ImageTk
from build_health import ROOT, STATES, digest, identifier, read, region, validate, write


class Editor:
    def __init__(self, master, session, reviewer, box):
        self.master, self.reviewer = master, reviewer
        self.files = sorted((ROOT/"raw"/identifier(session)).glob("*.webp"))
        if not self.files:
            raise ValueError("No WebP frames in that session")
        self.path = ROOT/"annotations"/(session+".json")
        if self.path.exists():
            self.data = read(self.path)
            if box:
                raise ValueError("This session already has a calibration.")
        else:
            if not box:
                raise ValueError("New session requires --box LEFT TOP RIGHT BOTTOM in source pixels")
            with Image.open(self.files[0]) as image:
                size = image.size
            roi = [v/n for v,n in zip(box,size*2)]
            region(size,roi)
            self.data = dict(session=session, size=list(size), roi=roi, frames={})
        self.index = next((i for i,p in enumerate(self.files) if p.stem not in self.data["frames"]),0)
        master.title("AURA | Health annotation")
        body = ttk.Frame(master,padding=14)
        body.pack()
        self.title = ttk.Label(body,font=("Segoe UI",13,"bold"))
        self.title.grid(row=0,column=0,columnspan=4,sticky="w")
        self.scene = ttk.Label(body)
        self.scene.grid(row=1,column=0,columnspan=4,pady=10)
        self.detail = ttk.Label(body)
        self.detail.grid(row=1,column=4,padx=10)
        self.fields = {}
        for i,key in enumerate(("state","current","maximum","note")):
            ttk.Label(body,text=key.title()).grid(row=2,column=i,sticky="w")
            var = self.fields[key] = tk.StringVar()
            widget = (ttk.Combobox(body,values=STATES,state="readonly",textvariable=var)
                      if i==0 else ttk.Entry(body,textvariable=var,width=24 if i==3 else 12))
            widget.grid(row=3,column=i,sticky="ew",padx=3)
            if i==1:
                self.current=widget
        ttk.Button(body,text="Save and next",command=self.save).grid(row=3,column=4)
        ttk.Button(body,text="Previous",command=lambda:self.move(-1)).grid(row=4,column=0,pady=10)
        ttk.Button(body,text="Next",command=lambda:self.move(1)).grid(row=4,column=1)
        ttk.Label(body,text="Unreadable digits? Clear both values.").grid(row=4,column=2,columnspan=3)
        master.bind("<Return>",lambda event:self.save())
        master.bind("<Prior>",lambda event:self.move(-1))
        master.bind("<Next>",lambda event:self.move(1))
        self.show()

    def show(self):
        path = self.files[self.index]
        self.original = self.data["frames"].get(path.stem,{})
        self.sha = digest(path)
        if self.original and self.original["sha256"] != self.sha:
            raise ValueError("Frame changed since annotation")
        with Image.open(path) as image:
            if list(image.size) != self.data["size"]:
                raise ValueError("Recalibrate changed resolution")
            detail = image.crop(region(image.size,self.data["roi"]))
            image.thumbnail((690,430))
            detail.thumbnail((300,430))
            self.photos = ImageTk.PhotoImage(image), ImageTk.PhotoImage(detail)
        self.scene.configure(image=self.photos[0])
        self.detail.configure(image=self.photos[1])
        self.title.configure(text=f"Frame {path.stem}    {self.index+1}/{len(self.files)}    "
                                  f"Saved {len(self.data['frames'])}    {self.original.get('reviewer','')}")
        for k,v in self.fields.items():
            value = self.original.get(k,"unknown" if k=="state" else "")
            v.set("" if value is None else str(value))
        self.loaded = {k:v.get() for k,v in self.fields.items()}
        self.current.focus_set()
        self.current.selection_range(0,tk.END)

    def move(self, delta):
        if any(v.get()!=self.loaded[k] for k,v in self.fields.items()):
            if not messagebox.askyesno("Unsaved label","Discard this edit?"):
                return
        self.index = max(0,min(self.index+delta,len(self.files)-1))
        self.show()

    def save(self):
        try:
            label = dict(self.original,sha256=self.sha,reviewer=self.reviewer)
            for key,var in self.fields.items():
                value = var.get().strip()
                label[key] = (int(value) if value else None) if key in ("current","maximum") else value
            validate(label)
        except ValueError as error:
            messagebox.showerror("Invalid label",str(error))
            return
        self.data["frames"][self.files[self.index].stem] = label
        tmp = self.path.with_suffix(".tmp")
        write(tmp,self.data)
        tmp.replace(self.path)
        self.index = min(self.index+1,len(self.files)-1)
        self.show()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("session")
    parser.add_argument("--reviewer",required=True)
    parser.add_argument("--box",type=int,nargs=4)
    args = parser.parse_args()
    window = tk.Tk()
    Editor(window,args.session,args.reviewer,args.box)
    window.mainloop()
