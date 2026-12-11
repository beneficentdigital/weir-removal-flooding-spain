"""Write HEC-RAS 1D steady-flow projects from the same sections our solver uses (Addendum 7, check H).

File formats copied from HEC's own example projects (HEC-RAS 7.0.2 Example Projects: "Chapter 4 Example Data" EX1.*
for the steady project/flow/plan/geometry layout; "Inline Structure with Gated Spillways" Inline_3Gates.g01 for the
inline weir block). SI units. River stations = metres from the downstream end; sections listed upstream first.

Plans written: p01 = no weir (g01), p02 = with weir (g02), both with flow file f01 (one profile per flow).
"""
import os

import numpy as np

RIVER, REACH = "River", "Reach"


def f8(v):
    """A number in an 8-character field (HEC-RAS fixed-width tables)."""
    for d in (3, 2, 1, 0):
        s = f"{v:.{d}f}"
        if len(s) <= 8:
            return s.rjust(8)
    raise ValueError(f"{v} does not fit 8 characters")


def table(values, per_line=10):
    vals = [f8(v) for v in values]
    return "\n".join("".join(vals[i:i + per_line]) for i in range(0, len(vals), per_line))


def rs_txt(rs):
    return f"{rs:<8g}"


def dedupe(y, z):
    """Drop a point identical to the one before it (HEC-RAS rejects duplicate station-elevation points)."""
    y, z = np.asarray(y, float), np.asarray(z, float)
    # compare as written (8-character fields), so points closer than the printed precision also count as duplicates
    txt = [(f8(a), f8(b)) for a, b in zip(y, z)]
    keep = np.r_[True, [txt[i] != txt[i - 1] for i in range(1, len(txt))]]
    return y[keep], z[keep]


def levee_line(levees):
    """HEC-RAS levee stations (format from HEC's BaldEagle.g01 example): left flag, station, elevation, right ..."""
    L, R = levees.get("L"), levees.get("R")
    left = f"-1,{f8(L[0]).strip()},{L[1]:.3f}" if L else "0,,"
    right = f"-1,{f8(R[0]).strip()},{R[1]:.3f}" if R else "0,,"
    return f"Levee={left},{right},0,0"


def xs_block(rs, length, y, z, yl, yr, n3, exp_cntr=(0.3, 0.1), levees=None):
    # bank stations exactly as the station table prints them (8-character fields), or HEC-RAS cannot find them
    # (run 15: "bank station not in station elevation data" once banks came from LiDAR interpolation)
    yl, yr = float(f8(yl)), float(f8(yr))
    if levees:  # HEC-RAS rejects levees inside the channel (data error dialog, run hangs)
        assert "L" not in levees or float(f8(levees["L"][0])) <= yl, (rs, levees, yl)
        assert "R" not in levees or float(f8(levees["R"][0])) >= yr, (rs, levees, yr)
    y, z = dedupe(y, z)
    # Manning n changes at the banks: left overbank n from the first station, channel n from yl, right n from yr
    mann = [y[0], n3[0], 0, yl, n3[1], 0, yr, n3[2], 0]
    return "\n".join([
        f"Type RM Length L Ch R = 1 ,{rs_txt(rs)},{length:g},{length:g},{length:g}",
        "BEGIN DESCRIPTION:", "END DESCRIPTION:",
        f"#Sta/Elev= {len(y)} ",
        table(np.column_stack([y, z]).ravel()),
        "#Mann= 3 , 0 , 0 ",
        table(mann, per_line=9),
    ] + ([levee_line(levees)] if levees else []) + [
        f"Bank Sta={f8(yl).strip()},{f8(yr).strip()}",
        "XS Rating Curve= 0 ,0",
        f"Exp/Cntr={exp_cntr[0]:g},{exp_cntr[1]:g}",
        "",
    ])


def weir_block(rs, dist, width, coef, crest_y, crest_z, max_sub=0.95):
    crest_y, crest_z = dedupe(crest_y, crest_z)
    # Is_Ogee = 0: broad-crested (FHWA submergence curve, Reference Manual Fig. 5-8)
    return "\n".join([
        f"Type RM Length L Ch R = 5 ,{rs_txt(rs)},,,",
        "BEGIN DESCRIPTION:", "Inline weir", "END DESCRIPTION:",
        "IW Pilot Flow=0",
        f"#Inline Weir SE= {len(crest_y)} ",
        table(np.column_stack([crest_y, crest_z]).ravel()),
        "IW Dist,WD,Coef,Skew,MaxSub,Min_El,Is_Ogee,SpillHt,DesHd",
        f"{dist:g},{width:g},{coef:g},0,{max_sub:g},,0 ,,,",
        "",
    ])


