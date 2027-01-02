import os
import struct
import threading
import tkinter as tk
from tkinter import ttk, filedialog

import wranim
import wrtpl
import wr_keyframe as KF


def _kids(d, s, e):
    p = s
    while p + 6 <= e:
        ce = struct.unpack_from("<I", d, p + 2)[0]
        if ce < p + 6 or ce > e:
            return
        yield d[p:p + 2], p + 6, ce
        p = ce


def _tiles(d, s, e):
    p = s
    while p + 6 <= e:
        ce = struct.unpack_from("<I", d, p + 2)[0]
        if ce < p + 6 or ce > e:
            return False
        p = ce
    return p == e


def _mesh(d, nd):
    out = {"faces": [], "uvs": None, "uv_faces": []}
    for tag, s, e in _kids(d, nd["offset"] + 6, nd["end"]):
        if tag == b"\x06\x01":
            out["said"] = struct.unpack_from("<I", d, s)[0]
            for t2, a, b in _kids(d, s + 4, e):
                if t2 == b"\xFF\x00" and b - a >= 6:
                    out["faces"].append(struct.unpack_from("<3H", d, a))
    return out


def check_block(d, name, start, end, game=None):
    bad, warn = [], []
    span = (start, end)
    if not _tiles(d, start + 6, end):
        bad.append("the file is cut off or a size in it is wrong")
    nodes = wranim.parse_nodes(d, span)
    if not nodes:
        return bad, warn
    skins = wranim.parse_skins(d, span)
    hit = wranim._find_top_chunk(d, wranim.TAG_ANIM_TRACK, span)
    nkeys = struct.unpack_from("<I", d, hit[0] + 6)[0] if hit else 0
    ids = {n["id"] for n in nodes if n["id"] is not None}
    used = {}
    for n in nodes:
        nm = n["name"] or "a part without a name"
        a = n["anim_nmb"]
        if a is not None and nkeys and a >= nkeys:
            bad.append("%s: uses animation track %d, but there are only %d" % (nm, a, nkeys))
        if n["is_mesh"]:
            m = _mesh(d, n)
            if m["faces"] and m["said"] != len(m["faces"]):
                bad.append("%s: says it has %d faces, but holds %d" % (nm, m["said"], len(m["faces"])))
            over = sum(1 for f in m["faces"] if max(f) >= n["nverts"])
            if over:
                bad.append("%s: %d face(s) use points that do not exist (it has %d points)" % (nm, over, n["nverts"]))
        k = n["skin_nmb"]
        if k is None or not skins:
            continue
        if k >= len(skins):
            bad.append("%s: uses bone weights %d, but there are only %d" % (nm, k, len(skins)))
            continue
        used.setdefault(k, []).append(nm)
        e = skins[k]
        if e["vert_count"] > n["nverts"]:
            bad.append("%s: has %d points, but its bone weights are made for %d. The game writes past the end of the "
                       "model and can crash" % (nm, n["nverts"], e["vert_count"]))
        elif e["vert_count"] < n["nverts"]:
            bad.append("%s: has %d points, but bone weights for only %d. The rest stay where they are"
                       % (nm, n["nverts"], e["vert_count"]))
    for k, e in enumerate(skins):
        nm = (used.get(k) or [e["mesh_name"] or "bone weights %d" % k])[0]
        if (e["offsets"] or [0])[-1] != len(e["pairs"]) or len(e["bind_local"]) != len(e["pairs"]):
            bad.append("%s: its bone weights do not add up (%d, %d and %d entries)"
                       % (nm, (e["offsets"] or [0])[-1], len(e["pairs"]), len(e["bind_local"])))
        lost = {b for b, _w in e["pairs"]} - ids
        if lost:
            bad.append("%s: follows %d bone(s) that are not in the model" % (nm, len(lost)))
    for q in wranim.parse_sequences(d, span):
        if not q["name"]:
            warn.append("an animation has no name")
    if game:
        acts = [a for a in wrtpl.extract_tpl_actors(d) if a["end_offset"] <= end + 1 and a["lpta_offset"] >= start]
        for a in acts[:1]:
            lost = [t for t in wrtpl.tpl_texture_names(d, a["e4_offset"], a["end_offset"]) if t and not game(t)]
            if lost:
                warn.append("textures not found in the game: %s" % ", ".join(sorted(set(lost))[:8]))
    return bad, warn


def check_data(d, game=None):
    out = []
    try:
        blocks = KF.template_blocks(d)
    except Exception as ex:
        return [("", ["cannot be read: %s" % ex], [])]
    for nm, _cls, s, e in blocks:
        try:
            bad, warn = check_block(d, nm, s, e, game)
        except Exception as ex:
            bad, warn = ["cannot be read: %s" % (ex or type(ex).__name__)], []
        out.append((nm, bad, warn))
    return out


def check_file(path, game=None):
    try:
        d = wrtpl.load_tpl_file(path) or b""
    except Exception as ex:
        return [("", ["cannot be opened: %s" % ex], [])]
    got = check_data(d, game)
    return got or [("", ["holds no model"], [])] if d else [("", ["is empty"], [])]


def find_model(folder, name):
    p = os.path.join(folder or "", (name or "") + ".tpl")
    return p if name and os.path.isfile(p) else None


