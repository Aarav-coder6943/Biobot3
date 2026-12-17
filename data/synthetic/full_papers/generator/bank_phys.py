"""Physics 9702 doubt-topic bank: 50 MCQ + 50 written, tied to the gap lines in the brief."""
import math

from dsl import *

g = 9.81
SECTIONS = [
    ("1.1–1.3", "Physical quantities, units, errors and uncertainties"),
    ("3.1", "Dynamics: Newton's laws, connected bodies, lifts"),
    ("3.3", "Momentum"),
    ("4.1–4.2", "Turning effects of forces; equilibrium"),
    ("4.3", "Density and pressure; upthrust"),
    ("5.1–5.2", "Work, energy, power"),
    ("6.1–6.2", "Deformation of solids"),
    ("7.1–7.3", "Waves"),
    ("8.1–8.4", "Superposition"),
    ("9.1–9.3", "Current electricity"),
    ("10.1–10.3", "D.C. circuits"),
    ("11.1–11.2", "Particle and nuclear physics"),
]
DATA = [["Quantity", "Value"], ["acceleration of free fall, g", "9.81 m s⁻²"],
        ["speed of light in free space, c", "3.00 × 10⁸ m s⁻¹"], ["elementary charge, e", "1.60 × 10⁻¹⁹ C"],
        ["speed of sound in air (use this value)", "340 m s⁻¹"]]
S1, S31, S33, S41, S43, S5, S6, S7, S8, S9, S10, S11 = [s[0] for s in SECTIONS]

# ------------------------------------------------------------------ MCQ (50)
MCQ = []
add = MCQ.append
# 1.1-1.3
add(MC(S1, "joule written as kg m³ s⁻²", "Which expression gives the SI base units of the joule?",
       ["kg m s⁻²", "kg m² s⁻¹", "*kg m² s⁻²", "kg m³ s⁻²"]))
add(MC(S1, "deriving base units", "Which expression gives the SI base units of pressure?",
       ["kg m⁻² s⁻²", "*kg m⁻¹ s⁻²", "kg m s⁻²", "kg m⁻¹ s⁻¹"]))
add(MC(S1, "homogeneity of equations",
       "The symbols v and u are speeds, a is acceleration, s is distance and t is time. Which equation is homogeneous?",
       ["v² = u² + 2at", "s = ut + at", "*v² = u² + 2as", "v = u + as"]))
pv, pi_ = 0.1 / 6.0 * 100, 0.01 / 0.50 * 100
add(NUM(S1, "quantities left out of the percentage sum",
        "A resistor has a potential difference of (6.0 ± 0.1) V across it and a current of (0.50 ± 0.01) A through it. "
        "What is the percentage uncertainty in the resistance calculated from these values?",
        pv + pi_, [pi_ - pv, pv, pi_], lambda v: f"{sf(v, 2)}%"))
add(MC(S1, "powers multiply the percentage uncertainty",
       "The side of a cube is measured as (2.0 ± 0.1) cm. What is the percentage uncertainty in the volume of the cube?",
       ["5%", "10%", "*15%", "30%"]))
assert 3 * 0.1 / 2.0 * 100 == 15.000000000000002 or abs(3 * 0.1 / 2.0 * 100 - 15) < 1e-9
# 3.1
m1, m2 = 0.40, 0.10
a_sys = m2 * g / (m1 + m2)
T_sys = m1 * a_sys
add(NUM(S31, "tension taken as the weight of the hanging mass",
        "Fig. {FIG} shows a trolley of mass 0.40 kg on a smooth horizontal table, joined by a light string over a smooth "
        "pulley to a hanging mass of 0.10 kg. The system is released. What is the tension in the string?",
        T_sys, [m2 * a_sys, m2 * g, m1 * g], lambda v: f"{sf(v, 2)} N", fig=F2("trolley_pulley", m_trolley=m1, m_hang=m2)))
add(NUM(S31, "acceleration of the whole system",
        "Fig. {FIG} shows a trolley of mass 0.40 kg on a smooth table joined to a hanging mass of 0.10 kg. What is the "
        "acceleration of the trolley after release?",
        a_sys, [m2 * g / m1 / 2.5, m2 * g / m1, g], lambda v: f"{sf(v, 2)} m s⁻²", fig=F2("trolley_pulley", m_trolley=m1, m_hang=m2)))
M_p, a_l = 60.0, 1.5
add(NUM(S31, "lift: deceleration while moving up is acceleration down",
        "A person of mass 60 kg stands on the floor of a lift that is moving upwards and slowing down at 1.5 m s⁻². "
        "What is the force of the floor on the person?",
        M_p * (g - a_l), [M_p * a_l, M_p * g, M_p * (g + a_l)], lambda v: f"{sf(v, 3)} N"))
add(NUM(S31, "resultant force ma taken as the force asked for",
        "A block of mass 2.0 kg is pulled along a rough horizontal surface by a force of 12 N. The friction force is 4.0 N. "
        "What is the acceleration of the block?",
        (12 - 4) / 2.0, [4.0 / 2.0, 12 / 2.0, (12 + 4) / 2.0], lambda v: f"{sf(v, 2)} m s⁻²"))
mA, mB = 0.30, 0.20
aA = (mA - mB) * g / (mA + mB)
add(NUM(S31, "time from s = ½at² when the acceleration is not g",
        "Two masses of 0.30 kg and 0.20 kg are joined by a light string over a smooth pulley and released from rest. How "
        "long does the 0.30 kg mass take to fall 0.50 m?",
        math.sqrt(2 * 0.5 / aA), [math.sqrt(2 * 0.5 / g), math.sqrt(2 * 0.5 / ((mA - mB) * g / mA)), 1.0],
        lambda v: f"{sf(v, 2)} s"))
# 3.3
mb, u_in, u_out = 0.20, 6.0, 4.0
add(NUM(S33, "change in momentum across a reversal taken as a difference",
        "A ball of mass 0.20 kg hits a wall at 6.0 m s⁻¹ and rebounds along the same line at 4.0 m s⁻¹. What is the "
        "magnitude of the change in momentum of the ball?",
        mb * (u_in + u_out), [mb * (u_in - u_out), mb * u_out, mb * u_in], lambda v: f"{sf(v, 2)} kg m s⁻¹"))
dp = mb * (u_in + u_out)
add(NUM(S33, "delta t inverted in F = Δp / Δt",
        "A ball is in contact with a wall for 0.050 s while its momentum changes by "
        "2.0 kg m s⁻¹. What is the average force on the ball?",
        dp / 0.050, [dp * 0.050, 0.40 / 0.050, dp / 0.0050], lambda v: f"{sf(v, 2)} N"))
