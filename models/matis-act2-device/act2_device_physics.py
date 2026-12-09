#!/usr/bin/env python3
"""
MATIS Lab - Act II Device Physics Engine (act2_device_physics.py)
Dependencies: numpy   (optional: matplotlib for --plot)

Runs real compact-model / semiconductor physics for the four Act II devices and
exports one animation-ready JSON that Three.js can scrub with scroll:

  1. HfOx filamentary RRAM   Stanford-PKU gap model: field/thermally activated gap
                             dynamics, tunnelling gap conduction, Joule self-heating,
                             compliance current, series resistance.
  2. SiOx/Ag diffusive       Ag-filament gap with field-driven growth AND
     memristor (volatile)    thermally activated spontaneous relaxation (Rayleigh-type
                             breakup): threshold switching, hold voltage, relaxation
                             transient, paired-pulse facilitation (short-term memory).
  3. HZO FeFET (MFIS)        Multi-domain nucleation-limited-switching (KAI) ferroelectric
                             self-consistently coupled to full MOS electrostatics
                             (depolarisation field, depletion/inversion, weak inversion):
                             Id-Vg hysteresis, P-V loop, memory window, pulse potentiation,
                             and a 5x5 domain map for the dipole animation.
  4. AOS TFT (IGZO-like)     1D Poisson solved across the channel thickness with
                             Fermi-Dirac statistics, interface traps (Dit) and
                             percolation mobility mu(n): transfer curves, carrier profile
                             n(y), and stretched-exponential bias-stress Vth drift.

Usage:
    python3 act2_device_physics.py --out ./public/data
    python3 act2_device_physics.py --out ./public/data --plot
"""

import argparse
import json
import math
import os
import time

import numpy as np

# =============================================================================
# 0. Physical constants & small helpers
# =============================================================================

Q = 1.602176634e-19        # C
KB = 1.380649e-23          # J/K
EPS0 = 8.8541878128e-12    # F/m


_trapz = getattr(np, 'trapezoid', None) or np.trapz


def _clip_exp(x):
    return math.exp(max(-700.0, min(700.0, x)))


def _sinh(x):
    x = max(-60.0, min(60.0, x))
    return math.sinh(x)


def _sig(a, n=5):
    """Round to n significant digits (keeps JSON small, keeps physics readable)."""
    arr = np.asarray(a, dtype=float)
    out = np.array([float(f"{x:.{n}g}") for x in arr.ravel()]).reshape(arr.shape)
    return out.tolist()


