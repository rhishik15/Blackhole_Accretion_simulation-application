#!/usr/bin/env python3
"""Build the XRDSpherical project report DOCX."""

from __future__ import annotations

from pathlib import Path

from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_ALIGN_VERTICAL, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor


PROJECT_ROOT = Path(__file__).resolve().parents[1]
OUT = PROJECT_ROOT / "XRDSpherical_Project_Report.docx"

BLUE = RGBColor(46, 116, 181)
DARK_BLUE = RGBColor(31, 77, 120)
INK = RGBColor(20, 20, 20)
MUTED = RGBColor(90, 90, 90)
LIGHT_FILL = "F2F4F7"
CALLOUT_FILL = "E8EEF5"
PLACEHOLDER_FILL = "F7F9FC"
BORDER = "B8C2CC"


def set_cell_shading(cell, fill: str) -> None:
    tc_pr = cell._tc.get_or_add_tcPr()
    shd = tc_pr.find(qn("w:shd"))
    if shd is None:
        shd = OxmlElement("w:shd")
        tc_pr.append(shd)
    shd.set(qn("w:fill"), fill)


def set_cell_border(cell, color: str = BORDER, size: str = "8") -> None:
    tc_pr = cell._tc.get_or_add_tcPr()
    tc_borders = tc_pr.first_child_found_in("w:tcBorders")
    if tc_borders is None:
        tc_borders = OxmlElement("w:tcBorders")
        tc_pr.append(tc_borders)
    for edge in ("top", "left", "bottom", "right"):
        tag = "w:" + edge
        element = tc_borders.find(qn(tag))
        if element is None:
            element = OxmlElement(tag)
            tc_borders.append(element)
        element.set(qn("w:val"), "single")
        element.set(qn("w:sz"), size)
        element.set(qn("w:space"), "0")
        element.set(qn("w:color"), color)


def set_cell_margins(cell, top=80, start=120, bottom=80, end=120) -> None:
    tc_pr = cell._tc.get_or_add_tcPr()
    tc_mar = tc_pr.first_child_found_in("w:tcMar")
    if tc_mar is None:
        tc_mar = OxmlElement("w:tcMar")
        tc_pr.append(tc_mar)
    for m, v in (("top", top), ("start", start), ("bottom", bottom), ("end", end)):
        node = tc_mar.find(qn(f"w:{m}"))
        if node is None:
            node = OxmlElement(f"w:{m}")
            tc_mar.append(node)
        node.set(qn("w:w"), str(v))
        node.set(qn("w:type"), "dxa")


def set_table_width(table, widths) -> None:
    table.alignment = WD_TABLE_ALIGNMENT.LEFT
    table.autofit = False
    tbl = table._tbl
    tbl_pr = tbl.tblPr
    tbl_w = tbl_pr.find(qn("w:tblW"))
    if tbl_w is None:
        tbl_w = OxmlElement("w:tblW")
        tbl_pr.append(tbl_w)
    tbl_w.set(qn("w:type"), "dxa")
    tbl_w.set(qn("w:w"), str(sum(widths)))

    grid = tbl.find(qn("w:tblGrid"))
    if grid is None:
        grid = OxmlElement("w:tblGrid")
        tbl.append(grid)
    for child in list(grid):
        grid.remove(child)
    for width in widths:
        col = OxmlElement("w:gridCol")
        col.set(qn("w:w"), str(width))
        grid.append(col)

    for row in table.rows:
        for i, cell in enumerate(row.cells):
            cell.width = width_dxa_to_inches(widths[i])
            tc_w = cell._tc.get_or_add_tcPr().tcW
            tc_w.set(qn("w:type"), "dxa")
            tc_w.set(qn("w:w"), str(widths[i]))
            set_cell_margins(cell)
            cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER


def width_dxa_to_inches(dxa: int) -> Inches:
    return Inches(dxa / 1440.0)


def add_run(paragraph, text, bold=False, italic=False, color=None, size=None,
            font="Calibri"):
    run = paragraph.add_run(text)
    run.bold = bold
    run.italic = italic
    run.font.name = font
    run._element.rPr.rFonts.set(qn("w:ascii"), font)
    run._element.rPr.rFonts.set(qn("w:hAnsi"), font)
    if color is not None:
        run.font.color.rgb = color
    if size is not None:
        run.font.size = Pt(size)
    return run