pA, pB = 0.50 * 0.80, 0.30 * -0.60
vc = (pA + pB) / 0.80
add(NUM(S33, "direction signs in a collision",
        "Trolley A (0.50 kg) moves at +0.80 m s⁻¹ towards trolley B (0.30 kg) moving at −0.60 m s⁻¹. They stick together. "
        "What is their common velocity?",
        vc, [-vc, pA + pB, (pA - pB) / 0.80], lambda v: ("+" if v > 0 else "−") + f"{sf(abs(v), 2)} m s⁻¹"))
add(NUM(S33, "elastic collision: relative speeds, not 'equal share'",
        "A 2.0 kg mass moving at 3.0 m s⁻¹ collides head-on and elastically with a stationary 1.0 kg mass. What is the speed "
        "of the 1.0 kg mass immediately afterwards?",
        4.0, [1.0, 2.0, 3.0], lambda v: f"{sf(v, 2)} m s⁻¹"))
add(MC(S33, "elastic vs inelastic",
       "Two objects collide and the total kinetic energy after the collision is less than before. Which statement is correct?",
       ["momentum is not conserved", "*momentum is conserved and the collision is inelastic",
        "the speed of approach equals the speed of separation", "the collision is elastic"]))
# 4.1-4.2
add(NUM(S41, "moment of an angled force: perpendicular distance",
        "Fig. {FIG} shows a bar of length 0.60 m pivoted at one end. A force of 20 N acts at the other end at 30° to the bar. "
        "What is the moment of the force about the pivot?",
        20 * 0.60 * math.sin(math.radians(30)), [20 * 0.60 * math.cos(math.radians(30)), 20 * 0.60, 20 / 0.60],
        lambda v: f"{sf(v, 2)} N m", fig=F2("bar_with_angled_force", length_m=0.60, angle_deg=30)))
add(NUM(S41, "principle of moments",
        "A uniform beam is pivoted at its centre. A 30 N load is 0.80 m from the pivot on the right. At what distance on "
        "the left must a 20 N load be placed to balance the beam?",
        30 * 0.80 / 20, [20 * 0.80 / 30, 0.80, 30 * 0.80 / 20 * 4 / 3], lambda v: f"{sf(v, 2)} m"))
add(MC(S41, "definition of a couple", "Which statement describes a couple?",
       ["a pair of equal forces acting in the same direction", "two forces that act at the same point",
        "*a pair of equal and opposite forces whose lines of action do not coincide",
        "a pair of equal and opposite forces acting along the same line"]))
RR = (80 * 2.0 + 40 * 1.0) / 4.0
add(NUM(S41, "support forces from two equilibrium conditions",
        "A uniform plank of length 4.0 m and weight 80 N rests on supports at its two ends. A 40 N load is placed 1.0 m "
        "from the left end. What is the force from the right-hand support?",
        RR, [(40 + 80) / 2, 30.0, 70.0], lambda v: f"{sf(v, 2)} N"))
add(MC(S41, "centre of gravity of a hanging body",
       "A body hangs freely at rest from a pivot. Which statement about its centre of gravity is correct?",
       ["it is at the pivot", "*it is vertically below the pivot", "it is at the geometric centre of the body",
        "it is horizontally level with the pivot"]))
# 4.3
add(NUM(S43, "p = ρgh as an equation",
        "What is the increase in pressure from the surface of water to a depth of 3.0 m? "
        "(density of water 1000 kg m⁻³)",
        1000 * g * 3.0, [1000 * g * 3.0 / 100, 1000 * g * 3.0 / 10, 1000 * g * 3.0 * 10], lambda v: f"{sci(v, 2)} Pa"))
add(MC(S43, "upthrust does not increase with depth",
       "A solid block is fully submerged in water and is lowered to a greater depth. What happens to the upthrust on it?",
       ["it increases because the pressure increases", "*it stays the same because the volume of water displaced is unchanged",
        "it decreases because the block is further from the surface", "it becomes zero"]))
cube, h_top = 0.10, 0.20
up = 1000 * g * cube * cube ** 2
add(NUM(S43, "upthrust from the pressure difference top-to-bottom",
        "A cube of side 0.10 m is fully submerged in water. The pressure difference between its bottom and top faces is "
        "980 Pa. What is the upthrust on the cube?",
        980 * cube ** 2, [980 * cube, 980 * cube ** 3, 980.0], lambda v: f"{sf(v, 2)} N"))
# 5
add(NUM(S5, "extension measured from the natural length",
        "A spring of natural length 0.30 m and spring constant 40 N m⁻¹ is stretched to a length of 0.40 m. How much energy "
        "is stored in the spring?",
        0.5 * 40 * 0.10 ** 2, [0.5 * 40 * 0.10 ** 2 * 2, 0.5 * 40 * 0.30 ** 2, 0.5 * 40 * 0.40 ** 2], lambda v: f"{sf(v, 2)} J"))
add(MC(S5, "'forces balanced' does not mean 'speed zero'",
       "A skydiver has reached terminal velocity. Which statement is correct?",
       ["the speed of the skydiver is zero", "*the resultant force is zero and the speed is constant",
        "the kinetic energy of the skydiver is decreasing", "the upward force is less than the weight"]))
add(NUM(S5, "KE ∝ v² so the square-root rule",
        "A car has kinetic energy 400 kJ at 20 m s⁻¹. What is its kinetic energy at 30 m s⁻¹?",
        400 * 1.5 ** 2, [400 * 1.5, 800, 1600], lambda v: f"{sf(v, 3)} kJ"))
Pu = 50 * 0.40
add(NUM(S5, "efficiency = useful output / total input",
        "A motor of efficiency 80% raises a load of weight 50 N at a constant speed of 0.40 m s⁻¹. What is the input power "
        "to the motor?",
        Pu / 0.80, [Pu * 0.80, Pu, 2 * Pu], lambda v: f"{sf(v, 2)} W"))
# 6
d_w = 0.40e-3
A_w = math.pi * (d_w / 2) ** 2
add(NUM(S6, "stress from the wrong area (diameter used as radius)",
        "A force of 20 N stretches a wire of diameter 0.40 mm. What is the stress in the wire?",
        20 / A_w, [20 / (math.pi * d_w ** 2), 20 / d_w ** 2, 20 / (math.pi * d_w ** 2 / 2)],
        lambda v: f"{sci(v, 2)} Pa"))
add(NUM(S6, "strain inverted",
        "A wire of original length 2.0 m extends by 1.0 mm. What is the strain?",
        1.0e-3 / 2.0, [1.0e-3 / 2.0 / 10, 1.0e-3 / 2.0 * 10, 2.0 / 1.0e-3], lambda v: sci(v, 2)))
add(NUM(S6, "elastic energy as the area under the F–x graph",
        "A spring obeys Hooke's law. A force of 12 N produces an extension of 6.0 cm. How much energy is stored?",
        0.5 * 12 * 0.060, [0.5 * 12 * 0.060 / 2, 12 * 0.060, 0.5 * 12 * 6.0], lambda v: f"{sf(v, 2)} J"))