def _clean(o):
    """Recursively turn NaN/inf into None so the JSON is strictly valid."""
    if isinstance(o, dict):
        return {k: _clean(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [_clean(v) for v in o]
    if isinstance(o, (np.floating, float)):
        return float(o) if math.isfinite(o) else None
    if isinstance(o, np.integer):
        return int(o)
    return o


def _thin(n_total, n_keep):
    if n_total <= n_keep:
        return np.arange(n_total)
    return np.unique(np.linspace(0, n_total - 1, n_keep).astype(int))


def _interp_cross(x, y, level):
    """First x where y crosses `level` (linear interp in log10 y). NaN if never."""
    ly = np.log10(np.maximum(np.asarray(y, float), 1e-300))
    L = math.log10(level)
    for k in range(len(ly) - 1):
        if (ly[k] - L) * (ly[k + 1] - L) <= 0 and ly[k] != ly[k + 1]:
            f = (L - ly[k]) / (ly[k + 1] - ly[k])
            return float(x[k] + f * (x[k + 1] - x[k]))
    return float("nan")


# =============================================================================
# 1. HfOx filamentary RRAM  (Stanford-PKU gap model)
#    I     = I0 exp(-g/g0) sinh(V/V0)
#    dg/dt = -Vel0 exp(-q Ea / kT) sinh(q a0 gamma V / (tox kT)),  gamma = gamma0 - beta (g/g1)^3
#    T     = T0 + |V I| Rth            (local filament temperature, Joule heating)
#    Positive V on the TE shrinks the gap (SET), negative V widens it (RESET).
# =============================================================================

class HfOxRRAM:
    DEFAULTS = dict(
        I0=61.4e-6, g0=0.25e-9, V0=0.25, Vel0=10.0, beta=0.8, gamma0=16.5, g1=1.0e-9,
        Ea=0.6, a0=0.25e-9, tox=12e-9, gmin=0.1e-9, gmax=1.7e-9, Rth=2.1e3, T0=300.0,
        Rs=300.0, Icc=100e-6,
    )

    def __init__(self, **kw):
        self.p = dict(self.DEFAULTS)
        self.p.update(kw)
        self.g = self.p["gmax"]

    def current(self, V, g):
        p = self.p
        return p["I0"] * _clip_exp(-g / p["g0"]) * _sinh(V / p["V0"])

    def device_voltage(self, Vapp, g):
        """Solve Vapp = Vd + Rs*I(Vd) (monotonic -> bisection), then enforce compliance."""
        p = self.p
        if Vapp == 0.0:
            return 0.0, 0.0
        sgn = 1.0 if Vapp > 0 else -1.0
        lo, hi = 0.0, abs(Vapp)
        for _ in range(48):
            mid = 0.5 * (lo + hi)
            f = mid + p["Rs"] * abs(self.current(mid, g)) - abs(Vapp)
            if f > 0:
                hi = mid
            else:
                lo = mid
        Vd = sgn * 0.5 * (lo + hi)
        I = self.current(Vd, g)
        if sgn > 0 and abs(I) > p["Icc"]:      # compliance only in the SET direction
            I = p["Icc"]
            Vd = p["V0"] * math.asinh(p["Icc"] * _clip_exp(g / p["g0"]) / p["I0"])
        return Vd, I

    def _rate(self, Vd, I, g):
        p = self.p
        T = p["T0"] + abs(Vd * I) * p["Rth"]
        gam = p["gamma0"] - p["beta"] * (g / p["g1"]) ** 3
        kT_eV = KB * T / Q
        rate = -p["Vel0"] * _clip_exp(-p["Ea"] / kT_eV) * _sinh(p["a0"] * gam * Vd / (p["tox"] * kT_eV))
        return rate, T

    def step(self, Vapp, dt, max_sub=400):
        """Advance dt seconds at constant applied voltage with adaptive sub-stepping."""
        p = self.p
        t_left = dt
        n = 0
        Vd = I = T = 0.0
        while t_left > 0 and n < max_sub:
            Vd, I = self.device_voltage(Vapp, self.g)
            rate, T = self._rate(Vd, I, self.g)
            if abs(rate) < 1e-30:
                break
            h = min(t_left, 0.01e-9 / abs(rate))
            if n == max_sub - 1:
                h = t_left
            self.g = min(p["gmax"], max(p["gmin"], self.g + rate * h))
            t_left -= h
            n += 1
        Vd, I = self.device_voltage(Vapp, self.g)
        _, T = self._rate(Vd, I, self.g)
        return Vd, I, T

    def fill(self):
        """0 = empty (HRS) .. 1 = filament fully bridged (LRS) - drives the 3D filament."""
        p = self.p
        return (p["gmax"] - self.g) / (p["gmax"] - p["gmin"])

    def read_resistance(self, Vread=0.1):
        return Vread / abs(self.current(Vread, self.g))


def sim_rram(n_pts=700, rate=1.0e3, vset=1.2, vreset=-1.4, pulses=30):
    dev = HfOxRRAM()
    p = dev.p
    # --- DC bipolar sweep: 0 -> +vset -> 0 -> vreset -> 0
    seg = lambda a, b, n: np.linspace(a, b, n, endpoint=False)
    v = np.concatenate([seg(0, vset, 420), seg(vset, 0, 420), seg(0, vreset, 420), seg(vreset, 0, 420), [0.0]])
    dv = abs(v[1] - v[0])
    dt = dv / rate
    rec = {k: [] for k in ("t", "v", "vd", "i", "gap_nm", "T_K", "fill")}
    t = 0.0
    for Va in v:
        Vd, I, T = dev.step(float(Va), dt)
        t += dt
        rec["t"].append(t); rec["v"].append(Va); rec["vd"].append(Vd); rec["i"].append(I)
        rec["gap_nm"].append(dev.g * 1e9); rec["T_K"].append(T); rec["fill"].append(dev.fill())
    iv = {k: np.asarray(x) for k, x in rec.items()}

    fill = iv["fill"]
    k_set = int(np.argmax(fill[:420] > 0.5))
    v_set = float(iv["v"][k_set]) if fill[:420].max() > 0.5 else float("nan")
    seg_r = fill[840:1260]
    k_rst = int(np.argmax(seg_r < 0.5)) if seg_r.min() < 0.5 else -1
    v_reset = float(iv["v"][840 + k_rst]) if k_rst >= 0 else float("nan")
    r_lrs = 0.1 / abs(dev.current(0.1, p["gmin"]))
    r_hrs = 0.1 / abs(dev.current(0.1, p["gmax"]))

    # --- Pulse train: one abrupt SET (20 us, 1.2 V) then incremental-step RESET pulses
    #     -> multi-level resistance states (HfOx: abrupt SET, gradual RESET), read at 0.1 V
    dev2 = HfOxRRAM(Icc=100e-6)
    pt = {"pulse": [], "amp_V": [], "gap_nm": [], "R_kohm": []}
    width = 20e-6

    def _pulse(V):
        for _ in range(8):
            dev2.step(V, width / 8)
        dev2.step(0.0, 1e-6)
        pt["pulse"].append(len(pt["pulse"]) + 1)
        pt["amp_V"].append(V)
        pt["gap_nm"].append(dev2.g * 1e9)
        pt["R_kohm"].append(dev2.read_resistance() / 1e3)

    _pulse(+1.2)
    for k in range(pulses):
        _pulse(-0.45 - 0.0125 * k)

    idx = _thin(len(v), n_pts)
    return {
        "params": {k_: v_ for k_, v_ in p.items()},
        "iv": {k_: _sig(x[idx]) for k_, x in iv.items()},
        "pulse_train": {k_: _sig(x) for k_, x in pt.items()},
        "metrics": {
            "V_set_V": v_set, "V_reset_V": v_reset, "R_LRS_ohm": r_lrs, "R_HRS_ohm": r_hrs,
            "on_off_ratio": r_hrs / r_lrs, "T_peak_K": float(iv["T_K"].max()),
            "sweep_rate_V_per_s": rate,
        },
    }


# =============================================================================
# 2. SiOx / Ag diffusive memristor (volatile threshold switching)
#    dg/dt = -v_g exp(-q Ea_g/kT) sinh(q a gamma V / (L kT))  +  (gmax - g)/tau(T)
#    tau(T) = tau0 exp(q Ea_d / kT)     (surface-energy driven Ag relaxation)
#    The competition of field-driven growth and spontaneous relaxation sets Vth/Vhold
#    and the short-term-memory time constant.
# =============================================================================

class DiffusiveAgMemristor:
    DEFAULTS = dict(
        I0=2.0e-5, g0=0.18e-9, V0=0.25, gmin=0.1e-9, gmax=2.0e-9, vg=10.0, Ea_g=0.45,
        a0=0.25e-9, gamma=12.0, L=10e-9, tau0=1.0e-10, Ea_d=0.35, Rth=1.0e6, T0=300.0,
        Rs=2000.0, Icc=5e-6, I_leak=2e-12,
    )

    def __init__(self, **kw):
        self.p = dict(self.DEFAULTS)
        self.p.update(kw)
        self.g = self.p["gmax"]

    def current(self, V, g):
        p = self.p
        return p["I0"] * _clip_exp(-g / p["g0"]) * _sinh(V / p["V0"]) + p["I_leak"] * V

    def device_voltage(self, Vapp, g):
        p = self.p
        if Vapp == 0.0:
            return 0.0, 0.0
        sgn = 1.0 if Vapp > 0 else -1.0
        lo, hi = 0.0, abs(Vapp)
        for _ in range(48):
            mid = 0.5 * (lo + hi)
            f = mid + p["Rs"] * abs(self.current(mid, g)) - abs(Vapp)
            if f > 0:
                hi = mid
            else:
                lo = mid
        Vd = sgn * 0.5 * (lo + hi)
        I = self.current(Vd, g)
        if abs(I) > p["Icc"]:
            I = sgn * p["Icc"]
            Vd = sgn * p["V0"] * math.asinh(p["Icc"] * _clip_exp(g / p["g0"]) / p["I0"])
        return Vd, I

    def _terms(self, Vd, I, g):
        p = self.p
        T = p["T0"] + abs(Vd * I) * p["Rth"]
        kT_eV = KB * T / Q
        grow = -p["vg"] * _clip_exp(-p["Ea_g"] / kT_eV) * _sinh(p["a0"] * p["gamma"] * Vd / (p["L"] * kT_eV))
        tau = p["tau0"] * _clip_exp(p["Ea_d"] / kT_eV)
        return grow, tau, T

    def step(self, Vapp, dt, max_sub=600):
        p = self.p
        t_left = dt
        n = 0
        while t_left > 0 and n < max_sub:
            Vd, I = self.device_voltage(Vapp, self.g)
            grow, tau, T = self._terms(Vd, I, self.g)
            relax = (p["gmax"] - self.g) / tau
            tot = grow + relax
            h = t_left if n == max_sub - 1 else min(t_left, 0.02e-9 / max(abs(tot), 1e-30), 0.2 * tau)
            self.g = min(p["gmax"], max(p["gmin"], self.g + tot * h))
            t_left -= h
            n += 1
        Vd, I = self.device_voltage(Vapp, self.g)
        _, _, T = self._terms(Vd, I, self.g)
        return Vd, I, T

    def fill(self):
        p = self.p
        return (p["gmax"] - self.g) / (p["gmax"] - p["gmin"])


def sim_diffusive(n_pts=700, rate=1.0e3, vmax=1.0):
    dev = DiffusiveAgMemristor()
    p = dev.p
    seg = lambda a, b, n: np.linspace(a, b, n, endpoint=False)
    v = np.concatenate([seg(0, vmax, 400), seg(vmax, 0, 400), [0.0]])
    dt = abs(v[1] - v[0]) / rate
    rec = {k: [] for k in ("t", "v", "vd", "i", "gap_nm", "fill")}
    t = 0.0
    for Va in v:
        Vd, I, _ = dev.step(float(Va), dt)
        t += dt
        rec["t"].append(t); rec["v"].append(Va); rec["vd"].append(Vd); rec["i"].append(I)
        rec["gap_nm"].append(dev.g * 1e9); rec["fill"].append(dev.fill())
    iv = {k: np.asarray(x) for k, x in rec.items()}
    jump = np.where(np.abs(iv["i"][:400]) > 0.5 * p["Icc"])[0]
    v_th = float(iv["v"][jump[0]]) if len(jump) else float("nan")
    dn_i = np.abs(iv["i"][400:800])
    off = np.where(dn_i < 0.2 * p["Icc"])[0]
    v_hold = float(iv["v"][400 + off[0]]) if len(off) else float("nan")

    # --- Relaxation transient: SET pulse, then read at 50 mV (log-spaced readout times)
    d2 = DiffusiveAgMemristor(Icc=10e-6)
    for _ in range(20):
        d2.step(0.9, 2.5e-6)
    t_read = np.logspace(-6, -2.5, 60)
    relax = {"t_s": [], "I_A": [], "gap_nm": [], "fill": []}
    t_prev = 0.0
    for tr in t_read:
        d2.step(0.0, tr - t_prev)
        t_prev = tr
        Vd, I = d2.device_voltage(0.05, d2.g)
        relax["t_s"].append(tr); relax["I_A"].append(abs(I)); relax["gap_nm"].append(d2.g * 1e9)
        relax["fill"].append(d2.fill())
    # 1/e time of the fill factor
    fl = np.asarray(relax["fill"])
    tau_eff = float("nan")
    if fl[0] > 0.05:
        j = np.where(fl < fl[0] / math.e)[0]
        tau_eff = float(t_read[j[0]]) if len(j) else float("nan")

    # --- Paired-pulse facilitation (short-term plasticity)
    amp, width = 0.40, 30e-6      # sub-threshold pulses: partial filament growth only
    ppf = {"interval_s": [], "ratio": []}
    for dti in np.logspace(-5.3, -2.7, 14):
        d3 = DiffusiveAgMemristor(Icc=1e-4)
        peaks = []
        for pulse_i in range(2):
            ipk = 0.0
            for _ in range(10):
                Vd, I, _ = d3.step(amp, width / 10)
                ipk = max(ipk, abs(I))
            peaks.append(ipk)
            if pulse_i == 0:
                d3.step(0.0, dti)
        ppf["interval_s"].append(float(dti)); ppf["ratio"].append(peaks[1] / max(peaks[0], 1e-30))

    idx = _thin(len(v), n_pts)
    return {
        "params": dict(p),
        "iv": {k_: _sig(x[idx]) for k_, x in iv.items()},
        "relaxation": {k_: _sig(x) for k_, x in relax.items()},
        "ppf": {k_: _sig(x) for k_, x in ppf.items()},
        "metrics": {"V_threshold_V": v_th, "V_hold_V": v_hold, "tau_relax_s": tau_eff,
                    "on_off_ratio": p["I0"] * math.exp(-p["gmin"] / p["g0"]) / (p["I0"] * math.exp(-p["gmax"] / p["g0"]))},
    }


# =============================================================================
# 3. HZO FeFET (MFIS) - multi-domain NLS ferroelectric + MOS electrostatics
#    Gate stack:  Vg = Phi_ms + psi_s + D t_IL/(eps0 eps_IL) + (D - P) t_FE/(eps0 eps_FE)
#    MOS (p-Si):  D(psi) = sgn(psi) sqrt(2 kT eps_Si N_A) F(psi)         (exact, no depletion approx)
#    Domains:     dp_i/dt = (sgn(E) - p_i)/tau_i,  tau_i = tau0 exp[(k Ec_i / |E|)^n]   (KAI / NLS)
#    P > 0 means polarisation pointing toward the channel (attracts electrons -> low Vth).
# =============================================================================

class HZOFeFET:
    DEFAULTS = dict(
        tFE=10e-9, epsFE=30.0, Ps=0.12, tIL=1.0e-9, epsIL=3.9, NA=1e23, ni=1e16, epsSi=11.7,
        T=300.0, phi_ms=-0.55, Ec_med=1.0e8, Ec_sigma=0.20, k_act=3.0, tau0=1e-10, nexp=2.0,
        mu=0.03, WL=10.0, Vds=0.1, n_dom=2000, grid=5,
    )

    def __init__(self, seed=3, **kw):
        self.p = dict(self.DEFAULTS)
        self.p.update(kw)
        p = self.p
        rng = np.random.default_rng(seed)
        self.Ec = p["Ec_med"] * np.exp(rng.normal(0.0, p["Ec_sigma"], p["n_dom"]))
        self.Ea = p["k_act"] * self.Ec
        self.cell = rng.permutation(p["n_dom"]) % (p["grid"] ** 2)  # domain -> 5x5 cell
        self.pdom = -np.ones(p["n_dom"])                             # start erased (P up, HVT)
        self.beta = Q / (KB * p["T"])
        self.kT = KB * p["T"]

    # ---- MOS physics ---------------------------------------------------------
    def _F2(self, psi):
        b, p = self.beta, self.p
        bp = b * psi
        hole = math.exp(max(-700, min(700, -bp))) + bp - 1.0
        elec = (p["ni"] / p["NA"]) ** 2 * (math.exp(max(-700, min(700, bp))) - bp - 1.0)
        return max(hole + elec, 0.0), max(elec, 0.0)

    def D_of_psi(self, psi):
        p = self.p
        F2, _ = self._F2(psi)
        return math.copysign(math.sqrt(2.0 * self.kT * p["epsSi"] * EPS0 * p["NA"] * F2), psi)

    def Qinv(self, psi):
        """Inversion (electron) sheet charge magnitude, C/m^2 (exact split of the MOS charge)."""
        p = self.p
        if psi <= 0:
            return 0.0
        F2, el = self._F2(psi)
        c = math.sqrt(2.0 * self.kT * p["epsSi"] * EPS0 * p["NA"])
        return max(c * (math.sqrt(F2) - math.sqrt(max(F2 - el, 0.0))), 0.0)

    def Pavg(self):
        return self.p["Ps"] * float(self.pdom.mean())

    def Vg_of_psi(self, psi, P):
        p = self.p
        D = self.D_of_psi(psi)
        return (p["phi_ms"] + psi + D * p["tIL"] / (EPS0 * p["epsIL"])
                + (D - P) * p["tFE"] / (EPS0 * p["epsFE"]))

    def solve_psi(self, Vg, P):
        lo, hi = -1.2, 2.2
        for _ in range(60):
            mid = 0.5 * (lo + hi)
            if self.Vg_of_psi(mid, P) > Vg:
                hi = mid
            else:
                lo = mid
        return 0.5 * (lo + hi)

    def fields(self, Vg, P=None):
        p = self.p
        P = self.Pavg() if P is None else P
        psi = self.solve_psi(Vg, P)
        D = self.D_of_psi(psi)
        E_fe = (D - P) / (EPS0 * p["epsFE"])
        return psi, D, E_fe

    def drain_current(self, psi):
        p = self.p
        return p["mu"] * p["WL"] * self.Qinv(psi) * p["Vds"]

    # ---- ferroelectric kinetics ---------------------------------------------
    def apply(self, Vg, dt, max_sub=80):
        """Advance the domain ensemble by dt at fixed Vg. The depolarisation field couples back
        through P, so we sub-step until each sub-step changes P by at most ~1% of Ps."""
        p = self.p
        left = dt
        n = 0
        while True:
            psi, D, E = self.fields(Vg)
            Ea_abs = abs(E)
            if Ea_abs <= 1e5 or left <= 0:
                break
            ratio = np.minimum((self.Ea / Ea_abs) ** p["nexp"], 600.0)
            tau = p["tau0"] * np.exp(ratio)
            s_dir = math.copysign(1.0, E)
            dPdt = float(np.mean((s_dir - self.pdom) / tau))
            h = left if abs(dPdt) < 1e-30 else min(left, 0.01 / abs(dPdt))
            if n >= max_sub - 1:
                h = left
            self.pdom += (s_dir - self.pdom) * (1.0 - np.exp(-h / tau))
            left -= h
            n += 1
            if left <= 0:
                break
        psi, D, E = self.fields(Vg)
        return psi, D, E

    def cell_map(self):
        g2 = self.p["grid"] ** 2
        sums = np.bincount(self.cell, weights=self.pdom, minlength=g2)
        cnt = np.bincount(self.cell, minlength=g2)
        return sums / np.maximum(cnt, 1)

    def vth_const_current(self, Icrit=1e-7):
        """Vth at Id = Icrit*W/L with domains frozen (read-out)."""
        p = self.p
        P = self.Pavg()
        target = Icrit * p["WL"]
        vg = np.linspace(-3.0, 4.0, 160)
        idr = np.array([self.drain_current(self.solve_psi(x, P)) for x in vg])
        return _interp_cross(vg, idr, target), vg, idr


def sim_fefet(n_pts=500, rate=1.0e4, vmax=4.0):
    # --- (a) quasi-static Id-Vg + P-Vg hysteresis: 0 -> +vmax -> -vmax -> +vmax -> 0
    dev = HZOFeFET()
    p = dev.p
    seg = lambda a, b, n: np.linspace(a, b, n, endpoint=False)
    v = np.concatenate([seg(0, vmax, 300), seg(vmax, -vmax, 600), seg(-vmax, vmax, 600), seg(vmax, 0, 300), [0.0]])
    dt = abs(v[1] - v[0]) / rate
    rec = {k: [] for k in ("t", "vg", "psi", "E_FE_MVcm", "P_uCcm2", "Id", "Qinv_Cm2")}
    cells = []
    t = 0.0
    for Vg in v:
        psi, D, E = dev.apply(float(Vg), dt)
        t += dt
        rec["t"].append(t); rec["vg"].append(Vg); rec["psi"].append(psi)
        rec["E_FE_MVcm"].append(E * 1e-8); rec["P_uCcm2"].append(dev.Pavg() * 100.0)
        rec["Id"].append(dev.drain_current(psi)); rec["Qinv_Cm2"].append(dev.Qinv(psi))
        cells.append(dev.cell_map())
    iv = {k: np.asarray(x) for k, x in rec.items()}
    cells = np.asarray(cells)

    # --- (b) memory window: erase / program, let depolarisation relax, read Vth at constant current
    def _relax(d_):
        for tr in (1e-6, 1e-3, 1e-1):
            d_.apply(0.0, tr)

    d2 = HZOFeFET()
    d2.apply(-vmax, 1e-5); _relax(d2)
    vth_hvt, vg_hvt, id_hvt = d2.vth_const_current()
    p_hvt = d2.Pavg() * 100.0
    d2.apply(+vmax, 1e-5); _relax(d2)
    vth_lvt, vg_lvt, id_lvt = d2.vth_const_current()
    p_lvt = d2.Pavg() * 100.0
    window = vth_hvt - vth_lvt

    # --- (c) potentiation / depression: incremental-step 20 ns pulses, 1 ms depolarisation relax
    d3 = HZOFeFET()
    d3.apply(-vmax, 1e-5)
    d3.apply(0.0, 1e-3)
    pulse = {"pulse": [], "amp_V": [], "Vth_V": [], "P_uCcm2": []}

    def _pulse(V):
        d3.apply(V, 2e-8)
        d3.apply(0.0, 1e-3)
        vt, _, _ = d3.vth_const_current()
        pulse["pulse"].append(len(pulse["pulse"]) + 1)
        pulse["amp_V"].append(V); pulse["Vth_V"].append(vt); pulse["P_uCcm2"].append(d3.Pavg() * 100.0)

    for k in range(20):
        _pulse(+(1.3 + 0.06 * k))
    for k in range(20):
        _pulse(-(1.3 + 0.06 * k))

    # --- (d) animation cycle: erase -> read -> program (200 ns) -> read -> erase
    d4 = HZOFeFET()
    frames = {"label": [], "vg": [], "E_FE_MVcm": [], "P_uCcm2": [], "psi": [], "Id": [], "cells": []}

    def _frame(lbl, Vg, dtf):
        psi, D, E = d4.apply(Vg, dtf)
        frames["label"].append(lbl); frames["vg"].append(Vg); frames["E_FE_MVcm"].append(E * 1e-8)
        frames["P_uCcm2"].append(d4.Pavg() * 100.0); frames["psi"].append(psi)
        frames["Id"].append(d4.drain_current(psi)); frames["cells"].append(d4.cell_map())

    for _ in range(10):
        _frame("erase", -vmax, 2e-8)
    for _ in range(6):
        _frame("read", 1.0, 1e-9)
    for _ in range(14):
        _frame("program", +3.0, 1.4e-8)
    for _ in range(6):
        _frame("read", 1.0, 1e-9)
    for _ in range(10):
        _frame("erase", -3.0, 1.4e-8)
    for _ in range(6):
        _frame("read", 1.0, 1e-9)

    idx = _thin(len(v), n_pts)
    return {
        "params": {k_: (float(v_) if not isinstance(v_, int) else v_) for k_, v_ in p.items()},
        "iv": {k_: _sig(x[idx]) for k_, x in iv.items()},
        "domain_cells_iv": _sig(cells[idx], 3),
        "transfer_after_program": {"vg": _sig(vg_lvt), "Id": _sig(id_lvt)},
        "transfer_after_erase": {"vg": _sig(vg_hvt), "Id": _sig(id_hvt)},
        "pulse_train": {k_: _sig(x) for k_, x in pulse.items()},
        "cycle": {"label": frames["label"], "vg": _sig(frames["vg"]), "E_FE_MVcm": _sig(frames["E_FE_MVcm"]),
                  "P_uCcm2": _sig(frames["P_uCcm2"]), "psi": _sig(frames["psi"]), "Id": _sig(frames["Id"]),
                  "cells": _sig(np.asarray(frames["cells"]), 3)},
        "metrics": {"Vth_HVT_V": vth_hvt, "Vth_LVT_V": vth_lvt, "memory_window_V": window,
                    "Pr_relaxed_uCcm2": 0.5 * (p_lvt - p_hvt), "Pmax_loop_uCcm2": float(iv["P_uCcm2"].max()),
                    "Ec_median_MVcm": p["Ec_med"] * 1e-8},
    }


# =============================================================================
# 4. AOS TFT (IGZO-like, bottom gate) - 1D Poisson + Fermi-Dirac + Dit + mu(n)
#    d2psi/dy2 = (q/eps)(n - n0),  n = Nc F_1/2(eta0 + q psi / kT)
#    y = 0 at gate dielectric, y = t_ch at the free surface (Neumann).
#    Gate: sigma_G = Cox (Vg - Vfb - psi0), acceptor-like interface traps Q_it = -q Dit psi0
# =============================================================================

def _build_fd_table():
    eta = np.linspace(-40.0, 60.0, 801)
    logF = np.empty_like(eta)
    for k, e in enumerate(eta):
        umax = math.sqrt(max(e, 0.0) + 45.0)
        u = np.linspace(0.0, umax, 3000)
        arg = np.clip(u * u - e, -700, 700)
        integrand = 2.0 * u * u / (1.0 + np.exp(arg))
        logF[k] = math.log((2.0 / math.sqrt(math.pi)) * _trapz(integrand, u))
    slope = np.gradient(logF, eta)
    return eta, logF, slope


_FD = None


def fd_density(eta):
    """Normalised Fermi-Dirac F_1/2(eta) and d(ln F)/d(eta), vectorised."""
    global _FD
    if _FD is None:
        _FD = _build_fd_table()
    et, lf, sl = _FD
    eta = np.asarray(eta, float)
    logF = np.where(eta < et[0], eta, np.where(eta > et[-1], math.log(4 / (3 * math.sqrt(math.pi))) + 1.5 * np.log(np.maximum(eta, 1e-9)),
                                                np.interp(eta, et, lf)))
    dlog = np.where(eta < et[0], 1.0, np.where(eta > et[-1], 1.5 / np.maximum(eta, 1e-9), np.interp(eta, et, sl)))
    return np.exp(logF), dlog


class AOSTFT:
    DEFAULTS = dict(
        t_ch=10e-9, eps_ch=10.0, t_ox=20e-9, eps_ox=20.0, Nc=5e24, n0=1e21, T=300.0,
        Vfb=0.1, Dit=2e16, mu0=1.2e-3, n_ref=1e24, gamma=0.30, mu_min=1e-5, WL=10.0, Vds=0.1,
        N=61, I_floor=1e-12, dVth_A=0.12, tau_s=2e3, beta_s=0.45, tau_r=2e4,
    )

    def __init__(self, **kw):
        self.p = dict(self.DEFAULTS)
        self.p.update(kw)
        p = self.p
        self.beta = Q / (KB * p["T"])
        self.eta0 = math.log(p["n0"] / p["Nc"])
        self.Cox = EPS0 * p["eps_ox"] / p["t_ox"]
        self.y = np.linspace(0.0, p["t_ch"], p["N"])
        self.dy = self.y[1] - self.y[0]
        self.psi_guess = np.zeros(p["N"])

    def solve(self, Vg, dVfb=0.0):
        p, N, dy = self.p, self.p["N"], self.dy
        eps = EPS0 * p["eps_ch"]
        Vfb = p["Vfb"] + dVfb
        psi = self.psi_guess.copy()
        for _ in range(200):
            F, dlog = fd_density(self.eta0 + self.beta * psi)
            n = p["Nc"] * F
            dn = self.beta * p["Nc"] * F * dlog
            sigG = self.Cox * (Vg - Vfb - psi[0]) - Q * p["Dit"] * psi[0]
            res = np.empty(N)
            J = np.zeros((N, N))
            res[1:-1] = (psi[:-2] - 2 * psi[1:-1] + psi[2:]) / dy**2 - Q * (n[1:-1] - p["n0"]) / eps
            for i in range(1, N - 1):
                J[i, i - 1] = 1 / dy**2
                J[i, i] = -2 / dy**2 - Q * dn[i] / eps
                J[i, i + 1] = 1 / dy**2
            # gate-side Robin node (ghost-node second-order)
            dsig = -self.Cox - Q * p["Dit"]
            res[0] = (2 * psi[1] - 2 * psi[0] + 2 * dy * sigG / eps) / dy**2 - Q * (n[0] - p["n0"]) / eps
            J[0, 0] = (-2 + 2 * dy * dsig / eps) / dy**2 - Q * dn[0] / eps
            J[0, 1] = 2 / dy**2
            # free-surface Neumann node
            res[-1] = 2 * (psi[-2] - psi[-1]) / dy**2 - Q * (n[-1] - p["n0"]) / eps
            J[-1, -1] = -2 / dy**2 - Q * dn[-1] / eps
            J[-1, -2] = 2 / dy**2
            step = np.linalg.solve(J, -res)
            step = np.clip(step, -0.25, 0.25)
            psi = psi + step
            if np.max(np.abs(step)) < 1e-9:
                break
        self.psi_guess = psi
        F, _ = fd_density(self.eta0 + self.beta * psi)
        return psi, p["Nc"] * F

    def mobility(self, n):
        p = self.p
        return np.maximum(p["mu0"] * (n / p["n_ref"]) ** p["gamma"], p["mu_min"])

    def drain_current(self, n):
        p = self.p
        G = Q * p["WL"] * _trapz(self.mobility(n) * n, self.y)
        return G * p["Vds"] + p["I_floor"]      # + gate/bulk leakage floor

    def transfer(self, vg_arr, dVfb=0.0):
        self.psi_guess = np.zeros(self.p["N"])
        ids, ns = [], []
        for Vg in vg_arr:
            _, n = self.solve(float(Vg), dVfb)
            ids.append(self.drain_current(n))
            ns.append(_trapz(n, self.y))
        return np.asarray(ids), np.asarray(ns)

    def vth(self, vg, idr, Icrit=1e-8):
        return _interp_cross(vg, idr, Icrit * self.p["WL"])


def sim_aos(n_pts=160):
    dev = AOSTFT()
    p = dev.p
    vg = np.linspace(-6.0, 8.0, n_pts)
    idr, nsheet = dev.transfer(vg)
    vth0 = dev.vth(vg, idr)
    dec = np.log10(np.maximum(idr, 1e-300))
    sl = np.gradient(dec, vg)
    ss = 1.0 / np.max(sl[(dec > math.log10(p["WL"] * 1e-13)) & (dec < math.log10(p["WL"] * 1e-9))]) if np.any((dec > math.log10(p["WL"] * 1e-13)) & (dec < math.log10(p["WL"] * 1e-9))) else float("nan")
    ss = 1.0 / np.max(sl[(dec > math.log10(p["WL"] * 1e-12))]) if math.isnan(ss) else ss

    # carrier profiles n(y) for the 3D electron cloud
    prof = {"y_nm": _sig(dev.y * 1e9), "Vg": [], "n_cm3": [], "sheet_cm2": []}
    dev.psi_guess = np.zeros(p["N"])
    for Vg in (-4.0, -1.0, 0.5, 2.0, 4.0, 6.0, 8.0):
        _, n = dev.solve(Vg)
        prof["Vg"].append(Vg)
        prof["n_cm3"].append(_sig(n * 1e-6, 4))
        prof["sheet_cm2"].append(float(_trapz(n, dev.y) * 1e-4))

    # positive-bias-stress drift (stretched exponential) + recovery
    Vstress = 10.0
    dV_inf = p["dVth_A"] * (Vstress - vth0)
    t_s = np.logspace(0, 4.7, 24)
    dV_t = dV_inf * (1.0 - np.exp(-(t_s / p["tau_s"]) ** p["beta_s"]))
    t_rec = np.logspace(0, 4.7, 16)
    dV_rec = dV_t[-1] * np.exp(-(t_rec / p["tau_r"]) ** p["beta_s"])
    stress = {"t_s": _sig(t_s), "dVth_V": _sig(dV_t), "t_rec_s": _sig(t_rec), "dVth_rec_V": _sig(dV_rec),
              "Vstress_V": Vstress, "curves": []}
    vg_c = np.linspace(-6.0, 8.0, 80)
    for tk in (0.0, 1e2, 1e3, 5e4):
        dV = dV_inf * (1.0 - math.exp(-(tk / p["tau_s"]) ** p["beta_s"])) if tk > 0 else 0.0
        ic, _ = dev.transfer(vg_c, dVfb=dV)
        stress["curves"].append({"t_s": tk, "dVth_V": dV, "vg": _sig(vg_c), "Id": _sig(ic)})

    return {
        "params": {k_: (float(v_) if not isinstance(v_, int) else v_) for k_, v_ in p.items()},
        "transfer": {"vg": _sig(vg), "Id": _sig(idr), "sheet_cm2": _sig(nsheet * 1e-4)},
        "profiles": prof,
        "bias_stress": stress,
        "metrics": {"Vth_V": vth0, "SS_mV_dec": ss * 1e3, "Ion_Ioff": float(idr[-1] / max(idr.min(), 1e-300)),
                    "mu_FE_peak_cm2Vs": float(dev.mobility(np.array([nsheet.max() / p["t_ch"]]))[0] * 1e4)},
    }


# =============================================================================
# 5. Report plot (optional) & CLI
# =============================================================================

def make_plot(R, path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, ax = plt.subplots(2, 4, figsize=(19, 8.5))
    r = R["hfox_rram"]; iv = r["iv"]
    ax[0, 0].semilogy(iv["v"], np.abs(iv["i"]), "C3"); ax[0, 0].set_title("HfOx RRAM  I-V (compliance + series R)")
    ax[0, 0].set_xlabel("V (V)"); ax[0, 0].set_ylabel("|I| (A)")
    ax[1, 0].plot(iv["t"], iv["gap_nm"], "C0"); ax2 = ax[1, 0].twinx(); ax2.plot(iv["t"], iv["T_K"], "C1")
    ax[1, 0].set_title("gap g(t) [blue]  filament T [orange]"); ax[1, 0].set_xlabel("t (s)")

    d = R["siox_diffusive"]; iv = d["iv"]
    ax[0, 1].semilogy(iv["v"], np.maximum(np.abs(iv["i"]), 1e-13), "C2"); ax[0, 1].set_title("SiOx/Ag diffusive: threshold & hold")
    ax[0, 1].set_xlabel("V (V)")
    ax[1, 1].semilogx(d["relaxation"]["t_s"], d["relaxation"]["I_A"], "C2o-", ms=3, label="relaxation")
    ax3 = ax[1, 1].twinx(); ax3.semilogx(d["ppf"]["interval_s"], d["ppf"]["ratio"], "C4s-", ms=3)
    ax[1, 1].set_title("relaxation I(t) [green]  PPF ratio [purple]"); ax[1, 1].set_yscale("log")

    f = R["fefet_hzo"]; iv = f["iv"]
    ax[0, 2].semilogy(iv["vg"], np.maximum(iv["Id"], 1e-14), "C0"); ax[0, 2].set_title("HZO FeFET Id-Vg hysteresis")
    ax[0, 2].set_xlabel("Vg (V)")
    ax[1, 2].plot(iv["vg"], iv["P_uCcm2"], "C3"); ax[1, 2].set_title("P-Vg loop (domain ensemble, uC/cm2)")
    ax[1, 2].set_xlabel("Vg (V)")

    a = R["aos_tft"]
    ax[0, 3].semilogy(a["transfer"]["vg"], a["transfer"]["Id"], "C1"); ax[0, 3].set_title("AOS TFT transfer (1D Poisson + FD)")
    ax[0, 3].set_xlabel("Vg (V)")
    for c in a["bias_stress"]["curves"]:
        ax[1, 3].semilogy(c["vg"], c["Id"], label=f"t={c['t_s']:.0e}s")
    ax[1, 3].legend(fontsize=7); ax[1, 3].set_title("positive bias stress drift"); ax[1, 3].set_xlabel("Vg (V)")
    for a_ in ax.ravel():
        a_.grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(path, dpi=110)
    plt.close(fig)


def main():
    ap = argparse.ArgumentParser(description="MATIS Act II device physics -> animation JSON")
    ap.add_argument("--out", default="./act2_data", help="output directory")
    ap.add_argument("--plot", action="store_true", help="also write act2_physics_report.png (needs matplotlib)")
    args = ap.parse_args()
    os.makedirs(args.out, exist_ok=True)

    R = {"meta": {"generator": "MATIS Lab Act II device physics engine", "units": {
        "voltage": "V", "current": "A", "gap": "nm", "time": "s", "field": "MV/cm", "polarisation": "uC/cm2",
        "density": "cm^-3 / cm^-2", "temperature": "K"}}}
    jobs = [("hfox_rram", sim_rram), ("siox_diffusive", sim_diffusive), ("fefet_hzo", sim_fefet), ("aos_tft", sim_aos)]
    for key, fn in jobs:
        t0 = time.time()
        R[key] = fn()
        print(f"  OK  {key:16s} {time.time() - t0:5.1f} s   metrics: " +
              ", ".join(f"{k}={v:.4g}" for k, v in R[key]["metrics"].items()))

    path = os.path.join(args.out, "act2_physics.json")
    with open(path, "w") as f:
        json.dump(_clean(R), f, separators=(",", ":"), allow_nan=False)
    print(f"\nWrote {path}  ({os.path.getsize(path) / 1024:.0f} KB)")
    if args.plot:
        pp = os.path.join(args.out, "act2_physics_report.png")
        make_plot(R, pp)
        print(f"Wrote {pp}")


if __name__ == "__main__":
    main()