def setup_styles(doc: Document) -> None:
    section = doc.sections[0]
    section.top_margin = Inches(1)
    section.bottom_margin = Inches(1)
    section.left_margin = Inches(1)
    section.right_margin = Inches(1)
    section.header_distance = Inches(0.492)
    section.footer_distance = Inches(0.492)

    styles = doc.styles
    normal = styles["Normal"]
    normal.font.name = "Calibri"
    normal._element.rPr.rFonts.set(qn("w:ascii"), "Calibri")
    normal._element.rPr.rFonts.set(qn("w:hAnsi"), "Calibri")
    normal.font.size = Pt(11)
    normal.font.color.rgb = INK
    normal.paragraph_format.space_after = Pt(6)
    normal.paragraph_format.line_spacing = 1.10

    for name, size, color, before, after in [
        ("Heading 1", 16, BLUE, 16, 8),
        ("Heading 2", 13, BLUE, 12, 6),
        ("Heading 3", 12, DARK_BLUE, 8, 4),
    ]:
        style = styles[name]
        style.font.name = "Calibri"
        style._element.rPr.rFonts.set(qn("w:ascii"), "Calibri")
        style._element.rPr.rFonts.set(qn("w:hAnsi"), "Calibri")
        style.font.size = Pt(size)
        style.font.color.rgb = color
        style.font.bold = True
        style.paragraph_format.space_before = Pt(before)
        style.paragraph_format.space_after = Pt(after)
        style.paragraph_format.keep_with_next = True

    for style_name in ("Title", "Subtitle"):
        style = styles[style_name]
        style.font.name = "Calibri"
        style._element.rPr.rFonts.set(qn("w:ascii"), "Calibri")
        style._element.rPr.rFonts.set(qn("w:hAnsi"), "Calibri")

    code_style = styles.add_style("Code Block", 1)
    code_style.font.name = "Courier New"
    code_style._element.rPr.rFonts.set(qn("w:ascii"), "Courier New")
    code_style._element.rPr.rFonts.set(qn("w:hAnsi"), "Courier New")
    code_style.font.size = Pt(8.5)
    code_style.paragraph_format.space_before = Pt(0)
    code_style.paragraph_format.space_after = Pt(0)
    code_style.paragraph_format.line_spacing = 1.0

    eq_style = styles.add_style("Equation", 1)
    eq_style.font.name = "Cambria Math"
    eq_style._element.rPr.rFonts.set(qn("w:ascii"), "Cambria Math")
    eq_style._element.rPr.rFonts.set(qn("w:hAnsi"), "Cambria Math")
    eq_style.font.size = Pt(11)
    eq_style.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.CENTER
    eq_style.paragraph_format.space_before = Pt(6)
    eq_style.paragraph_format.space_after = Pt(8)

    cap_style = styles.add_style("Figure Caption", 1)
    cap_style.font.name = "Calibri"
    cap_style._element.rPr.rFonts.set(qn("w:ascii"), "Calibri")
    cap_style._element.rPr.rFonts.set(qn("w:hAnsi"), "Calibri")
    cap_style.font.size = Pt(9.5)
    cap_style.font.italic = True
    cap_style.font.color.rgb = MUTED
    cap_style.paragraph_format.space_before = Pt(2)
    cap_style.paragraph_format.space_after = Pt(8)

    footer = section.footer.paragraphs[0]
    footer.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    add_run(footer, "XRDSpherical Project Report", color=MUTED, size=9)


def p(doc, text="", style=None, align=None):
    para = doc.add_paragraph(style=style)
    if text:
        para.add_run(text)
    if align is not None:
        para.alignment = align
    return para


def heading(doc, chapter: str, title: str) -> None:
    doc.add_page_break()
    doc.add_heading(f"{chapter}: {title}", level=1)


def subheading(doc, title: str, level=2) -> None:
    doc.add_heading(title, level=level)


def bullets(doc, items) -> None:
    for item in items:
        doc.add_paragraph(item, style="List Bullet")


def numbered(doc, items) -> None:
    for item in items:
        doc.add_paragraph(item, style="List Number")


def equation(doc, text: str) -> None:
    para = doc.add_paragraph(style="Equation")
    add_run(para, text, font="Cambria Math")


def table(doc, headers, rows, widths=None):
    t = doc.add_table(rows=1, cols=len(headers))
    t.style = "Table Grid"
    hdr = t.rows[0].cells
    for i, h in enumerate(headers):
        set_cell_shading(hdr[i], LIGHT_FILL)
        set_cell_border(hdr[i])
        para = hdr[i].paragraphs[0]
        add_run(para, h, bold=True)
    for row in rows:
        cells = t.add_row().cells
        for i, value in enumerate(row):
            set_cell_border(cells[i])
            para = cells[i].paragraphs[0]
            add_run(para, str(value))
    if widths:
        set_table_width(t, widths)
    return t


def callout(doc, title: str, body: str) -> None:
    t = doc.add_table(rows=1, cols=1)
    t.style = "Table Grid"
    set_table_width(t, [9360])
    cell = t.cell(0, 0)
    set_cell_shading(cell, CALLOUT_FILL)
    set_cell_border(cell, "9FB2C5")
    set_cell_margins(cell, top=120, bottom=120, start=180, end=180)
    para = cell.paragraphs[0]
    add_run(para, f"{title}: ", bold=True, color=DARK_BLUE)
    add_run(para, body)
    p(doc, "")