# 7
add(NUM(S7, "intensity ∝ 1 / r²",
        "The intensity of a point source is 8.0 W m⁻² at 2.0 m. What is the intensity at 4.0 m?",
        2.0, [1.0, 4.0, 16.0], lambda v: f"{sf(v, 2)} W m⁻²"))
add(NUM(S7, "reading a CRO trace: time-base",
        "A CRO time-base is set to 2.0 ms per division. One complete cycle of a trace occupies 5.0 divisions. What is the "
        "frequency?", 100.0, [10.0, 250.0, 500.0], lambda v: f"{sf(v, 3)} Hz"))
fs, vs_, vsnd = 500.0, 20.0, 340.0
add(NUM(S7, "Doppler: sign for approaching",
        "A source emitting 500 Hz moves towards a stationary observer at 20 m s⁻¹. The speed of sound is 340 m s⁻¹. What "
        "frequency does the observer detect?",
        fs * vsnd / (vsnd - vs_), [fs * vsnd / (vsnd + vs_), fs, fs + vs_], lambda v: f"{sf(v, 3)} Hz"))
add(MC(S7, "frequency set by the source, speed by the medium",
       "Light passes from air into glass. Which quantity does not change?",
       ["speed", "wavelength", "*frequency", "speed and wavelength"]))
# 8
add(MC(S8, "coherence = constant phase difference",
       "What is the necessary condition for two sources to be coherent?",
       ["they emit light of one frequency only", "they have equal amplitudes", "*they have a constant phase difference",
        "they are in phase"]))
a_, D_, x_ = 0.50e-3, 2.0, 2.4e-3
add(NUM(S8, "λ = ax / D with mm and m",
        "In a double-slit experiment the slit separation is 0.50 mm, the screen is 2.0 m from the slits and the fringe "
        "spacing is 2.4 mm. What is the wavelength of the light?",
        a_ * x_ / D_, [a_ * x_ / D_ / 1000, a_ * x_ / D_ * 1000, a_ * x_ / D_ * 1e6], lambda v: f"{sci(v, 2)} m"))
add(NUM(S8, "dark fringes at (n + ½)x",
        "The fringe spacing in a double-slit experiment is 3.0 mm. What is the distance from the central bright fringe to the "
        "fourth dark fringe?", 3.5 * 3.0, [3.0 * 3.0, 4.0 * 3.0, 4.5 * 3.0], lambda v: f"{sf(v, 3)} mm"))
add(NUM(S8, "closed pipe: λ = 4L",
        "A pipe closed at one end has length 0.30 m. The speed of sound is 340 m s⁻¹. What is the lowest resonant frequency?",
        340 / (4 * 0.30), [340 / (8 * 0.30), 340 / (2 * 0.30), 340 / (0.30)], lambda v: f"{sf(v, 3)} Hz"))
add(NUM(S8, "maximum order from sin θ = 1",
        "A diffraction grating has 600 lines per mm. Light of wavelength 5.0 × 10⁻⁷ m passes through it. What is the highest "
        "order of maximum that can be observed?",
        3.0, [2.0, 4.0, 6.0], lambda v: f"{int(v)}"))
# 9
dd, LL, rho = 0.50e-3, 2.0, 5.0e-7
add(NUM(S9, "area from a diameter (πd²/4)",
        "A wire of diameter 0.50 mm and length 2.0 m is made of material of resistivity 5.0 × 10⁻⁷ Ω m. What is its resistance?",
        rho * LL / (math.pi * dd ** 2 / 4), [rho * LL / (math.pi * dd ** 2), rho * LL / dd ** 2, rho * LL / (math.pi * (dd / 4) ** 2)],
        lambda v: f"{sf(v, 2)} Ω"))
add(MC(S9, "I = Anvq: which quantity changes when the wire narrows",
       "A wire carries a constant current. The wire narrows to half its original diameter. What happens to the drift "
       "velocity of the electrons in the narrow part?",
       ["it halves", "it is unchanged", "it doubles", "*it increases by a factor of four"]))
add(MC(S9, "diode I–V in the examiner's words", "Which statement describes a semiconductor diode?",
       ["it has a very low resistance in both directions", "*it has a very high resistance in reverse bias and a low resistance "
        "once forward bias exceeds the threshold", "its resistance is constant at all potential differences",
        "its resistance increases as the forward current increases"]))
add(NUM(S9, "power ratio with p.d. held constant",
        "A 2.0 Ω resistor and a 6.0 Ω resistor are connected in parallel across a cell. What is the ratio "
        "power in the 2.0 Ω resistor : power in the 6.0 Ω resistor?",
        3.0, [1 / 3, 1.0, 9.0], lambda v: f"{sf(v, 2)}"))
# 10
add(MC(S10, "false chain: more branches, more current, everything gets more",
       "A cell of negligible internal resistance supplies two identical lamps in parallel. A third identical lamp is added "
       "in parallel. What happens to the current in each of the first two lamps?",
       ["it increases", "*it stays the same", "it decreases", "it falls to zero"]))
add(NUM(S10, "internal resistance: current first",
        "A cell of e.m.f. 1.5 V gives a terminal potential difference of 1.2 V when the current is 0.50 A. What is the "
        "internal resistance?", (1.5 - 1.2) / 0.50, [1.5 / 0.50, 1.2 / 0.50, (1.5 - 1.2) / 2.0], lambda v: f"{sf(v, 2)} Ω"))
add(MC(S10, "Kirchhoff's second law",
       "Which statement is Kirchhoff's second law?",
       ["the total current entering a junction equals the total current leaving it",
        "*round a closed loop the sum of the e.m.f.s equals the sum of the potential differences",
        "the potential difference across a resistor is proportional to its current",
        "the total resistance of a parallel circuit is less than the smallest resistance"]))
add(NUM(S10, "loaded potential divider",
        "Fig. {FIG} shows a 12 V cell of negligible internal resistance, a 4.0 kΩ resistor and an 8.0 kΩ resistor in "
        "series. A voltmeter of resistance 8.0 kΩ is connected across the 8.0 kΩ resistor. What is the voltmeter reading?",
        12 * 4.0 / (4.0 + 4.0), [12 * 8.0 / 12.0, 4.0, 12.0], lambda v: f"{sf(v, 2)} V",
        fig=F2("circuit", emf="12", r_series="4.0 kΩ", r_left="8.0 kΩ", r_right="8.0 kΩ", meter_right=True)))
# 11
add(MC(S11, "decay equation: numbers on every particle, antineutrino with β⁻",
       "Which equation correctly represents the β⁻ decay of carbon-14?",
       ["*¹⁴₆C → ¹⁴₇N + ⁰₋₁β + ν̄", "¹⁴₆C → ¹⁴₅B + ⁰₊₁β + ν", "¹⁴₆C → ¹⁴₇N + ⁰₋₁β + ν",
        "¹⁴₆C → ¹⁴₇N + ⁰₊₁β + ν̄"]))
