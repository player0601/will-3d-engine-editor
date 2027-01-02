import os
import re
import shutil
import subprocess
import tempfile
import threading

_HERE = os.path.dirname(os.path.abspath(__file__))

EXE_NAME = "box_test.exe"
GAME_NAME = "WillRock_game.exe"
PLAY_DIR = "editor_play"
BESIDE = ("D3DIM700.DLL", "D3DImm.dll", "DDraw.dll", "dgVoodoo.conf", "controls.ini")
ENGINES = ("the rebuilt game (%s)" % GAME_NAME, "the test build (%s)" % EXE_NAME)

_CRASH_CODES = {
    0xC0000005: "access violation",
    0xC00000FD: "stack overflow",
    0xC0000094: "integer divide by zero",
    0xC000001D: "illegal instruction",
    0xC0000409: "stack buffer overrun",
    0x80000003: "breakpoint",
}


def find_exe(game_root=None, configured=None):
    cands = []
    if configured:
        cands.append(configured)
    cands.append(os.path.join(_HERE, "box_test", EXE_NAME))
    cands.append(os.path.join(_HERE, EXE_NAME))
    if game_root:
        cands.append(os.path.join(game_root, EXE_NAME))
        cands.append(os.path.join(game_root, "bin", EXE_NAME))
    for c in cands:
        if c and os.path.isfile(c):
            return os.path.abspath(c)
    return None


def find_game_exe(game_root=None):
    for c in ([os.path.join(game_root, "bin", GAME_NAME)] if game_root else []) + [
            os.path.join(_HERE, "box_test", GAME_NAME), os.path.join(_HERE, GAME_NAME)]:
        if os.path.isfile(c):
            return os.path.abspath(c)
    return None


def set_ini(text, section, key, value):
    lines, at, inside = text.split("\n"), None, False
    for i, ln in enumerate(lines):
        s = ln.strip().lower()
        if s.startswith("["):
            inside = s == "[%s]" % section.lower()
            if inside:
                at = i
        elif inside and re.match(r"%s\s*=" % re.escape(key.lower()), s):
            lines[i] = "%s=%s" % (key, value)
            return "\n".join(lines)
    if at is None:
        return text.rstrip("\n") + "\n\n[%s]\n%s=%s\n" % (section, key, value)
    lines.insert(at + 1, "%s=%s" % (key, value))
    return "\n".join(lines)


def _same(a, b):
    try:
        x, y = os.stat(a), os.stat(b)
        return x.st_size == y.st_size and int(x.st_mtime) == int(y.st_mtime)
    except OSError:
        return False


GAME_ENV = ("WR_GOD", "WR_DBGINFO", "WR_MARKS", "WR_GUNS")


def prepare_game(exe, game_root, lg_path, windowed=True, still=False):
    d = os.path.join(game_root, PLAY_DIR)
    os.makedirs(d, exist_ok=True)
    run = os.path.join(d, GAME_NAME)
    if not _same(exe, run):
        shutil.copy2(exe, run)
    b = os.path.join(game_root, "bin")
    for n in BESIDE:
        if os.path.isfile(os.path.join(b, n)) and not _same(os.path.join(b, n), os.path.join(d, n)):
            shutil.copy2(os.path.join(b, n), os.path.join(d, n))
    name = os.path.basename(lg_path)
    sc = os.path.join(d, "scenes")
    os.makedirs(sc, exist_ok=True)
    os.makedirs(os.path.join(d, "saves"), exist_ok=True)
    real = os.path.join(game_root, "scenes")
    want = {f.lower(): os.path.join(real, f) for f in os.listdir(real) if f.lower().endswith(".lg")} if os.path.isdir(real) else {}
    want.pop(name.lower(), None)
    for f in os.listdir(sc):
        src = want.get(f.lower())
        if src and os.path.samefile(src, os.path.join(sc, f)):
            del want[f.lower()]
        else:
            os.remove(os.path.join(sc, f))
    for f, src in want.items():
        try:
            os.link(src, os.path.join(sc, f))
        except OSError:
            break
    shutil.copyfile(lg_path, os.path.join(sc, name))
    with open(os.path.join(b, "willrock.ini"), encoding="latin-1", newline="") as fh:
        t = fh.read().replace("\r\n", "\n")
    for sec, key, val in (("Level", "File", "..\\%s\\scenes\\%s" % (PLAY_DIR, name)),
                          ("Level", "pathScn", '"..\\%s\\scenes"' % PLAY_DIR),
                          ("Level", "pathSAVEGAME", "..\\%s\\saves" % PLAY_DIR), ("Video", "UseMenu", "No"),
                          ("Video", "VIDEO_Show", "No"), ("Video", "VIDEO_FullScr", "No" if windowed else "Yes"),
                          ("Movies", "UbiSoftLogo", "none"), ("Movies", "Saber3dLogo", "none")):
        t = set_ini(t, sec, key, val)
    if still:
        t = set_ini(t, "Debug", "Decomp_OFF_AI", "Yes")
    with open(os.path.join(d, "willrock.ini"), "w", encoding="latin-1", newline="") as fh:
        fh.write(t.replace("\n", "\r\n"))
    conf = os.path.join(d, "dgVoodoo.conf")
    if os.path.isfile(conf) and windowed:
        with open(conf, encoding="latin-1", newline="") as fh:
            t = fh.read()
        with open(conf, "w", encoding="latin-1", newline="") as fh:
            fh.write(re.sub(r"(?mi)^(FullScreenMode\s*=\s*)\w+", r"\g<1>false", t))
    return run, d


