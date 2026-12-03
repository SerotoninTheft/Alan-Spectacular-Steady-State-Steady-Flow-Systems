import base64
import json
import math
import random

import streamlit as st


st.set_page_config(page_title="Steady Flow Simulator", page_icon="🌬️", layout="wide")


# Constants and configurations
BG_COLOR = "#DDDDDD"
TEXT_COLOR = "#222222"
GASES = {
    "Air": (287.0, 1005.0),
    "Nitrogen": (296.8, 1040.0),
    "Oxygen": (259.8, 918.0),
    "Hydrogen": (4124.0, 14300.0),
    "Helium": (2077.0, 5193.0),
    "Carbon Dioxide": (188.9, 844.0),
}
GAS_REFERENCE = {
    "Air": (132.5, 3786, 59.8, 5.3, 78.8, 59.0),
    "Nitrogen": (126.2, 3396, 63.15, 12.5, 77.36, 63.15),
    "Oxygen": (154.6, 5043, 54.36, 0.146, 90.19, 54.36),
    "Hydrogen": (33.15, 1296, 13.8, 7.04, 20.28, 14.0),
    "Helium": (5.20, 227, 2.18, 5.0, 4.22, None),
    "Carbon Dioxide": (304.13, 7377, 216.59, 517.95, 194.65, 216.59),
}
MISSION_TEMP_TOL = 5
MISSION_VELOCITY_TOL = 5
MISSION_INPUT_TOL = 5.0
MISSION_AREA_TOL = 0.05
BOLTZMANN_CONSTANT = 1.380649e-23
MOLECULES_PER_PARTICLE = 1e25

SINGLE_CONTROLS = {
    "T1": ("Inlet temperature (°C)", 0, 500, 25, 1),
    "P1": ("Inlet pressure (kPa)", 50, 1000, 200, 1),
    "V1": ("Inlet velocity (m/s)", 0, 200, 20, 1),
    "A1": ("Inlet area (m²)", 0.01, 1.0, 0.1, 0.01),
    "P2": ("Outlet pressure (kPa)", 10, 1000, 100, 1),
    "A2": ("Outlet area (m²)", 0.01, 1.0, 0.05, 0.01),
    "q": ("Heat transfer (kJ/kg)", -500, 500, 0, 1),
}
MULTIPLE_CONTROLS = {
    "T1": ("Inlet temperature (°C)", 0, 500, 25, 1),
    "P1": ("Inlet pressure (kPa)", 50, 1000, 200, 1),
    "V1": ("Inlet velocity (m/s)", 0, 200, 20, 1),
    "A1": ("Inlet area (m²)", 0.01, 1.0, 0.1, 0.01),
}
STAGE_DEFAULTS = ((150, 0.08), (100, 0.06), (100, 0.05))

# Generates random value
def random_value(control):
    _, minimum, maximum, _, step = control
    steps = round((maximum - minimum) / step)
    return round(minimum + random.randint(0, steps) * step, 6)

# Calculates the physics of the mission based on the provided parameters
def mission_physics(gas, T1_C, P1_kPa, V1, A1, P2_kPa, A2, q_kJ):
    gas_constant, heat_capacity = GASES[gas]
    T1 = T1_C + 273.15
    P1 = P1_kPa * 1000
    P2 = P2_kPa * 1000
    heat = q_kJ * 1000

    if min(T1, P1, P2, A1, A2) <= 0 or V1 < 0:
        return None

    density1 = P1 / (gas_constant * T1)
    mass_flow = density1 * A1 * V1
    k = mass_flow * gas_constant / (P2 * A2)
    a = 0.5 * k**2
    b = heat_capacity
    c = -heat_capacity * T1 - 0.5 * V1**2 - heat
    discriminant = b**2 - 4 * a * c

    if discriminant < 0:
        return None

    T2 = (-2 * c) / (b + math.sqrt(discriminant))
    if T2 <= 0:
        return None

    density2 = P2 / (gas_constant * T2)
    V2 = mass_flow / (density2 * A2)
    return T1, P1, V1, T2, P2, V2, A1, A2

