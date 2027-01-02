from wr_sheets import tpl_sheets
import re
import tkinter as tk

import wr_lgedit_core as core

try:
    import wr_authoring as AU
except Exception:
    AU = None

NAME_KEYS = {"objname", "command_objname", "navarea", "navbancross", "navheight", "anchor", "target",
             "vis", "objmarkup", "name_obj", "objnamesrc", "nameemitter"}
SPECIAL_NAMES = {"msg", "music", "player", "plr"}
CMDS = sorted(getattr(core, "_KNOWN_CMDS", ()))
BOOL_WORDS = ["Yes", "No"]
IACTION_KEYS = ["objName", "cmd", "delay", "isPartialName", "nAction", "condNmbLocks", "i1_", "i2_", "f1_", "f2_", "b1_", "b2_", "s1_"]


def _sections():
    out = {}
    if AU is None:
        return out
    for nm, val in AU.SECTIONS.items():
        base = nm.split("_%d")[0].split('_"')[0].upper()
        keys = []
        for k in (val[1] or {}):
            for part in str(k).split("/"):
                part = part.strip()
                if part:
                    keys.append(part.replace("%d", "1"))
        desc = val[0] if val else ""
        out.setdefault(base, (desc, []))[1].extend(keys)
    for base in getattr(AU, "KNOWN_SECTIONS", ()):
        out.setdefault(base, ("", []))
    for sec, rows in getattr(AU, "TPL_KEYS", {}).items():
        out.setdefault(sec.upper(), ("", []))[1].extend(r[0] for r in rows)
    for sec in getattr(AU, "IACTION_SECTIONS", ()):
        out.setdefault(sec, ("", []))[1].extend(IACTION_KEYS)
    return out


SECTIONS = _sections()


def entity_names(doc):
    names = set()
    for seq in (doc.objects, doc.nodes, doc.snias, doc.lights):
        for e in seq or ():
            n = getattr(e, "name", None)
            if n:
                names.add(n)
    for am in getattr(doc, "actor_meshes", None) or ():
        for n in (getattr(am, "actor", None), getattr(am, "node", None)):
            if n:
                names.add(n)
    for t in (tpl_sheets(doc)):
        names.add(t)
    return names


def class_names(doc):
    out = set()
    for s in doc.snias or ():
        c = getattr(s, "cls", "")
        if c:
            out.add(c)
    try:
        import wr_sfxclasses as SC
        out.update(SC.known_classes())
    except Exception:
        pass
    try:
        import wr_authoring as AU
        for k in ("classes", "enemies"):
            out.update(e[0] for e in AU.CATALOG.get(k, ()))
    except Exception:
        pass
    return out


def parse(text):
    lines = text.split("\n")
    sec = None
    out = []
    for i, raw in enumerate(lines):
        s = raw.strip()
        if s.startswith("[") and s.endswith("]"):
            sec = s[1:-1].strip()
            out.append((i, "section", sec, None, None))
        elif "=" in s and not s.startswith(";"):
            k, v = s.split("=", 1)
            out.append((i, "key", sec, k.strip(), v.strip()))
        else:
            out.append((i, "other", sec, None, None))
    return out


def problems(text, doc):
    probs = {}
    for w in core.validate_script(text) or []:
        m = re.match(r"line (\d+): (.*)", w, re.S)
        if m:
            probs.setdefault(int(m.group(1)) - 1, []).append(("warn", m.group(2)))
    names = entity_names(doc)
    lower = {n.lower(): n for n in names}
    for i, kind, sec, k, v in parse(text):
        if kind != "key" or not k:
            continue
        kl = k.lower()
        val = v.strip().strip('"')
        if not val:
            continue
        if kl in NAME_KEYS or kl.endswith("_objname"):
            if val.lower() in SPECIAL_NAMES:
                continue
            if val not in names:
                hint = ""
                if val.lower() in lower:
                    hint = ' (case differs: "%s")' % lower[val.lower()]
                else:
                    import difflib
                    near = difflib.get_close_matches(val, sorted(names), 1, 0.75)
                    if near:
                        hint = ' - did you mean "%s"?' % near[0]
                probs.setdefault(i, []).append(("err", '%s = "%s": nothing in this level has that name%s'
                                                % (k, val, hint)))
        t = None
        try:
            t = core._key_type(sec, k)
        except Exception:
            t = None
        if t in ("i", "I"):
            if not re.fullmatch(r"-?\d+", val):
                probs.setdefault(i, []).append(("err", "%s wants a whole number, got %r" % (k, val)))
        elif t == "f":
            if val.upper() != "INF" and not re.fullmatch(r"-?(\d+\.?\d*|\.\d+)([eE]-?\d+)?", val):
                probs.setdefault(i, []).append(("err", "%s wants a number, got %r" % (k, val)))
        elif t == "b":
            if val.lower() not in ("yes", "no", "1", "0", "true", "false", "on", "off"):
                probs.setdefault(i, []).append(("err", "%s wants Yes / No, got %r" % (k, val)))
    return probs


