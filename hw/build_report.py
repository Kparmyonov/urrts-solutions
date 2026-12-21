"""Generate PDF with Markdown 3.11.4 and WeasyPrint 70.0."""

from pathlib import Path
import markdown
from weasyprint import HTML

root = Path(__file__).resolve().parents[1] / "reports/hw"
src = (root / "report.md").read_text()
title, body = src.split("<!-- /титул -->")
title = title.replace('<div align="center">', "").replace("</div>", "")


def render(text):
    return markdown.markdown(text, extensions=["tables", "fenced_code"])


style = """
@page {size:A4; margin:20mm 15mm 20mm 30mm;
       @bottom-center {content:counter(page);font:12pt 'Liberation Serif'}}
@page:first {@bottom-center {content:none}}
body {margin:0; font:14pt/1.5 'Times New Roman','Liberation Serif'; overflow-wrap:anywhere}
header {text-align:center;break-after:page;line-height:1.35}
header p {margin:0 0 8mm}
header table {font-size:12pt;margin:12mm 0}
header td,header th {border:none;background:white}
h2,h3 {break-after:avoid;font-size:16pt;margin:12pt 0 6pt}
h3 {font-size:14pt}
p {margin:5pt 0;text-align:justify;orphans:2;widows:2}
header p {text-align:center}
a {color:#153e61}
code {font:10pt 'DejaVu Sans Mono'}
pre {white-space:pre-wrap;line-height:1.1;background:#f2f5f8;padding:6pt}
table {overflow-wrap:normal;hyphens:auto;border-collapse:collapse;font:10.5pt/1.18 'Liberation Serif'; width:100%;margin:7pt 0}
td,th {border:.6pt solid #8095a7;padding:3pt}
th {background:#e5edf3}
tr {break-inside:avoid}
td code,th code {font-size:8pt;overflow-wrap:anywhere;hyphens:none}
table:has(th:nth-child(6)) {font-size:9pt}
table:has(th:nth-child(6)) td,table:has(th:nth-child(6)) th {padding:2pt}
img {max-width:100%;max-height:140mm;display:block;margin:auto}
p:has(img), p.caption:has(+ table) {break-after:avoid}
p:last-child {break-inside:avoid}
pre {break-inside:avoid}

.caption {font:12pt/1.2 'Liberation Serif';break-inside:avoid}
"""
text = render(body)
for label in ["Рисунок", "Таблица"]:
    text = text.replace("<p>" + label + " ", '<p class="caption">' + label + " ")
html = (
    '<html lang="ru"><title>Многороботный склад. Бригада 7</title><style>'
    + style
    + "</style><header>"
    + render(title)
    + "</header>"
    + text
    + "</html>"
)


def relative_links(document, pdf):
    # Keep local report links portable when the checkout moves.
    base = root.as_uri() + "/"
    for obj in pdf.objects:
        if isinstance(obj, dict) and obj.get("Subtype") == "/Link":
            uri = obj.get("A", {}).get("URI")
            if uri and uri.string.startswith(base):
                uri.string = uri.string[len(base) :]


HTML(string=html, base_url=str(root) + "/").write_pdf(
    root / "report_hw7.pdf", finisher=relative_links
)