add(MC(S11, "hadron / baryon / meson / lepton classification", "Which particle is a meson?",
       ["electron", "neutron", "proton", "*pion"]))
add(MC(S11, "Rutherford scattering conclusions",
       "In the α-particle scattering experiment a very small fraction of α-particles were deflected through angles greater "
       "than 90°. What does this show?",
       ["most of the atom is empty space", "*the nucleus is small, dense and positively charged",
        "electrons are negatively charged", "α-particles are positively charged"]))
assert len(MCQ) == 50, len(MCQ)

# ------------------------------------------------------------ written (50)
W = []
add = W.append
# 1.1-1.3 (5)
add(WQ(S1, "joule written as kg m³ s⁻²; deriving base units", "Energy and pressure can both be expressed in SI base units.", [
    PL("Show that the SI base units of the joule are kg m² s⁻².",
       ["energy = force × distance and force = mass × acceleration, so N = kg m s⁻²", "J = N m = (kg m s⁻²) × m = kg m² s⁻²"], "CA"),
    PL("Determine the SI base units of pressure. Underline the base units in your answer.",
       ["p = F / A = (kg m s⁻²) / m²", "base units are kg m⁻¹ s⁻²"], "CA", cmd="Determine")]))
add(WQ(S1, "homogeneity of equations",
       "The speed v of a transverse wave on a stretched string depends on the tension T and the mass per unit length μ of the "
       "string. A student suggests v = √(T / μ).", [
    PL("Show that this equation is homogeneous.",
       ["base units of T are kg m s⁻²", "base units of μ are kg m⁻¹, so T / μ has units m² s⁻²", "√(m² s⁻²) = m s⁻¹, the units of v"],
       "BBB")]))
add(WQ(S1, "order-of-magnitude estimate left blank", "A car travels along a motorway.", [
    PL("Estimate the kinetic energy of the car. State the values you use.",
       ["mass of car about 1000 kg (allow 800–1500 kg)", "speed about 30 m s⁻¹ (allow 25–35 m s⁻¹)",
        "E = ½mv² ≈ 5 × 10⁵ J (allow 3 × 10⁵ to 1 × 10⁶ J)"], "BBA", unit="J", cmd="Estimate")]))
R_, dR, d_, dd_, L_, dL = 12.0, 0.3, 0.50e-3, 0.01e-3, 1.000, 0.002
pct = dR / R_ * 100 + 2 * dd_ / d_ * 100 + dL / L_ * 100
rho_ = R_ * math.pi * d_ ** 2 / (4 * L_)
add(WQ(S1, "percentage uncertainties: products, powers, every quantity",
       "The resistivity ρ of a wire is found using ρ = πRd² / 4L. The measured values are R = (12.0 ± 0.3) Ω, "
       "d = (0.50 ± 0.01) mm and L = (1.000 ± 0.002) m.", [
    PL("Calculate the percentage uncertainty in ρ.",
       ["%R = 2.5%, %d = 2.0% so 4.0% for d², %L = 0.2%", f"total = {sf(pct, 2)}% (allow {sf(pct, 2)}% to 7%)"], "CA", unit="%", cmd="Calculate"),
    PL("Calculate ρ and state its absolute uncertainty.",
       [f"ρ = π × 12.0 × (0.50 × 10⁻³)² / (4 × 1.000) = {sci(rho_, 3)} Ω m", f"absolute uncertainty = {sf(pct, 2)}% of ρ = {sci(rho_ * pct / 100, 1)} Ω m"],
       "CA", unit="Ω m")]))
Rr = math.hypot(6.0, 8.0)
add(WQ(S1, "scalars vs vectors; vector addition", "Two forces of 6.0 N and 8.0 N act at right angles on the same point.", [
    PL("Calculate the magnitude and direction of the resultant force. State the direction relative to the 8.0 N force.",
       ["R² = 6.0² + 8.0²", f"R = {sf(Rr, 3)} N", f"θ = tan⁻¹(6.0 / 8.0) = {sf(math.degrees(math.atan(6 / 8)), 2)}° to the 8.0 N force"], "CAA"),
    PL("State the difference between a scalar and a vector quantity.",
       ["a vector has magnitude and direction; a scalar has magnitude only"], "B")]))
# 3.1 (5)
mt, mh = 0.60, 0.20
a2 = mh * g / (mt + mh)
add(WQ(S31, "the trolley question: acceleration, tension, direction",
       "Fig. {FIG} shows a trolley of mass 0.60 kg on a smooth horizontal table, joined by a light string over a smooth pulley to a "
       "hanging mass of 0.20 kg. The system is released from rest.", [
    PL("Calculate the acceleration of the trolley.",
       ["hanging mass: mg − T = ma; trolley: T = Ma", "a = mg / (M + m) = 0.20 × 9.81 / 0.80", f"a = {sf(a2, 2)} m s⁻²"], "CCA", unit="m s⁻²"),
    PL("Calculate the tension in the string.", [f"T = Ma = 0.60 × {sf(a2, 3)}", f"T = {sf(mt * a2, 2)} N"], "CA", unit="N"),
    PL("State the direction of the acceleration of the hanging mass and explain why the tension is less than its weight.",
       ["downwards", "resultant force is downwards so weight > tension"], "BB", cmd="State")],
    fig=F2("trolley_pulley", m_trolley=mt, m_hang=mh)))
ml_, al_ = 70.0, 1.2
add(WQ(S31, "lift: direction of the acceleration decides T = m(g ∓ a)",
       "A lift carries a passenger of mass 70 kg. The lift is moving upwards and is slowing down with a deceleration of 1.2 m s⁻².", [
    PL("State the direction of the acceleration of the lift.", ["downwards"], "B"),
    PL("Calculate the force of the floor on the passenger.", ["mg − R = ma", f"R = 70 × (9.81 − 1.2) = {sf(ml_ * (g - al_), 2)} N"], "CA", unit="N", cmd="Calculate")]))
add(WQ(S31, "resultant force written as the force asked for",
       "A block of mass 3.0 kg is pulled along a rough horizontal surface by a force of 20 N. The friction force is 6.0 N.", [
    PL("State the resultant force on the block.", ["14 N"], "B", cmd="State"),
    PL("Calculate the acceleration of the block.", ["a = F / m = 14 / 3.0", f"a = {sf(14 / 3.0, 2)} m s⁻²"], "CA", unit="m s⁻²")]))
mA2, mB2 = 0.45, 0.35
aa = (mA2 - mB2) * g / (mA2 + mB2)
add(WQ(S31, "connected bodies released: s = ½at² with a ≠ g",
       "Two masses of 0.45 kg and 0.35 kg are joined by a light string over a smooth pulley and released from rest.", [
    PL("Calculate the acceleration of the masses.", ["(m₁ − m₂)g = (m₁ + m₂)a", f"a = 0.10 × 9.81 / 0.80 = {sf(aa, 2)} m s⁻²"], "CA", unit="m s⁻²"),
    PL("Calculate the time taken for the heavier mass to fall 0.60 m.", ["s = ½at² so t = √(2s / a)", f"t = √(1.2 / {sf(aa, 3)}) = {sf(math.sqrt(1.2 / aa), 2)} s"], "CA", unit="s")]))
