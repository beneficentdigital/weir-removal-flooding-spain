"""Sentinel-1 flood mapping, copied from Bauer-Marschallinger et al. (2022), Remote Sens. 14:3673
("Satellite-Based Flood Mapping through Bayesian Inference from a Sentinel-1 SAR Datacube"; read in full 2026-12-03).
This is the TU Wien member of the Copernicus GFM ensemble. Run here in Google Earth Engine with ONE fixed parameter
set for the whole record, so before- and after-removal images are classified identically.

Paper -> code (section / equation):
  2.2   VV, IW GRDH, 20 m; per relative orbit rho; theta_rho = mean incidence angle of that orbit's images in 2020.
  2.3.1 water PDF  N(mu_w, s_w): mu_w = -0.394*theta - 4.142 dB (Eq. 3), s_w = 2.75 dB (Eq. 4).
  2.3.2 non-flood PDF N(mu_l, s_l): harmonic model k = 3 per pixel and orbit (Eq. 5-7), fitted by least squares;
        mu_l = model at day-of-year (Eq. 10); s_l = sqrt(SSE / (n - (2k+1))) (Eq. 11).
  2.4   Bayes with P(F) = P(NF) = 0.5 (Eq. 12-15); conditional error = min posterior (Eq. 16).
  2.5.1 mask theta_rho < 27 or > 48 deg (Eq. 17).
  2.5.2 mask mu_l < mu_w + 0.5 s_w (Eq. 18).
  2.5.3 outlier mask (Eq. 19), as implemented by TU Wien in dask-flood-mapper 0.1.5: masked only if sigma0 fits
        neither the land distribution (mu_l +- 3 s_l) nor the water one (< mu_w + 3 s_w). The printed Eq. 19 omits
        the water part and would mask strong floods (pilot: IoU 0.29 vs GFM-TUW; research.md O).
  2.5.4 mask conditional error > 0.2 (Eq. 20).
  2.6.1 3 x 3 majority filter on the Bayes decision.
  2.6.2 mask HAND >= 20 m.

Differences from the paper (unavoidable with Earth Engine; recorded, not tuned):
  - Input is GEE COPERNICUS/S1_GRD (ESA GRD -> thermal noise removal, calibration, terrain correction with SRTM 30 m,
    dB), not TU Wien's own preprocessing on the Equi7Grid. 10 m is resampled bicubically to 20 m (paper: gdalwarp
    cubic spline to 20 m).
  - Incidence angle: GEE 'angle' band (ellipsoid incidence angle), not the projected local incidence angle; the paper
    notes PLIA "describes appropriately the radar geometry over flat terrain", where the two agree.
  - HAND: MERIT Hydro 'hnd' (from MERIT DEM, itself SRTM-based) instead of an SRTM HAND.
  - Fit period: an argument (paper: 2015-2020). Not fixed here; see analysis-plan.md.

Classes: 1 flood, 0 non-flood, 255 unclassified (any mask).
"""
import math

import ee

K = 3
B1, B0, SW = -0.394, -4.142, 2.75
IA_MIN, IA_MAX, ERR_MAX, HAND_MAX = 27.0, 48.0, 0.2, 20.0
SCALE = 20


def s1(region, start, end):
    return (ee.ImageCollection("COPERNICUS/S1_GRD").filterBounds(region).filterDate(start, end)
            .filter(ee.Filter.eq("instrumentMode", "IW"))
            .filter(ee.Filter.listContains("transmitterReceiverPolarisation", "VV"))
            .map(lambda im: im.clip(region)))  # bounds every reprojection to the study area


def _harm_bands(img, region):
    doy = ee.Number(ee.Date(img.get("system:time_start")).getRelative("day", "year")).add(1)
    nu = doy.multiply(2 * math.pi / 365)
    bands = [ee.Image.constant(1).rename("c0")]
    for i in range(1, K + 1):
        bands += [ee.Image.constant(nu.multiply(i).cos()).rename(f"cos{i}"),
                  ee.Image.constant(nu.multiply(i).sin()).rename(f"sin{i}")]
    return ee.Image.cat(bands).float().clip(region)  # constants are unbounded; bound them