def suggestions(text, line_no, col, doc, cls=None):
    lines = text.split("\n")
    line = lines[line_no] if line_no < len(lines) else ""
    before = line[:col]
    sec = None
    for j in range(line_no, -1, -1):
        s = lines[j].strip()
        if s.startswith("[") and s.endswith("]") and j != line_no:
            sec = s[1:-1].strip()
            break
    st = before.lstrip()
    if st.startswith("["):
        prefix = st[1:]
        pref = []
        if cls and AU is not None:
            pref = [s for s in AU.TPL_SECTIONS.get(cls.lower(), [])]
        allsec = sorted(SECTIONS)
        items = pref + [s for s in allsec if s not in pref]
        return prefix, [s for s in items if s.lower().startswith(prefix.lower())], "section"
    if "=" not in before:
        prefix = st
        base = core._section_base(sec or "").upper() if hasattr(core, "_section_base") else (sec or "").upper()
        keys = []
        if base in SECTIONS:
            keys = SECTIONS[base][1]
        seen, out = set(), []
        for k in keys:
            if k.lower() not in seen and k.lower().startswith(prefix.lower()):
                seen.add(k.lower())
                out.append(k)
        return prefix, out, "key"
    k, v = before.split("=", 1)
    kl = k.strip().lower()
    prefix = v.lstrip().lstrip('"')
    if kl in NAME_KEYS or kl.endswith("_objname"):
        items = sorted(entity_names(doc) | SPECIAL_NAMES, key=str.lower)
    elif kl.endswith("cmd"):
        items = CMDS
    elif kl in ("oppclass", "sclassname", "oppname", "stplname"):
        items = sorted(class_names(doc))
    else:
        t = None
        try:
            t = core._key_type(sec, k.strip())
        except Exception:
            pass
        items = BOOL_WORDS if t == "b" else []
    return prefix, [x for x in items if x.lower().startswith(prefix.lower())][:200], "value"


