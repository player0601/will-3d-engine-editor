import re

PLAIN_KEY_FAMILIES = {"objname": "_", "vis": "_", "nvis": "_", "subdom": ""}

_HDR = re.compile(r"^\s*\[\s*([A-Za-z][A-Za-z0-9_]*?)(?:_(\d+))?\s*\]")
_KEY = re.compile(r"^(\s*)([A-Za-z][A-Za-z0-9_]*?)(_?)(\d*)(\s*=.*)$")


def _sections(lines):
    out = []
    for i, ln in enumerate(lines):
        m = _HDR.match(ln)
        if m:
            if out:
                out[-1][3] = i
            out.append([i, m.group(1), int(m.group(2)) if m.group(2) else 0, len(lines)])
    return out


def _numbered_section(base, num):
    b = base.upper()
    return num > 0 or b.startswith("ON_") or b.startswith("STAGE")


def _key_parts(line):
    m = _KEY.match(line)
    if not m:
        return None
    ind, name, sep, num, rest = m.groups()
    if num:
        return ind, name, sep, int(num), rest
    low = name.lower()
    if low in PLAIN_KEY_FAMILIES:
        return ind, name, PLAIN_KEY_FAMILIES[low], 0, rest
    return None


def copy_next(text, line_no):
    lines = text.split("\n")
    if not lines or line_no < 0 or line_no >= len(lines):
        return None, None, "Put the cursor on a section or a numbered line first."
    secs = _sections(lines)
    cur = None
    for s in secs:
        if s[0] <= line_no < s[3]:
            cur = s
    kp = _key_parts(lines[line_no]) if not _HDR.match(lines[line_no]) else None
    if kp and cur is not None:
        ind, name, sep, num, rest = kp
        fam = name.lower()
        top, last = 0, line_no
        for i in range(cur[0] + 1, cur[3]):
            p = _key_parts(lines[i])
            if p and p[1].lower() == fam:
                top = max(top, p[3])
                last = i
        n = top + 1
        new_name = "%s%s%d" % (name, sep, n)
        new ="%s%s%s" % (ind, new_name, rest)
        lines.insert(last + 1, new)
        return "\n".join(lines), last + 1, "Added %s (copy of %s)." % (new_name, lines[line_no].split("=")[0].strip())
    if cur is None:
        return None, None, "Put the cursor inside a section first."
    base, num = cur[1], cur[2]
    if not _numbered_section(base, num):
        return None, None, ("[%s] is not a numbered section. ON_... and STAGE_... blocks and "
                            "keys like objName_1, vis_1, subDom1 can be copied." % base)
    top, last_end = 0, cur[3]
    for s in secs:
        if s[1].upper() == base.upper():
            top = max(top, s[2])
            last_end = max(last_end, s[3])
    n = top + 1
    body = lines[cur[0] + 1:cur[3]]
    while body and not body[-1].strip():
        body = body[:-1]
    hdr = "[%s_%d]" % (base, n)
    block = [hdr] + body
    at = last_end
    while at > 0 and not lines[at - 1].strip():
        at -= 1
    ins = ([""] if at > 0 else []) + block
    lines[at:at] = ins
    return "\n".join(lines), at + (1 if at > 0 else 0), "Added %s (copy of [%s%s])." % (
        hdr, base, "_%d" % num if num else "")


def attach(app, widget):
    def run(_e=None):
        try:
            ln = int(widget.index("insert").split(".")[0]) - 1
            txt = widget.get("1.0", "end-1c")
            new, at, msg = copy_next(txt, ln)
            if new is not None:
                widget.delete("1.0", "end")
                widget.insert("1.0", new)
                widget.mark_set("insert", "%d.0" % (at + 1))
                widget.see("insert")
                widget.event_generate("<KeyRelease>")
            try:
                app.log(msg)
            except Exception:
                pass
        except Exception:
            pass
        return "break"
    widget.bind("<Control-d>", run)
    widget.bind("<Control-D>", run)
    return run