def launch_game(exe, game_root, lg_path, on_exit=None, env_extra=None, windowed=True):
    run, d = prepare_game(exe, game_root, lg_path, windowed, bool((env_extra or {}).get("WR_NOAI")))
    env = {k: v for k, v in os.environ.items() if not k.startswith("WR_")}
    env.update({k: v for k, v in (env_extra or {}).items() if k in GAME_ENV})
    env["WR_ESCQUIT"] = "1"
    if windowed:
        env["__COMPAT_LAYER"] = "HIGHDPIAWARE"
    proc = subprocess.Popen([run], cwd=d, env=env)
    if on_exit:
        threading.Thread(target=lambda: on_exit(proc.wait()), daemon=True).start()
    return proc


def marks_path():
    d = os.path.join(tempfile.gettempdir(), "wr_playtest")
    os.makedirs(d, exist_ok=True)
    return os.path.join(d, "marks.txt")


def read_marks(path=None):
    out = []
    try:
        with open(path or marks_path(), encoding="latin-1") as fh:
            for ln in fh:
                c = ln.rstrip("\r\n").split("\t")
                if len(c) != 8:
                    continue
                v = [[float(x) for x in s.split()] for s in c[5:]]
                if all(len(x) == 3 for x in v):
                    out.append({"kind": c[0], "name": c[1], "wall": c[2], "face": int(c[3]), "tex": c[4],
                                "at": v[0], "eye": v[1], "dir": v[2]})
    except (OSError, ValueError):
        pass
    return out


def log_errors(game_root):
    out = []
    try:
        with open(os.path.join(game_root, PLAY_DIR, "WillRock_log.txt"), encoding="latin-1") as fh:
            for ln in fh:
                m = re.match(r"\S+\s+\S+ err\s+(.*\S)", ln)
                if m and m.group(1) != "QQQ" and m.group(1) not in out and not re.match(
                        r"Error loading file .*_(here|playtest)$", m.group(1)):
                    out.append(m.group(1))
    except OSError:
        pass
    return out


def describe_exit(code):
    if code is None:
        return "still running"
    u = code & 0xFFFFFFFF
    if u in _CRASH_CODES:
        return "crashed: %s (0x%08X)" % (_CRASH_CODES[u], u)
    if u >= 0xC0000000:
        return "crashed (0x%08X)" % u
    if code == 0:
        return "exited normally"
    return "exited with code %d" % code


def playtest_path(doc):
    base = os.path.splitext(os.path.basename(doc.source_path or "level.lg"))[0]
    while base.lower().endswith("_playtest") and len(base) > 9:
        base = base[:-9]
    d =os.path.join(tempfile.gettempdir(), "wr_playtest")
    os.makedirs(d, exist_ok=True)
    return os.path.join(d, base + "_playtest.lg")


def old_dir():
    d = os.path.join(tempfile.gettempdir(), "wr_playtest", "old")
    os.makedirs(d, exist_ok=True)
    return d


def keep_old(path, most=20):
    import filecmp
    import glob
    import shutil
    import time
    try:
        if not os.path.isfile(path):
            return None
        base = os.path.splitext(os.path.basename(path))[0]
        have = sorted(glob.glob(os.path.join(glob.escape(old_dir()), glob.escape(base) + "_????-??-??_??-??-??.lg")))
        if have and filecmp.cmp(have[-1], path, shallow=False):
            return have[-1]
        to = os.path.join(old_dir(), "%s_%s.lg" % (base, time.strftime("%Y-%m-%d_%H-%M-%S", time.localtime(os.path.getmtime(path)))))
        shutil.copy2(path, to)
        for f in (have + [to])[:-most]:
            os.remove(f)
        return to
    except OSError:
        return None