# Checks the realism of the mission parameters
def check_realism(gas, T1, P1, V1, T2, P2, V2, A1, A2):
    warnings = []
    gas_constant, heat_capacity = GASES[gas]
    Tc, Pc, Tt, Pt, _, _ = GAS_REFERENCE[gas]

    for name, temperature, pressure in (
        ("Inlet", T1, P1),
        ("Outlet", T2, P2),
    ):
        if temperature <= 0:
            warnings.append(f"{name}: Invalid absolute temperature.")
            continue
        if gas == "Air":
            if temperature < 90:
                warnings.append(
                    f"{name}: Air may partially condense or freeze. "
                    "Mixture phase behavior is not modeled."
                )
        elif gas == "Helium":
            if temperature < Tc and pressure < Pc:
                warnings.append(
                    f"{name}: Helium may be in a liquid-vapor region. "
                    "A helium-specific phase model is needed."
                )
        elif temperature < Tt:
            warnings.append(
                f"{name}: Temperature is below the triple point. "
                "Solid formation or sublimation may be relevant."
            )
        elif temperature < Tc:
            slope = math.log(Pc / Pt) / (1 / Tt - 1 / Tc)
            saturation_pressure = Pt * math.exp(
                slope * (1 / Tt - 1 / temperature)
            )
            if pressure > saturation_pressure:
                warnings.append(
                    f"{name}: Possible condensation. "
                    f"P = {pressure / 1000:.1f} kPa, estimated Psat = "
                    f"{saturation_pressure / 1000:.1f} kPa."
                )

    gamma = heat_capacity / (heat_capacity - gas_constant)
    sound_speed1 = math.sqrt(gamma * gas_constant * T1)
    sound_speed2 = math.sqrt(gamma * gas_constant * T2)
    for name, mach in (
        ("Inlet", abs(V1) / sound_speed1),
        ("Outlet", abs(V2) / sound_speed2),
    ):
        if mach >= 1:
            warnings.append(
                f"{name}: Sonic/supersonic flow (Mach {mach:.2f}). "
                "Choking may occur."
            )
        elif mach >= 0.8:
            warnings.append(
                f"{name}: High subsonic flow (Mach {mach:.2f}). "
                "Compressibility is important."
            )

    for name, temperature, pressure in (
        ("Inlet", T1, P1),
        ("Outlet", T2, P2),
    ):
        reduced_temperature = temperature / Tc
        reduced_pressure = pressure / (Pc * 1000)
        if reduced_temperature < 1.2 and reduced_pressure > 0.1:
            warnings.append(
                f"{name}: Near critical conditions "
                f"(Tr={reduced_temperature:.2f}, Pr={reduced_pressure:.2f}). "
                "Ideal-gas behavior may be inaccurate."
            )
        elif reduced_pressure > 0.5:
            warnings.append(
                f"{name}: Elevated reduced pressure "
                f"(Pr={reduced_pressure:.2f}). Consider real-gas properties."
            )

    if A2 > A1:
        r1 = math.sqrt(A1 / math.pi)
        r2 = math.sqrt(A2 / math.pi)
        half_angle = math.degrees(math.atan((r2 - r1) / 1.0))
        if half_angle > 7:
            warnings.append(
                f"Diffuser: Expansion half-angle {half_angle:.1f}°. "
                "Flow separation risk may be elevated."
            )

    return warnings

# Calculates the single-stage flow based on the provided gas and inputs
def calculate_single(gas, inputs):
    state = mission_physics(
        gas,
        inputs["T1"],
        inputs["P1"],
        inputs["V1"],
        inputs["A1"],
        inputs["P2"],
        inputs["A2"],
        inputs["q"],
    )
    if state is None:
        return None

    T1, P1, V1, T2, P2, V2, A1, A2 = state
    gas_constant, _ = GASES[gas]
    density1 = P1 / (gas_constant * T1)
    density2 = P2 / (gas_constant * T2)
    mass_flow = density1 * A1 * V1
    return {
        "gas": gas,
        "T1": T1,
        "P1": P1,
        "V1": V1,
        "A1": A1,
        "T2": T2,
        "P2": P2,
        "V2": V2,
        "A2": A2,
        "density1": density1,
        "density2": density2,
        "mass_flow": mass_flow,
        "q": inputs["q"] * 1000,
        "warnings": check_realism(gas, T1, P1, V1, T2, P2, V2, A1, A2),
    }