add(WQ(S31, "Newton's third law pairs (forces on different bodies)",
       "A book rests on a horizontal table.", [
    PL("State the Newton's third law pair of the weight of the book.",
       ["the (gravitational) force of the book on the Earth", "equal in magnitude, opposite in direction and of the same type"], "BB")]))
# 3.3 (5)
dp_ = 0.15 * (8.0 + 6.0)
add(WQ(S33, "change in momentum across a reversal is 2mv-type; F = Δp / Δt",
       "A ball of mass 0.15 kg hits a wall at 8.0 m s⁻¹ and rebounds along the same line at 6.0 m s⁻¹. The contact time is 0.020 s.", [
    PL("Calculate the magnitude of the change in momentum of the ball.", ["Δp = 0.15 × (8.0 + 6.0)", f"Δp = {sf(dp_, 2)} kg m s⁻¹"], "CA", unit="kg m s⁻¹"),
    PL("Calculate the average force exerted by the wall on the ball.", ["F = Δp / Δt = 2.1 / 0.020", f"F = {sf(dp_ / 0.02, 2)} N"], "CA", unit="N")]))
vcc = (0.80 * 1.5 + 0.40 * -1.0) / 1.20
add(WQ(S33, "direction signs in collisions",
       "Trolley A (0.80 kg) moves at +1.5 m s⁻¹ towards trolley B (0.40 kg), which moves at −1.0 m s⁻¹. The trolleys stick together.", [
    PL("Calculate the common velocity after the collision. Give the direction.", ["total momentum before = 0.80 × 1.5 + 0.40 × (−1.0) = 0.80 kg m s⁻¹",
       "v = 0.80 / 1.20", f"v = +{sf(vcc, 2)} m s⁻¹ in the direction of A's original motion"], "CCA", unit="m s⁻¹")]))
add(WQ(S33, "elastic collision test", "A 2.0 kg mass moving at 3.0 m s⁻¹ collides head-on with a stationary 1.0 kg mass. Afterwards the speeds are 1.0 m s⁻¹ and 4.0 m s⁻¹ in the original direction.", [
    PL("State what is meant by an elastic collision.", ["total kinetic energy is conserved", "relative speed of approach = relative speed of separation"], "BB", cmd="State"),
    PL("Show that the collision is elastic.", ["momentum: 6.0 = 2.0 × 1.0 + 1.0 × 4.0 (conserved)", "KE before 9.0 J, KE after ½ × 2.0 × 1.0² + ½ × 1.0 × 4.0² = 9.0 J (equal)"], "BB")]))
vBx, vBy = 6.0 - 2 * 2.0 * math.cos(math.radians(60)), 2 * 2.0 * math.sin(math.radians(60))
add(WQ(S33, "conservation of momentum in two dimensions",
       "A particle A of mass 2.0 kg moving at 3.0 m s⁻¹ collides with a stationary particle B of mass 1.0 kg. After the collision A moves at 2.0 m s⁻¹ at 60° to its original direction.", [
    PL("State the principle of conservation of momentum.", ["total momentum of a system of bodies is constant", "provided no external resultant force acts"], "BB", cmd="State"),
    PL("Calculate the speed of B after the collision.", [f"horizontal: 6.0 = 2.0 × 2.0 cos 60° + 1.0 × vₓ so vₓ = {sf(vBx, 2)} m s⁻¹", f"vertical: v_y = 2.0 × 2.0 sin 60° = {sf(vBy, 3)} m s⁻¹", f"v = √(vₓ² + v_y²) = {sf(math.hypot(vBx, vBy), 3)} m s⁻¹"], "CCA", unit="m s⁻¹")]))
vrec = 0.020 * 300 / 4.0
add(WQ(S33, "whose momentum change is being found",
       "A rifle of mass 4.0 kg fires a bullet of mass 0.020 kg at 300 m s⁻¹. The rifle is brought to rest against the shoulder in 0.10 s.", [
    PL("Calculate the recoil speed of the rifle.", ["0 = 0.020 × 300 − 4.0 v", f"v = {sf(vrec, 2)} m s⁻¹"], "CA", unit="m s⁻¹"),
    PL("Calculate the average force on the shoulder.", ["F = Δp / Δt = 4.0 × 1.5 / 0.10", f"F = {sf(4.0 * vrec / 0.10, 2)} N"], "CA", unit="N")]))
# 4.1-4.2 (5)
add(WQ(S41, "moment of an angled force; principle of moments",
       "Fig. {FIG} shows a bar of length 0.60 m pivoted at one end. A force F of 20 N acts at the other end at 30° to the bar.", [
    PL("Calculate the moment of F about the pivot.", ["perpendicular component of F = 20 sin 30°", f"moment = 20 × sin 30° × 0.60 = {sf(20 * math.sin(math.radians(30)) * 0.6, 2)} N m"], "CA", unit="N m"),
    PL("State the principle of moments.", ["for a body in equilibrium the sum of the clockwise moments about any point", "equals the sum of the anticlockwise moments about the same point"], "BB", cmd="State")],
    fig=F2("bar_with_angled_force", length_m=0.60, angle_deg=30)))
Tcab = 80 * 1.0 / (2.0 * math.sin(math.radians(30)))
add(WQ(S41, "hinge forces from the two equilibrium conditions",
       "A uniform horizontal beam of length 2.0 m and weight 80 N is hinged to a wall at its left end. A light cable joins the right end of the beam to the wall above the hinge. The cable makes an angle of 30° with the beam.", [
    PL("Calculate the tension in the cable.", ["moments about the hinge: T sin 30° × 2.0 = 80 × 1.0", f"T = {sf(Tcab, 2)} N"], "CA", unit="N"),
    PL("Calculate the horizontal and vertical components of the force of the hinge on the beam.", [f"horizontal = T cos 30° = {sf(Tcab * math.cos(math.radians(30)), 2)} N", f"vertical = 80 − T sin 30° = {sf(80 - Tcab * 0.5, 2)} N"], "AA", cmd="Calculate"),
    PL("A load is now hung from the middle of the beam. State and explain what happens to the horizontal force of the hinge.", ["it increases", "tension must increase to balance the extra moment so its horizontal component T cos 30° increases"], "BB", cmd="State")]))
add(WQ(S41, "definition of a couple and its torque", "A pair of forces of 15 N acts on a steering wheel, as a couple, with a perpendicular distance of 0.40 m between their lines of action.", [
    PL("State what is meant by a couple.", ["a pair of equal and opposite forces", "whose lines of action do not coincide"], "BB"),
    PL("Calculate the torque of the couple.", ["torque = force × perpendicular distance between the lines of action", "= 15 × 0.40 = 6.0 N m"], "CA", unit="N m")]))
