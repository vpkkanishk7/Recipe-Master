import os
import json
import random
import urllib.request
from io import BytesIO
from datetime import datetime

import ttkbootstrap as tb
from ttkbootstrap.constants import *
import tkinter as tk
from tkinter import ttk, messagebox, filedialog, simpledialog, Toplevel
from tkinter.scrolledtext import ScrolledText
from PIL import Image, ImageTk

# Optional PDF export
try:
    from reportlab.lib.pagesizes import letter
    from reportlab.pdfgen import canvas as pdfcanvas
    REPORTLAB_AVAILABLE = True
except Exception:
    REPORTLAB_AVAILABLE = False

# ---------- Files ----------
RECIPES_FILE = "recipes.json"
FAV_FILE = "favorites.json"
COUNTS_FILE = "counts.json"
IMG_CACHE_DIR = "image_cache"

os.makedirs(IMG_CACHE_DIR, exist_ok=True)

# ---------- Helpers ----------
def load_json(path, default):
    if not os.path.exists(path):
        return default
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return default

def save_json(path, data):
    try:
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
    except Exception as e:
        messagebox.showerror("Save Error", f"Could not save {path}:\n{e}")

def get_image_thumbnail(url, size=(260,160)):
    """Download and cache image thumbnail. Returns PhotoImage or None"""
    if not url:
        return None
    try:
        # safe filename from url
        fname = os.path.join(IMG_CACHE_DIR, url.replace("://","_").replace("/","_"))
        if not os.path.exists(fname):
            raw = urllib.request.urlopen(url, timeout=6).read()
            with open(fname, "wb") as f:
                f.write(raw)
        img = Image.open(fname)
        img.thumbnail(size)
        return ImageTk.PhotoImage(img)
    except Exception:
        return None

def human_time_to_minutes(t):
    if not isinstance(t, str): return 0
    s = t.lower()
    mins = 0
    if "hr" in s or "hour" in s:
        parts = s.replace("hours","hr").replace("hour","hr").split()
        for i,p in enumerate(parts):
            if "hr" in p:
                try:
                    val = int(parts[i-1]); mins += val*60
                except: pass
    if "min" in s:
        parts = s.replace("minutes","min").replace("minute","min").split()
        for i,p in enumerate(parts):
            if "min" in p:
                try:
                    val = int(parts[i-1]); mins += val
                except: pass
    if mins == 0:
        nums = [int(x) for x in s.split() if x.isdigit()]
        if nums: mins = nums[0]
    return mins

# ---------- Load Data ----------
recipes = load_json(RECIPES_FILE, [])
favorites = load_json(FAV_FILE, [])
counts = load_json(COUNTS_FILE, {})  # name -> count

# Ensure fields
for r in recipes:
    r.setdefault("category","Uncategorized")
    r.setdefault("difficulty","Medium")
    r.setdefault("ingredients",[])
    r.setdefault("instructions",[])
    r.setdefault("time","0")
    r.setdefault("calories",0)
    r.setdefault("image","")