# Calculates one stage of a multi-stage flow based on the provided gas and inputs
def solve_stage(gas, T1, P1, V1, A1, P2, A2, heat):
    gas_constant, heat_capacity = GASES[gas]
    density1 = P1 / (gas_constant * T1)
    mass_flow = density1 * A1 * V1
    k = mass_flow * gas_constant / (P2 * A2)
    a = 0.5 * k**2
    b = heat_capacity
    c = -heat_capacity * T1 - 0.5 * V1**2 - heat
    discriminant = b**2 - 4 * a * c

    if discriminant < 0:
        return None
    T2 = (-2 * c) / (b + math.sqrt(discriminant))
    if T2 <= 0:
        return None
    density2 = P2 / (gas_constant * T2)
    V2 = mass_flow / (density2 * A2)
    return T2, P2, V2, A2, mass_flow

# Calculates the multi-stage flow based on the provided gas and inputs
def calculate_multiple(gas, inlet_inputs, stage_inputs):
    gas_constant, _ = GASES[gas]
    T1 = inlet_inputs["T1"] + 273.15
    P1 = inlet_inputs["P1"] * 1000
    stations = [{
        "T": T1,
        "P": P1,
        "V": inlet_inputs["V1"],
        "A": inlet_inputs["A1"],
        "rho": P1 / (gas_constant * T1),
    }]
    stages = []
    warnings = []

    for index, controls in enumerate(stage_inputs, start=1):
        inlet = stations[-1]
        P2 = controls["pressure"] * 1000
        A2 = controls["area"]
        heat = controls["heat"] * 1000
        outlet = solve_stage(
            gas, inlet["T"], inlet["P"], inlet["V"], inlet["A"],
            P2, A2, heat,
        )
        if outlet is None:
            return None, f"Stage {index} has no positive outlet temperature solution."

        T2, P2, V2, A2, mass_flow = outlet
        outlet_state = {
            "T": T2,
            "P": P2,
            "V": V2,
            "A": A2,
            "rho": P2 / (gas_constant * T2),
        }
        warnings.extend(
            f"Stage {index} — {warning}"
            for warning in check_realism(
                gas,
                inlet["T"], inlet["P"], inlet["V"],
                T2, P2, V2, inlet["A"], A2,
            )
        )
        stages.append({
            "inlet": inlet,
            "outlet": outlet_state,
            "heat": heat,
            "mdot": mass_flow,
        })
        stations.append(outlet_state)

    return {
        "gas": gas,
        "stations": stations,
        "stages": stages,
        "mass_flow": stages[0]["mdot"],
        "warnings": warnings,
    }, None

# Generates a random mission with specific constraints
def create_mission(current_gas=None, current_inputs=None):
    for _ in range(2000):
        gas = random.choice(list(GASES))
        values = {key: random_value(control) for key, control in SINGLE_CONTROLS.items()}
        if values["V1"] <= 0:
            continue
        state = mission_physics(
            gas, values["T1"], values["P1"], values["V1"], values["A1"],
            values["P2"], values["A2"], values["q"],
        )
        if state is None:
            continue

        T1, P1, V1, T2, P2, V2, A1, A2 = state
        if V2 > 120 or check_realism(
            gas, T1, P1, V1, T2, P2, V2, A1, A2
        ):
            continue
        if gas == current_gas and current_inputs is not None:
            current_state = mission_physics(
                gas,
                current_inputs["T1"],
                current_inputs["P1"],
                current_inputs["V1"],
                current_inputs["A1"],
                current_inputs["P2"],
                current_inputs["A2"],
                current_inputs["q"],
            )
            if current_state is not None and (
                abs((current_state[3] - 273.15) - (T2 - 273.15))
                <= MISSION_TEMP_TOL
                and abs(current_state[5] - V2) <= MISSION_VELOCITY_TOL
            ):
                continue

        fixed_key = random.choice(("T1", "P1", "V1", "A1", "A2", "q"))
        fixed_name = {
            "T1": "Inlet temperature",
            "P1": "Inlet pressure",
            "V1": "Inlet speed",
            "A1": "Inlet area",
            "A2": "Outlet area",
            "q": "Heat input",
        }[fixed_key]
        return {
            "gas": gas,
            "temperature": T2 - 273.15,
            "velocity": V2,
            "fixed_name": fixed_name,
            "fixed_key": fixed_key,
            "fixed_value": values[fixed_key],
        }
    return None

# Interpolates a color based on the temperature for visualization purposes
def interpolate_color(temp):
    fraction = max(0, min(1, temp / 500))
    red = int(255 * fraction)
    green = 30
    blue = int(255 * (1 - fraction))
    return f"#{red:02x}{green:02x}{blue:02x}"