add(WQ(S41, "centre of gravity: definition and where it sits", "A uniform rod is hung from a pivot above its centre and allowed to come to rest.", [
    PL("State what is meant by the centre of gravity of a body.", ["the point at which the (entire) weight of the body may be considered to act"], "B"),
    PL("Explain why the centre of gravity of a freely hanging body is vertically below the pivot.", ["for equilibrium the moment of the weight about the pivot must be zero", "so the line of action of the weight passes through the pivot"], "BB", cmd="Explain")]))
add(WQ(S41, "equilibrium: two conditions", "A uniform plank of length 4.0 m and weight 80 N rests on supports at its ends. A load of 40 N is placed 1.0 m from the left-hand end.", [
    PL("Calculate the force from each support.", ["moments about the left end: R × 4.0 = 80 × 2.0 + 40 × 1.0", f"right support = {sf(RR, 2)} N", f"left support = 120 − {sf(RR, 2)} = {sf(120 - RR, 2)} N"], "CAA", unit="N")]))
# 4.3 (3)
rho_w, h1, side = 1000.0, 0.50, 0.20
dp_cube = rho_w * g * side
add(WQ(S43, "pressure difference and upthrust from ρgh",
       "A cube of side 0.20 m is held fully submerged in water of density 1000 kg m⁻³, with its top face 0.50 m below the surface.", [
    PL("Calculate the pressure difference between the bottom face and the top face.", ["Δp = ρgΔh = 1000 × 9.81 × 0.20", f"Δp = {sf(dp_cube, 3)} Pa"], "CA", unit="Pa"),
    PL("Calculate the upthrust on the cube.", [f"F = ΔpA = {sf(dp_cube, 4)} × 0.20²", f"F = {sf(dp_cube * side ** 2, 2)} N"], "CA", unit="N"),
    PL("State why the upthrust does not change if the cube is lowered further.", ["the pressure difference between the faces depends only on the height of the cube, not its depth"], "B")]))
add(WQ(S43, "upthrust derived from the pressure difference top-to-bottom",
       "A block of height h and horizontal cross-sectional area A is fully submerged in a fluid of density ρ.", [
    PL("Explain how the pressure difference in the fluid gives rise to an upthrust on the block.",
       ["pressure increases with depth so pressure on bottom face > pressure on top face", "force on bottom face greater than on top face so resultant upward force",
        "resultant = ρghA = weight of fluid displaced"], "BBB", cmd="Explain")]))
Vb = 0.50 / 2500.0
add(WQ(S43, "upthrust = weight of fluid displaced", "A block of mass 0.50 kg and density 2500 kg m⁻³ is suspended from a newton-meter and lowered fully into water of density 1000 kg m⁻³.", [
    PL("Calculate the reading on the newton-meter.", [f"V = m / ρ = {sci(Vb, 2)} m³, upthrust = ρgV = {sf(1000 * g * Vb, 3)} N", f"reading = weight − upthrust = {sf(0.5 * g, 3)} − {sf(1000 * g * Vb, 3)} = {sf(0.5 * g - 1000 * g * Vb, 2)} N"], "CCA", unit="N")]))
# 5 (4)
Es = 0.5 * 50 * 0.06 ** 2
add(WQ(S5, "extension from the natural length; KE ∝ v²",
       "A spring of natural length 0.20 m and spring constant 50 N m⁻¹ is stretched to a length of 0.26 m and then used to launch a trolley of mass 0.10 kg from rest.", [
    PL("Calculate the energy stored in the spring.", ["x = 0.26 − 0.20 = 0.06 m", f"E = ½kx² = ½ × 50 × 0.06² = {sf(Es, 2)} J"], "CA", unit="J"),
    PL("Calculate the speed of the trolley when the spring returns to its natural length, assuming no friction.", ["½mv² = E", f"v = √(2 × {sf(Es, 2)} / 0.10) = {sf(math.sqrt(2 * Es / 0.1), 2)} m s⁻¹"], "CA", unit="m s⁻¹")]))
add(WQ(S5, "KE ∝ v² (square-root rule); forces balanced ≠ speed zero", "A car has kinetic energy 250 kJ at a speed of 15 m s⁻¹.", [
    PL("Calculate the speed of the car when its kinetic energy is 1.0 MJ.", ["KE ∝ v², energy × 4 so speed × 2", "v = 30 m s⁻¹"], "CA", unit="m s⁻¹"),
    PL("A skydiver at terminal velocity has balanced forces. Explain why this does not mean that the speed is zero.", ["balanced forces give zero resultant force so zero acceleration", "the velocity is constant (not zero)"], "BB", cmd="Explain")]))
Pout = 120 * g * 0.50
add(WQ(S5, "P = Fv; efficiency = useful output / total input", "A motor of efficiency 85% lifts a load of mass 120 kg at a constant speed of 0.50 m s⁻¹.", [
    PL("Calculate the input power to the motor.", ["useful power = Fv = 120 × 9.81 × 0.50", f"= {sf(Pout, 3)} W", f"input power = {sf(Pout, 3)} / 0.85 = {sf(Pout / 0.85, 2)} W"], "CAA", unit="W")]))
add(WQ(S5, "P = VI when the circuit quantity is asked for", "An electric kettle is rated 230 V, 2.4 kW.", [
    PL("Calculate the current in the kettle.", ["I = P / V = 2400 / 230", f"I = {sf(2400 / 230, 3)} A"], "CA", unit="A"),
    PL("Calculate the energy transferred in 3.0 minutes.", ["E = Pt = 2400 × 180", f"E = {sci(2400 * 180, 2)} J"], "CA", unit="J")]))
# 6 (3)
dW, LW, FW, eW = 0.60e-3, 2.5, 30.0, 1.5e-3
AW = math.pi * dW ** 2 / 4
sigma, eps = FW / AW, eW / LW
add(WQ(S6, "stress area from the diameter; strain = extension / original length",
       "A wire of diameter 0.60 mm and original length 2.5 m extends by 1.5 mm when a force of 30 N is applied.", [
    PL("Calculate the stress in the wire.", [f"A = πd²/4 = {sci(AW, 3)} m²", f"stress = F / A = {sci(sigma, 3)} Pa"], "CA", unit="Pa"),
    PL("Calculate the strain.", [f"strain = 1.5 × 10⁻³ / 2.5 = {sci(eps, 2)}"], "A"),
    PL("Calculate the Young modulus of the material.", [f"E = stress / strain = {sci(sigma / eps, 2)} Pa"], "A", unit="Pa", cmd="Calculate")]))