def _hidden():
    if os.name != "nt":
        return {}
    si = subprocess.STARTUPINFO()
    si.dwFlags |= subprocess.STARTF_USESHOWWINDOW
    return {"startupinfo": si, "creationflags": 0x08000000}


def check_level(exe, game_root, lg_path, timeout=180):
    """Load the level with the game's own scene reader (box_test --checklevel), no window.
    Returns (ok, summary, error_lines, all_lines)."""
    cmd = [exe, "--checklevel", lg_path]
    if game_root:
        cmd[1:1] = ["--game", game_root]
    try:
        p = subprocess.run(cmd, cwd=os.path.dirname(exe), capture_output=True,
                           timeout=timeout, **_hidden())
    except subprocess.TimeoutExpired:
        return False, "the game's level loader hung (no answer after %ds)" % timeout, [], []
    except OSError as e:
        return False, "could not start %s: %s" % (exe, e), [], []
    out = (p.stdout or b"").decode("latin1", "replace").splitlines()
    out += (p.stderr or b"").decode("latin1", "replace").splitlines()
    errors = [l for l in out if l.startswith("ERROR") or "Not rebuilt yet" in l]
    if p.returncode == 0:
        return True, "the game loads this level (CHECK OK)", errors, out
    if p.returncode == 3:
        summary = "the game would draw this level wrong or crash on it (%d problem(s))" % max(1, len(errors))
    elif p.returncode == 2:
        summary = "the game's scene reader rejects this file"
    else:
        summary = "the game's level loader %s while reading this level" % describe_exit(p.returncode)
    return False, summary, errors, out


DBG_PARTS = (("pos", "Player position / level name"), ("domains", "Domains drawn in 3D + the ones you are in"),
             ("scripts", "Scripts of the domains you are in"), ("player", "Player state"),
             ("weapon", "Weapon state"), ("enemies", "Nearby enemies' state"),
             ("target", "What the crosshair is on"), ("stats", "Frame rate and counts"),
             ("coll", "Collision around the player"),
             ("look", "What you look at: object, face, texture, solid or not (rebuilt game)"))


def playtest_env(opts, cam=None):
    env = {}
    o = opts or {}
    if o.get("god"):
        env["WR_GOD"] = "1"
    if o.get("noai"):
        env["WR_NOAI"] = "1"
    w = o.get("weapons", "all")
    if w == "level start":
        env["WR_STARTAMMO"] = "1"
    elif w in ("shovel only", "no weapons"):
        env["WR_SHOVELONLY"] = "1"
        env["WR_STARTWPN"] = "0"
    if o.get("at_camera") and cam:
        (x, y, z), (dx, dz) = cam
        env["WR_GOTOPOS"] = "%.3f %.3f %.3f %.4f %.4f" % (x, y, z, dx, dz)
    mask = 0
    for i, (k, _lab) in enumerate(DBG_PARTS):
        if o.get("dbg_" + k):
            mask |= 1 << i
    if mask:
        env["WR_DBGINFO"] = "%X" % mask
    if o.get("nofog"):
        env["WR_NOFOG"] = "1"
    if o.get("nospots"):
        env["WR_NOSPOTS"] = "1"
    if o.get("nocomics"):
        env["WR_NOCOMICS"] = "1"
    if o.get("noflash"):
        env["WR_NOFLASH"] = "1"
    return env


def launch(exe, game_root, lg_path, on_exit=None, env_extra=None, windowed=True):
    """Start the level in box_test (no menu). on_exit(code) is called from a worker thread when it ends."""
    cmd = [exe, "--nomenu", "--level", lg_path]
    if windowed:
        cmd.append("--windowed")
    if game_root:
        cmd[1:1] = ["--game", game_root]
    env = dict(os.environ)
    for k in list(env):
        if k.startswith("WR_") and k not in ("WR_GAME_DIR",):
            env.pop(k)
    env.update(env_extra or {})
    if windowed:
        env["__COMPAT_LAYER"] = "HIGHDPIAWARE"
    proc = subprocess.Popen(cmd, cwd=os.path.dirname(exe), env=env)
    if on_exit:
        def wait():
            on_exit(proc.wait())
        threading.Thread(target=wait, daemon=True).start()
    return proc
