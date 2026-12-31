def _sheet_in(node):
    import wr_parts as PT
    if any(k["tag"] == PT.T_LPTA for k in node["kids"]):
        return PT._own_sheet(node)
    for k in node["kids"]:
        got = _sheet_in(k)
        if got is not None:
            return got
    return None


def learn_new(doc):
    have = doc.tpl_scripts
    for ch in getattr(doc, "pending_tpl_chunks", None) or ():
        import wr_lgedit_core as core
        name = core.chunk_template_name(ch)
        if not name or name in have:
            continue
        import wr_actorlib as AL
        try:
            blob = ch.to_bytes(0)
            tree, _ = AL._parse_chunk(blob, 0, len(blob))
            have[name] = (_sheet_in(tree) if tree else "") or ""
        except Exception:
            have[name] = ""


def tpl_sheets(doc):
    have = getattr(doc, "tpl_scripts", None)
    if have is None:
        return {}
    learn_new(doc)
    edits = getattr(doc, "tpl_script_edits", None)
    if not edits:
        return have
    out = dict(have)
    out.update(edits)
    return out