class Assist(object):

    def __init__(self, app, text, entity):
        self.app = app
        self.t = text
        self.ent = entity
        self.pop = None
        self.lb = None
        self._job = None
        self._probs = {}
        self._tip = None
        text.tag_configure("sa_err", underline=True, foreground="#ff7070")
        text.tag_configure("sa_warn", underline=True, foreground="#ffd36b")
        text.tag_configure("sa_sec", foreground="#7fd1ff")
        text.bind("<KeyRelease>", self._on_key, add="+")
        text.bind("<Control-space>", self._force, add="+")
        text.bind("<Motion>", self._hover, add="+")
        text.bind("<Leave>", lambda _e: self._hide_tip(), add="+")
        text.bind("<FocusOut>", lambda _e: self.t.after(150, self.close), add="+")
        for seq in ("<Down>", "<Up>", "<Return>", "<Tab>", "<Escape>"):
            text.bind(seq, self._nav, add="+")
        self.lint()

    def _cls(self):
        return getattr(self.ent, "cls", None)

    def lint(self):
        self._job = None
        try:
            txt = self.t.get("1.0", "end-1c")
        except tk.TclError:
            return
        for tg in ("sa_err", "sa_warn", "sa_sec"):
            self.t.tag_remove(tg, "1.0", "end")
        for i, kind, _sec, _k, _v in parse(txt):
            if kind == "section":
                self.t.tag_add("sa_sec", "%d.0" % (i + 1), "%d.end" % (i + 1))
        self._probs = problems(txt, self.app.doc)
        for i, items in self._probs.items():
            tg = "sa_err" if any(k == "err" for k, _m in items) else "sa_warn"
            self.t.tag_add(tg, "%d.0" % (i + 1), "%d.end" % (i + 1))

    def _on_key(self, e):
        if e.keysym in ("Up", "Down", "Return", "Tab", "Escape", "Control_L", "Control_R",
                        "Shift_L", "Shift_R"):
            return
        if self._job:
            self.t.after_cancel(self._job)
        self._job = self.t.after(250, self.lint)
        ch = e.char or ""
        if ch.isalnum() or ch in "[_\"=&":
            self.show(auto=True)
        elif self.pop:
            self.show(auto=True)

    def _force(self, _e=None):
        self.show(auto=False)
        return "break"

    def show(self, auto=True):
        idx = self.t.index("insert")
        ln, col = (int(x) for x in idx.split("."))
        txt = self.t.get("1.0", "end-1c")
        prefix, items, kind = suggestions(txt, ln - 1, col, self.app.doc, self._cls())
        if auto and (not items or (kind == "key" and len(prefix) < 1)):
            self.close()
            return
        if not items:
            self.close()
            return
        if len(items) == 1 and items[0] == prefix:
            self.close()
            return
        self._prefix, self._kind = prefix, kind
        bb = self.t.bbox("insert")
        if not bb:
            return
        x = self.t.winfo_rootx() + bb[0]
        y = self.t.winfo_rooty() + bb[1] + bb[3] + 2
        if self.pop is None:
            self.pop = tk.Toplevel(self.t)
            self.pop.wm_overrideredirect(True)
            self.lb = tk.Listbox(self.pop, height=8, width=34, bg="#1d2430", fg="#e8e8e8",
                                 selectbackground="#3b78c2", exportselection=False, activestyle="none")
            self.lb.pack()
            self.lb.bind("<Double-Button-1>", lambda _e: self.accept())
        self.pop.wm_geometry("+%d+%d" % (x, y))
        self.lb.delete(0, "end")
        for it in items[:200]:
            self.lb.insert("end", it)
        self.lb.selection_clear(0, "end")
        self.lb.selection_set(0)

    def close(self):
        if self.pop is not None:
            try:
                self.pop.destroy()
            except tk.TclError:
                pass
        self.pop = None
        self.lb = None

    def _nav(self, e):
        if self.pop is None:
            return None
        if e.keysym == "Escape":
            self.close()
            return "break"
        if e.keysym in ("Return", "Tab"):
            self.accept()
            return "break"
        cur = (self.lb.curselection() or [0])[0]
        n = self.lb.size()
        cur = (cur + (1 if e.keysym == "Down" else -1)) % max(1, n)
        self.lb.selection_clear(0, "end")
        self.lb.selection_set(cur)
        self.lb.see(cur)
        return "break"

    def accept(self):
        if self.lb is None:
            return
        sel = self.lb.curselection()
        if not sel:
            self.close()
            return
        word = self.lb.get(sel[0])
        n = len(self._prefix)
        if n:
            self.t.delete("insert-%dc" % n, "insert")
        if self._kind == "section":
            line = self.t.get("insert linestart", "insert lineend")
            self.t.insert("insert", word + ("" if "]" in line else "]"))
        elif self._kind == "key":
            self.t.insert("insert", word + " = ")
        else:
            k = self.t.get("insert linestart", "insert").split("=", 1)[0].strip().lower()
            quoted = k in NAME_KEYS or k.endswith("_objname") or k.endswith("cmd") or k in ("oppclass", "sclassname", "oppname", "stplname")
            line_before = self.t.get("insert linestart", "insert")
            has_q = line_before.rstrip().endswith('"') or line_before.count('"') % 2 == 1
            if quoted and not has_q:
                self.t.insert("insert", '"%s"' % word)
            elif quoted and has_q:
                self.t.insert("insert", word + '"')
            else:
                self.t.insert("insert", word)
        self.close()
        self.lint()
        try:
            self.t.event_generate("<KeyRelease>")
        except tk.TclError:
            pass

    def _hover(self, e):
        idx = self.t.index("@%d,%d" % (e.x, e.y))
        ln = int(idx.split(".")[0]) - 1
        items = self._probs.get(ln)
        if not items:
            self._hide_tip()
            return
        msg = "\n".join(m for _k, m in items)
        if self._tip is None:
            self._tip = tk.Toplevel(self.t)
            self._tip.wm_overrideredirect(True)
            self._tip_lbl = tk.Label(self._tip, justify="left", bg="#2a2f3a", fg="#ffe9a8",
                                     wraplength=420, padx=6, pady=4)
            self._tip_lbl.pack()
        self._tip_lbl.config(text=msg)
        self._tip.wm_geometry("+%d+%d" % (e.x_root + 14, e.y_root + 14))

    def _hide_tip(self):
        if self._tip is not None:
            try:
                self._tip.destroy()
            except tk.TclError:
                pass
        self._tip = None


def attach(app, text, entity):
    try:
        old = getattr(text, "_wr_assist", None)
        if old is None:
            text._wr_assist = Assist(app, text, entity)
    except Exception:
        pass
