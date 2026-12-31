import math
import os
import tkinter as tk
from tkinter import ttk

import wr_lgedit_core as core
import wr_sound as SND
from wr_sheets import tpl_sheets

NONE = "(no sound)"
CLOSE_ENOUGH = 0.02


def length_of(bank, name):
    path = bank.path(name) if name else None
    if not path:
        return None
    key = (path, os.path.getmtime(path))
    memo = bank.__dict__.setdefault("lengths", {})
    if key not in memo:
        try:
            a, rate = SND.decode_any(path)
            memo[key] = len(a) / float(rate)
        except Exception:
            memo[key] = None
    return memo[key]


def sound_rows(script):
    out = []
    for name, kv in SND.sections(script):
        n = SND._index(name, "SOUND")
        if n is not None and kv.get("name"):
            out.append((n, name, kv))
    return out


def sounds_for(script, seq):
    return [r for r in sound_rows(script) if (r[2].get("animseq") or "").lower() == seq.lower()]


def needed(bank, script, seq, start=0.0, end=0.0, action=0):
    rows = {n: kv for n, _s, kv in sound_rows(script)}
    best = None
    for _n, _sec, kv in sounds_for(script, seq):
        if SND._yes(kv, "isinfloop"):
            continue
        own = SND._num(kv, "time", 0.0) / 1000.0
        total = own if own > 0 else length_of(bank, kv["name"])
        if total is None:
            continue
        after = rows.get(int(SND._num(kv, "nextsoundnmb", -1.0)))
        if after and not SND._yes(after, "isinfloop"):
            total += length_of(bank, after["name"]) or 0.0
        if "actionframe" in kv and SND._num(kv, "actionframe", -1.0) >= 0 and abs(end - start) > 0:
            part = min(0.95, max(0.0, abs(action - start) / abs(end - start)))
            total /= 1.0 - part
        best = total if best is None else max(best, total)
    return best


def set_sound(script, seq, name):
    have = sounds_for(script, seq)
    if have:
        return SND.set_key(script, have[0][1], "name", '"%s"' % name)
    if not any(SND._index(n, "SOUND_CHN") is not None for n, _k in SND.sections(script)):
        script = SND.set_key(script, "SOUND_CHN", "maxDist", "60")
        script = SND.set_key(script, "SOUND_CHN", "minDist", "20")
    used = {SND._index(n, "SOUND") for n, _k in SND.sections(script)}
    i = 0
    while i in used:
        i += 1
    sec = "SOUND_%d" % i if i else "SOUND"
    for key, value in (("animSeq", '"%s"' % seq), ("isSkipSame", "1"), ("isInfLoop", "0"), ("name", '"%s"' % name)):
        script = SND.set_key(script, sec, key, value)
    return script


def names_for(bank):
    first = [n for n in bank.names if n.lower().startswith("object_")]
    return first + [n for n in bank.names if not n.lower().startswith("object_")]


def matched(cls, seqs, need):
    out = {s: t for s, t in need.items() if t}
    if (cls or "").lower() == "door":
        both = {s: t for s, t in out.items() if s.upper() in ("OPEN", "CLOSE")}
        if both:
            for s in seqs:
                if s.upper() in ("OPEN", "CLOSE"):
                    out[s] = max(both.values())
    return {s: float(math.ceil(t * 1000.0 - 1e-6)) for s, t in out.items()}