# ---------- Main App ----------
class RecipeApp:
    def __init__(self, root):
        self.root = root
        self.root.title("Recipe Master — All Features")
        self.root.geometry("1200x760")
        self.theme = "dark"  # start with dark theme; user can toggle
        self.view_mode = "list"  # or "grid"
        self.recent = []  # list of recipe names
        self.filtered = recipes[:]  # current list after search/filter
        self.image_thumbs = {}  # cache PhotoImage objects
        self.setup_ui()
        self.populate_list(self.filtered)

    def setup_ui(self):
        # top toolbar
        toolbar = ttk.Frame(self.root)
        toolbar.pack(fill="x", padx=8, pady=6)

        # Search
        ttk.Label(toolbar, text="🔎").pack(side="left")
        self.search_var = tk.StringVar()
        search_entry = ttk.Entry(toolbar, textvariable=self.search_var, width=30)
        search_entry.pack(side="left", padx=(2,8))
        self.search_var.trace_add("write", lambda *a: self.search_update())

        # Ingredient quick search button
        ttk.Button(toolbar, text="Ingredient Search", command=self.ingredient_search).pack(side="left", padx=4)

        # Filters
        categories = sorted({r.get("category","Uncategorized") for r in recipes})
        diffs = sorted({r.get("difficulty","Medium") for r in recipes})
        ttk.Label(toolbar, text="Category:").pack(side="left", padx=(12,4))
        self.cat_var = tk.StringVar(value="All")
        ttk.Combobox(toolbar, values=["All"]+categories, textvariable=self.cat_var, width=18).pack(side="left")
        ttk.Label(toolbar, text="Difficulty:").pack(side="left", padx=(12,4))
        self.diff_var = tk.StringVar(value="All")
        ttk.Combobox(toolbar, values=["All"]+diffs, textvariable=self.diff_var, width=12).pack(side="left")

        # calories/time filters
        ttk.Label(toolbar, text="Max Calories:").pack(side="left", padx=(12,4))
        self.max_cal_var = tk.StringVar(value="")
        ttk.Entry(toolbar, textvariable=self.max_cal_var, width=8).pack(side="left")
        ttk.Label(toolbar, text="Max Time (min):").pack(side="left", padx=(12,4))
        self.max_time_var = tk.StringVar(value="")
        ttk.Entry(toolbar, textvariable=self.max_time_var, width=8).pack(side="left")

        ttk.Button(toolbar, text="Apply Filters", command=self.apply_filters).pack(side="left", padx=8)
        ttk.Button(toolbar, text="Reset", command=self.reset_filters).pack(side="left")
        ttk.Separator(toolbar, orient="vertical").pack(side="left", padx=8, fill="y")

        # view mode toggles
        ttk.Button(toolbar, text="List View", command=lambda:self.set_view("list")).pack(side="left", padx=4)
        ttk.Button(toolbar, text="Grid View", command=lambda:self.set_view("grid")).pack(side="left", padx=4)

        # random / favorites / add / edit / delete
        ttk.Button(toolbar, text="Random Recipe", command=self.random_recipe).pack(side="right", padx=6)
        ttk.Button(toolbar, text="Toggle Theme", command=self.toggle_theme).pack(side="right", padx=6)
        ttk.Button(toolbar, text="Favorites", command=self.show_favorites).pack(side="right", padx=6)
        ttk.Button(toolbar, text="Add Recipe", command=self.add_recipe).pack(side="right", padx=6)
        ttk.Button(toolbar, text="Edit Selected", command=self.edit_selected).pack(side="right", padx=6)
        ttk.Button(toolbar, text="Delete Selected", command=self.delete_selected).pack(side="right", padx=6)
        ttk.Button(toolbar, text="Export Selected", command=self.export_selected).pack(side="right", padx=6)

        # main panes
        main = ttk.Frame(self.root)
        main.pack(fill="both", expand=True, padx=8, pady=6)

        # left: results (list or grid) + recently viewed
        left = ttk.Frame(main, width=420)
        left.pack(side="left", fill="y", padx=(0,8))

        # listbox for list view
        ttk.Label(left, text="📜 Recipe List", font=("Segoe UI", 14, "bold")).pack(anchor="w", pady=(0, 4))
        self.listbox = tk.Listbox(left, font=("Segoe UI",12), height=28,width=40)
        self.listbox.pack(fill="both", expand=True, side="top")
        self.listbox.bind("<<ListboxSelect>>", lambda e: self.on_select())

        # grid canvas for grid view
        self.grid_canvas = tk.Canvas(left, height=520)
        self.grid_scroll = ttk.Scrollbar(left, orient="vertical", command=self.grid_canvas.yview)
        self.grid_container = ttk.Frame(self.grid_canvas)
        self.grid_canvas.create_window((0,0), window=self.grid_container, anchor="nw")
        self.grid_container.bind("<Configure>", lambda e: self.grid_canvas.configure(scrollregion=self.grid_canvas.bbox("all")))
        # initially hide grid_canvas
        self.grid_canvas.pack_forget(); self.grid_scroll.pack_forget()

        # recently viewed
        rv_frame = ttk.LabelFrame(left, text="Recently Viewed")
        rv_frame.pack(fill="x", pady=(6,0))
        self.recent_box = tk.Listbox(rv_frame, height=5)
        self.recent_box.pack(fill="x")
        self.recent_box.bind("<<ListboxSelect>>", lambda e: self.on_recent_select())

        # right: recipe detail viewer
        right = ttk.Frame(main)
        right.pack(side="left", fill="both", expand=True)

        self.detail_canvas = tk.Canvas(right)
        self.detail_scroll = ttk.Scrollbar(right, orient="vertical", command=self.detail_canvas.yview)
        self.detail_canvas.pack(side="left", fill="both", expand=True)
        self.detail_canvas.configure(yscrollcommand=self.detail_scroll.set)
        self.detail_scroll.pack(side="right", fill="y")

        self.detail_frame = ttk.Frame(self.detail_canvas)
        self.detail_canvas.create_window((0,0), window=self.detail_frame, anchor="nw")
        self.detail_frame.bind("<Configure>", lambda e: self.detail_canvas.configure(scrollregion=self.detail_canvas.bbox("all")))

        # bottom status
        self.status = tk.StringVar(value="Ready")
        statusbar = ttk.Label(self.root, textvariable=self.status, anchor="w")
        statusbar.pack(fill="x", side="bottom")

        # initialize theme
        self.apply_theme()

    # ---------- UI Actions ----------
    def apply_theme(self):
        if self.theme == "dark":
            tb.Style(theme="darkly")
            self.root.configure(bg="#2b2b2b")
        else:
            tb.Style(theme="flatly")
            self.root.configure(bg="#f7f7f7")

    def toggle_theme(self):
        self.theme = "light" if self.theme=="dark" else "dark"
        self.apply_theme()
        self.status.set(f"Theme: {self.theme}")

    def populate_list(self, items):
        # items: list of recipe dicts
        self.filtered = items[:]
        self.listbox.delete(0, "end")
        for r in items:
            display = f"{r.get('name')}  [{r.get('category')}]"
            self.listbox.insert("end", display)
        # repopulate grid if needed
        if self.view_mode == "grid":
            self.populate_grid(items)

    def populate_grid(self, items):
        # clear
        for w in self.grid_container.winfo_children():
            w.destroy()
        # create cards (2 columns)
        cols = 2
        thumb_size = (320, 180)
        for idx, r in enumerate(items):
            frm = ttk.Frame(self.grid_container, relief="raised", padding=6)
            frm.grid(row=idx//cols, column=idx%cols, padx=6, pady=6, sticky="nwes")
            # image
            url = r.get("image","")
            thumb = self.image_thumbs.get(url)
            if not thumb:
                thumb = get_image_thumbnail(url, size=(thumb_size[0], thumb_size[1]))
                self.image_thumbs[url] = thumb
            if thumb:
                lbl = ttk.Label(frm, image=thumb); lbl.image = thumb
                lbl.pack()
            else:
                ttk.Label(frm, text="(No image)", width=42).pack()
            ttk.Label(frm, text=r.get("name"), font=("Segoe UI", 12, "bold")).pack(anchor="w")
            ttk.Label(frm, text=", ".join(r.get("ingredients", [])[:4]) + ("..." if len(r.get("ingredients",[]))>4 else "")).pack(anchor="w")
            ttk.Button(frm, text="View", command=lambda rr=r: self.show_detail(rr)).pack(pady=(6,0))

    def set_view(self, mode):
        self.view_mode = mode
        if mode == "grid":
            self.listbox.pack_forget()
            self.grid_canvas.pack(fill="both", expand=True)
            self.grid_scroll.pack(side="right", fill="y")
            self.populate_grid(self.filtered)
        else:
            self.grid_canvas.pack_forget()
            self.grid_scroll.pack_forget()
            self.listbox.pack(fill="both", expand=True)

    def search_update(self):
        q = self.search_var.get().strip().lower()
        if not q:
            self.populate_list(recipes)
            self.status.set("Cleared search")
            return
        results = []
        for r in recipes:
            if q in r.get("name","").lower() or any(q in ing.lower() for ing in r.get("ingredients",[])):
                results.append(r)
        self.populate_list(results)
        self.status.set(f"Search: {q} → {len(results)} results")

    def ingredient_search(self):
        ing = simpledialog.askstring("Ingredient Search", "Enter ingredient (comma-separated to match ALL):")
        if not ing:
            return
        parts = [p.strip().lower() for p in ing.split(",") if p.strip()]
        results = []
        for r in recipes:
            ings = [x.lower() for x in r.get("ingredients",[])]
            if all(p in ings for p in parts):
                results.append(r)
        self.populate_list(results)
        self.status.set(f"Ingredient search: found {len(results)}")

    def apply_filters(self):
        cat = self.cat_var.get()
        diff = self.diff_var.get()
        maxcal = self.max_cal_var.get().strip()
        maxt = self.max_time_var.get().strip()
        out = []
        for r in recipes:
            if cat != "All" and r.get("category") != cat: continue
            if diff != "All" and r.get("difficulty") != diff: continue
            if maxcal and str(r.get("calories","")).isdigit():
                try:
                    if int(r.get("calories",0)) > int(maxcal): continue
                except: pass
            if maxt:
                try:
                    if human_time_to_minutes(r.get("time","")) > int(maxt): continue
                except: pass
            out.append(r)
        self.populate_list(out)
        self.status.set(f"Filters applied: {len(out)} results")

    def reset_filters(self):
        self.cat_var.set("All"); self.diff_var.set("All"); self.max_cal_var.set(""); self.max_time_var.set("")
        self.search_var.set("")
        self.populate_list(recipes)
        self.status.set("Filters reset")

    def on_select(self):
        sel = self.listbox.curselection()
        if not sel: return
        idx = sel[0]
        recipe = self.filtered[idx]
        self.show_detail(recipe)

    def on_recent_select(self):
        sel = self.recent_box.curselection()
        if not sel: return
        name = self.recent_box.get(sel[0])
        for r in recipes:
            if r.get("name")==name:
                self.show_detail(r)
                break

    def show_detail(self, r):
        # update counts & recent
        name = r.get("name")
        counts[name] = counts.get(name,0) + 1
        save_json(COUNTS_FILE, counts)
        if name in self.recent:
            self.recent.remove(name)
        self.recent.insert(0, name)
        self.recent = self.recent[:10]
        self.refresh_recent_box()

        # clear detail frame
        for w in self.detail_frame.winfo_children():
            w.destroy()

        ttk.Label(self.detail_frame, text=name, font=("Arial", 22, "bold")).pack(anchor="w", pady=6)
        ttk.Label(self.detail_frame, text=f"Category: {r.get('category')}    Difficulty: {r.get('difficulty')}    Time: {r.get('time')}    Calories: {r.get('calories')}").pack(anchor="w")

        # image
        url = r.get("image","")
        thumb = self.image_thumbs.get(url)
        if not thumb:
            thumb = get_image_thumbnail(url, size=(520,320))
            self.image_thumbs[url] = thumb
        if thumb:
            lbl = ttk.Label(self.detail_frame, image=thumb); lbl.image = thumb
            lbl.pack(pady=8)
        else:
            ttk.Label(self.detail_frame, text="(Image unavailable)").pack(pady=8)

        ttk.Label(self.detail_frame, text="Ingredients", font=("Arial",14,"bold")).pack(anchor="w")
        for ing in r.get("ingredients",[]):
            ttk.Label(self.detail_frame, text="• " + ing).pack(anchor="w")

        ttk.Label(self.detail_frame, text="Instructions", font=("Arial",14,"bold")).pack(anchor="w", pady=(8,0))
        inst_text = ScrolledText(self.detail_frame, height=12, wrap="word")
        inst_text.pack(fill="both", expand=False)
        ins = r.get("instructions",[])
        if isinstance(ins, list):
            inst_text.insert("end", "\n\n".join(f"{i+1}. {s}" for i,s in enumerate(ins)))
        else:
            inst_text.insert("end", str(ins))
        inst_text.config(state="disabled")

        # bottom action buttons for this recipe
        action_frame = ttk.Frame(self.detail_frame)
        action_frame.pack(fill="x", pady=8)
        fav_text = "Unfavorite" if name in favorites else "Favorite"
        ttk.Button(action_frame, text=fav_text, command=lambda: self.toggle_fav(name)).pack(side="left", padx=4)
        ttk.Button(action_frame, text="Export (TXT/PDF)", command=lambda: self.export_recipe(r)).pack(side="left", padx=4)
        ttk.Button(action_frame, text="Copy Ingredients", command=lambda: self.copy_ingredients(r)).pack(side="left", padx=4)
        self.status.set(f"Viewing: {name}")

    def refresh_recent_box(self):
        self.recent_box.delete(0, "end")
        for n in self.recent:
            self.recent_box.insert("end", n)

    def toggle_fav(self, name):
        if name in favorites:
            favorites.remove(name)
            messagebox.showinfo("Favorites", f"Removed '{name}' from favorites.")
        else:
            favorites.append(name)
            messagebox.showinfo("Favorites", f"Added '{name}' to favorites.")
        save_json(FAV_FILE, favorites)
        # update detail button label by refreshing view (if currently viewing)
        # (simpler: just update status)
        self.status.set(f"Favorites: {len(favorites)}")

    def show_favorites(self):
        favs = [r for r in recipes if r.get("name") in favorites]
        if not favs:
            messagebox.showinfo("Favorites", "No favorites yet.")
            return
        self.populate_list(favs)
        self.status.set(f"Showing favorites ({len(favs)})")

    def random_recipe(self):
        if not recipes:
            return
        r = random.choice(recipes)
        self.show_detail(r)

    def add_recipe(self):
        d = AddEditDialog(self.root, title="Add Recipe")
        self.root.wait_window(d.top)
        if d.ok:
            recipes.append(d.data)
            save_json(RECIPES_FILE, recipes)
            self.populate_list(recipes)
            messagebox.showinfo("Added", f"Recipe '{d.data.get('name')}' added.")

    def edit_selected(self):
        sel = self.listbox.curselection()
        if not sel:
            messagebox.showwarning("Edit", "Select a recipe first.")
            return
        r = self.filtered[sel[0]]
        d = AddEditDialog(self.root, data=r, title="Edit Recipe")
        self.root.wait_window(d.top)
        if d.ok:
            # replace data in recipes list by name match (first occurrence)
            for i,rr in enumerate(recipes):
                if rr.get("name")==r.get("name"):
                    recipes[i] = d.data
                    break
            save_json(RECIPES_FILE, recipes)
            self.populate_list(recipes)
            messagebox.showinfo("Edited", f"Recipe '{d.data.get('name')}' updated.")

    def delete_selected(self):
        sel = self.listbox.curselection()
        if not sel:
            messagebox.showwarning("Delete", "Select a recipe first.")
            return
        r = self.filtered[sel[0]]
        if not messagebox.askyesno("Delete", f"Delete '{r.get('name')}'?"):
            return
        # remove first matching recipe by name
        for i,rr in enumerate(recipes):
            if rr.get("name")==r.get("name"):
                del recipes[i]
                break
        save_json(RECIPES_FILE, recipes)
        self.populate_list(recipes)
        messagebox.showinfo("Deleted", f"'{r.get('name')}' deleted.")

    def export_recipe(self, r):
        name = r.get("name","recipe").replace(" ","_")
        path = filedialog.asksaveasfilename(defaultextension=".txt", initialfile=name+".txt")
        if not path:
            return
        # write TXT
        try:
            with open(path, "w", encoding="utf-8") as f:
                f.write(r.get("name","") + "\n\n")
                f.write("Category: " + str(r.get("category","")) + "\n")
                f.write("Time: " + str(r.get("time","")) + "\n")
                f.write("Difficulty: " + str(r.get("difficulty","")) + "\n")
                f.write("Calories: " + str(r.get("calories","")) + "\n\n")
                f.write("Ingredients:\n")
                for ing in r.get("ingredients",[]):
                    f.write("- " + ing + "\n")
                f.write("\nInstructions:\n")
                ins = r.get("instructions",[])
                if isinstance(ins, list):
                    for i,s in enumerate(ins,1):
                        f.write(f"{i}. {s}\n")
                else:
                    f.write(str(ins))
            messagebox.showinfo("Exported", f"Saved TXT to {path}")
            # try PDF if available and user wants
            if REPORTLAB_AVAILABLE and messagebox.askyesno("PDF", "Also export PDF?"):
                pdf_path = os.path.splitext(path)[0] + ".pdf"
                self.create_pdf(r, pdf_path)
                messagebox.showinfo("Exported", f"Saved PDF to {pdf_path}")
        except Exception as e:
            messagebox.showerror("Export Error", str(e))

    def create_pdf(self, r, path):
        c = pdfcanvas.Canvas(path, pagesize=letter)
        w,h = letter
        x = 40; y = h - 50
        c.setFont("Helvetica-Bold", 16); c.drawString(x,y, r.get("name",""))
        y -= 30
        meta = f"Category: {r.get('category','')}   Time: {r.get('time','')}   Difficulty: {r.get('difficulty','')}   Calories: {r.get('calories','')}"
        c.setFont("Helvetica", 10); c.drawString(x, y, meta); y -= 30
        c.setFont("Helvetica-Bold", 12); c.drawString(x, y, "Ingredients:"); y -= 18
        c.setFont("Helvetica", 10)
        for ing in r.get("ingredients",[]):
            c.drawString(x+10, y, "- " + ing); y -= 14
            if y < 100:
                c.showPage(); y = h - 50
        y -= 10
        c.setFont("Helvetica-Bold", 12); c.drawString(x, y, "Instructions:"); y -= 18
        c.setFont("Helvetica", 10)
        ins = r.get("instructions",[])
        if isinstance(ins, list):
            for i,s in enumerate(ins,1):
                c.drawString(x+10, y, f"{i}. {s}"); y -= 14
                if y < 100:
                    c.showPage(); y = h - 50
        else:
            c.drawString(x+10, y, str(ins)); y -= 14
        c.save()

    def copy_ingredients(self, r):
        txt = "\n".join(r.get("ingredients",[]))
        self.root.clipboard_clear()
        self.root.clipboard_append(txt)
        messagebox.showinfo("Copied", "Ingredients copied to clipboard.")

    def export_selected(self):
        sel = self.listbox.curselection()
        if not sel:
            messagebox.showwarning("Export", "Select a recipe first.")
            return
        r = self.filtered[sel[0]]
        self.export_recipe(r)

# ---------- Add/Edit Dialog ----------
class AddEditDialog:
    def __init__(self, parent, data=None, title="Add Recipe"):
        self.top = Toplevel(parent)
        self.top.title(title)
        self.top.geometry("600x600")
        self.ok = False
        self.data = None
        # fields
        tk.Label(self.top, text="Name:").pack(anchor="w", padx=8, pady=(8,0))
        self.name = tk.Entry(self.top, width=70); self.name.pack(padx=8)
        tk.Label(self.top, text="Category:").pack(anchor="w", padx=8, pady=(8,0))
        self.category = tk.Entry(self.top, width=40); self.category.pack(padx=8)
        tk.Label(self.top, text="Time (e.g. 20 minutes):").pack(anchor="w", padx=8, pady=(8,0))
        self.time = tk.Entry(self.top, width=30); self.time.pack(padx=8)
        tk.Label(self.top, text="Difficulty:").pack(anchor="w", padx=8, pady=(8,0))
        self.diff = ttk.Combobox(self.top, values=["Easy","Medium","Hard"], width=20); self.diff.set("Medium"); self.diff.pack(padx=8)
        tk.Label(self.top, text="Calories:").pack(anchor="w", padx=8, pady=(8,0))
        self.cals = tk.Entry(self.top, width=20); self.cals.pack(padx=8)
        tk.Label(self.top, text="Image URL (optional):").pack(anchor="w", padx=8, pady=(8,0))
        self.image = tk.Entry(self.top, width=70); self.image.pack(padx=8)
        tk.Label(self.top, text="Ingredients (comma separated):").pack(anchor="w", padx=8, pady=(8,0))
        self.ing = tk.Text(self.top, height=4); self.ing.pack(padx=8, fill="x")
        tk.Label(self.top, text="Instructions (one per line):").pack(anchor="w", padx=8, pady=(8,0))
        self.ins = tk.Text(self.top, height=10); self.ins.pack(padx=8, fill="both", expand=True)
        frm = ttk.Frame(self.top); frm.pack(pady=8)
        ttk.Button(frm, text="Save", command=self.on_save).pack(side="left", padx=6)
        ttk.Button(frm, text="Cancel", command=self.top.destroy).pack(side="left")

        if data:
            self.name.insert(0, data.get("name",""))
            self.category.insert(0, data.get("category",""))
            self.time.insert(0, data.get("time",""))
            self.diff.set(data.get("difficulty","Medium"))
            self.cals.insert(0, str(data.get("calories","")))
            self.image.insert(0, data.get("image",""))
            self.ing.insert("1.0", ", ".join(data.get("ingredients",[])))
            instrs = data.get("instructions",[])
            if isinstance(instrs, list):
                self.ins.insert("1.0", "\n".join(instrs))
            else:
                self.ins.insert("1.0", str(instrs))

    def on_save(self):
        name = self.name.get().strip()
        if not name:
            messagebox.showwarning("Input", "Name required")
            return
        data = {
            "name": name,
            "category": self.category.get().strip() or "Uncategorized",
            "time": self.time.get().strip() or "0",
            "difficulty": self.diff.get().strip() or "Medium",
            "calories": int(self.cals.get().strip()) if self.cals.get().strip().isdigit() else 0,
            "image": self.image.get().strip(),
            "ingredients": [i.strip() for i in self.ing.get("1.0","end").strip().split(",") if i.strip()],
            "instructions": [s.strip() for s in self.ins.get("1.0","end").strip().splitlines() if s.strip()]
        }
        self.ok = True
        self.data = data
        self.top.destroy()

# ---------- Start ----------
if __name__ == "__main__":
    root = tb.Window(themename="darkly")
    app = RecipeApp(root)
    root.mainloop()