def figure_placeholder(doc, label: str, caption: str, expected_file: str) -> None:
    t = doc.add_table(rows=1, cols=1)
    t.style = "Table Grid"
    set_table_width(t, [9360])
    cell = t.cell(0, 0)
    set_cell_shading(cell, PLACEHOLDER_FILL)
    set_cell_border(cell, "AAB7C4")
    set_cell_margins(cell, top=160, bottom=160, start=180, end=180)
    cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
    para = cell.paragraphs[0]
    para.alignment = WD_ALIGN_PARAGRAPH.CENTER
    add_run(para, "FIGURE PLACEHOLDER", bold=True, color=DARK_BLUE, size=11)
    para = cell.add_paragraph()
    para.alignment = WD_ALIGN_PARAGRAPH.CENTER
    add_run(para, label, bold=True)
    para = cell.add_paragraph()
    para.alignment = WD_ALIGN_PARAGRAPH.CENTER
    add_run(para, f"Insert generated figure: {expected_file}", color=MUTED, size=9)
    for _ in range(4):
        cell.add_paragraph("")
    cap = doc.add_paragraph(style="Figure Caption")
    add_run(cap, f"{label}. {caption}", italic=True, color=MUTED, size=9.5)


def code_block(doc, title: str, code: str, explanation: str) -> None:
    subheading(doc, title, level=3)
    p(doc, explanation)
    t = doc.add_table(rows=1, cols=1)
    t.style = "Table Grid"
    set_table_width(t, [9360])
    cell = t.cell(0, 0)
    set_cell_shading(cell, "F6F8FA")
    set_cell_border(cell, "D0D7DE")
    set_cell_margins(cell, top=100, bottom=100, start=140, end=140)
    for i, line in enumerate(code.strip("\n").split("\n")):
        para = cell.paragraphs[0] if i == 0 else cell.add_paragraph()
        para.style = "Code Block"
        add_run(para, line, font="Courier New", size=8.5)


def read_source(rel_path: str) -> str:
    return (PROJECT_ROOT / rel_path).read_text(encoding="utf-8").rstrip()


def source_code_block(doc, title: str, rel_path: str, explanation: str) -> None:
    subheading(doc, title, level=3)
    p(doc, explanation)
    src = doc.add_paragraph(style="Figure Caption")
    add_run(src, f"Source file: {rel_path}", italic=True, color=MUTED, size=9.5)
    for line in read_source(rel_path).splitlines():
        para = doc.add_paragraph(style="Code Block")
        add_run(para, line if line else " ", font="Courier New", size=7.5)
    p(doc, "")


def title_page(doc: Document) -> None:
    for _ in range(4):
        p(doc)
    title = p(doc, align=WD_ALIGN_PARAGRAPH.CENTER)
    add_run(
        title,
        "Numerical Simulation of Spherical Bondi Accretion\n"
        "with Angular Momentum in a Paczynski-Wiita Black Hole Potential",
        bold=True,
        size=22,
        color=INK,
    )
    subtitle = p(doc, align=WD_ALIGN_PARAGRAPH.CENTER)
    add_run(
        subtitle,
        "Hydro-only finite-volume validation report for XRDSpherical",
        italic=True,
        size=13,
        color=MUTED,
    )
    for _ in range(2):
        p(doc)
    table(
        doc,
        ["Project Component", "Description"],
        [
            ("Simulation language", "C++17 with optional OpenMP"),
            ("Analysis language", "Python 3 with NumPy, Pandas, Matplotlib, SciPy, ImageIO"),
            ("Numerical method", "TVD finite-volume hydro with HLLC fluxes"),
            ("Physics", "Bondi accretion, Paczynski-Wiita gravity, angular momentum prescription"),
            ("Study cases", "lambda = 0, 1, 2.5, 4, 5 at fixed 128 x 64 grid"),
        ],
        [2600, 6760],
    )
    p(doc)
    callout(
        doc,
        "Figure policy",
        "This draft intentionally leaves figure placeholders. Insert the generated PNG/PDF figures after the simulation and figure pipeline finish.",
    )


def front_matter(doc: Document) -> None:
    doc.add_page_break()
    doc.add_heading("Abstract", level=1)
    p(
        doc,
        "This project develops and validates a two-dimensional axisymmetric hydrodynamic "
        "solver for spherical Bondi accretion onto a black hole. The code evolves density, "
        "pressure, and velocity components in spherical coordinates using a TVD finite-volume "
        "method with HLLC Riemann fluxes, minmod reconstruction, logarithmic radial spacing, "
        "and Paczynski-Wiita pseudo-Newtonian gravity. The simulation is configured through "
        "a parameter file, writes checkpoint and diagnostic data, and is paired with a Python "
        "visualization pipeline for academic figures. The report studies a baseline non-rotating "
        "Bondi case and angular momentum cases lambda = 0, 1, 2.5, 4, and 5 on the same grid. "
        "The goal is to establish a stable hydro-only foundation before adding wider physics "
        "such as radiation, viscosity, or magnetic fields.",
    )
    doc.add_heading("Manual Table of Contents", level=1)
    toc = [
        "Chapter 1: Introduction",
        "Chapter 2: Physical Model",
        "Chapter 3: Numerical Method",
        "Chapter 4: Code Architecture and Implementation",
        "Chapter 5: Baseline Validation Case, lambda = 0",
        "Chapter 6: Angular Momentum Case, lambda = 1",
        "Chapter 7: Angular Momentum Case, lambda = 2.5",
        "Chapter 8: Angular Momentum Case, lambda = 4",
        "Chapter 9: Angular Momentum Case, lambda = 5",
        "Chapter 10: Comparative Angular Momentum Analysis",
        "Chapter 11: Validation, Stability, and Limitations",
        "Chapter 12: Conclusion",
        "Appendix A: Parameter Files and Run Workflow",
        "Appendix B: Programming Stack and Source File Map",
    ]
    numbered(doc, toc)

    doc.add_heading("List of Symbols", level=1)
    table(
        doc,
        ["Symbol", "Meaning"],
        [
            ("rho", "Gas density"),
            ("P", "Gas pressure"),
            ("v_r, v_theta, v_phi", "Spherical velocity components"),
            ("E", "Total gas energy density"),
            ("gamma", "Adiabatic index, fixed at 4/3"),
            ("Phi", "Paczynski-Wiita gravitational potential"),
            ("r_g", "Schwarzschild radius in code units"),
            ("r_B", "Bondi radius"),
            ("lambda", "Specific angular momentum control parameter"),
            ("M", "Mach number or black-hole mass depending on context"),
        ],
        [1800, 7560],
    )


