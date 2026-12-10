"""Post-processing of the generated HTML for Qt's rich-text engine."""

import html
import re
from threading import local

# Markdown and the worker thread are loaded on first use, not at import:
# together they cost ~70 ms that would otherwise delay the first window.

# Each converter owns mutable extension state, so the UI and worker each
# reuse their own instance.
_converters = local()
_worker = None


def preview_worker():
    """The thread that renders long documents in the background."""
    global _worker
    if _worker is None:
        from concurrent.futures import ThreadPoolExecutor
        _worker = ThreadPoolExecutor(max_workers=1, thread_name_prefix="mdview-render")
    return _worker


def warm_up():
    """Load Markdown on the worker thread, off the UI thread's startup path."""
    preview_worker().submit(markdown_converter)


def opening_passage(source):
    if len(source) < 16_384:
        return None
    prefix = source[:6_400]
    boundary = prefix.rfind("\n\n")
    return prefix[:boundary] if boundary > 0 else prefix


def is_mermaid_fence(match):
    classes = (match["attrs"] or "").lower().split()
    return (match["lang"] or "").lower() == "mermaid" or ".mermaid" in classes


def markdown_converter():
    if not hasattr(_converters, "markdown"):
        import markdown
        from markdown.extensions.codehilite import CodeHiliteExtension
        from markdown.extensions.extra import ExtraExtension
        from markdown.extensions.fenced_code import FencedBlockPreprocessor, FencedCodeExtension
        from markdown.preprocessors import Preprocessor
        from markdown.extensions.nl2br import Nl2BrExtension
        from markdown.extensions.tables import TableExtension
        from markdown.extensions.toc import TocExtension

        class MermaidFences(Preprocessor):
            def run(self, lines):
                source = "\n".join(lines)
                if "mermaid" not in source.lower():
                    return lines

                def diagram(match):
                    # ```mermaid, or the attribute form ```{.mermaid}
                    if not is_mermaid_fence(match):
                        return match[0]
                    code = html.escape(match["code"])
                    block = f'<pre data-mdview-mermaid="{self.md.diagram_theme}">{code}</pre>'
                    return "\n" + self.md.htmlStash.store(block) + "\n"

                # Match whole fences so Mermaid examples inside longer code
                # fences remain ordinary code.
                return FencedBlockPreprocessor.FENCED_BLOCK_RE.sub(diagram, source).split("\n")

        # Instances rather than names: a name makes Markdown scan every
        # installed package's entry points for it first (~30 ms)
        _converters.markdown = markdown.Markdown(extensions=[
            FencedCodeExtension(), CodeHiliteExtension(), TableExtension(),
            TocExtension(), ExtraExtension(), Nl2BrExtension()])
        _converters.markdown.preprocessors.register(MermaidFences(_converters.markdown),
                                                    "mermaid_fences", 26)
    return _converters.markdown


def convert_markdown(source, css, row_color, code_color, is_dark=False):
    try:
        converter = markdown_converter().reset()
        converter.diagram_theme = "dark" if is_dark else "default"
        body = converter.convert(source)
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
