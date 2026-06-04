#!/usr/bin/env python3
"""Build a source-grounded XRDSpherical software and physics manual DOCX."""

from __future__ import annotations

from pathlib import Path
import re
from typing import Iterable, Sequence

from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_ALIGN_VERTICAL, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor


PROJECT_ROOT = Path(__file__).resolve().parents[1]
OUT = PROJECT_ROOT / "XRDSpherical_Software_Physics_Manual.docx"

BLUE = RGBColor(46, 116, 181)
DARK_BLUE = RGBColor(31, 77, 120)
INK = RGBColor(20, 20, 20)
MUTED = RGBColor(90, 90, 90)
LIGHT_FILL = "E8EEF5"
SOFT_FILL = "F4F6F9"
CODE_FILL = "F6F8FA"
BORDER = "B8C2CC"
WARNING_FILL = "FFF7D6"
GOOD_FILL = "EAF4EA"

CONTENT_DXA = 9360
TABLE_INDENT_DXA = 120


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
    for margin, value in (("top", top), ("start", start), ("bottom", bottom), ("end", end)):
        node = tc_mar.find(qn(f"w:{margin}"))
        if node is None:
            node = OxmlElement(f"w:{margin}")
            tc_mar.append(node)
        node.set(qn("w:w"), str(value))
        node.set(qn("w:type"), "dxa")


def width_dxa_to_inches(dxa: int) -> Inches:
    return Inches(dxa / 1440.0)


def set_table_geometry(table, widths: Sequence[int], indent: int = TABLE_INDENT_DXA) -> None:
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

    tbl_ind = tbl_pr.find(qn("w:tblInd"))
    if tbl_ind is None:
        tbl_ind = OxmlElement("w:tblInd")
        tbl_pr.append(tbl_ind)
    tbl_ind.set(qn("w:type"), "dxa")
    tbl_ind.set(qn("w:w"), str(indent))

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
            tc_pr = cell._tc.get_or_add_tcPr()
            tc_w = tc_pr.find(qn("w:tcW"))
            if tc_w is None:
                tc_w = OxmlElement("w:tcW")
                tc_pr.append(tc_w)
            tc_w.set(qn("w:type"), "dxa")
            tc_w.set(qn("w:w"), str(widths[i]))
            set_cell_margins(cell)
            cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER


def add_run(paragraph, text: str, *, bold=False, italic=False, color=None, size=None,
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
    normal.paragraph_format.space_before = Pt(0)
    normal.paragraph_format.space_after = Pt(6)
    normal.paragraph_format.line_spacing = 1.25

    heading_specs = [
        ("Heading 1", 16, BLUE, 18, 10),
        ("Heading 2", 13, BLUE, 14, 7),
        ("Heading 3", 12, DARK_BLUE, 10, 5),
    ]
    for name, size, color, before, after in heading_specs:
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

    for style_name in ("List Bullet", "List Number"):
        style = styles[style_name]
        style.font.name = "Calibri"
        style._element.rPr.rFonts.set(qn("w:ascii"), "Calibri")
        style._element.rPr.rFonts.set(qn("w:hAnsi"), "Calibri")
        style.font.size = Pt(11)
        style.paragraph_format.left_indent = Inches(0.375)
        style.paragraph_format.first_line_indent = Inches(-0.188)
        style.paragraph_format.space_after = Pt(4)
        style.paragraph_format.line_spacing = 1.25

    code_style = styles.add_style("Code Block", 1)
    code_style.font.name = "Courier New"
    code_style._element.rPr.rFonts.set(qn("w:ascii"), "Courier New")
    code_style._element.rPr.rFonts.set(qn("w:hAnsi"), "Courier New")
    code_style.font.size = Pt(8.5)
    code_style.paragraph_format.space_before = Pt(0)
    code_style.paragraph_format.space_after = Pt(0)
    code_style.paragraph_format.line_spacing = 1.0

    equation_style = styles.add_style("Equation Text", 1)
    equation_style.font.name = "Cambria Math"
    equation_style._element.rPr.rFonts.set(qn("w:ascii"), "Cambria Math")
    equation_style._element.rPr.rFonts.set(qn("w:hAnsi"), "Cambria Math")
    equation_style.font.size = Pt(11)
    equation_style.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.CENTER
    equation_style.paragraph_format.space_before = Pt(6)
    equation_style.paragraph_format.space_after = Pt(8)

    caption = styles.add_style("Figure Caption", 1)
    caption.font.name = "Calibri"
    caption._element.rPr.rFonts.set(qn("w:ascii"), "Calibri")
    caption._element.rPr.rFonts.set(qn("w:hAnsi"), "Calibri")
    caption.font.size = Pt(9.5)
    caption.font.italic = True
    caption.font.color.rgb = MUTED
    caption.paragraph_format.space_before = Pt(2)
    caption.paragraph_format.space_after = Pt(8)

    footer = section.footer.paragraphs[0]
    footer.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    add_run(footer, "XRDSpherical Software and Physics Manual", color=MUTED, size=9)


def para(doc: Document, text: str = "", style: str | None = None,
         align: WD_ALIGN_PARAGRAPH | None = None):
    p = doc.add_paragraph(style=style)
    if text:
        add_run(p, text)
    if align is not None:
        p.alignment = align
    return p


def heading(doc: Document, title: str, level: int = 1, page_break: bool = False) -> None:
    if page_break:
        doc.add_page_break()
    doc.add_heading(title, level=level)


def bullets(doc: Document, items: Iterable[str]) -> None:
    for item in items:
        para(doc, item, style="List Bullet")


def numbered(doc: Document, items: Iterable[str]) -> None:
    num_id = new_numbering_id(doc)
    for item in items:
        p = para(doc, item, style="List Number")
        apply_numbering(p, num_id)


def new_numbering_id(doc: Document) -> int:
    """Create a decimal numbering instance that restarts at 1."""
    numbering = doc.part.numbering_part.element
    existing = [
        int(num.get(qn("w:numId")))
        for num in numbering.findall(qn("w:num"))
        if num.get(qn("w:numId")) is not None
    ]
    num_id = (max(existing) + 1) if existing else 1

    num = OxmlElement("w:num")
    num.set(qn("w:numId"), str(num_id))
    abstract = OxmlElement("w:abstractNumId")
    abstract.set(qn("w:val"), "7")  # Built-in List Number abstract definition.
    override = OxmlElement("w:lvlOverride")
    override.set(qn("w:ilvl"), "0")
    start = OxmlElement("w:startOverride")
    start.set(qn("w:val"), "1")
    override.append(start)
    num.append(abstract)
    num.append(override)
    numbering.append(num)
    return num_id


def apply_numbering(paragraph, num_id: int) -> None:
    p_pr = paragraph._p.get_or_add_pPr()
    num_pr = p_pr.find(qn("w:numPr"))
    if num_pr is None:
        num_pr = OxmlElement("w:numPr")
        p_pr.append(num_pr)
    ilvl = num_pr.find(qn("w:ilvl"))
    if ilvl is None:
        ilvl = OxmlElement("w:ilvl")
        num_pr.append(ilvl)
    ilvl.set(qn("w:val"), "0")
    num_id_node = num_pr.find(qn("w:numId"))
    if num_id_node is None:
        num_id_node = OxmlElement("w:numId")
        num_pr.append(num_id_node)
    num_id_node.set(qn("w:val"), str(num_id))


def equation(doc: Document, text: str) -> None:
    p = doc.add_paragraph(style="Equation Text")
    add_run(p, text, font="Cambria Math")


def table(doc: Document, headers: Sequence[str], rows: Sequence[Sequence[str]],
          widths: Sequence[int] | None = None) -> None:
    t = doc.add_table(rows=1, cols=len(headers))
    t.style = "Table Grid"
    hdr = t.rows[0].cells
    for i, header in enumerate(headers):
        set_cell_shading(hdr[i], LIGHT_FILL)
        set_cell_border(hdr[i])
        p = hdr[i].paragraphs[0]
        add_run(p, header, bold=True, color=DARK_BLUE)
    for row in rows:
        cells = t.add_row().cells
        for i, value in enumerate(row):
            set_cell_border(cells[i])
            p = cells[i].paragraphs[0]
            add_run(p, str(value))
    if widths is None:
        width = CONTENT_DXA // len(headers)
        widths = [width] * len(headers)
        widths[-1] += CONTENT_DXA - sum(widths)
    set_table_geometry(t, widths)
    para(doc)


def callout(doc: Document, title: str, body: str, fill: str = SOFT_FILL) -> None:
    t = doc.add_table(rows=1, cols=1)
    t.style = "Table Grid"
    set_table_geometry(t, [CONTENT_DXA])
    cell = t.cell(0, 0)
    set_cell_shading(cell, fill)
    set_cell_border(cell, "9FB2C5")
    set_cell_margins(cell, top=120, bottom=120, start=180, end=180)
    p = cell.paragraphs[0]
    add_run(p, f"{title}: ", bold=True, color=DARK_BLUE)
    add_run(p, body)
    para(doc)


def code_block(doc: Document, title: str, code: str, explanation: str | None = None) -> None:
    heading(doc, title, level=3)
    if explanation:
        para(doc, explanation)
    t = doc.add_table(rows=1, cols=1)
    t.style = "Table Grid"
    set_table_geometry(t, [CONTENT_DXA])
    cell = t.cell(0, 0)
    set_cell_shading(cell, CODE_FILL)
    set_cell_border(cell, "D0D7DE")
    set_cell_margins(cell, top=100, bottom=100, start=140, end=140)
    lines = code.strip("\n").splitlines() or [""]
    for i, line in enumerate(lines):
        p = cell.paragraphs[0] if i == 0 else cell.add_paragraph()
        p.style = "Code Block"
        add_run(p, line if line else " ", font="Courier New", size=8.5)
    para(doc)


def read_params(path: Path) -> dict[str, str]:
    params: dict[str, str] = {}
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.split("#", 1)[0].strip()
        if not line:
            continue
        parts = line.split(maxsplit=1)
        if len(parts) == 2:
            params[parts[0]] = parts[1]
    return params


def source_text(rel_path: str) -> str:
    return (PROJECT_ROOT / rel_path).read_text(encoding="utf-8")


def source_excerpt(rel_path: str, start_pattern: str, end_pattern: str | None = None,
                   max_lines: int = 28) -> str:
    lines = source_text(rel_path).splitlines()
    start = 0
    for i, line in enumerate(lines):
        if start_pattern in line:
            start = i
            break
    end = min(len(lines), start + max_lines)
    if end_pattern:
        for j in range(start + 1, min(len(lines), start + max_lines + 20)):
            if end_pattern in lines[j]:
                end = j + 1
                break
    numbered_lines = []
    for line_no, line in enumerate(lines[start:end], start=start + 1):
        numbered_lines.append(f"{line_no:4d}: {line}")
    return "\n".join(numbered_lines)


def add_figure_if_exists(doc: Document, rel_path: str, caption: str,
                         width_inches: float = 6.2) -> None:
    path = PROJECT_ROOT / rel_path
    if not path.exists():
        callout(doc, "Missing optional figure", f"{rel_path} was not present at build time.", fill=WARNING_FILL)
        return
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = p.add_run()
    run.add_picture(str(path), width=Inches(width_inches))
    cap = doc.add_paragraph(style="Figure Caption")
    add_run(cap, caption, italic=True, color=MUTED, size=9.5)


def title_page(doc: Document) -> None:
    for _ in range(4):
        para(doc)
    title = para(doc, align=WD_ALIGN_PARAGRAPH.CENTER)
    add_run(title, "XRDSpherical Software and Physics Manual", bold=True, size=24, color=INK)
    subtitle = para(doc, align=WD_ALIGN_PARAGRAPH.CENTER)
    add_run(
        subtitle,
        "Source-grounded guide to the implemented equations, modules, parameters, tests, tuning, and visual diagnostics",
        italic=True,
        size=12.5,
        color=MUTED,
    )
    for _ in range(2):
        para(doc)
    table(
        doc,
        ["Item", "Value"],
        [
            ("Project", "XRDSpherical"),
            ("Main workflow", "Hydro-only spherical Bondi accretion solver"),
            ("Core language", "C++17 with optional OpenMP"),
            ("Analysis stack", "Python scripts for figures, dashboard, animations, and X-ray lag post-processing"),
            ("Manual generated from", "Repository source inspected in /Users/noorjahan/Documents/submission copy"),
            ("Verification recorded", "make test passed: 950 passed, 0 failed, on 2026-06-02"),
        ],
        [2300, 7060],
    )
    callout(
        doc,
        "Scope",
        "This manual teaches what is implemented in the repository. It does not claim that unconnected or future physics is active in the production executable.",
        fill=GOOD_FILL,
    )


def front_matter(doc: Document) -> None:
    heading(doc, "How to Read This Manual", page_break=True)
    para(
        doc,
        "The safest way to understand this software is to follow the data path: configuration values are parsed into SimulationParams, derived scales are computed, the spherical solver builds a grid, Bondi primitive variables are initialized, the TVD/HLLC update evolves the hydro state, optional source terms modify pressure and azimuthal velocity, and CSV diagnostics/figures check whether the result is physical.",
    )
    callout(
        doc,
        "Important active-code boundary",
        "The README states that the submitted executable is hydro-only. The C++ Monte Carlo engine and the Python X-ray lag workflow exist, but the main executable does not feed Monte Carlo radiation back into the hydro update in this version.",
        fill=WARNING_FILL,
    )
    heading(doc, "Contents", level=2)
    numbered(
        doc,
        [
            "Mental model and module map",
            "Mathematics and physics implemented in the solver",
            "Numerical method and stability protections",
            "Radiation, inverse Compton, bremsstrahlung, and viscosity source terms",
            "All configuration parameters and constants",
            "How to build, run, restart, test, and verify the software",
            "What to visualize and how to interpret each plot",
            "Tuning guide and failure diagnosis",
            "Appendices with exact source snippets and output schemas",
        ],
    )


def chapter_module_map(doc: Document) -> None:
    heading(doc, "1. Mental Model and Module Map", page_break=True)
    para(
        doc,
        "XRDSpherical is organized around a small C++ hydro core and a larger Python analysis layer. The C++ executable is responsible for the scientific state evolution. The Python scripts read CSV snapshots and diagnostics to produce validation figures, dashboards, animations, and post-processed X-ray lag products.",
    )
    table(
        doc,
        ["Module", "Main files", "What it owns"],
        [
            ("Configuration", "include/config.h, src/config.cpp, params.txt, studies/*.txt", "Parameter parsing, defaults, validation, derived physical scales, output directory selection."),
            ("Constants", "include/constants.h", "Centralized gamma, G, c, k_B, electron rest energy, density floor, pressure floor, and pi."),
            ("Analytic Bondi model", "include/bondi_solution.h, src/bondi_solution.cpp", "Paczynski-Wiita Bondi primitive state at any radius using a Bernoulli residual bisection solve."),
            ("Initial conditions", "include/initial_condition_sph.h, src/initial_condition_sph.cpp", "Fills density, v_r, v_theta, v_phi, and pressure on the native spherical grid."),
            ("Hydro solver", "include/hydro_solver_sph.h, src/hydro_solver_sph.cpp", "Grid construction, CFL/source timestep limits, boundary conditions, TVD/HLLC update, source terms, and CSV snapshot output."),
            ("Riemann solver", "include/hllc_solver.h, src/hllc_solver.cpp", "HLLC interface fluxes for mass, normal momentum, transverse momentum, azimuthal momentum, and energy."),
            ("Main executable", "src/main.cpp", "Run loop, checkpoints, diagnostics, snapshot cadence, crash-state handling, and source-term calls."),
            ("Monte Carlo engine", "include/mc_engine.h, src/mc_engine.cpp", "Legacy/available photon spawning, scattering, propagation, and spectrum/event output routines; not coupled into main hydro workflow."),
            ("Tests", "tests/test_suite.cpp", "Config, HLLC, Bondi, grid, CFL stability, cooling, viscosity, lamp-post spawn, and source-term smoke tests."),
            ("Post-processing", "scripts/analysis_utils.py, scripts/generate_figures.py, scripts/final_visuals.py, scripts/dashboard/app.py, scripts/xray_lag_postprocess.py", "Derived fields, figures, dashboard, comparisons, animations, and X-ray lag products."),
        ],
        [1600, 3000, 4760],
    )
    heading(doc, "1.1 State Variables", level=2)
    table(
        doc,
        ["Concept", "Code variable", "Meaning"],
        [
            ("Density", "density, U_mass", "Mass density rho in code units."),
            ("Radial velocity", "v_r", "Velocity along increasing spherical radius r; inward accretion is negative."),
            ("Polar velocity", "v_theta", "Velocity along increasing polar angle theta in the r-theta plane."),
            ("Azimuthal velocity", "v_phi", "Rotational velocity around the symmetry axis."),
            ("Gas pressure", "pressure", "Thermal pressure P."),
            ("Total energy density", "U_eng", "P/(gamma - 1) plus kinetic energy density."),
            ("Specific angular momentum", "specific_angular_momentum", "l = r sin(theta) v_phi, written to snapshots."),
            ("Angular momentum gradient", "ang_mom_gradient_r", "Finite-difference radial derivative of l, written to snapshots."),
        ],
        [2100, 2200, 5060],
    )
    equation(doc, "Primitive W = [rho, v_r, v_theta, v_phi, P]")
    equation(doc, "Conserved U = [rho, rho v_r, rho v_theta, rho v_phi, E]")
    equation(doc, "E = P/(gamma - 1) + 0.5 rho (v_r^2 + v_theta^2 + v_phi^2)")


def chapter_physics(doc: Document) -> None:
    heading(doc, "2. Implemented Physics and Equations", page_break=True)
    heading(doc, "2.1 Euler Hydrodynamics", level=2)
    para(
        doc,
        "The solver evolves compressible Euler hydrodynamics in axisymmetric spherical coordinates. The code stores primitive variables, converts them to conserved variables at the start of each TVD step, computes radial and angular flux divergences, adds spherical source terms, then recovers primitives with floors.",
    )
    equation(doc, "dU/dt + div(F_r) + div(F_theta) = S_geometry + S_gravity")
    equation(doc, "d rho / dt has no explicit source term in the solver")
    para(
        doc,
        "In src/hydro_solver_sph.cpp, the finite-volume update uses r^2 weighting for radial fluxes and sin(theta) weighting for angular fluxes. This is the discrete form of the spherical divergence in an axisymmetric domain.",
    )

    heading(doc, "2.2 Equation of State", level=2)
    equation(doc, "P = (gamma - 1) e_int")
    equation(doc, "c_s = sqrt(gamma P / rho)")
    para(
        doc,
        "The adiabatic index is not read from the parameter file. It is centralized in include/constants.h as GAMMA = 4/3 and GAMMA_M1 = 1/3. Any future change to gamma should be treated as an interface change, not a local hardcoded edit.",
    )

    heading(doc, "2.3 Paczynski-Wiita Gravity", level=2)
    equation(doc, "Phi(r) = -G M / (r - r_g)")
    equation(doc, "dPhi/dr = G M / (r - r_g)^2")
    equation(doc, "r_g = 2 G M / c^2")
    para(
        doc,
        "The gravity gradient is implemented by SphericalHydroSolver::calculate_gravity_gradient_r. It returns zero inside a small guard region r <= 1.01 r_g to avoid singular behavior, and otherwise returns G M_bh / (r - r_g)^2. The radial momentum source subtracts rho dPhi/dr and the energy source subtracts rho v_r dPhi/dr.",
    )

    heading(doc, "2.4 Bondi Accretion", level=2)
    equation(doc, "r_B = G M / c_s,inf^2")
    equation(doc, "Mdot = 4 pi lambda_B rho_inf (G M)^2 / c_s,inf^3")
    equation(doc, "Mdot/(4 pi) = rho |v_r| r^2")
    equation(doc, "0.5 v^2 + c_s^2/(gamma - 1) + Phi(r) = B_inf")
    para(
        doc,
        "compute_bondi_state solves a one-dimensional Bernoulli residual for the positive speed magnitude v and then stores v_r = -v. For r > r_B the bracket is [1e-12, c_s,inf]; for r <= r_B the bracket is [1e-10, v_freefall]. If the bracket does not contain a root, the fallback uses rho proportional to (r_B/r)^1.5 and reconstructs v_r from the mass flux.",
    )
    table(
        doc,
        ["Bondi quantity", "Code source", "Tuning variables"],
        [
            ("rho_inf", "params.rho_inf", "Sets density scale of the analytic inflow."),
            ("cs_inf", "params.cs_inf", "Sets Bondi radius, pressure at infinity, and inflow speed scale."),
            ("lambda_bondi", "params.lambda_bondi", "Dimensionless mass-accretion eigenvalue used in Mdot."),
            ("M_bh", "params.M_bh", "Mass in code units; sets r_g, r_B, and gravity strength."),
            ("r_min, r_max", "params.r_min, params.r_max", "Must keep r_min > 1.5 r_g and should cover a useful fraction of r_B."),
        ],
        [2200, 2500, 4660],
    )

    heading(doc, "2.5 Angular Momentum Prescription", level=2)
    equation(doc, "v_phi = lambda_angular_momentum sin(theta) / r")
    equation(doc, "l = r sin(theta) v_phi = lambda_angular_momentum sin(theta)^2")
    para(
        doc,
        "The initial condition and the outer boundary both impose the same v_phi formula. At the equator, sin(theta) is approximately one, so l is approximately lambda_angular_momentum. Near the pole, the prescription smoothly reduces rotational velocity through sin(theta).",
    )
    para(
        doc,
        "This is not a self-consistent rotating equilibrium by itself. It is an imposed angular momentum profile layered on top of Bondi inflow, so strong lambda values should be validated with diagnostics and visual checks for centrifugal support, shocks, or instability.",
    )

    heading(doc, "2.6 Spherical Geometry Sources", level=2)
    para(
        doc,
        "The momentum equations include curvature terms caused by the spherical basis. In the code these are S_mom_r, S_mom_theta, and S_mom_phi inside step_tvd. The cot(theta) factor is computed in a well-balanced discrete form from neighboring sin(theta) face values.",
    )
    equation(doc, "S_mom_r = 2P/r + rho (v_theta^2 + v_phi^2)/r - rho dPhi/dr")
    equation(doc, "S_mom_theta = P cot(theta)/r + rho v_phi^2 cot(theta)/r - rho v_r v_theta/r")
    equation(doc, "S_mom_phi = -rho v_phi v_r/r - rho v_phi v_theta cot(theta)/r")
    equation(doc, "S_energy = -rho v_r dPhi/dr")


def chapter_sources(doc: Document) -> None:
    heading(doc, "3. Cooling, Inverse Compton, Viscosity, and Radiation Status", page_break=True)
    callout(
        doc,
        "Active path",
        "The local source terms are called in main.cpp after each hydrodynamic step through hydro_solver.apply_physics_sources(...). The Monte Carlo radiative feedback function exists, but main.cpp does not call it.",
        fill=WARNING_FILL,
    )
    heading(doc, "3.1 Operator-Split Source Terms", level=2)
    para(
        doc,
        "The source-term update is explicit and operator split: first step_tvd updates hydrodynamics; then apply_physics_sources modifies pressure and, for viscosity, v_phi. This means source coefficients must be tuned conservatively because they are not solved implicitly.",
    )
    equation(doc, "e_int = P/(gamma - 1)")
    equation(doc, "P_new = max((gamma - 1) max(e_int + delta_e, P_FLOOR/(gamma - 1)), P_FLOOR)")
    para(
        doc,
        "Cooling and heating are limited by cooling_fraction_limit and viscosity_fraction_limit so one source step cannot remove or add an arbitrarily large fraction of internal energy.",
    )

    heading(doc, "3.2 Bremsstrahlung Cooling", level=2)
    para(
        doc,
        "Bremsstrahlung is free-free radiative emission from charged particles in a plasma. In this code it is implemented as a local code-unit cooling law proportional to rho^2 sqrt(T_code), where T_code is pressure divided by density. It is not a calibrated cgs emissivity unless the coefficient is calibrated externally.",
    )
    equation(doc, "T_code = P / rho")
    equation(doc, "cooling_rate_brem = bremsstrahlung_coeff rho^2 sqrt(max(T_code, 0))")
    table(
        doc,
        ["Variable", "Where set", "Effect"],
        [
            ("enable_bremsstrahlung_cooling", "params.txt / SimulationParams", "Turns this local source on when 1."),
            ("bremsstrahlung_coeff", "params.txt / SimulationParams", "Scales rho^2 sqrt(T) cooling rate. Zero disables the effect even if the flag is 1."),
            ("cooling_fraction_limit", "params.txt / SimulationParams", "Caps pressure/internal-energy loss or gain in one source step."),
            ("RHO_FLOOR, P_FLOOR", "include/constants.h", "Prevent invalid temperature and pressure recovery."),
        ],
        [3100, 2400, 3860],
    )

    heading(doc, "3.3 Inverse Compton Cooling or Heating", level=2)
    para(
        doc,
        "Inverse Compton scattering transfers energy between photons and electrons. Hot electrons can boost photon energy; a hotter radiation bath can heat cooler gas. The local hydro source model does not simulate individual scatterings. Instead, it uses a lamp-post radiation-energy-density proxy and applies a local coupling proportional to rho, radiation energy density, and the temperature difference.",
    )
    equation(doc, "R_cyl = r sin(theta)")
    equation(doc, "z = r cos(theta)")
    equation(doc, "distance2 = R_cyl^2 + (z - lamp_post_height)^2 + tiny")
    equation(doc, "u_rad = lamp_post_luminosity / (4 pi distance2)")
    equation(doc, "cooling_rate_IC = inverse_compton_coeff rho u_rad (T_code - compton_radiation_temperature)")
    para(
        doc,
        "If T_code is larger than compton_radiation_temperature, the rate is positive and the source update removes internal energy. If T_code is lower, the rate is negative and the source update can heat the gas, still bounded by cooling_fraction_limit.",
    )
    table(
        doc,
        ["Variable", "Meaning", "Tuning guidance"],
        [
            ("enable_inverse_compton_cooling", "Source flag", "Set 1 only for controlled source-term experiments."),
            ("inverse_compton_coeff", "Coupling strength", "Start very small, then increase while watching min_pressure, max_mach, and source_dt."),
            ("lamp_post_luminosity", "Code-unit central luminosity", "Must be positive for inverse Compton source to activate."),
            ("lamp_post_height", "Height on the polar axis", "Changes distance2 and therefore radiation energy density geometry."),
            ("compton_radiation_temperature", "Reference radiation temperature in code units", "Controls whether the source cools or heats local gas."),
            ("cooling_fraction_limit", "Limiter", "Keep <= 0.1 for cautious runs unless a stability study justifies more."),
        ],
        [3300, 2500, 3560],
    )

    heading(doc, "3.4 Alpha Viscosity", level=2)
    para(
        doc,
        "Alpha viscosity is a Shakura-Sunyaev-style prescription used here as a local angular-momentum smoothing and viscous-heating source. The code estimates nu = alpha c_s^2 / Omega_K, diffuses specific angular momentum radially, clamps the angular-momentum change, and adds nonnegative shear heating.",
    )
    equation(doc, "Omega_K = sqrt((dPhi/dr) / r)")
    equation(doc, "nu = alpha_viscosity c_s^2 / Omega_K")
    equation(doc, "l = r sin(theta) v_phi")
    equation(doc, "heating = rho nu (r dOmega/dr)^2 dt")
    para(
        doc,
        "The implementation only uses radial neighbors for angular-momentum diffusion. It is useful as an exploratory source term, but it is not a full Navier-Stokes viscous stress tensor in spherical coordinates.",
    )
    table(
        doc,
        ["Variable", "Effect", "Risk if too large"],
        [
            ("enable_alpha_viscosity", "Turns viscosity source on.", "Can change rotational structure even when cooling is disabled."),
            ("alpha_viscosity", "Scales kinematic viscosity nu.", "Too large can force very small source_dt or over-smooth angular momentum."),
            ("viscosity_fraction_limit", "Caps angular-momentum and heating increments.", "Too high can cause abrupt pressure or v_phi changes."),
        ],
        [3000, 3260, 3100],
    )

    heading(doc, "3.5 C++ Monte Carlo Engine", level=2)
    para(
        doc,
        "src/mc_engine.cpp contains photon-bundle routines: disk photon spawning, lamp-post photon spawning, spherical density lookup, Klein-Nishina cross section, Maxwell-Juttner electron sampling, 3D Compton scattering, spherical photon propagation, legacy cylindrical propagation, spectrum output, and event-list output.",
    )
    para(
        doc,
        "This engine implements individual photon concepts more directly than the local source model. A photon samples optical depth, advances through a grid, scatters when tau reaches a target, samples an electron energy, changes photon energy, randomizes direction, and deposits energy exchange into delta_E_grid. However, this path is not connected to the current production main loop.",
    )
    table(
        doc,
        ["Concept", "Function", "Variables"],
        [
            ("Lamp-post photon source", "spawn_lamp_post_photons", "lamp_height, energy_min_keV, energy_max_keV, power_law_index, emission_start, emission_duration"),
            ("Klein-Nishina opacity", "klein_nishina_cross_section", "E_photon, gamma_e, mu, v_e, M_E_C2"),
            ("Thermal electron sampling", "sample_electron_gamma", "T_e, K_B, M_E_C2"),
            ("Compton energy exchange", "perform_3d_scattering", "photon.energy, Te_local, gamma_e, theta"),
            ("Spherical propagation", "propagate_photons_spherical", "density, pressure, delta_E_grid, r_faces, dtheta, r_g, R_out"),
            ("Hydro feedback hook", "apply_radiative_feedback", "delta_E_grid, cell volume, pressure"),
        ],
        [2100, 2600, 4660],
    )

    heading(doc, "3.6 Python X-ray Lag Post-Processing", level=2)
    para(
        doc,
        "scripts/xray_lag_postprocess.py is an active post-processing workflow. It reads a frozen hydro snapshot, launches lamp-post photon packets, uses nearest-neighbor hydro lookup, applies a configurable scattering probability and Compton gain, and writes photon_events.csv, spectrum.csv/png, light_curves.csv/png, lag_frequency.csv/png, and lag_energy.csv/png.",
    )
    table(
        doc,
        ["Argument", "Default", "Meaning"],
        [
            ("--num-photons", "20000", "Number of photon packets to sample."),
            ("--lamp-height", "10.0", "Initial source height on the polar axis."),
            ("--energy-min / --energy-max", "0.3 / 30.0", "Power-law photon energy band in keV."),
            ("--power-law-index", "2.0", "Photon energy spectral index."),
            ("--opacity-scale", "1.0e-3", "Code-unit scattering probability scale."),
            ("--compton-gain", "1.0", "Multiplier for post-processing energy exchange."),
            ("--step-fraction", "0.5", "Propagation step as a fraction of minimum radial spacing."),
            ("--energy-bands", "0.3:1,1:3,3:10,10:30", "Bands used for light curves and lags."),
        ],
        [2500, 1600, 5260],
    )


def chapter_numerics(doc: Document) -> None:
    heading(doc, "4. Numerical Method and Stability Protections", page_break=True)
    heading(doc, "4.1 Grid", level=2)
    para(
        doc,
        "The simulation domain is 0 <= theta <= pi/2 and r_min <= r <= r_max. The radial grid is logarithmic by default, which concentrates cells near the inner boundary where gravity and gradients are strongest. The angular grid is uniform.",
    )
    equation(doc, "log grid: r_face[i] = r_min exp(log(r_max/r_min) i / N_r)")
    equation(doc, "uniform grid: r_face[i] = r_min + i (r_max - r_min)/N_r")
    equation(doc, "theta_face[j] = j (pi/2) / N_theta")
    equation(doc, "idx = i_theta N_r + i_r")

    heading(doc, "4.2 TVD Reconstruction and Minmod", level=2)
    para(
        doc,
        "The solver reconstructs left and right interface primitive states using a minmod slope limiter. Minmod is robust because it returns zero slope when neighboring slopes disagree in sign, reducing spurious oscillations near steep gradients or shocks.",
    )
    equation(doc, "minmod(a,b) = 0 if a b < 0")
    equation(doc, "minmod(a,b) = sign(a) min(|a|, |b|) otherwise")

    heading(doc, "4.3 HLLC Riemann Solver", level=2)
    para(
        doc,
        "The HLLC solver treats one direction at a time. In the radial sweep, normal velocity is v_r and transverse velocity is v_theta. In the angular sweep, normal velocity is v_theta and transverse velocity is v_r. v_phi is carried as an additional momentum component.",
    )
    equation(doc, "a_L = sqrt(gamma P_L / rho_L), a_R = sqrt(gamma P_R / rho_R)")
    equation(doc, "S_L = min(v_n,L - a_L, v_n,R - a_R)")
    equation(doc, "S_R = max(v_n,L + a_L, v_n,R + a_R)")
    para(
        doc,
        "For supersonic cases the solver returns the upwind physical flux directly. For subsonic cases it computes a contact speed S_star and star-region states.",
    )

    heading(doc, "4.4 CFL and Source Timesteps", level=2)
    equation(doc, "dt_r = dr / (|v_r| + c_s + tiny)")
    equation(doc, "dt_theta = r dtheta / (|v_theta| + c_s + tiny)")
    equation(doc, "dt_CFL = cfl_number min(dt_r, dt_theta)")
    equation(doc, "dt_run = min(dt_CFL, params.dt, source_dt if finite)")
    para(
        doc,
        "compute_cfl_dt ignores v_phi for the wave-speed timestep because azimuthal velocity is not an explicit direction on the 2D r-theta grid. Source terms have a separate compute_physics_dt limiter for cooling and viscosity.",
    )

    heading(doc, "4.5 Boundary Conditions", level=2)
    table(
        doc,
        ["Boundary", "Implementation", "Physical/numerical role"],
        [
            ("Inner radial cells", "First three radial cells are set to rho floor, P floor, v_r = -1e-3, v_theta = 0, v_phi = 0.", "Absorbing black-hole boundary and stable primitive recovery."),
            ("Outer radial cells", "Last three radial cells are reset from compute_bondi_state and the angular momentum formula.", "Maintains inflow reservoir."),
            ("Theta boundaries", "Boundary-aware getters reflect index and flip v_theta sign.", "Axis/equatorial reflection symmetry."),
            ("Floors", "RHO_FLOOR and P_FLOOR are applied in reconstruction, primitive recovery, diagnostics, and source terms.", "Avoids NaNs, negative pressure, and invalid sound speed."),
        ],
        [2100, 4300, 2960],
    )

    heading(doc, "4.6 Diagnostics and Crash Detection", level=2)
    para(
        doc,
        "main.cpp computes diagnostics after each cycle and writes them at diagnostics_interval or immediately if a nonphysical state is detected. A run fails if nonfinite cells are present, density or pressure becomes negative, max Mach is nonfinite, or total mass is nonfinite.",
    )
    table(
        doc,
        ["Diagnostic column", "Meaning", "Healthy behavior"],
        [
            ("cycle, time, dt", "Progress and last accepted timestep.", "time increases smoothly; dt remains positive."),
            ("min_density, max_density", "Density range.", "No negative values; floor cells mostly boundary-localized."),
            ("min_pressure, max_pressure", "Pressure range.", "min_pressure >= P_FLOOR; no rapid pressure collapse."),
            ("max_velocity, max_mach", "Largest speed and Mach number.", "Smooth evolution; no sudden unbounded jumps."),
            ("total_mass", "Volume-integrated gas mass outside radial ghost zones.", "Interpretable trend for the chosen boundaries."),
            ("inner_mass_flux, outer_mass_flux", "Surface-integrated rho v_r area at selected radial shells.", "Useful for quasi-steady accretion comparison."),
            ("nonfinite_cells", "NaN/Inf count.", "Must remain zero."),
            ("floor_density_cells, floor_pressure_cells", "Cells at floors outside radial ghost zones.", "Should not spread through the physical domain."),
        ],
        [2500, 3300, 3760],
    )


def chapter_params(doc: Document) -> None:
    heading(doc, "5. Parameters, Constants, and Tunable Variables", page_break=True)
    params = read_params(PROJECT_ROOT / "params.txt")
    heading(doc, "5.1 Current params.txt Snapshot", level=2)
    current_rows = [[k, v] for k, v in params.items()]
    table(doc, ["Parameter", "Current value"], current_rows, [3200, 6160])
    try:
        lambda_value = float(params.get("lambda_angular_momentum", "nan"))
    except ValueError:
        lambda_value = float("nan")
    output_dir = params.get("output_dir", "")
    if "lambda_10" in output_dir and abs(lambda_value - 10.0) > 1.0e-12:
        callout(
            doc,
            "Configuration hygiene warning",
            f"Current params.txt has lambda_angular_momentum = {params.get('lambda_angular_momentum')} but output_dir = {output_dir}. Rename output_dir or change lambda before a production run so checkpoints and figures are not mislabeled.",
            fill=WARNING_FILL,
        )

    heading(doc, "5.2 Constants", level=2)
    table(
        doc,
        ["Name", "Value", "Used for"],
        [
            ("GAMMA", "4.0 / 3.0", "Adiabatic equation of state, sound speed, energy recovery."),
            ("GAMMA_M1", "GAMMA - 1.0", "Internal energy conversion P/(gamma - 1)."),
            ("G", "1.0", "Geometric-unit gravity in Bondi and Paczynski-Wiita formulas."),
            ("C", "1.0", "Geometric-unit speed of light used in r_g."),
            ("K_B", "8.617e-8 keV/K", "Monte Carlo electron temperature and Maxwell-Juttner sampling."),
            ("M_E_C2", "511.0 keV", "Electron rest energy in Klein-Nishina and Compton formulas."),
            ("RHO_FLOOR", "1.0e-6", "Minimum density for stability."),
            ("P_FLOOR", "1.0e-6", "Minimum pressure for stability."),
            ("PI", "3.14159265358979323846", "Geometry, fluxes, volumes, angular grids."),
            ("G_CGS", "6.67430e-8", "Config time unit conversion only."),
            ("C_CGS", "2.99792458e10", "Config time unit conversion only."),
            ("MSUN_CGS", "1.98847e33", "Config time unit conversion only."),
        ],
        [1900, 2200, 5260],
    )

    heading(doc, "5.3 Parameter Reference", level=2)
    table(
        doc,
        ["Parameter group", "Variables", "What to tune"],
        [
            ("Black hole and Bondi flow", "M_bh, rho_inf, cs_inf, lambda_bondi", "Set the analytic inflow, Bondi radius, mass accretion rate, and pressure scale."),
            ("Angular momentum", "lambda_angular_momentum", "Controls imposed v_phi and approximate equatorial specific angular momentum."),
            ("Grid", "N_r, N_theta, r_min, r_max, log_grid", "Resolution, domain size, and radial concentration."),
            ("Time stepping", "dt, cfl_number, t_end", "Maximum step, CFL safety, optional physical-time stop."),
            ("Run cadence", "max_cycles, hydro_steps_per_cycle, snapshot_interval, checkpoint_interval, report_interval, diagnostics_interval", "Runtime length and output frequency."),
            ("Restart/output", "restart_from_checkpoint, output_dir", "Whether to load checkpoint.bin and where outputs are written."),
            ("Physical scaling", "physical_bh_mass_msun, density_scale_cgs, luminosity_scale_cgs, time_unit_seconds", "Diagnostics and post-processing conversion scales; not the core code-unit hydro update."),
            ("Cooling", "enable_bremsstrahlung_cooling, enable_inverse_compton_cooling, bremsstrahlung_coeff, inverse_compton_coeff, lamp_post_luminosity, lamp_post_height, compton_radiation_temperature, cooling_fraction_limit", "Optional local pressure source terms."),
            ("Viscosity", "enable_alpha_viscosity, alpha_viscosity, viscosity_fraction_limit", "Optional angular-momentum diffusion and viscous heating."),
            ("Legacy cylindrical", "N_R, N_z, cell_size, rho_bg, rho_in, m_dot_d, m_dot_h, v_R_in, v_z_in, enable_cooling", "Mostly retained for legacy Monte Carlo compatibility; enable_cooling is ignored by the hydro-only main workflow."),
        ],
        [2100, 3400, 3860],
    )


def chapter_run_verify(doc: Document) -> None:
    heading(doc, "6. How to Build, Run, Restart, Test, and Verify", page_break=True)
    heading(doc, "6.1 Build", level=2)
    code_block(
        doc,
        "Build command",
        "make all",
        "This compiles every src/*.cpp into build/*.o and links build/xrd_spherical. The Makefile automatically enables OpenMP if Homebrew libomp is available.",
    )
    code_block(
        doc,
        "Debug build with sanitizers",
        "make debug",
        "Use this when investigating memory bugs, undefined behavior, or suspicious NaN production. It uses -g -O0 and address/undefined sanitizers.",
    )

    heading(doc, "6.2 Run the Active Case", level=2)
    code_block(
        doc,
        "Run command",
        "make run",
        "The run target copies params.txt into build/ and executes ./xrd_spherical from the build directory. Relative output_dir values are therefore relative to build/.",
    )
    table(
        doc,
        ["Output", "Where it appears", "What it contains"],
        [
            ("Snapshots", "build/<output_dir>/grid_cycle_*.csv", "r, theta, density, velocities, pressure, specific angular momentum, angular momentum gradient."),
            ("Diagnostics", "build/<output_dir>/diagnostics/hydro_diagnostics.csv", "Cycle/time stability and physics summary."),
            ("Checkpoint", "build/<output_dir>/checkpoint.bin", "Binary restart state plus metadata."),
            ("Crash snapshot", "build/<output_dir>/grid_crash.csv", "State written when diagnostics detect failure."),
            ("Crash checkpoint", "build/<output_dir>/checkpoint_crash.bin", "Binary crash state for debugging."),
        ],
        [1900, 3400, 4160],
    )

    heading(doc, "6.3 Restart", level=2)
    para(
        doc,
        "Set restart_from_checkpoint 1 and keep the same output_dir. The loader requires compatible grid and physics metadata: N_r, N_theta, log_grid, r_min, r_max, M_bh, rho_inf, cs_inf, lambda_bondi, lambda_angular_momentum, and source-term settings must match. Version-2 checkpoints cannot be used with source physics enabled because they lack source metadata.",
    )

    heading(doc, "6.4 Test Suite", level=2)
    code_block(
        doc,
        "Test command",
        "make test",
        "This builds build/test_suite and runs short numerical regressions. Verified on 2026-06-02: 950 passed, 0 failed.",
    )
    table(
        doc,
        ["Test", "What it checks", "Why it matters"],
        [
            ("Config validation", "Valid config loads; invalid CFL is rejected.", "Prevents dangerous parameter values."),
            ("HLLC Sod interface", "Positive mass/energy flux and finite momentum flux.", "Checks shock-interface behavior."),
            ("HLLC supersonic", "Uniform supersonic flux equals physical upwind flux.", "Protects Riemann solver consistency."),
            ("HLLC floor state", "Floor-state fluxes are finite.", "Protects low-density/pressure stability."),
            ("Bondi analytic solution", "Positive rho/P/c_s, inward velocity, mass conservation, horizon floors.", "Validates analytic initializer."),
            ("Grid construction", "Dimensions, monotonic faces, log spacing, centers between faces.", "Protects coordinate geometry."),
            ("CFL stability", "2000-step short run without NaNs, timestep explosion, or density blow-up.", "Protects hydro update stability."),
            ("Bondi initialization resolution", "Analytic pressure match for 32/64/128 radial grids.", "Protects initialization and analysis consistency."),
            ("Local cooling", "Bremsstrahlung reduces pressure but limiter and floor hold.", "Protects optional cooling source."),
            ("Alpha viscosity", "Angular momentum peak smooths and heating is nonnegative.", "Protects optional viscosity source."),
            ("Lamp-post spawn", "Photon positions, energies, emission times, and scatter count initialize correctly.", "Protects Monte Carlo setup."),
            ("Source runtime smoke", "Short hydro run with cooling, inverse Compton, and viscosity remains finite.", "Protects combined source path."),
        ],
        [2100, 4300, 2960],
    )

    heading(doc, "6.5 Production Verification Checklist", level=2)
    numbered(
        doc,
        [
            "Run make test before changing physics or running long studies.",
            "For a new parameter set, start with small max_cycles and short output cadence.",
            "Check console reports for smooth dt, max Mach, min pressure, and density ranges.",
            "Inspect hydro_diagnostics.csv for nonfinite_cells = 0 and pressure/density floors not spreading.",
            "Plot latest snapshot using make figures or scripts/generate_figures.py.",
            "Compare lambda = 0 or non-rotating output to Bondi profiles before trusting rotating cases.",
            "For cooling/viscosity, check source_dt and keep coefficients small until stability is demonstrated.",
            "Before restart, confirm output_dir and physics metadata match the checkpoint case.",
            "Archive params.txt with each production output directory so figures can be interpreted later.",
        ],
    )


def chapter_visuals(doc: Document) -> None:
    heading(doc, "7. Visualization and What Each Plot Should Prove", page_break=True)
    para(
        doc,
        "The repository visualizes solver output in physical cylindrical coordinates R = r sin(theta) and z = r cos(theta). This conversion is essential: the hydro grid is spherical, but the diagnostic plots are easier to interpret in the meridional R-z plane.",
    )
    equation(doc, "R = r sin(theta)")
    equation(doc, "z = r cos(theta)")
    equation(doc, "v_R = v_r sin(theta) + v_theta cos(theta)")
    equation(doc, "v_z = v_r cos(theta) - v_theta sin(theta)")

    heading(doc, "7.1 Snapshot Columns", level=2)
    table(
        doc,
        ["Column", "Meaning", "Visual use"],
        [
            ("r, theta", "Cell-center spherical coordinates.", "Grid reconstruction and R-z mapping."),
            ("density", "rho.", "Log density maps and radial density validation."),
            ("v_r, v_theta, v_phi", "Spherical velocity components.", "Mach number, velocity vectors, angular momentum."),
            ("pressure", "P.", "Pressure maps, sound speed, temperature, entropy."),
            ("specific_angular_momentum", "r sin(theta) v_phi.", "Rotational support and angular momentum transport checks."),
            ("ang_mom_gradient_r", "Radial derivative of l.", "Sharp angular momentum structure or viscous smoothing checks."),
        ],
        [2200, 3000, 4160],
    )

    heading(doc, "7.2 Derived Fields", level=2)
    table(
        doc,
        ["Derived field", "Formula", "What to check"],
        [
            ("Sound speed", "sqrt(gamma P / rho)", "Positive finite values everywhere outside floors."),
            ("Mach number", "sqrt(v_r^2 + v_theta^2 + v_phi^2) / c_s", "Sonic contour should be interpretable; no unbounded spikes."),
            ("Temperature proxy", "P / rho", "Cooling/heating source behavior and thermal structure."),
            ("Entropy proxy", "P / rho^gamma", "Adiabatic consistency and shock/heating signatures."),
            ("Specific angular momentum", "r sin(theta) v_phi", "Whether imposed lambda profile remains smooth or transports."),
            ("Centrifugal support", "v_phi^2 / (r dPhi/dr) or related post-processing support metric", "How strongly rotation resists gravity."),
            ("Mass flux", "integral rho v_r dA", "Quasi-steady accretion and inner/outer consistency."),
        ],
        [2200, 3000, 4160],
    )

    heading(doc, "7.3 Figure Generator", level=2)
    code_block(
        doc,
        "Academic figures",
        "make figures\npython3 scripts/generate_figures.py\npython3 scripts/generate_figures.py --all-snapshots",
        "The generator reads params.txt, locates the latest configured snapshot, and writes PNG/PDF figures plus a manifest.",
    )
    table(
        doc,
        ["Figure", "Produced by", "Pass/fail interpretation"],
        [
            ("Bondi validation profiles", "plot_bondi_validation", "Simulation and analytic rho/P/|v_r| should agree for non-rotating validation outside ghost zones."),
            ("State maps", "plot_2d_state", "Density, pressure, Mach, and angular momentum should be finite and coherent in R-z geometry."),
            ("Velocity field", "plot_velocity", "Poloidal vectors should point physically; sign errors show up quickly here."),
            ("Diagnostics time series", "plot_diagnostics", "dt, max Mach, min pressure, and total mass should evolve smoothly."),
            ("Figure manifest", "write_manifest", "Confirms what files were generated and their captions."),
        ],
        [2500, 2600, 4260],
    )

    heading(doc, "7.4 Dashboard", level=2)
    code_block(
        doc,
        "Dashboard",
        "python3 -m pip install -r requirements.txt\nmake dashboard",
        "The dashboard runs at http://127.0.0.1:8050 and watches snapshots while the solver runs independently.",
    )
    table(
        doc,
        ["Dashboard tab", "Purpose", "Use it to detect"],
        [
            ("Live State", "Current R-z maps with optional velocity overlay.", "NaNs, wrong geometry, unphysical floors, sign errors."),
            ("Fluid Evolution", "Animation-like progression over snapshots.", "Instability onset and morphology changes."),
            ("Radial Profiles", "Equatorial and selected-theta profiles.", "Bondi mismatch, sonic radius, mass-flux structure."),
            ("Diagnostics", "Time series from hydro_diagnostics.csv.", "Timestep collapse, pressure-floor spread, runaway Mach."),
            ("Study Compare", "Side-by-side case comparison.", "How lambda changes morphology and support."),
            ("X-ray Lags", "Post-processing spectrum/light-curve/lag products.", "Photon escape/scattering behavior in frozen snapshots."),
        ],
        [1900, 3500, 4060],
    )

    heading(doc, "7.5 Example Visual Products Already Present", level=2)
    add_figure_if_exists(
        doc,
        "build/figures/final_visuals/lambda_0/lambda_0_state_cycle_100000.png",
        "Example state-map panel for the lambda = 0 case. Use this type of figure to inspect density, pressure, Mach number, and angular momentum in one view.",
    )
    doc.add_page_break()
    add_figure_if_exists(
        doc,
        "build/figures/final_visuals/comparison/comparison_mach_log.png",
        "Example same-scale Mach comparison across angular momentum cases. Use this to see how rotation changes sonic structure.",
    )
    doc.add_page_break()
    add_figure_if_exists(
        doc,
        "build/xray_lags_smoke/cycle_100000/lag_frequency.png",
        "Example post-processed lag-frequency product. This is not hydro feedback; it is generated from a frozen hydro snapshot.",
    )


def chapter_tuning(doc: Document) -> None:
    heading(doc, "8. Tuning Guide and Failure Diagnosis", page_break=True)
    heading(doc, "8.1 Conservative Tuning Order", level=2)
    numbered(
        doc,
        [
            "Validate the unmodified non-rotating Bondi setup with lambda_angular_momentum = 0.",
            "Increase grid resolution only after the lower-resolution run is stable.",
            "Vary lambda_angular_momentum while keeping grid, dt, and source terms fixed.",
            "Only then enable alpha viscosity with a small alpha_viscosity and conservative viscosity_fraction_limit.",
            "Enable bremsstrahlung or inverse Compton source terms one at a time.",
            "For radiation post-processing, first use a low photon count and inspect escaped fraction before running high-count samples.",
        ],
    )

    heading(doc, "8.2 Common Failure Modes", level=2)
    table(
        doc,
        ["Symptom", "Likely cause", "First checks"],
        [
            ("nonfinite_cells > 0", "Too-large dt/source coefficient, invalid pressure recovery, singular geometry, or bad restart.", "Reduce dt/CFL/source coefficients; inspect grid_crash.csv; run debug build."),
            ("min_pressure at floor across many physical cells", "Cooling too strong or energy recovery after flux update losing thermal energy.", "Lower cooling coefficients; lower cooling_fraction_limit; inspect source_dt."),
            ("max_mach jumps suddenly", "Shock/instability, velocity sign issue, or pressure collapse.", "Plot Mach map, velocity vectors, and diagnostics near onset."),
            ("total_mass changes unexpectedly", "Boundary-driven inflow/outflow imbalance or crash near inner cells.", "Compare inner_mass_flux and outer_mass_flux; inspect ghost-zone exclusion."),
            ("Angular momentum map noisy", "Too high lambda, insufficient resolution, viscosity/source instability.", "Plot l and grad_l; run lower lambda or alpha."),
            ("Checkpoint refuses to load", "Metadata mismatch.", "Compare params with checkpoint-producing run, especially grid/source flags/output_dir."),
            ("X-ray post-processing no escaped photons", "Opacity too high, max_steps too low, domain/absorb radius issue.", "Lower opacity_scale, increase max_steps, inspect photon_events.csv absorbed/escaped counts."),
        ],
        [2300, 3600, 3460],
    )

    heading(doc, "8.3 Parameter Sensitivity", level=2)
    table(
        doc,
        ["Parameter", "Increasing it tends to", "Risk"],
        [
            ("N_r, N_theta", "Improve resolution and visualization fidelity.", "Longer runtime and more output data."),
            ("r_max", "Cover more of the Bondi scale.", "Larger domain and potentially longer physical relaxation."),
            ("r_min", "Move inner boundary outward if increased.", "Can remove important inner physics; must remain > 1.5 r_g."),
            ("dt", "Allow larger maximum step.", "Can exceed stable source or CFL limits if too large; actual run uses min with CFL/source_dt."),
            ("cfl_number", "Permit larger CFL timestep.", "Higher instability risk."),
            ("lambda_angular_momentum", "Increase rotational support.", "Can create non-Bondi morphology and stronger shocks/support."),
            ("bremsstrahlung_coeff", "Cool dense/hot regions faster.", "Pressure collapse if too high."),
            ("inverse_compton_coeff", "Strengthen lamp-post thermal coupling.", "Heating/cooling stiffness and pressure instability."),
            ("lamp_post_luminosity", "Increase local inverse-Compton coupling.", "Strong source near lamp-post geometry."),
            ("alpha_viscosity", "Smooth angular momentum and add heating.", "Small source timestep, over-smoothed rotation."),
            ("snapshot_interval", "Save fewer snapshots if increased.", "Less temporal detail for debugging."),
            ("diagnostics_interval", "Write fewer diagnostic rows if increased.", "May miss transient instability details."),
        ],
        [2300, 3960, 3100],
    )

    heading(doc, "8.4 What Working Perfectly Means", level=2)
    para(
        doc,
        "For this codebase, 'working perfectly' does not mean every optional physics idea is active. It means the selected configuration is internally consistent, the solver remains finite and stable, the output matches the expected validation target, and every visualization tells a coherent story in the correct coordinates.",
    )
    bullets(
        doc,
        [
            "Hydro-only Bondi case: radial profiles agree with analytic Bondi state outside boundary zones.",
            "Rotating cases: differences from Bondi are explainable by lambda and visible in v_phi, l, support, Mach, and density maps.",
            "Cooling/viscosity cases: source terms modify pressure/v_phi without causing floor spread, NaNs, or abrupt diagnostics.",
            "Radiation post-processing: photon products report escaped/absorbed/scattered behavior and lags are interpreted as frozen-snapshot diagnostics.",
            "No plot should hide floors or nonfinite values; use masks only to exclude known ghost/floor regions, not to hide physical failure.",
        ],
    )


def chapter_source_appendix(doc: Document) -> None:
    heading(doc, "9. Source-Grounded Implementation Snippets", page_break=True)
    para(
        doc,
        "This appendix includes short excerpts so the physics explanations can be traced directly to code. Line numbers are from the repository state used to build this manual.",
    )
    snippets = [
        ("Constants", "include/constants.h", "constexpr double GAMMA", None, 32),
        ("Bondi Bernoulli residual", "src/bondi_solution.cpp", "static double bernoulli_residual", "BondiState compute_bondi_state", 22),
        ("Bondi state root solve", "src/bondi_solution.cpp", "BondiState compute_bondi_state", "return state;", 60),
        ("HLLC wave speeds and energy", "src/hllc_solver.cpp", "void calculate_hllc_flux", "if (S_star", 42),
        ("Grid construction", "src/hydro_solver_sph.cpp", "void SphericalHydroSolver::build_grid", "PRE-ALLOCATE", 62),
        ("CFL timestep", "src/hydro_solver_sph.cpp", "double SphericalHydroSolver::compute_cfl_dt", "double SphericalHydroSolver::compute_physics_dt", 54),
        ("Local cooling and inverse Compton source", "src/hydro_solver_sph.cpp", "if (cooling_enabled)", "double e_new", 44),
        ("Spherical source terms", "src/hydro_solver_sph.cpp", "double S_mass = 0.0", "// UPDATE", 24),
        ("Snapshot schema", "src/hydro_solver_sph.cpp", 'file << "r,theta', "for (int i_theta", 18),
        ("Main run loop source call", "src/main.cpp", "hydro_solver.step_tvd", "global_time += dt", 14),
        ("Monte Carlo Compton scattering", "src/mc_engine.cpp", "double MonteCarloEngine::perform_3d_scattering", "return delta_E", 34),
        ("Python post-processing Compton gain", "scripts/xray_lag_postprocess.py", "def scatter_photon", "def propagate_photons", 25),
    ]
    for title, path, start, end, max_lines in snippets:
        code_block(doc, title, source_excerpt(path, start, end, max_lines), f"Source: {path}")


def chapter_limitations(doc: Document) -> None:
    heading(doc, "10. Limitations and Safe Extension Rules", page_break=True)
    heading(doc, "10.1 Implemented vs Not Implemented", level=2)
    table(
        doc,
        ["Capability", "Status", "Notes"],
        [
            ("Finite-volume Euler hydro", "Implemented and active", "Core C++ main workflow."),
            ("Paczynski-Wiita gravity", "Implemented and active", "Radial momentum and energy source."),
            ("Analytic Bondi initialization", "Implemented and active", "Used at initialization and outer boundary."),
            ("Imposed angular momentum", "Implemented and active", "v_phi formula at initialization and outer boundary."),
            ("Bremsstrahlung local cooling", "Implemented optional source", "Active only when flag and coefficient are enabled."),
            ("Inverse Compton local source", "Implemented optional source", "Local lamp-post proxy; not full photon transport."),
            ("Alpha viscosity", "Implemented optional source", "Angular-momentum diffusion/heating approximation."),
            ("C++ Monte Carlo photon scattering", "Implemented legacy/available module", "Not called by production main.cpp."),
            ("Radiative hydro feedback", "Hook exists", "apply_radiative_feedback is not called by main.cpp."),
            ("Python X-ray lags", "Implemented post-processing", "Frozen-snapshot diagnostic, no hydro feedback."),
            ("Magnetic fields/MHD", "Not implemented", "No B-field state or MHD fluxes."),
            ("Relativistic hydrodynamics", "Not implemented", "Pseudo-Newtonian gravity only."),
            ("Self-gravity", "Not implemented", "Gravity from central mass only."),
            ("Full viscous stress tensor", "Not implemented", "Only radial angular-momentum smoothing source."),
        ],
        [2500, 2600, 4260],
    )
    heading(doc, "10.2 Safe Extension Rules", level=2)
    numbered(
        doc,
        [
            "Trace parameter flow from config to solver before adding new physics.",
            "Never hardcode new physical constants inside hot loops; centralize constants or pass parameters.",
            "Add new physics through source terms, fluxes, or explicit module hooks, not by silently overwriting conserved variables.",
            "Maintain spherical coordinate consistency; convert to R-z only for analysis/visualization.",
            "Preserve floors and safe divisions around rho, P, sin(theta), r, and r - r_g.",
            "Add tests for any new source term: finite output, correct sign, limiter behavior, and a short runtime smoke case.",
            "Run make test and at least one representative short simulation before trusting a long production case.",
        ],
    )


def build() -> None:
    doc = Document()
    setup_styles(doc)
    title_page(doc)
    front_matter(doc)
    chapter_module_map(doc)
    chapter_physics(doc)
    chapter_sources(doc)
    chapter_numerics(doc)
    chapter_params(doc)
    chapter_run_verify(doc)
    chapter_visuals(doc)
    chapter_tuning(doc)
    chapter_source_appendix(doc)
    chapter_limitations(doc)
    doc.save(OUT)
    print(OUT)


if __name__ == "__main__":
    build()