# Calculates the particle rate based on pressure, temperature, area, and velocity
def particle_rate(pressure, temperature, area, velocity):
    molecules_per_second = (
        pressure / (BOLTZMANN_CONSTANT * temperature) * area * velocity
    )
    return molecules_per_second / MOLECULES_PER_PARTICLE

# Generates an HTML representation of the animated flow visualization
def animated_flow_html(svg, profiles, dots_per_second):
    profiles_json = json.dumps(profiles)
    rate_json = json.dumps(max(0, dots_per_second))
    return f"""
    <!doctype html>
    <html>
    <head>
      <meta charset="utf-8">
      <meta name="viewport" content="width=device-width, initial-scale=1">
    </head>
    <body style="margin:0">
    <div id="flow-visualization" class="flow-visualization">
      {svg}
    <script>
      (() => {{
        const svg = document.getElementById("flow-visualization").querySelector("svg");
        const profiles = {profiles_json};
        const rate = {rate_json};
        const particles = [];
        let lastFrame = performance.now();
        let spawnAccumulator = 0;
        const maxParticles = 5000;
        const firstX = profiles[0].x1;
        const lastX = profiles[profiles.length - 1].x2;
        const centerY = 205;
        const svgNamespace = "http://www.w3.org/2000/svg";

        function profileAt(x) {{
          const segment = profiles.find((item) => x <= item.x2) || profiles[profiles.length - 1];
          const fraction = Math.max(0, Math.min(1, (x - segment.x1) / (segment.x2 - segment.x1)));
          return {{
            radius: segment.r1 + (segment.r2 - segment.r1) * fraction,
            velocity: segment.v1 + (segment.v2 - segment.v1) * fraction
          }};
        }}

        function spawnParticle() {{
          const circle = document.createElementNS(svgNamespace, "circle");
          circle.setAttribute("r", "2.5");
          circle.setAttribute("fill", "#eeeeee");
          circle.setAttribute("stroke", "#555555");
          circle.setAttribute("stroke-width", "0.7");
          circle.setAttribute("pointer-events", "none");
          svg.appendChild(circle);
          particles.push({{
            circle,
            x: firstX + Math.random() * 8,
            offset: Math.random() * 1.9 - 0.95
          }});
        }}

        function animate(now) {{
          const dt = Math.min((now - lastFrame) / 1000, 0.05);
          lastFrame = now;
          spawnAccumulator += rate * dt;
          while (spawnAccumulator >= 1 && particles.length < maxParticles) {{
            spawnParticle();
            spawnAccumulator -= 1;
          }}

          for (let index = particles.length - 1; index >= 0; index--) {{
            const particle = particles[index];
            const before = profileAt(particle.x);
            particle.x += (15 + 1.5 * before.velocity) * dt;
            if (particle.x >= lastX) {{
              particle.circle.remove();
              particles.splice(index, 1);
              continue;
            }}
            const current = profileAt(particle.x);
            particle.circle.setAttribute("cx", particle.x);
            particle.circle.setAttribute("cy", centerY + particle.offset * current.radius);
          }}
          requestAnimationFrame(animate);
        }}

        requestAnimationFrame(animate);
      }})();
    </script>
    </div>
    </body>
    </html>
    """

# Displays the animated flow visualization in a Streamlit iframe
def show_animated_flow(svg, profiles, dots_per_second, height):
    html = animated_flow_html(svg, profiles, dots_per_second)
    encoded_html = base64.b64encode(html.encode("utf-8")).decode("ascii")
    st.iframe(f"data:text/html;base64,{encoded_html}", height=height)