class SoundSyncMixin(object):

    _sync_win = None

    def sync_target(self):
        pw = getattr(self, "_pose_window", None)
        if pw is not None and pw.rig is not None:
            return pw.rig.name
        for e in self.selected_entities():
            if isinstance(e, core.EdActorMesh):
                return e.actor
            if isinstance(e, core.EdSnia) and (e.tpl or e.name):
                return e.tpl or e.name
        return None

    def sync_rig(self, name):
        import wr_kfpose as KP
        pw = getattr(self, "_pose_window", None)
        if pw is not None and name in pw.sources:
            return pw.get_rig(name), pw
        src = KP.template_sources(self.doc).get(name)
        if src is None:
            return None, None
        cls, buf, span, origin = src
        cls = next((s.cls for s in self.doc.snias if (s.tpl or s.name) == name and s.cls), cls)
        return KP.Rig(name, cls, buf, span, origin), None

    def sync_sheet(self, name):
        for s in self.doc.snias:
            if (s.tpl or s.name) == name and SND.sections(s.script or ""):
                return s, s.script
        return None, tpl_sheets(self.doc).get(name, "")

    def apply_sound_sync(self, name, sounds=None, match=True):
        rig, pw = self.sync_rig(name)
        if rig is None:
            return {}
        bank = self.snd_bank()
        own, was = self.sync_sheet(name)
        script = was
        for seq, snd in (sounds or {}).items():
            now = sounds_for(script, seq)
            if snd and snd != NONE and (not now or now[0][2]["name"].lower() != snd.lower()):
                script = set_sound(script, seq, snd)
        seqs = rig.anim.sequences
        times = matched(rig.cls, [s.name for s in seqs], {
            s.name: needed(bank, script, s.name, s.start, s.end, s.action_frame) for s in seqs}) if match else {}
        change = {n: ms for n, ms in times.items() if any(s.name == n and abs(s.duration_ms - ms) > 0.5 for s in seqs)}
        if script == was and not change:
            return {}
        self.push_undo("match animation to sound")
        if script != was:
            if own is not None:
                own.script = script
            else:
                self.doc.tpl_script_edits[name] = script
            self.doc.dirty = True
        if change:
            for s in seqs:
                if s.name in change:
                    s.duration_ms = change[s.name]
            rig.dirty = True
            if pw is not None:
                pw.fill_seqs()
                pw.changed()
            else:
                import wr_kfpose_ui as UI
                keep = [(getattr(e, "inst_name", None), getattr(e, "node", None)) for e in self.selected_entities()
                        if isinstance(e, core.EdActorMesh)]
                UI.commit_rig(self, rig, {})
                self.doc.dirty = True
                self.refresh_actor_preview(frame=False, quiet=True)
                if keep:
                    self.set_selection([a for a in self.doc.actor_meshes if (a.inst_name, a.node) in keep])
        self.build_inspector()
        self.vp.request_redraw()
        if change:
            self.log("%s: %s.%s" % (name, ", ".join("%s now takes %.2f s" % (n, ms / 1000.0)
                                                    for n, ms in sorted(change.items())),
                                    " Press Apply to level in the F9 window to keep it." if pw is not None else ""))
        else:
            self.log("%s: sounds changed." % name)
        return change

    def sound_sync_dialog(self, name=None):
        from wr_lgedit import THEME
        name = name or self.sync_target()
        rig = self.sync_rig(name)[0] if name else None
        if rig is None or not rig.anim.sequences:
            self.log("Match to sound: select a placed actor that has an animation first.")
            return
        if self._sync_win is not None:
            try:
                self._sync_win.destroy()
            except tk.TclError:
                pass
        bank = self.snd_bank()
        if not bank.names:
            self.log("Match to sound: set the game folder first (Game > Set game folder).")
            return
        w = self._sync_win = tk.Toplevel(self.root)
        w.title("Match animation to sound - %s" % name)
        w.configure(bg=THEME["bg_panel"])
        w.transient(self.root)
        w.resizable(False, False)
        f = ttk.Frame(w)
        f.pack(padx=12, pady=10)
        ttk.Label(f, text="The game starts the sound with the animation and cuts it when the\n"
                          "animation ends. Match makes the animation exactly as long.",
                  foreground=THEME["fg_dim"], justify="left").grid(row=0, column=0, columnspan=4, sticky="w",
                                                                   pady=(0, 8))
        script = self.sync_sheet(name)[1]
        door = (rig.cls or "").lower() == "door"
        rows = []
        names = names_for(bank)
        for i, s in enumerate(rig.anim.sequences):
            have = sounds_for(script, s.name)
            v = tk.StringVar(value=have[0][2]["name"] if have else NONE)
            ttk.Label(f, text=s.name).grid(row=i * 2 + 1, column=0, sticky="w", padx=(0, 10))
            ttk.Combobox(f, textvariable=v, values=names, width=34).grid(row=i * 2 + 1, column=1, sticky="we")
            ttk.Button(f, text="Hear", width=6, command=lambda v=v: self.snd_play(v.get())).grid(
                row=i * 2 + 1, column=2, padx=(6, 0))
            info = ttk.Label(f, text="", foreground=THEME["fg_dim"])
            info.grid(row=i * 2 + 2, column=1, columnspan=2, sticky="w", pady=(0, 6))
            rows.append((s, v, info))
        last = len(rows) * 2 + 1
        if door:
            ttk.Label(f, text="In the game a door always opens as slowly as it closes,\nso both get the longer time.",
                      foreground=THEME["fg_dim"], justify="left").grid(row=last, column=0, columnspan=4, sticky="w")

        def picked():
            return {s.name: v.get().strip() for s, v, _i in rows}

        def show(*_a):
            text = script
            for seq, snd in picked().items():
                if snd and snd != NONE:
                    text = set_sound(text, seq, snd)
            times = {s.name: needed(bank, text, s.name, s.start, s.end, s.action_frame) for s, _v, _i in rows}
            new = matched(rig.cls, list(times), times)
            for s, v, info in rows:
                now, t = s.duration_ms / 1000.0, times[s.name]
                if v.get().strip() in ("", NONE):
                    msg = "takes %.2f s, no sound" % now
                elif t is None:
                    loops = any(SND._yes(kv, "isinfloop") for _n, _s, kv in sounds_for(text, s.name))
                    msg = "takes %.2f s, the sound repeats" % now if loops else "there is no such sound file"
                elif now < t - CLOSE_ENOUGH:
                    msg = "sound %.2f s, animation %.2f s: cut %.2f s early" % (t, now, t - now)
                elif now > t + CLOSE_ENOUGH:
                    msg = "sound %.2f s, animation %.2f s: silent for the last %.2f s" % (t, now, now - t)
                else:
                    msg = "sound %.2f s, animation %.2f s: they match" % (t, now)
                if s.name in new and abs(new[s.name] - s.duration_ms) > 0.5:
                    msg += "  ->  %.2f s" % (new[s.name] / 1000.0)
                info.config(text=msg)

        def same():
            first = next((v.get() for _s, v, _i in rows if v.get() not in ("", NONE)), None)
            if first:
                for _s, v, _i in rows:
                    v.set(first)

        def close():
            self._sync_win = None
            w.destroy()

        def go():
            got = picked()
            close()
            self.apply_sound_sync(name, got)

        for _s, v, _i in rows:
            v.trace_add("write", show)
        b = ttk.Frame(f)
        b.grid(row=last + 1, column=0, columnspan=4, sticky="e", pady=(10, 0))
        if len(rows) > 1:
            ttk.Button(b, text="Same sound for all", command=same).pack(side="left", padx=(0, 6))
        ttk.Button(b, text="Match", command=go).pack(side="left", padx=(0, 6))
        ttk.Button(b, text="Cancel", command=close).pack(side="left")
        w.protocol("WM_DELETE_WINDOW", close)
        w.bind("<Escape>", lambda _e: close())
        w.sync_rows, w.sync_go, w.sync_same = rows, go, same
        show()