def chapter_intro(doc: Document) -> None:
    heading(doc, "Chapter 1", "Introduction")
    subheading(doc, "1.1 Background")
    p(
        doc,
        "Accretion onto compact objects is a central problem in high-energy astrophysics. "
        "Bondi accretion provides one of the simplest analytic descriptions of gas falling "
        "onto a gravitating mass. Although idealized, it is a useful validation problem for "
        "hydrodynamic codes because it combines compressible flow, gravity, sonic transition, "
        "and strong radial gradients.",
    )
    subheading(doc, "1.2 Motivation")
    p(
        doc,
        "The goal of XRDSpherical is to provide a serious hydro-only simulation framework "
        "rather than a toy visual demonstration. The current stage emphasizes numerical "
        "stability, reproducibility, validation against Bondi behavior, and clear diagnostics. "
        "Radiative transfer code remains in the repository as legacy context but is not part "
        "of the main workflow used for this report.",
    )
    subheading(doc, "1.3 Scope")
    bullets(
        doc,
        [
            "The solver models inviscid hydrodynamics in spherical coordinates.",
            "The gravitational field is represented by a Paczynski-Wiita potential.",
            "The gas follows an adiabatic equation of state with gamma = 4/3.",
            "Angular momentum enters through an imposed azimuthal velocity prescription.",
            "Magnetic fields, viscosity, and active radiative cooling are outside the current scope.",
        ],
    )
    subheading(doc, "1.4 Contributions")
    bullets(
        doc,
        [
            "A C++17 spherical hydro solver using TVD reconstruction and HLLC fluxes.",
            "Analytic Bondi initialization through a Bernoulli residual root solve.",
            "Config-driven run controls, checkpoint metadata, and diagnostics.",
            "A Python figure pipeline for validation plots and angular momentum comparisons.",
            "A same-grid angular momentum study for lambda = 0, 1, 2.5, 4, and 5.",
        ],
    )


def chapter_physics(doc: Document) -> None:
    heading(doc, "Chapter 2", "Physical Model")
    subheading(doc, "2.1 Coordinate System")
    p(
        doc,
        "The simulation is axisymmetric in spherical coordinates. The computational plane is "
        "spanned by radius r and polar angle theta, while azimuthal symmetry assumes no explicit "
        "phi-dependence.",
    )
    equation(doc, "∂/∂φ = 0")
    subheading(doc, "2.2 Primitive and Conserved Variables")
    p(doc, "The primitive variables stored by the solver are:")
    equation(doc, "W = [ ρ, v_r, v_θ, v_φ, P ]")
    p(doc, "The corresponding conserved state is:")
    equation(doc, "U = [ ρ, ρv_r, ρv_θ, ρv_φ, E ]")
    equation(doc, "E = P/(γ - 1) + 1/2 ρ(v_r² + v_θ² + v_φ²)")
    subheading(doc, "2.3 Equation of State")
    equation(doc, "P = (γ - 1)e,     γ = 4/3")
    p(
        doc,
        "The value gamma = 4/3 is fixed centrally in the code constants. It is appropriate "
        "for a hot, relativistic-gas approximation and is kept fixed in this project to avoid "
        "adding unnecessary interface complexity before validation.",
    )
    subheading(doc, "2.4 Paczynski-Wiita Gravity")
    equation(doc, "Φ(r) = -GM/(r - r_g)")
    equation(doc, "r_g = 2GM/c²")
    equation(doc, "dΦ/dr = GM/(r - r_g)²")
    p(
        doc,
        "This potential mimics the presence of a relativistic inner radius while preserving "
        "a Newtonian-like hydrodynamic form.",
    )
    subheading(doc, "2.5 Bondi Accretion")
    equation(doc, "Ṁ = 4πr²ρ|v_r|")
    equation(doc, "r_B = GM/c_{s,∞}²")
    equation(doc, "v²/2 + c_s²/(γ - 1) + Φ(r) = B_∞")
    p(
        doc,
        "The code computes the Bondi state by solving the Bernoulli residual with bisection "
        "and uses that solution to initialize density, pressure, and radial inflow velocity.",
    )
    subheading(doc, "2.6 Angular Momentum Prescription")
    equation(doc, "l = r sin(θ) v_φ")
    equation(doc, "v_φ = λ sin(θ)/r")
    equation(doc, "l = λ sin²(θ)")
    p(
        doc,
        "At the equator, the prescribed specific angular momentum is approximately lambda. "
        "The angular momentum study changes only lambda while keeping the grid and hydrodynamic "
        "parameters fixed.",
    )


