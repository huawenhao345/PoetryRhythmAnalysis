from __future__ import annotations

import hashlib

from .domain import Character, Document, PoemLine


def is_han(ch: str) -> bool:
    return any(
        start <= ord(ch) <= end
        for start, end in (
            (0x3400, 0x4DBF),
            (0x4E00, 0x9FFF),
            (0xF900, 0xFAFF),
            (0x20000, 0x2FA1F),
            (0x30000, 0x323AF),
        )
    )


def parse_document(text: str) -> Document:
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    characters, lines, stanza_ids = [], [], []
    offset, han_index, stanza = 0, 0, 0
    new_stanza = True
    for line_number, raw in enumerate(text.split("\n")):
        if not raw.strip():
            new_stanza = True
            offset += len(raw) + 1
            continue
        if new_stanza:
            stanza += 1
            stanza_ids.append(f"s{stanza}")
            new_stanza = False
        sid, lid = f"s{stanza}", f"l{line_number}"
        ids = []
        for i, ch in enumerate(raw):
            cid = f"c{offset + i}"
            ids.append(cid)
            if is_han(ch):
                han_index += 1
            characters.append(
                Character(
                    id=cid,
                    offset=offset + i,
                    text=ch,
                    line_id=lid,
                    stanza_id=sid,
                    han_index=han_index if is_han(ch) else None,
                )
            )
        lines.append(
            PoemLine(
                id=lid,
                stanza_id=sid,
                start=offset,
                end=offset + len(raw),
                text=raw,
                character_ids=ids,
            )
        )
        offset += len(raw) + 1
    return Document(
        text=text,
        content_hash=hashlib.sha256(text.encode()).hexdigest(),
        characters=characters,
        lines=lines,
        stanza_ids=stanza_ids,
    )