# Generates an SVG representation of a single-stage flow visualization
def single_flow_svg(result):
    x1, x2, cy = 90, 610, 205
    r1 = max(18, math.sqrt(result["A1"] / math.pi) * 180)
    r2 = max(18, math.sqrt(result["A2"] / math.pi) * 180)
    color1 = interpolate_color(result["T1"] - 273.15)
    color2 = interpolate_color(result["T2"] - 273.15)
    heat = result["q"] / 1000
    if heat > 0:
        heat_label, heat_color = f"HEATING: +{heat:.1f} kJ/kg", "#c62828"
    elif heat < 0:
        heat_label, heat_color = f"COOLING: {heat:.1f} kJ/kg", "#1565c0"
    else:
        heat_label, heat_color = "ADIABATIC: q = 0", "#555555"
    heat_arrow = ""
    if heat != 0:
        arrow_start, arrow_end = (50, 130) if heat > 0 else (130, 50)
        heat_arrow = f"""
          <line x1="350" y1="{arrow_start}" x2="350" y2="{arrow_end}"
                stroke="{heat_color}" stroke-width="4" marker-end="url(#heat-arrow)"/>
        """
    return f"""
    <svg viewBox="0 0 700 470" role="img" aria-label="Steady-flow duct visualization"
         style="width:100%;height:auto;background:{BG_COLOR};border:1px solid #999">
      <defs>
        <linearGradient id="flow-gradient" x1="0" x2="1">
          <stop offset="0%" stop-color="{color1}"/>
          <stop offset="100%" stop-color="{color2}"/>
        </linearGradient>
        <marker id="heat-arrow" markerWidth="10" markerHeight="8" refX="8" refY="4"
                orient="auto" markerUnits="strokeWidth">
          <path d="M0,0 L0,8 L10,4 z" fill="{heat_color}"/>
        </marker>
      </defs>
      <text x="350" y="35" text-anchor="middle" font-weight="bold" fill="{heat_color}">{heat_label}</text>
      <polygon points="{x1},{cy-r1} {x2},{cy-r2} {x2},{cy+r2} {x1},{cy+r1}"
               fill="url(#flow-gradient)" stroke="black" stroke-width="2"/>
      {heat_arrow}
      <text x="{x1}" y="{cy+r1+35}" text-anchor="middle" font-size="13" fill="{TEXT_COLOR}">
        <tspan x="{x1}" dy="0">INLET · T={result["T1"]-273.15:.1f} °C</tspan>
        <tspan x="{x1}" dy="18">A={result["A1"]:.3f} m² · V={result["V1"]:.1f} m/s</tspan>
      </text>
      <text x="{x2}" y="{cy+r2+35}" text-anchor="middle" font-size="13" fill="{TEXT_COLOR}">
        <tspan x="{x2}" dy="0">OUTLET · T={result["T2"]-273.15:.1f} °C</tspan>
        <tspan x="{x2}" dy="18">A={result["A2"]:.3f} m² · V={result["V2"]:.1f} m/s</tspan>
      </text>
      <text x="350" y="445" text-anchor="middle" font-weight="bold" fill="{TEXT_COLOR}">Single Stream Steady Flow System</text>
    </svg>
    """