def chapter_methods(doc: Document) -> None:
    heading(doc, "Chapter 3", "Numerical Method")
    subheading(doc, "3.1 Finite-Volume Form")
    equation(doc, "U^{n+1}_{i,j} = U^n_{i,j} - Δt(∇·F)_{i,j} + Δt S_{i,j}")
    p(
        doc,
        "The solver evolves cell-centered quantities. Fluxes are computed at cell interfaces "
        "and geometric source terms account for spherical coordinates and gravity.",
    )
    subheading(doc, "3.2 Grid")
    bullets(
        doc,
        [
            "Radial grid: logarithmic by default to resolve the inner accretion region.",
            "Angular grid: uniform in theta over the simulated quadrant.",
            "Indexing: cell index is flattened as i_theta * N_r + i_r.",
        ],
    )
    subheading(doc, "3.3 TVD Reconstruction")
    equation(doc, "minmod(a,b) = 0 if ab < 0")
    equation(doc, "minmod(a,b) = sign(a) min(|a|, |b|) if ab > 0")
    p(
        doc,
        "The minmod limiter reduces spurious oscillations near sharp gradients. It is "
        "more diffusive than higher-order limiters, but robust for a submission-focused "
        "hydrodynamic validation code.",
    )
    subheading(doc, "3.4 HLLC Riemann Solver")
    p(
        doc,
        "The HLLC solver estimates left and right wave speeds, reconstructs the contact "
        "wave, and returns fluxes for mass, normal momentum, transverse momentum, azimuthal "
        "momentum, and energy.",
    )
    equation(doc, "S_L = min(v_{n,L} - a_L, v_{n,R} - a_R)")
    equation(doc, "S_R = max(v_{n,L} + a_L, v_{n,R} + a_R)")
    subheading(doc, "3.5 CFL Timestep")
    equation(doc, "Δt_CFL = C_CFL min( Δr/(|v_r|+c_s), rΔθ/(|v_θ|+c_s) )")
    equation(doc, "Δt = min(Δt_CFL, Δt_max)")
    p(
        doc,
        "In many production runs the printed timestep remains constant because the user "
        "maximum dt is smaller than the CFL-limited timestep.",
    )
    subheading(doc, "3.6 Boundary Conditions")
    bullets(
        doc,
        [
            "Inner boundary: absorbing cells near the black-hole radius are reset to floor state.",
            "Outer boundary: Bondi inflow values are imposed at the outer radial boundary.",
            "Angular boundaries: reflection symmetry is handled by boundary-aware getters.",
            "Floors: density and pressure floors prevent invalid primitive recovery.",
        ],
    )
    subheading(doc, "3.7 Diagnostics")
    p(
        doc,
        "The main program writes hydro diagnostics including min/max density, min/max pressure, "
        "maximum Mach number, total gas mass, inner and outer mass flux, non-finite cell count, "
        "and floor-cell counts.",
    )