XNAMES = ["c0"] + [f"{f}{i}" for i in range(1, K + 1) for f in ("cos", "sin")]


def _prep(img, proj, region):
    vv = img.select("VV").resample("bicubic").reproject(proj)
    return _harm_bands(img, region).addBands(vv.rename("y")).copyProperties(img, ["system:time_start"])


def params(region, orbit, fit_start, fit_end, proj):
    """Per-pixel harmonic coefficients, s_l and n for one relative orbit (Eq. 5-7, 11), plus theta_rho (2020 mean)."""
    col = s1(region, fit_start, fit_end).filter(ee.Filter.eq("relativeOrbitNumber_start", orbit))
    stack = col.map(lambda im: _prep(im, proj, region))
    fit = stack.select(XNAMES + ["y"]).reduce(ee.Reducer.linearRegression(numX=len(XNAMES), numY=1))
    coef = fit.select("coefficients").arrayProject([0]).arrayFlatten([XNAMES])

    def sq(im):
        pred = im.select(XNAMES).multiply(coef).reduce(ee.Reducer.sum())
        return im.select("y").subtract(pred).pow(2).rename("r2")

    sse = stack.map(sq).sum()
    n = stack.select("y").count().rename("n")
    sl = sse.divide(n.subtract(2 * K + 1)).sqrt().rename("s_l")
    theta = (s1(region, "2020-01-01", "2021-01-01").filter(ee.Filter.eq("relativeOrbitNumber_start", orbit))
             .select("angle").map(lambda im: im.resample("bilinear").reproject(proj)).mean().rename("theta"))
    return coef.addBands([sl, n, theta])


def classify(img, par, proj, region):
    """Bayes flood classification of one S1 image with the orbit's parameters (Sections 2.4-2.6)."""
    x = _harm_bands(img, region)
    mu_l = x.select(XNAMES).multiply(par.select(XNAMES)).reduce(ee.Reducer.sum())
    s_l = par.select("s_l")
    theta = par.select("theta")
    mu_w = theta.multiply(B1).add(B0)
    sig = img.select("VV").resample("bicubic").reproject(proj)

    def pdf(v, m, s):
        return v.subtract(m).divide(s).pow(2).multiply(-0.5).exp().divide(s.multiply(math.sqrt(2 * math.pi)))

    pf = pdf(sig, mu_w, ee.Image.constant(SW))
    pnf = pdf(sig, mu_l, s_l)
    post_f = pf.divide(pf.add(pnf))  # equal priors cancel (Eq. 12-14)
    flood = post_f.gt(0.5)
    err = post_f.min(ee.Image.constant(1).subtract(post_f))
    flood_f = flood.focalMode(radius=1, kernelType="square", units="pixels").reproject(proj)  # 2.6.1
    # Eq. 19 as printed masks everything outside mu_l +- 3 s_l, which would also remove strong floods. TU Wien's own
    # implementation (dask-flood-mapper 0.1.5, processing.mask_outliers) keeps a pixel if it fits EITHER the land
    # distribution (within mu_l +- 3 s_l) OR the water distribution (below mu_w + 3 s_w). We follow that.
    fits_land = sig.gt(mu_l.subtract(s_l.multiply(3))).And(sig.lt(mu_l.add(s_l.multiply(3))))
    fits_water = sig.lt(mu_w.add(3 * SW))
    outlier = fits_land.Or(fits_water).Not()
    hand = ee.Image("MERIT/Hydro/v1_0_1").select("hnd").clip(region)
    masked = (theta.lt(IA_MIN).Or(theta.gt(IA_MAX))                         # Eq. 17
              .Or(mu_l.lt(mu_w.add(0.5 * SW)))                             # Eq. 18
              .Or(outlier)                                                 # Eq. 19 as implemented by TU Wien (see above)
              .Or(err.gt(ERR_MAX))                                         # Eq. 20
              .Or(hand.gte(HAND_MAX))                                      # 2.6.2
              .Or(sig.mask().Not()))
    cls = flood_f.where(masked, 255).unmask(255).rename("cls").toUint8()
    return cls.addBands([post_f.rename("p_flood"), sig.rename("sigma0"), mu_l.rename("mu_l"), mu_w.rename("mu_w")])
