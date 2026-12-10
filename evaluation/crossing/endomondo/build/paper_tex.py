"""Typeset the report as a two-column paper in the ACM conference template (acmart, sigconf: the format of CHI papers).

make_report.py hands every heading, paragraph, figure and table to a Paper; build() writes the LaTeX source next to
this file and compiles it with tectonic (https://tectonic-typesetting.github.io), which fetches the template itself.
"""
import html
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

SPECIAL = {"\\": r"\textbackslash{}", "&": r"\&", "%": r"\%", "$": r"\$", "#": r"\#", "_": r"\_", "{": r"\{", "}": r"\}",
           "~": r"\textasciitilde{}", "^": r"\textasciicircum{}"}
TAG = re.compile(r"<(/?)(b|i|u|sub|font|link)\b([^>]*)>")
CITE = re.compile(r"\[(\d+(?:(?:, ?|–)\d+)*)\]")
WIDE = {"fig-model.png": 0.74, "fig7-main.png": 0.9, "fig-study.png": 0.7}      # figures that span both columns, and how much
LABEL = re.compile(r"^(Figure|Table) \d+\.\s*")                                 # LaTeX numbers figures and tables itself


SMALL = {"a", "an", "and", "at", "by", "for", "in", "of", "on", "or", "the", "to", "with"}


def title_case(text):
    """Headline capitals, as the template's titles have them."""
    words, first = [], True
    for word in text.split(" "):
        parts = [w if (w.lower() in SMALL and not first) else w[:1].upper() + w[1:] for w in word.split("-")]
        words.append("-".join(parts))
        first = word.endswith(":")
    return " ".join(words)


def plain(text):
    return "".join(SPECIAL.get(c, c) for c in html.unescape(text))


def _cite(match):
    keys = []
    for part in re.split(r", ?", match.group(1)):
        if "–" in part:
            a, b = part.split("–")
            keys += range(int(a), int(b) + 1)
        else:
            keys.append(int(part))
    return r"\cite{" + ",".join(f"r{k}" for k in keys) + "}"


def tex(text, cite=True):
    """The report's small markup (<b>, <i>, <font color>, <link href>) as LaTeX; [5] and [2–4] become citations."""
    def chunk(s):
        s = plain(s)
        return CITE.sub(_cite, s) if cite else s
    out, pos, closers = [], 0, []
    for m in TAG.finditer(text):
        out.append(chunk(text[pos:m.start()]))
        pos = m.end()
        closing, name, attrs = m.groups()
        if closing:
            out.append(closers.pop() if closers else "")
            continue
        if name == "b":
            out.append(r"\textbf{"); closers.append("}")
        elif name == "i":
            out.append(r"\emph{"); closers.append("}")
        elif name == "sub":
            out.append(r"\textsubscript{"); closers.append("}")
        elif name == "font":
            colour = re.search(r'color="#([0-9A-Fa-f]{6})"', attrs)
            out.append(r"\textcolor[HTML]{%s}{" % colour.group(1).upper() if colour else "{"); closers.append("}")
        elif name == "link":
            url = re.search(r'href="([^"]+)"', attrs).group(1)
            out.append(r"\href{%s}{" % url.replace("%", r"\%").replace("#", r"\#").replace("&", r"\&")); closers.append("}")
        else:                                                                    # <u>: links are already marked by the template
            closers.append("")
    out.append(chunk(text[pos:]))
    return "".join(out)