add(WQ(S6, "Hooke's law; elastic energy; limits", "A spring obeys Hooke's law up to a force of 8.0 N, where its extension is 4.0 cm.", [
    PL("Calculate the spring constant.", ["k = F / x = 8.0 / 0.040", "k = 200 N m⁻¹"], "CA", unit="N m⁻¹"),
    PL("Calculate the energy stored in the spring at an extension of 4.0 cm.", ["E = ½Fx = ½ × 8.0 × 0.040", "E = 0.16 J"], "CA", unit="J"),
    PL("State the difference between the limit of proportionality and the elastic limit.", ["beyond the limit of proportionality force is no longer proportional to extension", "beyond the elastic limit the material does not return to its original length when the force is removed"], "BB", cmd="State")]))
add(WQ(S6, "chain: stress → strain → extension", "A steel wire of original length 1.5 m is under a stress of 1.0 × 10⁸ Pa. The Young modulus of steel is 2.0 × 10¹¹ Pa.", [
    PL("Calculate the strain.", ["strain = stress / E = 1.0 × 10⁸ / 2.0 × 10¹¹", "strain = 5.0 × 10⁻⁴"], "CA"),
    PL("Calculate the extension of the wire.", ["extension = strain × original length = 5.0 × 10⁻⁴ × 1.5", "extension = 7.5 × 10⁻⁴ m"], "CA", unit="m")]))
# 7 (4)
add(WQ(S7, "intensity ∝ amplitude² and ∝ 1/r²", "A small loudspeaker is a point source of sound. At 3.0 m the intensity is 0.40 W m⁻².", [
    PL("Calculate the intensity at 6.0 m.", ["I ∝ 1/r², distance doubled", "I = 0.40 / 4 = 0.10 W m⁻²"], "CA", unit="W m⁻²"),
    PL("The amplitude of the wave at 3.0 m is 2.0 mm. Calculate the amplitude at 6.0 m.", ["I ∝ amplitude²", "amplitude halves, so 1.0 mm"], "CA", unit="mm", cmd="Calculate")]))
add(WQ(S7, "reading a CRO trace: time-base and y-gain", "Fig. {FIG} shows the trace on a CRO screen. The time-base is set to 5.0 ms per division and the Y-gain to 2.0 V per division.", [
    PL("Determine the frequency of the signal.", ["period = 5.0 divisions × 5.0 ms = 25 ms", "f = 1 / T = 40 Hz"], "CA", unit="Hz"),
    PL("Determine the amplitude of the signal.", ["amplitude = 2.0 divisions", "= 2.0 × 2.0 = 4.0 V"], "BA", unit="V")], fig=F2("cro_screen", amp_div=2.0, cycles=2)))
fobs1, fobs2 = 700 * 340 / (340 - 25), 700 * 340 / (340 + 25)
add(WQ(S7, "Doppler effect: which sign, and the size check", "An ambulance siren emits sound of frequency 700 Hz. The ambulance moves at 25 m s⁻¹ along a straight road past a stationary observer. The speed of sound is 340 m s⁻¹.", [
    PL("Calculate the frequency heard as the ambulance approaches.", ["f = f₀v / (v − vₛ)", f"f = 700 × 340 / (340 − 25) = {sf(fobs1, 3)} Hz"], "CA", unit="Hz"),
    PL("Calculate the frequency heard as the ambulance moves away.", ["f = f₀v / (v + vₛ)", f"f = 700 × 340 / (340 + 25) = {sf(fobs2, 3)} Hz"], "CA", unit="Hz")]))
add(WQ(S7, "frequency from the source, speed from the medium; polarisation", "Light of frequency 5.0 × 10¹⁴ Hz passes from air into glass.", [
    PL("State and explain which of frequency, speed and wavelength change.", ["frequency is unchanged because it is set by the source", "speed and wavelength decrease (speed depends on the medium; λ = v / f)"], "BB"),
    PL("State what is meant by polarisation and which type of wave can be polarised.", ["oscillations restricted to one direction / plane (perpendicular to the direction of travel)", "only transverse waves"], "BB", cmd="State")]))
# 8 (5)
add(WQ(S8, "coherence is a constant phase difference", "Two torches placed side by side do not produce an interference pattern on a wall.", [
    PL("State what is meant by coherent sources.", ["sources with a constant phase difference"], "B"),
    PL("Explain why the torches do not produce an observable interference pattern.", ["the light is emitted in random bursts so the phase difference between the sources changes", "so the sources are not coherent"], "BB", cmd="Explain")]))
lam = 0.30e-3 * 3.0e-3 / 1.5
add(WQ(S8, "λ = ax / D with each symbol pinned", "In a double-slit experiment the slit separation is 0.30 mm and the screen is 1.50 m from the slits. The distance across six bright fringes (five fringe spacings) is 15.0 mm.", [
    PL("Calculate the fringe spacing.", ["x = 15.0 / 5 = 3.0 mm"], "A", unit="mm"),
    PL("Calculate the wavelength of the light.", ["λ = ax / D = 0.30 × 10⁻³ × 3.0 × 10⁻³ / 1.50", f"λ = {sci(lam, 2)} m"], "CA", unit="m")]))
add(WQ(S8, "dark fringes at (n + ½)x on both sides of the centre", "In a double-slit experiment the fringe spacing is 2.4 mm.", [
    PL("Calculate the distance between the second dark fringe on one side of the central maximum and the second dark fringe on the other side.", ["second dark fringe is 1.5 fringe spacings from the centre", f"separation = 2 × 1.5 × 2.4 = {sf(2 * 1.5 * 2.4, 2)} mm"], "BA", unit="mm")]))
add(WQ(S8, "stationary waves: allowed frequencies, strings and pipes", "A stretched string of length 0.80 m is fixed at both ends. Its fundamental frequency is 150 Hz.", [
    PL("Calculate the speed of the waves on the string.", ["λ = 2L = 1.6 m", "v = fλ = 150 × 1.6 = 240 m s⁻¹"], "CA", unit="m s⁻¹"),
    PL("State the frequency of the next possible stationary wave on the string.", ["300 Hz"], "B", unit="Hz", cmd="State"),
    PL("A pipe of length 0.25 m is closed at one end. Calculate its fundamental frequency (speed of sound 340 m s⁻¹).", ["λ = 4L = 1.0 m", "f = 340 Hz"], "CA", unit="Hz", cmd="Calculate")]))
d_g = 1 / 400e-3
add(WQ(S8, "diffraction grating: d sin θ = nλ; maximum order", "A diffraction grating has 400 lines per mm. Light of wavelength 6.0 × 10⁻⁷ m is incident normally on it.", [
    PL("Calculate the angle of the first-order maximum.", ["d = 1 / 400 000 = 2.5 × 10⁻⁶ m", f"sin θ = λ / d = 0.24 so θ = {sf(math.degrees(math.asin(0.24)), 3)}°"], "CA", unit="°"),
    PL("Determine the maximum order that can be observed.", ["n = d sin 90° / λ = 4.2", "so the highest order is 4"], "CA")]))