class ModelCheckMixin(object):

    def _mc_folder(self):
        g = getattr(self, "game_dirs", None) or {}
        d = g.get("database")
        if not d and getattr(self, "game_root", None):
            d = os.path.join(self.game_root, "database")
        return d if d and os.path.isdir(d) else None

    def _mc_textures(self):
        ix = getattr(self, "tex_index", None)
        if ix is None:
            return None
        import wrtexload
        own = {str(v[0] if isinstance(v, (tuple, list)) else v).lower() for v in wrtexload.BUILTIN.values()}
        own |= {k.lower() for k in wrtexload.BUILTIN}

        def have(name):
            n = name.lower()
            if n in own:
                return True
            try:
                return ix.find(name) is not None
            except Exception:
                return True
        return have

    def model_check_level(self):
        d = self._mc_folder()
        out = []
        names = {(s.tpl or "").strip() for s in self.doc.snias} - {""}
        for n in sorted(names, key=str.lower):
            p = find_model(d, n)
            if p:
                for _nm, bad, warn in check_file(p):
                    if bad:
                        out.append((n, bad, warn))
        src = getattr(self.doc, "_source_bytes", None)
        if src:
            for nm, bad, warn in check_data(src):
                if bad:
                    out.append((nm + " (inside the level)", bad, warn))
        return out

    def model_check_dialog(self):
        from wr_lgedit import THEME
        old = getattr(self, "_mc_win", None)
        if old is not None and old.winfo_exists():
            old.lift()
            return old
        w = self._mc_win = tk.Toplevel(self.root)
        w.title("Check models (.tpl)")
        w.configure(bg=THEME["bg_panel"])
        w.transient(self.root)
        w.geometry("860x480")
        f = ttk.Frame(w)
        f.pack(fill="both", expand=True, padx=12, pady=10)
        ttk.Label(f, text="Looks for faults in model files that make the game crash or draw them wrong. It changes nothing.",
                  font=THEME["font_small"], foreground=THEME["fg_dim"]).pack(anchor="w", pady=(0, 6))
        bar = ttk.Frame(f)
        bar.pack(fill="x")
        say = ttk.Label(f, text="")
        box = ttk.Frame(f)
        tv = ttk.Treeview(box, columns=("what",), show="tree headings")
        tv.heading("#0", text="Model")
        tv.heading("what", text="Problem")
        tv.column("#0", width=230, stretch=False)
        tv.column("what", width=580)
        sb = ttk.Scrollbar(box, orient="vertical", command=tv.yview)
        tv.configure(yscrollcommand=sb.set)
        tv.tag_configure("bad", foreground=THEME["warn"])
        run = {"id": 0}
        w.found = []

        def begin(files, level=False):
            run["id"] += 1
            me = run["id"]
            tv.delete(*tv.get_children())
            w.found = []
            w.busy = True
            have = self._mc_textures()
            jobs = [(os.path.basename(p)[:-4], p) for p in files]
            src = getattr(self.doc, "_source_bytes", None) if level else None
            box_ = {"n": 0, "rows": [], "done": False}

            def work():
                for nm, p in jobs:
                    if run["id"] != me:
                        return
                    for sub, bad, warn in check_file(p, have):
                        box_["rows"].append((nm, sub, bad, warn))
                    box_["n"] += 1
                if src:
                    for sub, bad, warn in check_data(src, have):
                        box_["rows"].append((sub + " (inside the level)", sub, bad, warn))
                box_["done"] = True

            def show():
                if run["id"] != me or not w.winfo_exists():
                    return
                done = box_["done"]
                rows, box_["rows"] = box_["rows"], []
                for nm, sub, bad, warn in rows:
                    lab = nm if not sub or sub.lower() == nm.lower().split(" (")[0] else "%s / %s" % (nm, sub)
                    for t in bad:
                        tv.insert("", 0 if not w.found else "end", text=lab, values=(t,), tags=("bad",))
                        w.found.append((lab, t, True))
                    for t in warn:
                        tv.insert("", "end", text=lab, values=(t,))
                        w.found.append((lab, t, False))
                if done:
                    nb = len({a for a, _t, b in w.found if b})
                    nw = len({a for a, _t, b in w.found if not b})
                    say.config(text="%d model file(s) checked: %s%s" % (
                        box_["n"], "%d with faults" % nb if nb else "no faults",
                        ", %d with a note" % nw if nw else ""))
                    w.busy = False
                else:
                    say.config(text="Checking %d of %d..." % (box_["n"], len(jobs)))
                    w.after(80, show)
            threading.Thread(target=work, daemon=True).start()
            show()

        def used():
            d = self._mc_folder()
            names = {(s.tpl or "").strip() for s in self.doc.snias} - {""}
            files = [p for p in (find_model(d, n) for n in sorted(names, key=str.lower)) if p]
            begin(files, True)

        def every():
            d = self._mc_folder()
            if not d:
                say.config(text="Set the game folder first (Game > Set game folder).")
                return
            begin([os.path.join(d, n) for n in sorted(os.listdir(d), key=str.lower) if n.lower().endswith(".tpl")])

        def pick():
            got = filedialog.askopenfilenames(title="Models to check", filetypes=[("Will Rock model", "*.tpl")],
                                              initialdir=self._mc_folder(), parent=w)
            if got:
                begin(list(got))

        for t, c in (("Used in this level", used), ("All in the game", every), ("Choose files\u2026", pick)):
            ttk.Button(bar, text=t, command=c).pack(side="left", padx=(0, 6))
        say.pack(anchor="w", pady=(8, 4))
        box.pack(fill="both", expand=True)
        sb.pack(side="right", fill="y")
        tv.pack(side="left", fill="both", expand=True)
        w.every, w.used, w.say = every, used, say
        w.bind("<Escape>", lambda _e: w.destroy())
        used()
        return w