# Generates an SVG representation of a multi-stage flow visualization
def multiple_flow_svg(result):
    x_positions = (80, 260, 440, 620)
    center_y = 205
    shapes = []
    for index, stage in enumerate(result["stages"]):
        x1 = x_positions[index]
        x2 = x_positions[index + 1]
        inlet = stage["inlet"]
        outlet = stage["outlet"]
        r1 = max(18, math.sqrt(inlet["A"] / math.pi) * 180)
        r2 = max(18, math.sqrt(outlet["A"] / math.pi) * 180)
        color1 = interpolate_color(inlet["T"] - 273.15)
        color2 = interpolate_color(outlet["T"] - 273.15)
        heat = stage["heat"] / 1000
        heat_color = "#c62828" if heat > 0 else "#1565c0" if heat < 0 else "#555"
        heat_text = f"S{index + 1}: {heat:+.1f} kJ/kg" if heat else f"S{index + 1}: q = 0"
        arrow = ""
        if heat != 0:
            arrow_start, arrow_end = (50, 100) if heat > 0 else (100, 50)
            arrow = f"""
              <line x1="{(x1+x2)/2}" y1="{arrow_start}" x2="{(x1+x2)/2}"
                    y2="{arrow_end}" stroke="{heat_color}" stroke-width="3"
                    marker-end="url(#stage-arrow-{index})"/>
            """
        shapes.append(f"""
          <defs>
            <linearGradient id="stage-{index}" x1="0" x2="1">
              <stop offset="0%" stop-color="{color1}"/>
              <stop offset="100%" stop-color="{color2}"/>
            </linearGradient>
            <marker id="stage-arrow-{index}" markerWidth="9" markerHeight="7"
                    refX="7" refY="3.5" orient="auto" markerUnits="strokeWidth">
              <path d="M0,0 L0,7 L9,3.5 z" fill="{heat_color}"/>
            </marker>
          </defs>
          <text x="{(x1+x2)/2}" y="35" text-anchor="middle" font-size="13"
                font-weight="bold" fill="{heat_color}">{heat_text}</text>
          <polygon points="{x1},{center_y-r1} {x2},{center_y-r2} {x2},{center_y+r2} {x1},{center_y+r1}"
                   fill="url(#stage-{index})" stroke="black" stroke-width="2"/>
          {arrow}
        """)
    labels = []
    for index, station in enumerate(result["stations"]):
        name = "INLET" if index == 0 else (
            "OUTLET" if index == 3 else f"CONNECTION {index}"
        )
        y = center_y + max(18, math.sqrt(station["A"] / math.pi) * 180) + 32
        labels.append(f"""
          <text x="{x_positions[index]}" y="{y}" text-anchor="middle" font-size="11"
                fill="{TEXT_COLOR}">
            <tspan x="{x_positions[index]}" dy="0">{name}</tspan>
            <tspan x="{x_positions[index]}" dy="15">T={station["T"]-273.15:.1f} °C</tspan>
            <tspan x="{x_positions[index]}" dy="15">P={station["P"]/1000:.1f} kPa</tspan>
            <tspan x="{x_positions[index]}" dy="15">V={station["V"]:.1f} m/s</tspan>
            <tspan x="{x_positions[index]}" dy="15">A={station["A"]:.3f} m²</tspan>
          </text>
        """)
    connectors = []
    for index, station in enumerate(result["stations"][1:-1], start=1):
        radius = max(18, math.sqrt(station["A"] / math.pi) * 180)
        connectors.append(f"""
          <rect x="{x_positions[index]-5}" y="{center_y-radius}" width="10"
                height="{radius*2}" fill="{interpolate_color(station["T"]-273.15)}"
                stroke="black" stroke-width="2"/>
        """)
    return f"""
    <svg viewBox="0 0 700 490" role="img" aria-label="Three-stage flow visualization"
         style="width:100%;height:auto;background:{BG_COLOR};border:1px solid #999">
      {''.join(shapes)}
      {''.join(connectors)}
      {''.join(labels)}
      <text x="350" y="480" text-anchor="middle" font-weight="bold" fill="{TEXT_COLOR}">
        Three-Stage Steady Flow System
      </text>
    </svg>
    """

# Displays warnings in the Streamlit app
def show_warnings(warnings):
    if warnings:
        st.warning("\n\n".join(f"⚠️ {warning}" for warning in warnings))
    else:
        st.success("✓ No realism warnings detected.")

# Main App
st.title("Alan's Spectacular Steady State Steady Flow Systems")
st.caption("Ideal-gas steady-flow simulator")
mode = st.sidebar.radio(
    "Choose a mode",
    ("Free Play", "Mission Mode", "Multiple Mode"),
    key="mode",
)

# Initialize session state variables
for key, control in SINGLE_CONTROLS.items():
    st.session_state.setdefault(f"single_{key}", control[3])
st.session_state.setdefault("single_gas", "Air")
for key, control in MULTIPLE_CONTROLS.items():
    st.session_state.setdefault(f"multi_{key}", control[3])
st.session_state.setdefault("multi_gas", "Air")
for index, (pressure, area) in enumerate(STAGE_DEFAULTS, start=1):
    st.session_state.setdefault(f"stage_{index}_pressure", pressure)
    st.session_state.setdefault(f"stage_{index}_area", area)
    st.session_state.setdefault(f"stage_{index}_heat", 0)
st.session_state.setdefault("mission_score", 0)
st.session_state.setdefault("mission", None)
st.session_state.setdefault("mission_notice", "")