def chapter_code(doc: Document) -> None:
    heading(doc, "Chapter 4", "Code Architecture and Implementation")
    subheading(doc, "4.1 Project Structure")
    table(
        doc,
        ["Path", "Purpose"],
        [
            ("include/", "C++ interfaces, constants, and simulation parameter definitions."),
            ("src/", "Hydro solver, HLLC fluxes, Bondi initialization, config parser, and main loop."),
            ("tests/", "C++ validation and regression tests."),
            ("studies/", "Parameter files for resolution and angular momentum studies."),
            ("Makefile", "Build, test, execution, figure, and study workflow targets."),
            ("build/output/", "Runtime CSV snapshots, checkpoints, and diagnostics."),
        ],
        [2300, 7060],
    )
    subheading(doc, "4.2 Programming Stack")
    table(
        doc,
        ["Tool", "Role"],
        [
            ("C++17", "Core solver, fluxes, configuration, diagnostics, checkpoints."),
            ("OpenMP", "Optional loop-level parallelization for expensive grid loops."),
            ("Makefile", "Build, test, run, figure, and study workflow targets."),
            ("CSV output", "Portable diagnostics, snapshots, and checkpoint data products."),
        ],
        [2200, 7160],
    )
    callout(
        doc,
        "Chapter 4 code scope",
        "This chapter includes the production C++ hydrodynamics source and the Makefile. "
        "Python visualization and study-driver files are intentionally not reproduced here.",
    )
    source_sections = [
        (
            "4.3 Build System",
            "Makefile",
            "The Makefile defines the compilation flags, optional OpenMP linkage, main "
            "binary target, test target, execution target, figure target, study target, "
            "and cleanup target used by the project workflow.",
        ),
        (
            "4.4 Physical Constants",
            "include/constants.h",
            "This header defines shared constants and numerical floors used across the "
            "hydrodynamics code.",
        ),
        (
            "4.5 Configuration Interface",
            "include/config.h",
            "This header declares the simulation parameter structure and the configuration "
            "loading interface used by main, initialization, and solver modules.",
        ),
        (
            "4.6 Configuration Parser",
            "src/config.cpp",
            "This implementation reads key-value parameter files, computes derived scales, "
            "validates user input, and keeps cooling disabled in the hydro-only executable.",
        ),
        (
            "4.7 Bondi Solution Interface",
            "include/bondi_solution.h",
            "This header declares the analytic Bondi state used to initialize and validate "
            "the spherical accretion solution.",
        ),
        (
            "4.8 Bondi Solution Implementation",
            "src/bondi_solution.cpp",
            "This implementation solves the Bondi Bernoulli residual and returns density, "
            "radial velocity, pressure, and sound speed at a requested radius.",
        ),
        (
            "4.9 Initial Condition Interface",
            "include/initial_condition_sph.h",
            "This header declares the spherical-grid initialization routine.",
        ),
        (
            "4.10 Initial Condition Implementation",
            "src/initial_condition_sph.cpp",
            "This implementation fills every r-theta cell with the Bondi primitive state "
            "and adds the prescribed angular momentum profile when requested.",
        ),
        (
            "4.11 HLLC Solver Interface",
            "include/hllc_solver.h",
            "This header declares the HLLC flux routine for one-dimensional interface "
            "states with transverse velocity components.",
        ),
        (
            "4.12 HLLC Solver Implementation",
            "src/hllc_solver.cpp",
            "This implementation computes conservative fluxes using left, right, and "
            "star-region states for the TVD finite-volume update.",
        ),
        (
            "4.13 Spherical Hydro Solver Interface",
            "include/hydro_solver_sph.h",
            "This header defines cell state containers, flux containers, diagnostics, "
            "and the spherical hydro solver public interface.",
        ),
        (
            "4.14 Spherical Hydro Solver Implementation",
            "src/hydro_solver_sph.cpp",
            "This implementation contains grid construction, primitive-to-conserved "
            "conversion, CFL timestep estimation, radial and angular HLLC updates, "
            "source terms, floors, and boundary conditions.",
        ),
        (
            "4.15 Main Simulation Program",
            "src/main.cpp",
            "This source file contains the main function, run loop, checkpoint handling, "
            "diagnostic writing, grid snapshot output, metadata output, and hydro-only "
            "execution workflow.",
        ),
    ]
    for title, rel_path, explanation in source_sections:
        source_code_block(doc, title, rel_path, explanation)


def lambda_chapter(doc: Document, chapter_no: int, lam: str, label: str) -> None:
    heading(doc, f"Chapter {chapter_no}", f"Angular Momentum Case, λ = {lam}")
    subheading(doc, f"{chapter_no}.1 Setup")
    table(
        doc,
        ["Parameter", "Value"],
        [
            ("Grid", "N_r = 128, N_theta = 64"),
            ("r_min, r_max", "3.1, 250.0"),
            ("rho_inf, cs_inf", "1.0, 0.1"),
            ("lambda_bondi", "0.25"),
            ("lambda_angular_momentum", lam),
            ("Output directory", f"output/study/lambda_{label}"),
        ],
        [3200, 6160],
    )
    subheading(doc, f"{chapter_no}.2 Physical Expectation")
    if lam == "0":
        p(
            doc,
            "This case is the non-rotating reference state. The flow should remain closest "
            "to the analytic spherical Bondi solution, with radial inflow dominating the "
            "velocity field and no imposed centrifugal support.",
        )
    else:
        p(
            doc,
            f"This case introduces angular momentum through lambda = {lam}. As lambda increases, "
            "the azimuthal velocity component produces stronger rotational support, changes the "
            "distribution of angular momentum, and may alter the inner density and Mach structure.",
        )
    subheading(doc, f"{chapter_no}.3 Required Figures")
    figure_placeholder(
        doc,
        f"Figure {chapter_no}.1",
        f"Density, pressure, Mach number, and angular momentum maps for lambda = {lam}.",
        f"build/figures/lambda_{label}/state_maps_cycle_*.png",
    )
    figure_placeholder(
        doc,
        f"Figure {chapter_no}.2",
        f"Poloidal velocity direction over density for lambda = {lam}.",
        f"build/figures/lambda_{label}/velocity_field_cycle_*.png",
    )
    figure_placeholder(
        doc,
        f"Figure {chapter_no}.3",
        f"Hydro diagnostics time history for lambda = {lam}.",
        f"build/figures/lambda_{label}/hydro_diagnostics_timeseries.png",
    )
    subheading(doc, f"{chapter_no}.4 Interpretation Notes")
    bullets(
        doc,
        [
            "Record whether the run completed without NaN or Inf values.",
            "Compare maximum density and maximum Mach number against the lambda = 0 baseline.",
            "Discuss whether the angular momentum map remains smooth and physically interpretable.",
            "Use inner and outer mass-flux diagnostics to assess whether the flow remains stable.",
        ],
    )


