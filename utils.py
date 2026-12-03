import re

from nbconvert.exporters.html import HTMLExporter as HtmlExporter
import typer

app = typer.Typer(context_settings={"help_option_names": ["-h", "--help"]})

def has_magic(line: str) -> bool:
    MAGIC_RE = re.compile(
        r"\S*(?P<prefix>%%)(?P<magic_name>[A-Za-z_]*).*"
    )

    match = MAGIC_RE.match(line)
    if match:
        name = match.groupdict()["magic_name"]
        if name: 
            return name
        return "html" 

def ansi2html(text: str) -> str:
    from ansi2html import Ansi2HTMLConverter
    conv = Ansi2HTMLConverter()
    return conv.convert(text)

def dict2css(style: dict) -> str:
    from dict2css import dumps
    return dumps(style)

def prepare_href_src_for_github(soup):
    for tag in soup.find_all(["a", "img"], href=True):
        if tag.name == "a" and tag["href"].startswith("/"):
            tag["href"] = "{{site.baseurl}}" + tag["href"]
        if tag.name == "img" and tag["src"].startswith("/"):
            tag["src"] = "https://github.com" + tag["src"]

class Exporter(HtmlExporter):
    template_name = "templates/template.html.j2"

    def markdown2html(self, source):
        from midgy.tangle import get_markdown_it
        md = get_markdown_it()
        return md.render(source)


    def from_notebook_node(self, nb, resources=None, **kw):   
        self.environment.filters.update(has_magic=has_magic, dict2css=dict2css, ansi2html=ansi2html)
        result = super().from_notebook_node(nb, resources=resources, **kw)
        import bs4
        soup = bs4.BeautifulSoup(result[0], "html.parser")
        metadata = result[1]
        attachments = {}
        for cell in nb.cells:
            if "attachments" in cell:
                attachments.update(cell["attachments"])
        for img in soup.select("img[src^='attachment:']"):
            src = img["src"].replace("attachment:", "")
            if src in attachments:
                for mimetype, data in attachments[src].items():
                    if mimetype.startswith("image/"):
                        img["src"] = "data:" + mimetype + ";base64," + data
                        break
        headings = []
        for i,heading in enumerate(soup.select("h1, h2, h3, h4, h5, h6")):
            if i == 0:
                soup.head.title.clear()
                soup.head.title.append(heading.get_text())
            if "id" not in heading.attrs:
                heading["id"] = heading.get_text().replace(" ", "-").lower()
                heading_link = soup.new_tag("a", href="#" + heading["id"])
                heading_link.extend(heading.children)
                heading.append(heading_link)
                heading.append(heading_link)
                headings.append(heading)


        nav = soup.select("nav.headings>ol.headings")
        cell_items = list(soup.select("ol.cells>li.cell"))
        for detail in soup.select("table.details>tbody>tr"):
            cell = int(detail.td.text) - 1 
            headings = list(cell_items[cell].select("h1, h2, h3, h4, h5, h6"))
            if headings:
                a_tag = soup.new_tag("a", href="#" + headings[0]["id"])
                a_tag.string = headings[0].get_text()
                detail.select_one("td:nth-child(3)").string = headings[0].name[1]
                detail.select_one("td:nth-child(4)").append(a_tag)
                detail.select_one("td:nth-child(5)").string = str(cell_items[cell].select("pre code")[0].get_text().count("\n") + 1) if cell_items[cell].select("pre code") else "0"
                detail.select_one("td:nth-child(6)").string = ", ".join(cell_items[cell].get("class", []))

                for heading in headings[1:]:
                    a_tag = soup.new_tag("a", href="#" + heading["id"])
                    a_tag.string = heading.get_text()
                    detail.insert_after(soup.new_tag("tr", role="group"))
                    new_detail = detail.find_next("tr")
                    new_detail.append(soup.new_tag("th", **{"class": "id"}))
                    new_detail.append(soup.new_tag("td", **{"class": "index"}))
                    new_detail.append(soup.new_tag("td", **{"class": "level"}))
                    new_detail.append(soup.new_tag("td", **{"class": "heading", "role": "listitem"}))
                    new_detail.append(soup.new_tag("td", **{"class": "loc"}))
                    new_detail.append(soup.new_tag("td", **{"class": "tags"}))
                    cell_link = "#" + cell_items[cell]["id"]
                    new_detail.select_one("td:nth-child(2)").append(soup.new_tag("a", href=cell_link, string=str(cell + 1)))
                    new_detail.select_one("td:nth-child(3)").string = heading.name[1]
                    new_detail.select_one("td:nth-child(4)").append(a_tag)
                    new_detail.select_one("td:nth-child(5)").string = str(cell_items[cell].select("pre code")[0].get_text().count("\n") + 1) if cell_items[cell].select("pre code") else "0"
                    new_detail.select_one("td:nth-child(6)").string = ", ".join(cell_items[cell].get("class", []))
                    # new_detail.select_one("td:nth-child(2)").append(soup.new_tag("a", href=cell_link, string=str(cell + 1)))
                    # new_detail.select_one("td:nth-child(3)").string = a_tag.string
                    # new_detail.select_one("td:nth-child(4)").append(a_tag)
                    # new_detail.select_one("td:nth-child(5)").string = str(cell_items[cell].select("pre code")[0].get_text().count("\n") + 1) if cell_items[cell].select("pre code") else "0"
                    # new_detail.select_one("td:nth-child(6)").string = ", ".join(cell_items[cell].get("class", []))


        # if headings:
        #     soup.select_one("details.headings")["open"] = "open"
        # prepare_href_src_for_github(soup)
        return str(soup), metadata

        return "---\n" + "{" + "}\n---\n" + str(soup), metadata