def write_project(folder, name, secs, spacing, flows, dn_slope, weir=None, title="check H", base_weirs=(), dn_ws=None):
    """secs: list of dicts y, z, yl, yr, n (3) ordered upstream -> downstream, equally spaced.
    weir: dict k (headwater section index), crest_y, crest_z, coef, dist (m below section k), width (m): the weir
    being tested (g02 only). base_weirs: other structures in the reach, in both g01 and g02 (Addendum 7, D2)."""
    os.makedirs(folder, exist_ok=True)
    nsec = len(secs)
    rs = [(nsec - 1 - k) * spacing for k in range(nsec)]

    def geom(with_weir, max_sub=0.95, as_section=False):
        out = [f"Geom Title={title} {'with weir' if with_weir else 'no weir'}", "Program Version=7.00",
               "Viewing Rectangle= 0 , 1 , 1 , 0 ", "",
               f"River Reach={RIVER:<16},{REACH:<16}", "Reach XY= 2 ",
               f"{0:16g}{1:16g}{0:16g}{0:16g}", "Rch Text X Y=0,0.5", "Reverse River Text= 0 ", ""]
        ws_here = list(base_weirs) + ([weir] if with_weir and weir is not None else [])
        near = {w["k"] for w in ws_here} | {w["k"] + 1 for w in ws_here}
        for k, s in enumerate(secs):
            length = spacing if k < nsec - 1 else 0
            ec = (0.5, 0.3) if k in near else (0.3, 0.1)
            if as_section and weir is not None and k == weir["k"]:
                # g03 (2026-12-10): the tested weir as raised ground in an extra cross-section at the weir, no inline
                # structure, so HEC-RAS computes through it with the energy equation (as the Hydraulic Reference
                # Manual describes for drop structures modelled with cross sections). Same levees and n as section k.
                out.append(xs_block(rs[k], weir["dist"], s["y"], s["z"], s["yl"], s["yr"], s["n"], ec,
                                    s.get("levees")))
                out.append(xs_block(rs[k] - weir["dist"], spacing - weir["dist"], weir["crest_y"], weir["crest_z"],
                                    s["yl"], s["yr"], s["n"], ec, s.get("levees")))
                continue
            out.append(xs_block(rs[k], length, s["y"], s["z"], s["yl"], s["yr"], s["n"], ec, s.get("levees")))
            for w in ws_here:
                if w is weir and as_section:
                    continue
                if k == w["k"]:
                    ms = max_sub if (weir is not None and w is weir) else 0.95
                    out.append(weir_block(rs[k] - w["dist"], w["dist"], w["width"], w["coef"],
                                          w["crest_y"], w["crest_z"], max_sub=ms))
        return "\n".join(out) + "\n"

    open(f"{folder}/{name}.g01", "w").write(geom(False))
    open(f"{folder}/{name}.g02", "w").write(geom(True))
    # g03: the same weir as a cross-section (energy method). The earlier g03 (inline weir, maximum submergence 0.01)
    # gave results identical to g02: HEC-RAS has no energy switch for inline weirs without gates (2026-12-10).
    open(f"{folder}/{name}.g03", "w").write(geom(True, as_section=True))

    names = ",".join(f"Q{i + 1:<10d}"[:11] for i in range(len(flows)))
    fl = [f"Flow Title={title}", f"Number of Profiles= {len(flows)} ", f"Profile Names={names}",
          f"River Rch & RM={RIVER:<16},{REACH:<16},{rs_txt(rs[0])}", table(flows)]
    for i in range(len(flows)):
        # dn_ws (2026-12-10, Addendum 7 log): known water surface per flow = our normal depth, so both models start
        # from the same level (HEC-RAS's normal-depth routine fell back to critical depth at N10 for 7 of 25 flows)
        bc = ["Dn Type= 3 ", f"Dn Slope={dn_slope:.6g}"] if dn_ws is None else ["Dn Type= 1 ", f"Dn Known WS={dn_ws[i]:.4f}"]
        fl += [f"Boundary for River Rch & Prof#={RIVER:<16},{REACH:<16}, {i + 1} ", "Up Type= 0 "] + bc
    open(f"{folder}/{name}.f01", "w").write("\n".join(fl) + "\n")

    for p, g, label in (("p01", "g01", "no weir"), ("p02", "g02", "with weir"), ("p03", "g03", "weir as XS")):
        open(f"{folder}/{name}.{p}", "w").write("\n".join([
            f"Plan Title={label}", f"Short Identifier={label:<12}", f"Geom File={g}", "Flow File=f01",
            "Subcritical Flow", "K Sum by GR= 0 ", "Std Step Tol= 0.003 ", "Critical Tol= 0.003 ",
            "Num of Std Step Trials= 20 ", "Max Error Tol= 0.1 ", "Flow Tol Ratio= 0.001 ", "Log Output Level= 0 ",
            "Friction Slope Method= 1 ", "Parabolic Critical Depth", "Global Vel Dist= 0 , 0 , 0 ",
            "Global Log Level= 0 ", "Encroach Param=-1 ,0,0, 0 ", ""]))

    open(f"{folder}/{name}.prj", "w").write("\n".join([
        f"Proj Title={title}", "Current Plan=p02", "Default Exp/Contr=0.3,0.1", "SI Units",
        "Geom File=g01", "Geom File=g02", "Geom File=g03", "Flow File=f01", "Plan File=p01", "Plan File=p02",
        "Plan File=p03",
        "Y Axis Title=Elevation", "X Axis Title(PF)=Main Channel Distance", "X Axis Title(XS)=Station",
        "BEGIN DESCRIPTION:", "", "END DESCRIPTION:", ""]))
    return rs
