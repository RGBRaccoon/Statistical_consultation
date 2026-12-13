"""번호가 붙은 보고서의 Markdown, 오프라인 HTML, GitHub 노트북을 함께 생성한다."""
import base64
import hashlib
import json
import mimetypes
import re
from html import escape
from pathlib import Path

import markdown

DIRECTORY = Path(__file__).resolve().parent
IMAGE = re.compile(r"!\[([^\]\n]*)\]\(([^()\s]+)\)")


def export(path):
    source = path.read_text(encoding="utf-8-sig")
    attachments = {}

    def encoded(match):
        alt, url = match.groups()
        if url.startswith("data:image/"):
            head, payload = url.split(",", 1)
            mime = head[5:].split(";")[0]
            raw = base64.b64decode(payload, validate=True)
        else:
            file = path.parent / url
            raw = file.read_bytes()
            mime = mimetypes.guess_type(file.name)[0]
            payload = base64.b64encode(raw).decode("ascii")
        key = hashlib.sha256(raw).hexdigest() + mimetypes.guess_extension(mime)
        attachments[key] = {mime: payload}
        return f"![{alt}](data:{mime};base64,{payload})"

    embedded = IMAGE.sub(encoded, source)
    if embedded != source:
        path.write_text(embedded, encoding="utf8")
    html_source = re.sub(r"(?<=\d)<(?=[A-Za-z])", "&lt;", embedded)
    body = markdown.markdown(html_source, extensions=["tables", "fenced_code"])
    style = "body{font:17px/1.65 system-ui,sans-serif;max-width:76rem;margin:auto;padding:2rem}img{max-width:100%;height:auto}table{display:block;overflow:auto;border-collapse:collapse}th,td{padding:.35em .65em;border:1px solid #aaa}"
    page = f'<!doctype html><html lang="ko"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{escape(path.stem)}</title><style>{style}</style><main>{body}</main></html>'
    path.with_suffix(".html").write_text(page, encoding="utf8")
    for key, bundle in attachments.items():
        mime, payload = next(iter(bundle.items()))
        embedded = embedded.replace(f"](data:{mime};base64,{payload})", f"](attachment:{key})")
    cell = dict(cell_type="markdown", metadata={}, source=embedded.splitlines(True), attachments=attachments)
    book = dict(nbformat=4, nbformat_minor=4, metadata={}, cells=[cell])
    path.with_suffix(".ipynb").write_text(json.dumps(book, ensure_ascii=False, indent=1)+"\n", encoding="utf8")


if __name__ == "__main__":
    for report in sorted(DIRECTORY.glob("[0-9][0-9]_*.md")):
        export(report)