# Draws the sidebar controls and handles the logic for Free Play and Mission Mode
if mode in ("Free Play", "Mission Mode"):
    if st.sidebar.button("🎲 Randomize inputs", key="randomize_single"):
        for key, control in SINGLE_CONTROLS.items():
            st.session_state[f"single_{key}"] = random_value(control)
        st.session_state["single_gas"] = random.choice(list(GASES))
    gas = st.sidebar.selectbox(
        "Select gas", list(GASES), key="single_gas"
    )
    st.sidebar.subheader("Inlet")
    single_inputs = {}
    for key in ("T1", "P1", "V1", "A1"):
        label, minimum, maximum, default, step = SINGLE_CONTROLS[key]
        single_inputs[key] = st.sidebar.slider(
            label, minimum, maximum, step=step, key=f"single_{key}"
        )
    st.sidebar.subheader("Outlet")
    for key in ("P2", "A2"):
        label, minimum, maximum, default, step = SINGLE_CONTROLS[key]
        single_inputs[key] = st.sidebar.slider(
            label, minimum, maximum, step=step, key=f"single_{key}"
        )
    st.sidebar.subheader("Energy transfer")
    label, minimum, maximum, default, step = SINGLE_CONTROLS["q"]
    single_inputs["q"] = st.sidebar.slider(
        label, minimum, maximum, step=step, key="single_q"
    )

    if mode == "Mission Mode":
        if st.session_state["mission"] is None:
            st.session_state["mission"] = create_mission(gas, single_inputs)
        mission = st.session_state["mission"]
        st.subheader("Mission Mode")
        st.write(f"**Score: {st.session_state['mission_score']}**")
        if st.session_state["mission_notice"]:
            st.success(st.session_state["mission_notice"])
            st.session_state["mission_notice"] = ""
        if mission is None:
            st.error("Could not generate a warning-free mission. Try again.")
            if st.button("Generate another mission"):
                st.session_state["mission"] = create_mission(gas, single_inputs)
                st.rerun()
        else:
            tolerance = (
                MISSION_AREA_TOL
                if mission["fixed_key"] in ("A1", "A2")
                else MISSION_INPUT_TOL
            )
            st.info(
                f"Use **{mission['gas']}**. Reach an outlet temperature of "
                f"**{mission['temperature']:.1f} °C** (±{MISSION_TEMP_TOL:g} °C) "
                f"and velocity of **{mission['velocity']:.1f} m/s** "
                f"(±{MISSION_VELOCITY_TOL:g} m/s). Keep "
                f"**{mission['fixed_name']}** at **{mission['fixed_value']:.2f}** "
                f"(±{tolerance:g}). Avoid realism warnings."
            )

    result = calculate_single(gas, single_inputs)
    if result is None:
        st.error("Invalid conditions: no positive outlet temperature solution.")
    else:
        if mode == "Mission Mode":
            mission = st.session_state["mission"]
            if mission is not None:
                tolerance = (
                    MISSION_AREA_TOL
                    if mission["fixed_key"] in ("A1", "A2")
                    else MISSION_INPUT_TOL
                )
                fixed_tolerance = max(
                    tolerance, SINGLE_CONTROLS[mission["fixed_key"]][4] / 2
                )
                is_complete = (
                    gas == mission["gas"]
                    and abs(result["T2"] - 273.15 - mission["temperature"])
                    <= MISSION_TEMP_TOL
                    and abs(result["V2"] - mission["velocity"])
                    <= MISSION_VELOCITY_TOL
                    and abs(
                        single_inputs[mission["fixed_key"]]
                        - mission["fixed_value"]
                    ) <= fixed_tolerance
                    and not result["warnings"]
                )
                if is_complete:
                    st.session_state["mission_score"] += 1
                    st.session_state["mission_notice"] = (
                        f"🎉 Mission complete! Score: "
                        f"{st.session_state['mission_score']}"
                    )
                    st.session_state["mission"] = create_mission(gas, single_inputs)
                    st.rerun()

        st.subheader("Calculated results")
        metric_columns = st.columns(4)
        metric_columns[0].metric("Mass flow", f"{result['mass_flow']:.3f} kg/s")
        metric_columns[1].metric(
            "Outlet temperature", f"{result['T2']-273.15:.2f} °C"
        )
        metric_columns[2].metric("Outlet velocity", f"{result['V2']:.2f} m/s")
        metric_columns[3].metric(
            "Heat rate", f"{result['mass_flow'] * result['q'] / 1000:.2f} kW"
        )
        st.write(
            f"Inlet density: **{result['density1']:.3f} kg/m³** · "
            f"Outlet density: **{result['density2']:.3f} kg/m³** · "
            f"Applied heat: **{result['q']/1000:.2f} kJ/kg**"
        )
        show_warnings(result["warnings"])
        svg = single_flow_svg(result)
        profiles = [{
            "x1": 90,
            "x2": 610,
            "r1": max(18, math.sqrt(result["A1"] / math.pi) * 180),
            "r2": max(18, math.sqrt(result["A2"] / math.pi) * 180),
            "v1": result["V1"],
            "v2": result["V2"],
        }]
        show_animated_flow(
            svg,
            profiles,
            particle_rate(
                result["P1"], result["T1"], result["A1"], result["V1"]
            ),
            height=470,
        )

