"""
Write one short note at every place of the website that uses the shortage in the Taipei region:
the demand per region behind it is being corrected (notes/log.md, 2026-12-24).

A page marks the place with <p class="region-note" data-note="region-demand"></p>; the text
exists only here. stamp_assets.py runs this script. When the corrected runs are published,
delete the marked paragraphs, this file and its call in stamp_assets.py.

    python viewer/region_note.py
"""

import re
from pathlib import Path

DOCS = Path(__file__).resolve().parents[1] / "docs"
NOTE_RE = re.compile(r'(<p class="region-note" data-note="region-demand">).*?(</p>)', re.S)
EN = ('The demand per region is being corrected: the model puts too much of it into Taipei. This shortage may become much '
      'smaller; that is not tested yet. <a href="data-gaps.html#cmp-regions">Details</a>')
ZH = ('各分區的用電正在修正：模型把過多用電放在台北。這項缺電結果可能大幅縮小，但尚未測試。'
      '<a href="data-gaps.html#cmp-regions">詳情</a>')


def apply(docs=DOCS):
    changed = []
    for path in sorted(docs.glob("*.html")):
        text = path.read_text(encoding="utf-8")
        new = NOTE_RE.sub(lambda m: f'{m.group(1)}<span class="t-en">{EN}</span><span class="t-zh">{ZH}</span>{m.group(2)}', text)
        if new != text:
            path.write_text(new, encoding="utf-8")
            changed.append(path.name)
    return changed


if __name__ == "__main__":
    print(f"note updated in: {', '.join(apply()) or 'no page'}")