def baseline_chapter(doc: Document) -> None:
    heading(doc, "Chapter 5", "Baseline Validation Case, λ = 0")
    subheading(doc, "5.1 Purpose")
    p(
        doc,
        "The lambda = 0 case is both the non-rotating baseline and the primary analytic "
        "validation problem. It should show the closest agreement with the Bondi solution "
        "because no azimuthal support is imposed.",
    )
    subheading(doc, "5.2 Simulation Setup")
    table(
        doc,
        ["Parameter", "Value"],
        [
            ("N_r, N_theta", "128, 64"),
            ("r_min, r_max", "3.1, 250.0"),
            ("rho_inf", "1.0"),
            ("cs_inf", "0.1"),
            ("lambda_bondi", "0.25"),
            ("lambda_angular_momentum", "0.0"),
        ],
        [3200, 6160],
    )
    subheading(doc, "5.3 Figures to Insert")
    figure_placeholder(
        doc,
        "Figure 5.1",
        "One-dimensional comparison between numerical state and analytic Paczynski-Wiita Bondi solution.",
        "build/figures/lambda_0/bondi_validation_cycle_*.png",
    )
    figure_placeholder(
        doc,
        "Figure 5.2",
        "Two-dimensional density, pressure, Mach number, and angular momentum maps for the baseline case.",
        "build/figures/lambda_0/state_maps_cycle_*.png",
    )
    figure_placeholder(
        doc,
        "Figure 5.3",
        "Velocity field over density for the baseline case.",
        "build/figures/lambda_0/velocity_field_cycle_*.png",
    )
    subheading(doc, "5.4 Discussion Points")
    bullets(
        doc,
        [
            "Show that density increases inward and velocity becomes more negative toward the black hole.",
            "Check whether rho |v_r| r^2 remains approximately flat outside boundary zones.",
            "Identify the sonic transition using the Mach = 1 contour or radial Mach profile.",
            "Use this chapter as the reference for all rotating cases.",
        ],
    )


def comparative_chapter(doc: Document) -> None:
    heading(doc, "Chapter 10", "Comparative Angular Momentum Analysis")
    subheading(doc, "10.1 Study Matrix")
    table(
        doc,
        ["Case", "lambda", "Grid", "Primary Question"],
        [
            ("Baseline", "0", "128 x 64", "Does the solver reproduce Bondi-like inflow?"),
            ("Weak rotation", "1", "128 x 64", "How much does mild angular momentum change morphology?"),
            ("Intermediate rotation", "2.5", "128 x 64", "Does stronger rotation alter Mach structure?"),
            ("Strong rotation", "4", "128 x 64", "Does centrifugal support become visible?"),
            ("Highest tested rotation", "5", "128 x 64", "Does the run remain stable at high lambda?"),
        ],
        [1900, 1100, 1500, 4860],
    )
    subheading(doc, "10.2 Comparative Figures")
    figure_placeholder(
        doc,
        "Figure 10.1",
        "Side-by-side density comparison for lambda = 0, 1, 2.5, 4, and 5.",
        "Insert manually after exporting figures from each lambda directory.",
    )
    figure_placeholder(
        doc,
        "Figure 10.2",
        "Side-by-side Mach number comparison for all angular momentum cases.",
        "Insert manually after exporting figures from each lambda directory.",
    )
    figure_placeholder(
        doc,
        "Figure 10.3",
        "Comparison of diagnostics: max Mach, total mass, and inner mass flux versus time.",
        "Use build/output/study/lambda_*/diagnostics/hydro_diagnostics.csv",
    )
    subheading(doc, "10.3 Summary Table")
    table(
        doc,
        ["lambda", "Max density", "Max Mach", "Inner mass flux", "Stability", "Notes"],
        [
            ("0", "To fill", "To fill", "To fill", "To fill", "Baseline"),
            ("1", "To fill", "To fill", "To fill", "To fill", "Weak rotation"),
            ("2.5", "To fill", "To fill", "To fill", "To fill", "Intermediate rotation"),
            ("4", "To fill", "To fill", "To fill", "To fill", "Strong rotation"),
            ("5", "To fill", "To fill", "To fill", "To fill", "Highest tested rotation"),
        ],
        [900, 1400, 1300, 1600, 1300, 2860],
    )