# Draws the sidebar controls and handles the logic for Multiple Mode
else:
    if st.sidebar.button("🎲 Randomize inputs", key="randomize_multiple"):
        for key, control in MULTIPLE_CONTROLS.items():
            st.session_state[f"multi_{key}"] = random_value(control)
        for index, (pressure, area) in enumerate(STAGE_DEFAULTS, start=1):
            st.session_state[f"stage_{index}_pressure"] = random_value(
                ("Pressure", 10, 1000, pressure, 1)
            )
            st.session_state[f"stage_{index}_area"] = random_value(
                ("Area", 0.01, 1.0, area, 0.01)
            )
            st.session_state[f"stage_{index}_heat"] = random_value(
                ("Heat", -500, 500, 0, 1)
            )
        st.session_state["multi_gas"] = random.choice(list(GASES))

    gas = st.sidebar.selectbox("Select gas", list(GASES), key="multi_gas")
    st.sidebar.subheader("System inlet")
    inlet_inputs = {}
    for key, control in MULTIPLE_CONTROLS.items():
        label, minimum, maximum, default, step = control
        inlet_inputs[key] = st.sidebar.slider(
            label, minimum, maximum, step=step, key=f"multi_{key}"
        )
    stage_inputs = []
    for index in range(1, 4):
        st.sidebar.subheader(f"Stage {index} outlet")
        pressure = st.sidebar.slider(
            "Pressure (kPa)", 10, 1000,
            key=f"stage_{index}_pressure",
        )
        area = st.sidebar.slider(
            "Area (m²)", 0.01, 1.0,
            step=0.01, key=f"stage_{index}_area",
        )
        heat = st.sidebar.slider(
            "Heat transfer (kJ/kg)", -500, 500,
            key=f"stage_{index}_heat",
        )
        stage_inputs.append({"pressure": pressure, "area": area, "heat": heat})

    multiple_result, error = calculate_multiple(gas, inlet_inputs, stage_inputs)
    if error:
        st.error(error)
    else:
        st.subheader("Calculated results")
        st.metric("Mass flow", f"{multiple_result['mass_flow']:.3f} kg/s")
        show_warnings(multiple_result["warnings"])
        svg = multiple_flow_svg(multiple_result)
        x_positions = (80, 260, 440, 620)
        profiles = []
        for index, stage in enumerate(multiple_result["stages"]):
            profiles.append({
                "x1": x_positions[index] if index == 0 else x_positions[index] + 5,
                "x2": x_positions[index + 1] - 5,
                "r1": max(18, math.sqrt(stage["inlet"]["A"] / math.pi) * 180),
                "r2": max(18, math.sqrt(stage["outlet"]["A"] / math.pi) * 180),
                "v1": stage["inlet"]["V"],
                "v2": stage["outlet"]["V"],
            })
        inlet = multiple_result["stations"][0]
        show_animated_flow(
            svg,
            profiles,
            particle_rate(inlet["P"], inlet["T"], inlet["A"], inlet["V"]),
            height=490,
        )
        station_rows = []
        for index, station in enumerate(multiple_result["stations"]):
            name = "Inlet" if index == 0 else (
                "Outlet" if index == 3 else f"Connection {index}"
            )
            station_rows.append({
                "Station": name,
                "Temperature (°C)": round(station["T"] - 273.15, 2),
                "Pressure (kPa)": round(station["P"] / 1000, 2),
                "Velocity (m/s)": round(station["V"], 2),
                "Area (m²)": round(station["A"], 3),
                "Density (kg/m³)": round(station["rho"], 3),
            })
        st.dataframe(station_rows, hide_index=True, width="stretch")
        stage_rows = [{
            "Stage": index,
            "Heat transfer (kJ/kg)": round(stage["heat"] / 1000, 2),
            "Heat rate (kW)": round(
                stage["mdot"] * stage["heat"] / 1000, 2
            ),
        } for index, stage in enumerate(multiple_result["stages"], start=1)]
        st.dataframe(stage_rows, hide_index=True, width="stretch")
