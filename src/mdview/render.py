"""Post-processing of the generated HTML for Qt's rich-text engine."""

import html
import re
from concurrent.futures import ThreadPoolExecutor
from threading import local

import markdown

# Each converter owns mutable extension state, so the UI and worker each
# reuse their own instance.
_converters = local()
preview_worker = ThreadPoolExecutor(max_workers=1, thread_name_prefix="mdview-render")


def opening_passage(source):
    if len(source) < 16_384:
        return None
    prefix = source[:6_400]
    boundary = prefix.rfind("\n\n")
    return prefix[:boundary] if boundary > 0 else prefix


def markdown_converter():
    if not hasattr(_converters, "markdown"):
        _converters.markdown = markdown.Markdown(extensions=[
            "fenced_code", "codehilite", "tables", "toc", "extra", "nl2br"])
    return _converters.markdown


def convert_markdown(source, css, row_color, code_color):
    try:
        body = markdown_converter().reset().convert(source)
        body = style_copy_links(shade_table_rows(body, row_color), code_color)
    except Exception as error:
        body = (f"<h1>Error rendering markdown</h1><p>{html.escape(str(error))}</p>"
                f"<pre>{html.escape(source)}</pre>")
    return css + body


BODY = re.compile(r"<tbody>(.*?)</tbody>", re.DOTALL | re.IGNORECASE)
ROW = re.compile(r"<tr[^>]*>.*?</tr>", re.DOTALL | re.IGNORECASE)
CELL = re.compile(r"<td(?=[\s>])", re.IGNORECASE)

COPY_LINK = re.compile(r'<a href="copy:', re.IGNORECASE)


def shade_table_rows(html, color):
    """Give every second body row of each table a tinted background."""

    def shade_body(match):
        rows = []
        last = 0
        for index, row in enumerate(ROW.finditer(match.group(1))):
            rows.append(match.group(1)[last:row.start()])
            text = row.group(0)
            if index % 2 == 1:
                text = CELL.sub(f'<td style="background-color: {color};"', text)
            rows.append(text)
            last = row.end()
        rows.append(match.group(1)[last:])
        return "<tbody>" + "".join(rows) + "</tbody>"

    return BODY.sub(shade_body, html)


def style_copy_links(html, color):
    """Keep copy: links looking like the inline code they wrap."""
    return COPY_LINK.sub(
        f'<a style="color: {color}; text-decoration: none;" href="copy:', html)