def validation_chapter(doc: Document) -> None:
    heading(doc, "Chapter 11", "Validation, Stability, and Limitations")
    subheading(doc, "11.1 Stability Criteria")
    bullets(
        doc,
        [
            "No NaN or Inf values in density, pressure, or velocity fields.",
            "Density and pressure floors remain confined mainly to absorbing boundary zones.",
            "Maximum Mach number grows smoothly rather than explosively.",
            "Checkpoints load only when metadata are compatible with the current parameter file.",
            "Diagnostics CSV files remain complete and physically interpretable.",
        ],
    )
    subheading(doc, "11.2 Resolution Validation")
    p(
        doc,
        "The repository includes Bondi resolution parameter files for 64 x 32, 128 x 64, "
        "and 256 x 128 grids. These cases should be used to compare radial profile errors "
        "and demonstrate that the non-rotating solution improves or remains consistent with "
        "resolution.",
    )
    figure_placeholder(
        doc,
        "Figure 11.1",
        "Resolution comparison of L1 and L2 Bondi errors for density, pressure, and velocity.",
        "Build from build/diagnostics/*bondi_error_metrics*.csv",
    )
    subheading(doc, "11.3 Limitations")
    bullets(
        doc,
        [
            "The flow is inviscid and does not include explicit angular momentum transport.",
            "Magnetic fields and MHD turbulence are not modeled.",
            "Radiative cooling is not active in the main hydro workflow.",
            "The adiabatic index is fixed at gamma = 4/3.",
            "Time integration is first-order in the current solver.",
            "Spherical finite-volume geometry is robust but can be made more exact in future work.",
        ],
    )
    subheading(doc, "11.4 Future Work")
    bullets(
        doc,
        [
            "Introduce exact spherical cell volumes and face areas in the flux update.",
            "Add SSP-RK2 or SSP-RK3 time integration.",
            "Implement a positivity-preserving limiter before primitive recovery.",
            "Add evolved convergence studies at matched physical time.",
            "Reconnect radiation only after the hydro-only solver is fully validated.",
        ],
    )


def conclusion_and_appendices(doc: Document) -> None:
    heading(doc, "Chapter 12", "Conclusion")
    p(
        doc,
        "XRDSpherical provides a stable hydro-only foundation for simulating black-hole "
        "Bondi accretion in spherical coordinates. The solver combines finite-volume "
        "hydrodynamics, HLLC fluxes, TVD reconstruction, Paczynski-Wiita gravity, analytic "
        "Bondi initialization, and reproducible diagnostics. The angular momentum study "
        "extends the baseline inflow by varying lambda while keeping the grid fixed, making "
        "the resulting density, Mach, velocity, and angular momentum structures directly "
        "comparable. The project is suitable as a validated hydrodynamic submission and a "
        "foundation for future physics modules.",
    )

    heading(doc, "Appendix A", "Parameter Files and Run Workflow")
    subheading(doc, "A.1 Study Parameter Files")
    table(
        doc,
        ["File", "lambda", "Output directory"],
        [
            ("studies/params_rotating_lambda_0.txt", "0.0", "output/study/lambda_0"),
            ("studies/params_rotating_lambda_1.txt", "1.0", "output/study/lambda_1"),
            ("studies/params_rotating_lambda_2p5.txt", "2.5", "output/study/lambda_2p5"),
            ("studies/params_rotating_lambda_4.txt", "4.0", "output/study/lambda_4"),
            ("studies/params_rotating_lambda_5.txt", "5.0", "output/study/lambda_5"),
        ],
        [4200, 1200, 3960],
    )
    subheading(doc, "A.2 Commands")
    code_block(
        doc,
        "Build and run workflow",
        """
make all
make test
make run
make figures
make study-run
""",
        "Use the first two commands to verify the code. Use make run for the active "
        "params.txt case. Use make study-run only when ready to execute the full study.",
    )

    heading(doc, "Appendix B", "Source File Map")
    table(
        doc,
        ["File", "Report role"],
        [
            ("src/main.cpp", "Run loop, diagnostics, checkpointing, hydro-only workflow."),
            ("src/hydro_solver_sph.cpp", "Grid construction, CFL timestep, TVD update, boundaries."),
            ("src/hllc_solver.cpp", "Riemann solver and interface fluxes."),
            ("src/bondi_solution.cpp", "Analytic Bondi state and Bernoulli residual solve."),
            ("src/config.cpp", "Parameter parsing, derived quantities, validation."),
            ("scripts/generate_figures.py", "Academic figures and diagnostic tables."),
            ("scripts/analysis_utils.py", "Shared Python formulas, grid loading, and derived fields."),
        ],
        [3000, 6360],
    )


def build() -> None:
    doc = Document()
    setup_styles(doc)
    title_page(doc)
    front_matter(doc)
    chapter_intro(doc)
    chapter_physics(doc)
    chapter_methods(doc)
    chapter_code(doc)
    baseline_chapter(doc)
    lambda_chapter(doc, 6, "1", "1")
    lambda_chapter(doc, 7, "2.5", "2p5")
    lambda_chapter(doc, 8, "4", "4")
    lambda_chapter(doc, 9, "5", "5")
    comparative_chapter(doc)
    validation_chapter(doc)
    conclusion_and_appendices(doc)
    doc.save(OUT)
    print(OUT)


if __name__ == "__main__":
    build()