# 9 (4)
rhoCu, Lc, dc = 1.7e-8, 5.0, 0.80e-3
Ac = math.pi * dc ** 2 / 4
add(WQ(S9, "R = ρL/A with the area from a diameter", "A copper wire of length 5.0 m and diameter 0.80 mm has resistivity 1.7 × 10⁻⁸ Ω m.", [
    PL("Calculate the resistance of the wire.", [f"A = π(0.80 × 10⁻³)² / 4 = {sci(Ac, 2)} m²", f"R = ρL / A = {sf(rhoCu * Lc / Ac, 2)} Ω"], "CA", unit="Ω")]))
add(WQ(S9, "I = Anvq: which quantity changes", "A wire X of diameter d carries a current I. Wire Y is made of the same material and has diameter 2d. It carries the same current.", [
    PL("Determine the ratio drift velocity in X : drift velocity in Y.", ["I = Anvq with n and q the same so v ∝ 1 / A", "A ∝ d² so ratio = 4 : 1"], "CA")]))
add(WQ(S9, "I–V of a filament lamp in the examiner's words; Ohm's law", "Fig. {FIG} shows the I–V characteristic of a filament lamp.", [
    PL("Describe how the resistance of the lamp changes as the potential difference increases.", ["the gradient of the graph decreases", "so the resistance increases"], "BB"),
    PL("Explain this change in terms of electrons and ions.", ["temperature of the filament increases", "ions vibrate with greater amplitude so there are more collisions with electrons"], "BB", cmd="Explain"),
    PL("State Ohm's law, including the condition needed.", ["current is proportional to potential difference", "provided the temperature is constant"], "BB")], fig=F2("iv_curve", shape="lamp")))
add(WQ(S9, "power ratios with the right quantity held constant", "Two resistors of 12 Ω and 4.0 Ω are connected first in series and then in parallel across the same cell.", [
    PL("Determine the ratio power in 12 Ω resistor : power in 4.0 Ω resistor when they are in series.", ["same current so P ∝ R (P = I²R)", "ratio = 3 : 1"], "CA"),
    PL("Determine the same ratio when they are in parallel.", ["same p.d. so P ∝ 1/R (P = V²/R)", "ratio = 1 : 3"], "CA")]))
# 10 (4)
add(WQ(S10, "adding a branch: what each branch does", "A cell of e.m.f. 12 V and negligible internal resistance is connected across a 6.0 Ω lamp and a 3.0 Ω lamp in parallel. A third lamp of 6.0 Ω is then added in parallel.", [
    PL("Calculate the total resistance before and after the third lamp is added.", ["before: 1/R = 1/6.0 + 1/3.0 so R = 2.0 Ω", "after: 1/R = 1/6.0 + 1/3.0 + 1/6.0 so R = 1.5 Ω"], "BB", unit="Ω"),
    PL("State and explain the effect on the current in the original 6.0 Ω lamp.", ["unchanged (2.0 A)", "the p.d. across each parallel branch is still 12 V"], "BB", cmd="State")]))
add(WQ(S10, "e.m.f. definition; internal resistance with the current first", "A cell of e.m.f. 1.5 V is connected to a resistor of resistance 4.0 Ω. The potential difference across the resistor is 1.2 V.", [
    PL("Define electromotive force (e.m.f.).", ["energy transferred from other forms to electrical energy", "per unit charge passing through the source"], "BB"),
    PL("Calculate the internal resistance of the cell.", ["I = V / R = 1.2 / 4.0 = 0.30 A", "r = (E − V) / I = (1.5 − 1.2) / 0.30 = 1.0 Ω"], "CA", unit="Ω", cmd="Calculate")]))
add(WQ(S10, "Kirchhoff's laws stated correctly", "A circuit contains a junction where currents of 2.0 A and 3.0 A enter and a current I leaves.", [
    PL("State Kirchhoff's first law and use it to find I.", ["the sum of the currents into a junction equals the sum of the currents out of it", "I = 5.0 A"], "BA"),
    PL("State Kirchhoff's second law.", ["round a closed loop the sum of the e.m.f.s equals the sum of the p.d.s", "(conservation of energy)"], "BB")]))
add(WQ(S10, "potential dividers: loaded sliders and reasoning about split currents", "Fig. {FIG} shows a 12 V cell of negligible internal resistance connected to a 4.0 kΩ resistor in series with an 8.0 kΩ resistor. A voltmeter of resistance 8.0 kΩ is connected across the 8.0 kΩ resistor.", [
    PL("Calculate the potential difference across the 8.0 kΩ resistor when the voltmeter is not connected.", ["V = 12 × 8.0 / (4.0 + 8.0) = 8.0 V"], "A", unit="V"),
    PL("Calculate the voltmeter reading.", ["parallel combination of 8.0 kΩ and 8.0 kΩ = 4.0 kΩ", "V = 12 × 4.0 / (4.0 + 4.0) = 6.0 V"], "CA", unit="V")],
    fig=F2("circuit", emf="12", r_series="4.0 kΩ", r_left="8.0 kΩ", r_right="8.0 kΩ", meter_right=True)))
# 11 (3)
add(WQ(S11, "decay equations: numbers on every particle", "Carbon-14 undergoes β⁻ decay to form nitrogen.", [
    PL("Complete the decay equation ¹⁴₆C → ... showing the nucleon and proton number of every particle.", ["¹⁴₆C → ¹⁴₇N + ⁰₋₁β + ν̄", "nucleon numbers 14 = 14 + 0 + 0 and proton numbers 6 = 7 − 1 + 0"], "BB"),
    PL("State why an antineutrino and not a neutrino is emitted.", ["lepton number must be conserved", "the electron has lepton number +1 so the antineutrino (−1) is needed"], "BB", cmd="State")]))
add(WQ(S11, "Rutherford scattering conclusions as both halves; α discrete, β continuous", "In the α-particle scattering experiment most α-particles pass through a thin gold foil undeviated and a very small fraction are deflected through more than 90°.", [
    PL("State the two conclusions about the atom that can be drawn from these observations.", ["most of the atom is empty space", "the nucleus is small, dense and positively charged"], "BB"),
    PL("State how the energy spectrum of β particles differs from that of α particles and what this shows.", ["α particles have discrete energies; β particles have a continuous range of energies", "another particle (neutrino) shares the energy"], "BB", cmd="State")], fig=None))
add(WQ(S11, "quark composition, charge sums with signs, hadron classification", "A proton consists of two up quarks and one down quark. An up quark has charge +2/3 e and a down quark has charge −1/3 e.", [
    PL("Show that the charge of the proton is +1 e.", ["(+2/3) + (+2/3) + (−1/3)", "= +1 e"], "CA"),
    PL("Determine the quark composition of a neutron.", ["udd", "charge (+2/3) + 2 × (−1/3) = 0"], "BB"),
    PL("State whether a proton is a baryon or a meson. Justify your answer.", ["baryon", "made of three quarks"], "BB", cmd="State")]))
assert len(W) == 50, len(W)