class Paper:
    def __init__(self):
        self.top, self.abstract, self.body = [], [], []
        self.teaser = None
        self.acks = self.ai = None
        self.refs = {}
        self.started = False                                                     # the first section heading has been seen

    # ---- what make_report.py calls
    def p(self, text, kind):
        if kind == "top":
            self.top.append(text)
        elif kind == "ref":
            number = re.match(r"\[(\d+)\] ", text)
            if number:
                self.refs[int(number.group(1))] = text[number.end():]
            elif text.startswith("<b>Acknowledgements.</b>"):
                self.acks = text.split("</b>", 1)[1].strip()
            elif text.startswith("<b>AI usage statement.</b>"):
                self.ai = text.split("</b>", 1)[1].strip()
            else:
                self.body.append(tex(text) + "\n")
        elif not self.started:
            self.abstract.append(text)
        elif kind == "step":
            self.body.append(r"\par\smallskip\noindent\hangindent=1.4em\hangafter=1 " + tex(text) + "\\par\n")
        else:
            self.body.append(tex(text) + "\n")

    def h1(self, text):
        self.started = True
        if not text.startswith("Acknowledgements"):
            self.body.append(r"\section{%s}" % tex(text) + "\n")

    def h2(self, text, *following):
        self.body.append(r"\subsection{%s}" % tex(text) + "\n")
        self.body.extend(tex(t) + "\n" for t in following)

    def figure(self, file, caption):
        caption = LABEL.sub("", caption)
        if file == "fig-teaser.png":
            self.teaser = (file, caption)
            return
        star, width = ("*", r"%.2f\textwidth" % WIDE[file]) if file in WIDE else ("", r"\columnwidth")
        self.body.append("\\begin{figure%s}[t]\n  \\centering\n  \\includegraphics[width=%s]{%s}\n  \\caption{%s}\n"
                         "  \\Description{%s}\n\\end{figure%s}\n" % (star, width, file, tex(caption), plain(caption), star))

    def table(self, rows, widths, caption):
        star, size = ("*", r"\small") if len(rows[0]) >= 5 else ("", r"\footnotesize")
        total = float(sum(widths))
        spec = "".join(r">{\raggedright\arraybackslash}p{\dimexpr %.3f\linewidth-2\tabcolsep\relax}" % (w / total) for w in widths)
        lines = ["\\begin{table%s}[t]" % star, "  \\caption{%s}" % tex(LABEL.sub("", caption or "")), "  " + size,
                 "  \\begin{tabular}{%s}" % spec, "    \\toprule",
                 "    " + " & ".join(r"\textbf{%s}" % tex(str(c)) for c in rows[0]) + r" \\", "    \\midrule"]
        lines += ["    " + " & ".join(tex(str(c)) for c in row) + r" \\" for row in rows[1:]]
        lines += ["    \\bottomrule", "  \\end{tabular}", "\\end{table%s}" % star]
        self.body.append("\n".join(lines) + "\n")

    def box(self, text):
        self.body.append("\\par\\smallskip\\noindent\\fcolorbox{draftred}{white}{\\parbox{\\dimexpr\\linewidth-2\\fboxsep-2\\fboxrule\\relax}"
                         "{\\small %s}}\\par\\smallskip\n" % tex(text))

    # ---- the LaTeX source
    def source(self, draft):
        title, subtitle, author = (self.top + ["", "", ""])[:3]
        title = title_case(title)
        subtitle = subtitle.split("?")[0] + "?" if "?" in subtitle else subtitle          # one line under the title
        name, institution, course = ([part.strip() for part in author.split("·")] + ["", ""])[:3]
        out = [r"\documentclass[sigconf,nonacm]{acmart}", r"\usepackage{booktabs}", r"\usepackage{array}", r"\usepackage{eso-pic}",
               r"\graphicspath{{figures/}}", r"\definecolor{draftred}{HTML}{A74322}", r"\settopmatter{printfolios=true}", r"\raggedbottom",
               r"\setlength{\tabcolsep}{4pt}"]
        if draft:
            out.append(r"\AddToShipoutPictureFG{\AtPageUpperLeft{\raisebox{-20pt}{\makebox[\paperwidth]{\color{draftred}"
                       r"\sffamily\bfseries\footnotesize DRAFT: the runner study values are placeholders}}}}")
        out += [r"\begin{document}", r"\title{%s}" % tex(title), r"\subtitle{%s}" % tex(subtitle), r"\author{%s}" % tex(name),
                r"\affiliation{%s\institution{%s}\city{Stony Brook}\state{New York}\country{USA}}"
                % (r"\department{%s}" % tex(course) if course else "", tex(institution))]
        if self.teaser:
            file, caption = self.teaser
            out += [r"\begin{teaserfigure}", r"  \includegraphics[width=\textwidth]{%s}" % file, r"  \caption{%s}" % tex(caption),
                    r"  \Description{%s}" % plain(caption), r"\end{teaserfigure}"]
        out += [r"\begin{abstract}", "\n\n".join(tex(a) for a in self.abstract), r"\end{abstract}",
                r"\ccsdesc[500]{Human-centered computing~Ubiquitous and mobile computing systems and tools}",
                r"\ccsdesc[300]{Human-centered computing~Empirical studies in ubiquitous and mobile computing}",
                r"\keywords{run tracking, automatic pause, crossing memory, GPS, keystroke-level model, Fitts' law}",
                r"\maketitle", ""]
        out.append("\n".join(self.body))
        if self.acks:
            out += [r"\begin{acks}", tex(self.acks), r"\end{acks}", ""]
        if self.ai:
            out += [r"\section*{AI Usage Statement}", tex(self.ai), ""]
        if self.refs:
            out.append(r"\begin{thebibliography}{%d}" % max(self.refs))
            out += [r"\bibitem{r%d} %s" % (n, tex(self.refs[n], cite=False)) for n in sorted(self.refs)]
            out.append(r"\end{thebibliography}")
        out.append(r"\end{document}")
        return "\n".join(out) + "\n"

    def build(self, tex_file, pdf_file, draft=False):
        """Write the source, compile it, put the PDF in place; returns the number of pages."""
        tex_file.write_text(self.source(draft))
        tectonic = shutil.which("tectonic") or "/opt/homebrew/bin/tectonic"
        with tempfile.TemporaryDirectory() as tmp:
            run = subprocess.run([tectonic, "--keep-logs", "--outdir", tmp, str(tex_file)], capture_output=True, text=True)
            if run.returncode:
                raise SystemExit("tectonic failed:\n" + run.stderr[-3000:])
            logs = list(Path(tmp).glob("*.log"))
            log = (logs[0].read_text(errors="replace") if logs else "") + run.stderr
            for line in sorted(set(re.findall(r"Missing character.*|Overfull \\hbox \((?:[2-9]\d|\d{3,})\.[^\n]*", log)))[:12]:
                print("  tex:", line[:150])
            shutil.copyfile(Path(tmp) / (tex_file.stem + ".pdf"), pdf_file)
        info = shutil.which("pdfinfo")
        pages = re.search(r"Pages:\s+(\d+)", subprocess.run([info, str(pdf_file)], capture_output=True, text=True).stdout) if info else None
        return int(pages.group(1)) if pages else "?"