@app.command("serve")
def serve_directory(directory: str = "."):
    """a flask app, that serves files from a directory with jinja templates"""
    from flask import Flask, send_from_directory, render_template
    from jinja_frontmatter import YAMLFrontmatterExtension  
    app = Flask(__name__, template_folder=directory)
    app.jinja_env.add_extension(YAMLFrontmatterExtension)
    @app.route("/<path:filename>")
    def serve_file(filename):
        if filename.endswith(".html"):
            return render_template(filename, directory=directory, filename=filename, site=dict(baseurl="antisocial"))
        return send_from_directory(directory, filename)
    app.run(debug=True)

@app.command("export")
def export_notebook(file: str):
    """Export a Jupyter notebook to an HTML file.

    Args:
        file (str): Path to the Jupyter notebook file to export.
    """
    from nbformat import read
    with open(file, "r", encoding="utf-8") as f:
        nb = read(f, as_version=4)
    exporter = Exporter(template_file = "templates/template.html.j2")
    html, metadata = exporter.from_notebook_node(nb)
    output_file = file.rsplit(".", 1)[0] + ".html"
    with open(output_file, "w", encoding="utf-8") as f:
        f.write(html)
    print(f"Exported HTML to {output_file}")

@app.command("strip-tspan")
def remove_tspan_from_svg_file(file):
    """Remove all <tspan> elements from an SVG file, unwrapping their content.

    Args:
        file (str): Path to the SVG file to process.
    """
    import bs4
    with open(file, "r", encoding="utf-8") as f:
        soup = bs4.BeautifulSoup(f, "xml")
    for tspan in soup.find_all("tspan"):
        tspan.unwrap()
    with open(file, "w", encoding="utf-8") as f:
        f.write(str(soup).replace("<svg:", "<").replace("</svg:", "</"))

@app.command("image-to-text")
def image_to_text(image_path: str, output_svg_path: str, embed_image: bool = False):
    """Convert an image to an SVG file with OCR-detected text.

    Args:
        image_path (str): Path to the input image.
        output_svg_path (str): Path to the output SVG file.
        embed_image (bool, optional): Whether to embed the original image in the SVG. Defaults to False.
    """
    ocr_to_svg(image_path, output_svg_path, embed_image)

def ocr_to_svg(image_path, output_svg_path, embed_image=False):
    img = Image.open(image_path)
    width, height = img.size

    # Extract word-level bounding boxes and text
    data = pytesseract.image_to_data(img, output_type=Output.DICT)

    svg_lines = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">'
    ]

    # Optional: Embed the original raster image as a background layer
    if embed_image:
        svg_lines.append(f'  <image href="{html.escape(image_path)}" width="{width}" height="{height}" />')

    svg_lines.append('  <g font-family="sans-serif" fill="black">')

    for i in range(len(data["text"])):
        word = data["text"][i].strip()
        conf = int(data["conf"][i])

        # Filter out empty blocks and low-confidence noise
        if word and conf > 30:
            x = data["left"][i]
            y = data["top"][i]
            h = data["height"][i]

            # SVG <text> y-coordinate represents the baseline, so add box height
            baseline_y = y + int(h * 0.85)
            escaped_word = html.escape(word)

            svg_lines.append(
                f'    <text x="{x}" y="{baseline_y}" font-size="{h}px">{escaped_word}</text>'
            )

    svg_lines.append("  </g>")
    svg_lines.append("</svg>")

    with open(output_svg_path, "w", encoding="utf-8") as f:
        f.write(
            "\n".join(svg_lines)
        )



if __name__ == "__main__":
    app()