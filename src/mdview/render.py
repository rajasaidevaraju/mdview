"""Post-processing of the generated HTML for Qt's rich-text engine."""

import re

# Qt's rich text supports neither :nth-child nor a background on <tr>, so the
# alternating shading has to be baked into the cells of every other body row
BODY = re.compile(r"<tbody>(.*?)</tbody>", re.DOTALL | re.IGNORECASE)
ROW = re.compile(r"<tr[^>]*>.*?</tr>", re.DOTALL | re.IGNORECASE)
CELL = re.compile(r"<td(?=[\s>])", re.IGNORECASE)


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
