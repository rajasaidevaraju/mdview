"""Post-processing of the generated HTML for Qt's rich-text engine."""

import re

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
