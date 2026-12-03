import random
import time

import tkinter as tk
from tkinter import ttk
import math

  
BG_COLOR = "#DDDDDD"       # Main background
TEXT_COLOR = "#222222"     # All text


mainMenu = True
gameMode = 0
# 1 = free-play, 2 = mission mode, 3 = multiple mode



score = 0
current_mission = None
mission_complete = False

# Tolerances for missions
MISSION_TEMP_TOL = 5 
MISSION_VELOCITY_TOL = 5 
MISSION_INPUT_TOL = 5.0
MISSION_AREA_TOL = 0.05 


# Gas properties
gases = {
    "Air": (287.0, 1005.0),
    "Nitrogen": (296.8, 1040.0),
    "Oxygen": (259.8, 918.0),
    "Hydrogen": (4124.0, 14300.0),
    "Helium": (2077.0, 5193.0),
    "Carbon Dioxide": (188.9, 844.0)
}

# More gas properties
gas_reference = {
    "Air": (132.5, 3786, 59.8, 5.3, 78.8, 59.0),
    "Nitrogen": (126.2, 3396, 63.15, 12.5, 77.36, 63.15),
    "Oxygen": (154.6, 5043, 54.36, 0.146, 90.19, 54.36),
    "Hydrogen": (33.15, 1296, 13.8, 7.04, 20.28, 14.0),
    "Helium": (5.20, 227, 2.18, 5.0, 4.22, None),
    "Carbon Dioxide": (304.13, 7377, 216.59, 517.95, 194.65, 216.59)
}

k_B = 1.380649e-23

# Molecules represented by one dot
MOLECULES_PER_DOT = 1e25

def randomize_inputs():
    sliders = [
        temp_slider,
        pressure_slider,
        speed_slider,
        area_slider,
        out_pressure_slider,
        out_area_slider,
        heat_slider
    ]

    for slider in sliders:
        minimum = float(slider.cget("from"))
        maximum = float(slider.cget("to"))
        resolution = float(slider.cget("resolution"))

        steps = round((maximum - minimum) / resolution)
        value = minimum + random.randint(0, steps) * resolution

        slider.set(value)
    
    gas_choice.set(random.choice(list(gases.keys())))
    calculate()


def display_mission():
    if current_mission is None:
        return

    m = current_mission
    tolerance = MISSION_INPUT_TOL

    if m["fixed_name"] in ("Inlet area", "Outlet area"):
        tolerance = MISSION_AREA_TOL
    mission_label.config(
        text=(
            f"Gas: {m['gas']}\n"
            f"Reach outlet temperature: "
            f"{m['temperature']:.1f} °C "
            f"(±{MISSION_TEMP_TOL:g} °C)\n"
            f"Reach outlet velocity: "
            f"{m['velocity']:.1f} m/s "
            f"(±{MISSION_VELOCITY_TOL:g} m/s)\n"
            f"Keep {m['fixed_name']} at "
            f"{m['fixed_value']:.2f} "
            f"(±{tolerance:g})\n\n"
            f"Move input sliders to achieve the requirements without warnings to score!"
        )
    )

    score_label.config(text=f"Score: {score}")

def check_mission(T2, V2, warnings):
    global score

    if gameMode != 2 or current_mission is None:
        return

    if warnings:
        return

    m = current_mission

    correct_gas = gas_choice.get() == m["gas"]

    correct_temp = (
        abs((T2 - 273.15) - m["temperature"])
        <= MISSION_TEMP_TOL
    )

    correct_velocity = (
        abs(V2 - m["velocity"])
        <= MISSION_VELOCITY_TOL
    )
    
    slider = mission_sliders[m["fixed_name"]]
    resolution = float(slider.cget("resolution"))

    tolerance = MISSION_INPUT_TOL

    if m["fixed_name"] in ("Inlet area", "Outlet area"):
        tolerance = MISSION_AREA_TOL

    correct_fixed = (
        abs(slider.get() - m["fixed_value"])
        <= max(tolerance, resolution / 2)
    )

    if not all((
        correct_gas,
        correct_temp,
        correct_velocity,
        correct_fixed
    )):
        return
    score += 1

    mission_status.config(
        text=f"🎉 Mission complete! Score: {score}"
    )

    generate_mission()


def show_error(message):
    canvas.delete("cone")
    canvas.delete("particle")
    canvas.delete("error")

    particles.clear()

    canvas.create_text(
        310, 220,
        text=message,
        fill="red",
        font=("Arial", 16, "bold"),
        justify="center",
        width=500,
        tags="error"
    )

def update_warnings(warnings):
    if not warnings:
        warning_label.config(
            text="✓ No realism warnings detected.",
            fg="green"
        )
        return

    message = "\n\n".join(
        f"⚠ {warning}" for warning in warnings
    )

    warning_label.config(
        text=message,
        fg="#b45309"
    )


def generate_mission():
    global current_mission

    sliders = {
        "T1": temp_slider,
        "P1": pressure_slider,
        "V1": speed_slider,
        "A1": area_slider,
        "P2": out_pressure_slider,
        "A2": out_area_slider,
        "q": heat_slider
    }

    for attempt in range(2000):
        gas = random.choice(list(gases))
        values = {
            key: random_slider_value(slider)
            for key, slider in sliders.items()
        }

        state = mission_physics(
            gas,
            values["T1"], values["P1"],
            values["V1"], values["A1"],
            values["P2"], values["A2"],
            values["q"]
        )

        if state is None:
            continue

        T1, P1, V1, T2, P2, V2, A1, A2 = state
        if V2 > 120:
            continue
        if check_realism(gas, T1, P1, V1, T2, P2, V2, A1, A2):
            continue

        # Avoid generating a mission already solved by current settings
        current_T2 = None
        if gas_choice.get() == gas:
            current_state = mission_physics(
                gas,
                temp_slider.get(),
                pressure_slider.get(),
                speed_slider.get(),
                area_slider.get(),
                out_pressure_slider.get(),
                out_area_slider.get(),
                heat_slider.get()
            )
            if current_state is not None:
                current_T2 = current_state[3] - 273.15

        if current_T2 is not None:
            same_temp = abs(current_T2 - (T2 - 273.15)) <= MISSION_TEMP_TOL
            same_velocity = abs(
                current_state[5] - V2
            ) <= MISSION_VELOCITY_TOL

            if same_temp and same_velocity:
                continue

        fixed_name = random.choice(list(mission_sliders))
        fixed_slider = mission_sliders[fixed_name]

        fixed_key = next(
            key for key, slider in sliders.items()
            if slider is fixed_slider
        )

        current_mission = {
            "gas": gas,
            "temperature": T2 - 273.15,
            "velocity": V2,
            "fixed_name": fixed_name,
            "fixed_key": fixed_key,
            "fixed_value": values[fixed_key],
            "solution": values
        }

        display_mission()
        return

    current_mission = None
    mission_label.config(
        text="Could not generate a warning-free mission.\nTry expanding the slider ranges."
    )

def mission_physics(gas, T1_C, P1_kPa, V1, A1, P2_kPa, A2, q_kJ):
    R, cp = gases[gas]

    T1 = T1_C + 273.15
    P1 = P1_kPa * 1000
    P2 = P2_kPa * 1000
    q = q_kJ * 1000

    if min(T1, P1, P2, A1, A2) <= 0 or V1 <= 0:
        return None

    rho1 = P1 / (R * T1)
    mdot = rho1 * A1 * V1

    k = mdot * R / (P2 * A2)
    a = 0.5 * k**2
    b = cp
    c = -cp*T1 - 0.5*V1**2 - q

    discriminant = b*b - 4*a*c

    if discriminant < 0:
        return None

    T2 = (-2*c) / (b + math.sqrt(discriminant))

    if T2 <= 0:
        return None

    rho2 = P2 / (R*T2)
    V2 = mdot / (rho2*A2)

    return T1, P1, V1, T2, P2, V2, A1, A2


def random_slider_value(slider):
    minimum = float(slider.cget("from"))
    maximum = float(slider.cget("to"))
    step = float(slider.cget("resolution"))

    steps = int((maximum - minimum) / step)
    return round(minimum + random.randint(0, steps) * step, 6)



def check_realism(gas, T1, P1, V1, T2, P2, V2, A1, A2):
    warnings = []

    R, cp = gases[gas]
    Tc, Pc, Tt, Pt, Tb, Tm = gas_reference[gas]

    # Phase change screening
    for name, T, P in [("Inlet", T1, P1), ("Outlet", T2, P2)]:
        if T <= 0:
            warnings.append(f"{name}: Invalid absolute temperature.")
            continue

        # Approximate saturation curve for pure gases
        if gas == "Air":
            if T < 90:
                warnings.append(
                    f"{name}: Air may partially condense or freeze. "
                    "Mixture phase behavior is not modeled."
                )

        elif gas == "Helium":
            if T < Tc and P < Pc:
                warnings.append(
                    f"{name}: Helium may be in a liquid-vapor region. "
                    "A helium-specific phase model is needed."
                )

        elif T < Tt:
            warnings.append(
                f"{name}: Temperature is below the triple point. "
                "Solid formation or sublimation may be relevant."
            )

        elif T < Tc:
            # Estimate saturation pressure using a fitted Clausius-Clapeyron relation between triple and critical reference points
            slope = (
                math.log(Pc / Pt) /
                (1 / Tt - 1 / Tc)
            )

            Psat = Pt * math.exp(
                slope * (1 / Tt - 1 / T)
            )

            if P > Psat:
                warnings.append(
                    f"{name}: Possible condensation. "
                    f"P = {P/1000:.1f} kPa, "
                    f"estimated Psat = {Psat/1000:.1f} kPa."
                )

    # Mach number
    gamma = cp / (cp - R)

    a1 = math.sqrt(gamma * R * T1)
    a2 = math.sqrt(gamma * R * T2)

    M1 = abs(V1) / a1
    M2 = abs(V2) / a2

    for name, M in [("Inlet", M1), ("Outlet", M2)]:
        if M >= 1:
            warnings.append(
                f"{name}: Sonic/supersonic flow "
                f"(Mach {M:.2f}). Choking may occur."
            )
        elif M >= 0.8:
            warnings.append(
                f"{name}: High subsonic flow "
                f"(Mach {M:.2f}). Compressibility is important."
            )

    # Ideal-gas approximation
    for name, T, P in [("Inlet", T1, P1), ("Outlet", T2, P2)]:
        Tr = T / Tc
        Pr = P / (Pc * 1000)

        if Tr < 1.2 and Pr > 0.1:
            warnings.append(
                f"{name}: Near critical conditions "
                f"(Tr={Tr:.2f}, Pr={Pr:.2f}). "
                "Ideal-gas behavior may be inaccurate."
            )
        elif Pr > 0.5:
            warnings.append(
                f"{name}: Elevated reduced pressure "
                f"(Pr={Pr:.2f}). Consider real-gas properties."
            )

    # Diffuser flow separation
    if A2 > A1:
        r1 = math.sqrt(A1 / math.pi)
        r2 = math.sqrt(A2 / math.pi)

        # cone length (meters)
        cone_length = 1.0

        half_angle = math.degrees(
            math.atan((r2 - r1) / cone_length)
        )

        if half_angle > 7:
            warnings.append(
                f"Diffuser: Expansion half-angle "
                f"{half_angle:.1f}°. Flow separation risk "
                "may be elevated."
            )

    return warnings

def calculate(value=None):
    R, cp = gases[gas_choice.get()]

    # Inlet conditions
    T1 = temp_slider.get() + 273.15
    P1 = pressure_slider.get() * 1000
    V1 = speed_slider.get()
    A1 = area_slider.get()

    # Outlet settings
    P2 = out_pressure_slider.get() * 1000
    A2 = out_area_slider.get()

    # Heat added or removed
    q = heat_slider.get() * 1000

    # Inlet density and mass flow
    rho1 = P1 / (R * T1)
    mdot = rho1 * A1 * V1

    # Molecular number density (molecules/m³)
    n1 = P1 / (k_B * T1)

    # Number of molecules entering per second
    molecules_per_second = n1 * A1 * V1

    # Convert molecular flow into visible dots per second
    dots_per_second = molecules_per_second / MOLECULES_PER_DOT

    # Continuity and energy equation:
    # V2 = mdot * R * T2 / (P2 * A2)
    # cp*(T2-T1) + (V2²-V1²)/2 = q

    k = mdot * R / (P2 * A2)
    a = 0.5 * k**2
    b = cp
    c = -cp*T1 - 0.5*V1**2 - q

    # Solve quadratic for actual outlet temperature
    discriminant = b**2 - 4*a*c

    if discriminant < 0:
        result.config(
            text="Invalid conditions: No real outlet temperature solution."
        )
        
        show_error("INVALID FLOW CONDITIONS\nNo real outlet temperature solution.")

        flow_state["V1"] = 0
        flow_state["V2"] = 0

        canvas.delete("particle")
        particles.clear()
        canvas.delete("cone")
        update_warnings([
            "Cannot evaluate realism: invalid outlet state."
        ])
        return

    T2 = (-2*c) / (b + math.sqrt(discriminant))

    if T2 <= 0:
        result.config(
            text="Invalid conditions: Outlet temperature below absolute zero."
        )

        show_error("INVALID FLOW CONDITIONS\nOutlet temperature below absolute zero.")

        flow_state["V1"] = 0
        flow_state["V2"] = 0

        canvas.delete("particle")
        particles.clear()
        canvas.delete("cone")
        update_warnings([
            "Cannot evaluate realism: invalid outlet state."
        ])
        return

    rho2 = P2 / (R * T2)
    V2 = mdot / (rho2 * A2)
    n2 = P2 / (k_B * T2)

    warnings = check_realism(
        gas_choice.get(),
        T1, P1, V1,
        T2, P2, V2,
        A1, A2
    )

    update_warnings(warnings)
    if gameMode == 2:
        check_mission(T2, V2, warnings)
    result.config(text=(
        f"Gas: {gas_choice.get()}\n"
        f"Mass Flow: {mdot:.3f} kg/s\n"
        f"Inlet Density: {rho1:.3f} kg/m³\n"
        f"Outlet Density: {rho2:.3f} kg/m³\n\n"
        f"Outlet Temp: {T2-273.15:.2f} °C\n"
        f"Outlet Velocity: {V2:.2f} m/s\n\n"
        f"Applied Heat: {q/1000:.2f} kJ/kg\n"
        f"Total Heat Rate: {mdot*q/1000:.2f} kW"
    ))

    flow_state.update({
        "multiple": False,
        "segments": [],
        "A1": A1,
        "A2": A2,
        "V1": V1,
        "V2": V2,
        "dots_per_second": dots_per_second
    })

    draw_cone(A1, A2, V1, V2, q, T1, T2)


def solve_stage(gas, T1, P1, V1, A1, P2, A2, q):
    R, cp = gases[gas]
    rho1 = P1 / (R * T1)
    mdot = rho1 * A1 * V1

    k = mdot * R / (P2 * A2)
    a = 0.5 * k**2
    b = cp
    c = -cp*T1 - 0.5*V1**2 - q
    discriminant = b**2 - 4*a*c

    if discriminant < 0:
        return None

    T2 = (-2*c) / (b + math.sqrt(discriminant))
    if T2 <= 0:
        return None

    rho2 = P2 / (R * T2)
    V2 = mdot / (rho2 * A2)
    return T2, P2, V2, A2, mdot


def calculate_multiple(value=None):
    gas = multiple_gas_choice.get()
    R, _ = gases[gas]
    stations = [{
        "T": multiple_temp_slider.get() + 273.15,
        "P": multiple_pressure_slider.get() * 1000,
        "V": multiple_speed_slider.get(),
        "A": multiple_area_slider.get(),
        "rho": (
            multiple_pressure_slider.get() * 1000
            / (R * (multiple_temp_slider.get() + 273.15))
        )
    }]
    stages = []
    warnings = []

    for index, controls in enumerate(multiple_stage_sliders, start=1):
        inlet = stations[-1]
        P2 = controls["pressure"].get() * 1000
        A2 = controls["area"].get()
        q = controls["heat"].get() * 1000
        outlet = solve_stage(
            gas, inlet["T"], inlet["P"], inlet["V"], inlet["A"],
            P2, A2, q
        )

        if outlet is None:
            multiple_result.config(
                text=f"Invalid conditions in Stage {index}: "
                     "No positive outlet temperature solution."
            )
            show_error(
                f"INVALID FLOW CONDITIONS\n"
                f"Stage {index} has no positive outlet temperature solution."
            )
            flow_state.update({
                "multiple": True,
                "segments": [],
                "dots_per_second": 0,
                "V1": 0,
                "V2": 0
            })
            particles.clear()
            canvas.delete("particle")
            canvas.delete("cone")
            update_warnings([
                f"Cannot evaluate realism: invalid outlet state in Stage {index}."
            ])
            return

        T2, P2, V2, A2, mdot = outlet
        outlet_state = {
            "T": T2,
            "P": P2,
            "V": V2,
            "A": A2,
            "rho": P2 / (R * T2)
        }
        warnings.extend(
            f"Stage {index} — {warning}"
            for warning in check_realism(
                gas,
                inlet["T"], inlet["P"], inlet["V"],
                T2, P2, V2, inlet["A"], A2
            )
        )
        stages.append({
            "inlet": inlet,
            "outlet": outlet_state,
            "heat": q,
            "mdot": mdot
        })
        stations.append(outlet_state)

    update_warnings(warnings)

    inlet = stations[0]
    mdot = stages[0]["mdot"]
    density = inlet["rho"]
    molecules_per_second = (
        inlet["P"] / (k_B * inlet["T"]) * inlet["A"] * inlet["V"]
    )
    dots_per_second = molecules_per_second / MOLECULES_PER_DOT

    station_results = []
    for index, station in enumerate(stations):
        name = "Inlet" if index == 0 else (
            "Outlet" if index == len(stations) - 1 else f"Connection {index}"
        )
        station_results.append(
            f"{name}: T={station['T']-273.15:.2f} °C, "
            f"P={station['P']/1000:.2f} kPa, "
            f"V={station['V']:.2f} m/s, "
            f"A={station['A']:.3f} m², "
            f"ρ={station['rho']:.3f} kg/m³"
        )

    stage_results = [
        f"Stage {index}: q={stage['heat']/1000:.2f} kJ/kg, "
        f"heat rate={stage['mdot']*stage['heat']/1000:.2f} kW"
        for index, stage in enumerate(stages, start=1)
    ]
    multiple_result.config(
        text=(
            f"Gas: {gas}\n"
            f"Mass Flow: {mdot:.3f} kg/s\n"
            f"Inlet Density: {density:.3f} kg/m³\n\n"
            + "\n".join(station_results)
            + "\n\n"
            + "\n".join(stage_results)
        )
    )

    segments = []
    node_x = [78, 230, 390, 542]
    for index, stage in enumerate(stages):
        segments.append({
            **stage,
            "x_start": node_x[index] if index == 0 else node_x[index] + 5,
            "x_end": node_x[index + 1] - 5
        })

    flow_state.update({
        "multiple": True,
        "segments": segments,
        "A1": inlet["A"],
        "A2": stations[-1]["A"],
        "V1": inlet["V"],
        "V2": stations[-1]["V"],
        "dots_per_second": dots_per_second
    })
    draw_multiple_flow(stations, stages, node_x)



def temp_to_color(temp):
    # Temperature in Celsius
    t = max(0, min(1, temp / 500))

    red = int(255 * t)
    green = 30
    blue = int(255 * (1 - t))

    return f"#{red:02x}{green:02x}{blue:02x}"


# Particle animation settings
particles = []
particle_limit = 5000
spawn_rate = 2.5
spawn_accumulator = 0
last_frame = time.perf_counter()

# Current flow conditions
flow_state = {
    "multiple": False,
    "segments": [],
    "A1": 0.1,
    "A2": 0.05,
    "V1": 20,
    "V2": 80
}

def visual_speed(v):
    return 15 +1.5*v


def multiple_profile(x, segments):
    previous_outlet = None
    for segment in segments:
        if x < segment["x_start"]:
            state = previous_outlet or segment["inlet"]
            return max(12, math.sqrt(state["A"] / math.pi) * 180), state["V"]

        if x <= segment["x_end"]:
            fraction = (x - segment["x_start"]) / (
                segment["x_end"] - segment["x_start"]
            )
            inlet = segment["inlet"]
            outlet = segment["outlet"]
            inlet_radius = math.sqrt(inlet["A"] / math.pi) * 180
            outlet_radius = math.sqrt(outlet["A"] / math.pi) * 180
            radius = max(
                12,
                inlet_radius + (outlet_radius - inlet_radius) * fraction
            )
            velocity = inlet["V"] + (outlet["V"] - inlet["V"]) * fraction
            return radius, velocity

        previous_outlet = segment["outlet"]

    state = previous_outlet
    return max(12, math.sqrt(state["A"] / math.pi) * 180), state["V"]


def update_particles():
    global last_frame, spawn_accumulator

    now = time.perf_counter()
    dt = min(now - last_frame, 0.05)
    last_frame = now

    A1 = flow_state["A1"]
    A2 = flow_state["A2"]
    V1 = flow_state["V1"]
    V2 = flow_state["V2"]

    multiple = flow_state.get("multiple", False)
    segments = flow_state.get("segments", [])
    x1 = segments[0]["x_start"] if multiple and segments else 100
    x2 = segments[-1]["x_end"] if multiple and segments else 520
    cy = 200

    r1 = max(12, math.sqrt(A1 / math.pi) * 180)
    r2 = max(12, math.sqrt(A2 / math.pi) * 180)

    # Spawn rate proportional to molecular flow
    if not multiple or segments:
        spawn_accumulator += flow_state["dots_per_second"] * dt

    while (
        spawn_accumulator >= 1
        and len(particles) < particle_limit
        and (not multiple or segments)
    ):
        offset = random.uniform(-0.95, 0.95)
        xoffset = random.uniform(-10, 10)

        particle_id = canvas.create_oval(
            0, 0, 0, 0,
            fill="#DDDDDD",
            outline="",
            tags="particle"
        )

        particles.append({
            "id": particle_id,
            "x": x1+xoffset,
            "offset": offset
        })

        spawn_accumulator -= 1

    # Move existing particles
    for p in particles[:]:
        if multiple:
            if not segments:
                canvas.delete(p["id"])
                particles.remove(p)
                continue

            radius, velocity = multiple_profile(p["x"], segments)
            p["x"] += visual_speed(velocity) * dt
            if p["x"] >= x2:
                canvas.delete(p["id"])
                particles.remove(p)
                continue
            radius, _ = multiple_profile(p["x"], segments)
            y = cy + p["offset"] * radius
            size = 2.5
            canvas.coords(
                p["id"],
                p["x"] - size,
                y - size,
                p["x"] + size,
                y + size
            )
            continue

        fraction = (p["x"] - x1) / (x2 - x1)
        fraction = max(0, min(1, fraction))

        smooth = fraction * fraction * (3 - 2 * fraction)
        velocity = V1 + (V2 - V1) * smooth

        speed = visual_speed(velocity)

        p["x"] += speed * dt

        fraction = (p["x"] - x1) / (x2 - x1)

        if fraction >= 1:
            canvas.delete(p["id"])
            particles.remove(p)
            continue

        radius = r1 + (r2 - r1) * fraction

        # Keep particles within cone
        y = cy + p["offset"] * radius

        size = 2.5

        canvas.coords(
            p["id"],
            p["x"] - size,
            y - size,
            p["x"] + size,
            y + size
        )

    # Keep particles above the gradient
    canvas.tag_raise("particle")
    canvas.tag_raise("error")
    canvas.after(16, update_particles)



def draw_cone(A1, A2, V1, V2, q, T1, T2):
    canvas.delete("cone")
    canvas.delete("error")

    
    width = 620
    cy = 200
    x1 = 100
    x2 = 520

    # Radius proportional to sqrt(area)
    r1 = math.sqrt(A1 / math.pi) * 180
    r2 = math.sqrt(A2 / math.pi) * 180

    # Scale up for visibility
    r1 = max(12, r1)
    r2 = max(12, r2)



    # Temperature colors
    color1 = temp_to_color(T1 - 273.15)
    color2 = temp_to_color(T2 - 273.15)

    # Convert hex colors to RGB
    rgb1 = [int(color1[i:i+2], 16) for i in (1, 3, 5)]
    rgb2 = [int(color2[i:i+2], 16) for i in (1, 3, 5)]

    # Draw cone as thin colored strips
    steps = 150

    for i in range(steps):
        fraction1 = i / steps
        fraction2 = (i + 1) / steps

        xa = x1 + (x2 - x1) * fraction1
        xb = x1 + (x2 - x1) * fraction2

        ra = r1 + (r2 - r1) * fraction1
        rb = r1 + (r2 - r1) * fraction2

        rgb = [
            int(rgb1[j] + (rgb2[j] - rgb1[j]) * fraction1)
            for j in range(3)
        ]

        color = "#{:02x}{:02x}{:02x}".format(*rgb)

        canvas.create_polygon(
            xa, cy-ra,
            xb+1, cy-rb,
            xb+1, cy+rb,
            xa, cy+ra,
            fill=color,
            outline=color,
            tags="cone"
        )

    # Cone outline
    canvas.create_polygon(
        x1, cy-r1,
        x2, cy-r2,
        x2, cy+r2,
        x1, cy+r1,
        fill="",
        outline="black",
        width=2,
        tags="cone"
    )



    # Inlet label
    canvas.create_text(
        x1, cy+r1+45,
        text=(
            f"INLET\n"
            f"T = {T1-273.15:.1f} °C\n"
            f"A = {A1:.3f} m²\n"
            f"V = {V1:.1f} m/s"
        ),
        font=("Arial", 11),
        justify="center",
        fill = TEXT_COLOR,
        tags="cone"

    )

    # Outlet label
    canvas.create_text(
        x2, cy+r2+45,
        text=(
            f"OUTLET\n"
            f"T = {T2-273.15:.1f} °C\n"
            f"A = {A2:.3f} m²\n"
            f"V = {V2:.1f} m/s"
        ),
        font=("Arial", 11),
        justify="center",
        fill = TEXT_COLOR,
        tags="cone"

    )

    # Heat transfer indication
    if q > 0:
        heat_text = f"HEATING: +{q/1000:.1f} kJ/kg"
        heat_color = "red"
        heat_arrow = tk.LAST
    elif q < 0:
        heat_text = f"COOLING: {q/1000:.1f} kJ/kg"
        heat_color = "blue"
        heat_arrow = tk.FIRST
    else:
        heat_text = "ADIABATIC: q = 0"
        heat_color = "gray"
        heat_arrow = None

    canvas.create_text(
        310, 30,
        text=heat_text,
        font=("Arial", 14, "bold"),
        fill=heat_color,
        tags="cone"
    )

    if heat_arrow:
        canvas.create_line(
            310, 60,
            310, 120,
            arrow=heat_arrow,
            fill=heat_color,
            width=4,
            tags="cone"
        )

    canvas.create_text(
        310, 400,
        text="Single Stream Steady Flow System",
        font=("Arial", 14, "bold"),
        fill=TEXT_COLOR,
        tags="cone"
    )


def draw_multiple_flow(stations, stages, node_x):
    canvas.delete("cone")
    canvas.delete("error")
    cy = 200

    def radius(area):
        return max(12, math.sqrt(area / math.pi) * 180)

    def rgb_for_temp(temp):
        color = temp_to_color(temp - 273.15)
        return [int(color[i:i+2], 16) for i in (1, 3, 5)]

    for index, stage in enumerate(stages):
        inlet = stage["inlet"]
        outlet = stage["outlet"]
        x1 = node_x[index] if index == 0 else node_x[index] + 5
        x2 = node_x[index + 1] - 5
        r1 = radius(inlet["A"])
        r2 = radius(outlet["A"])
        rgb1 = rgb_for_temp(inlet["T"])
        rgb2 = rgb_for_temp(outlet["T"])
        steps = max(1, int((x2 - x1) / 2))

        for strip in range(steps):
            fraction1 = strip / steps
            fraction2 = (strip + 1) / steps
            xa = x1 + (x2 - x1) * fraction1
            xb = x1 + (x2 - x1) * fraction2
            ra = r1 + (r2 - r1) * fraction1
            rb = r1 + (r2 - r1) * fraction2
            color_rgb = [
                int(rgb1[channel] + (rgb2[channel] - rgb1[channel]) * fraction1)
                for channel in range(3)
            ]
            color = "#{:02x}{:02x}{:02x}".format(*color_rgb)
            canvas.create_polygon(
                xa, cy-ra,
                xb+1, cy-rb,
                xb+1, cy+rb,
                xa, cy+ra,
                fill=color,
                outline=color,
                tags="cone"
            )

        canvas.create_polygon(
            x1, cy-r1,
            x2, cy-r2,
            x2, cy+r2,
            x1, cy+r1,
            fill="",
            outline="black",
            width=2,
            tags="cone"
        )

        heat_kj = stage["heat"] / 1000
        if heat_kj > 0:
            heat_text, heat_color, arrow = f"S{index+1}: +{heat_kj:.1f} kJ/kg", "red", tk.LAST
        elif heat_kj < 0:
            heat_text, heat_color, arrow = f"S{index+1}: {heat_kj:.1f} kJ/kg", "blue", tk.FIRST
        else:
            heat_text, heat_color, arrow = f"S{index+1}: q = 0", "gray", None

        center_x = (node_x[index] + node_x[index + 1]) / 2
        canvas.create_text(
            center_x, 24,
            text=heat_text,
            font=("Arial", 9, "bold"),
            fill=heat_color,
            tags="cone"
        )
        if arrow:
            canvas.create_line(
                center_x, 42,
                center_x, 82,
                arrow=arrow,
                fill=heat_color,
                width=3,
                tags="cone"
            )

    for index in range(len(stages) - 1):
        x1 = node_x[index + 1] - 5
        x2 = node_x[index + 1] + 5
        station = stations[index + 1]
        r = radius(station["A"])
        color_rgb = rgb_for_temp(station["T"])
        color = "#{:02x}{:02x}{:02x}".format(*color_rgb)
        canvas.create_rectangle(
            x1, cy-r, x2, cy+r,
            fill=color,
            outline="black",
            width=2,
            tags="cone"
        )

    for index, station in enumerate(stations):
        name = "INLET" if index == 0 else (
            "OUTLET" if index == len(stations) - 1 else f"CONNECTION {index}"
        )
        canvas.create_text(
            node_x[index], cy + radius(station["A"]) + 55,
            text=(
                f"{name}\n"
                f"T = {station['T']-273.15:.1f} °C\n"
                f"P = {station['P']/1000:.1f} kPa\n"
                f"V = {station['V']:.1f} m/s\n"
                f"A = {station['A']:.3f} m²\n"
                f"ρ = {station['rho']:.3f} kg/m³"
            ),
            font=("Arial", 9),
            justify="center",
            fill=TEXT_COLOR,
            width=150,
            tags="cone"
        )

    canvas.create_text(
        310, 425,
        text="Three-Stage Steady Flow System",
        font=("Arial", 13, "bold"),
        fill=TEXT_COLOR,
        tags="cone"
    )


# GUI

root = tk.Tk()
root.configure(bg=BG_COLOR)

root.option_add("*Background", BG_COLOR)
root.option_add("*Foreground", TEXT_COLOR)
root.option_add("*highlightBackground", BG_COLOR)

root.title("Steady Flow Simulator")
root.geometry("1100x850")

# Left panel

left_container = tk.Frame(root, width=440)
left_container.pack(side="left", fill="y", padx=10, pady=10)
left_container.pack_propagate(False)

scroll_canvas = tk.Canvas(left_container, highlightthickness=0)
scrollbar = ttk.Scrollbar(
    left_container,
    orient="vertical",
    command=scroll_canvas.yview
)

scroll_canvas.configure(yscrollcommand=scrollbar.set)

scrollbar.pack(side="right", fill="y")
scroll_canvas.pack(side="left", fill="both", expand=True)

left_frame = tk.Frame(scroll_canvas)
multiple_frame = tk.Frame(scroll_canvas)

window_id = scroll_canvas.create_window(
    (0, 0),
    window=left_frame,
    anchor="nw"
)

def update_scroll_region(event):
    scroll_canvas.configure(
        scrollregion=scroll_canvas.bbox("all")
    )

def resize_content(event):
    scroll_canvas.itemconfigure(
        window_id,
        width=event.width
    )

left_frame.bind("<Configure>", update_scroll_region)
multiple_frame.bind("<Configure>", update_scroll_region)
scroll_canvas.bind("<Configure>", resize_content)


# Right panel
right_frame = tk.Frame(root)
right_frame.pack(
    side="right",
    fill="both",
    expand=True,
    padx=20,
    pady=10
)

tk.Label(
    left_frame,
    text="STEADY FLOW CONTROLS",
    font=("Arial", 15, "bold")
).pack(pady=5)



randomize_button = tk.Button(
    left_frame,
    text="Randomize Inputs", padx=20, pady=10,
    command=randomize_inputs
)
randomize_button.pack(pady=15)



tk.Label(left_frame, text="Select Gas").pack()

gas_choice = ttk.Combobox(
    left_frame,
    values=list(gases.keys()),
    state="readonly"
)
gas_choice.set("Air")
gas_choice.pack(pady=5)
gas_choice.bind("<<ComboboxSelected>>", calculate)


def add_slider(label, minimum, maximum, default, resolution=1):
    tk.Label(left_frame, text=label).pack()

    slider = tk.Scale(
        left_frame,
        from_=minimum,
        to=maximum,
        resolution=resolution,
        orient="horizontal",
        length=350,
        command=calculate
    )
    slider.set(default)
    slider.pack(pady=1)
    return slider


tk.Label(
    left_frame,
    text="INLET",
    font=("Arial", 12, "bold")
).pack(pady=8)

temp_slider = add_slider(
    "Temperature (°C)", 0, 500, 25
)
pressure_slider = add_slider(
    "Pressure (kPa)", 50, 1000, 200
)
speed_slider = add_slider(
    "Velocity (m/s)", 0, 200, 20
)
area_slider = add_slider(
    "Area (m²)", 0.01, 1, 0.1, 0.01
)

tk.Label(
    left_frame,
    text="OUTLET",
    font=("Arial", 12, "bold")
).pack(pady=8)

out_pressure_slider = add_slider(
    "Pressure (kPa)", 10, 1000, 100
)
out_area_slider = add_slider(
    "Area (m²)", 0.01, 1, 0.05, 0.01
)

tk.Label(
    left_frame,
    text="ENERGY TRANSFER",
    font=("Arial", 12, "bold")
).pack(pady=8)

heat_slider = add_slider(
    "Heat Transfer (kJ/kg)", -500, 500, 0
)

tk.Label(
    left_frame,
    text="CALCULATED RESULTS",
    font=("Arial", 12, "bold")
).pack(pady=10)

result = tk.Label(
    left_frame,
    text="",
    font=("Arial", 11),
    justify="left"
)
result.pack(pady=5)


def add_multiple_slider(label, minimum, maximum, default, resolution=1):
    tk.Label(multiple_frame, text=label).pack()

    slider = tk.Scale(
        multiple_frame,
        from_=minimum,
        to=maximum,
        resolution=resolution,
        orient="horizontal",
        length=350,
        command=calculate_multiple
    )
    slider.set(default)
    slider.pack(pady=1)
    return slider


tk.Label(
    multiple_frame,
    text="THREE-STAGE FLOW CONTROLS",
    font=("Arial", 15, "bold")
).pack(pady=5)

multiple_randomize_button = tk.Button(
    multiple_frame,
    text="Randomize Inputs", padx=20, pady=10,
    command=lambda: randomize_multiple_inputs()
)
multiple_randomize_button.pack(pady=15)

tk.Label(multiple_frame, text="Select Gas").pack()
multiple_gas_choice = ttk.Combobox(
    multiple_frame,
    values=list(gases.keys()),
    state="readonly"
)
multiple_gas_choice.set("Air")
multiple_gas_choice.pack(pady=5)
multiple_gas_choice.bind("<<ComboboxSelected>>", calculate_multiple)

tk.Label(
    multiple_frame,
    text="SYSTEM INLET",
    font=("Arial", 12, "bold")
).pack(pady=8)

multiple_temp_slider = add_multiple_slider("Temperature (°C)", 0, 500, 25)
multiple_pressure_slider = add_multiple_slider("Pressure (kPa)", 50, 1000, 200)
multiple_speed_slider = add_multiple_slider("Velocity (m/s)", 0, 200, 20)
multiple_area_slider = add_multiple_slider(
    "Area (m²)", 0.01, 1, 0.1, 0.01
)

multiple_stage_sliders = []
for stage_number, defaults in enumerate(
    ((150, 0.08), (100, 0.06), (100, 0.05)),
    start=1
):
    tk.Label(
        multiple_frame,
        text=f"STAGE {stage_number} OUTLET",
        font=("Arial", 12, "bold")
    ).pack(pady=8)
    multiple_stage_sliders.append({
        "pressure": add_multiple_slider(
            "Pressure (kPa)", 10, 1000, defaults[0]
        ),
        "area": add_multiple_slider(
            "Area (m²)", 0.01, 1, defaults[1], 0.01
        ),
        "heat": add_multiple_slider(
            "Heat Transfer (kJ/kg)", -500, 500, 0
        )
    })

tk.Label(
    multiple_frame,
    text="CALCULATED RESULTS",
    font=("Arial", 12, "bold")
).pack(pady=10)

multiple_result = tk.Label(
    multiple_frame,
    text="",
    font=("Arial", 10),
    justify="left",
    wraplength=380
)
multiple_result.pack(pady=5)


def randomize_multiple_inputs():
    sliders = [
        multiple_temp_slider,
        multiple_pressure_slider,
        multiple_speed_slider,
        multiple_area_slider
    ]
    for stage in multiple_stage_sliders:
        sliders.extend(stage.values())

    for slider in sliders:
        slider.set(random_slider_value(slider))

    multiple_gas_choice.set(random.choice(list(gases.keys())))
    calculate_multiple()




tk.Label(
    right_frame,
    text="FLOW VISUALIZATION",
    font=("Arial", 16, "bold")
).pack(pady=10)



mission_sliders = {
    "Inlet temperature": temp_slider,
    "Inlet pressure": pressure_slider,
    "Inlet speed": speed_slider,
    "Inlet area": area_slider,
    "Outlet area": out_area_slider,
    "Heat input": heat_slider
}


# Physical realism warning panel
warning_frame = tk.LabelFrame(
    right_frame,
    text="Physical Realism Warnings",
    font=("Arial", 12, "bold"),
    padx=12,
    pady=10
)
warning_frame.pack(fill="x", padx=10, pady=10)

warning_label = tk.Label(
    warning_frame,
    text="Checking flow conditions...",
    font=("Arial", 10),
    justify="left",
    anchor="w",
    wraplength=550
)
warning_label.pack(fill="x")


canvas = tk.Canvas(
    right_frame,
    width=620,
    height=440,
    bg=BG_COLOR,
    highlightthickness=1,
    highlightbackground="gray"
)
canvas.pack(pady=20)


mission_frame = tk.LabelFrame(
    right_frame,
    text="Mission Mode",
    bg=BG_COLOR,
    fg=TEXT_COLOR,
    font=("Arial", 12, "bold"),
    padx=12,
    pady=10
)

score_label = tk.Label(
    mission_frame,
    text="Score: 0",
    bg=BG_COLOR,
    fg=TEXT_COLOR,
    font=("Arial", 13, "bold")
)
score_label.pack(anchor="w")

mission_label = tk.Label(
    mission_frame,
    text="",
    bg=BG_COLOR,
    fg=TEXT_COLOR,
    font=("Arial", 11),
    justify="left",
    wraplength=500
)
mission_label.pack(anchor="w", pady=8)

mission_status = tk.Label(
    mission_frame,
    text="",
    bg=BG_COLOR,
    fg="green",
    font=("Arial", 11, "bold")
)
mission_status.pack(anchor="w")


def reset_particles():
    global spawn_accumulator
    canvas.delete("particle")
    particles.clear()
    spawn_accumulator = 0


def show_control_panel(frame):
    scroll_canvas.itemconfigure(window_id, window=frame)
    scroll_canvas.update_idletasks()
    scroll_canvas.configure(scrollregion=scroll_canvas.bbox("all"))


def freeplayon():
    global gameMode, mainMenu
    gameMode = 1
    mainMenu = False
    show_control_panel(left_frame)
    reset_particles()
    menuOverlay.place_forget()
    calculate()


def missionon():
    global gameMode, mainMenu
    gameMode = 2
    show_control_panel(left_frame)
    reset_particles()
    mission_frame.pack(fill="x", padx=10, pady=10)
    mission_status.config(text="")
    generate_mission()
    mainMenu = False
    menuOverlay.place_forget()


def multipleon():
    global gameMode, mainMenu
    gameMode = 3
    mainMenu = False
    show_control_panel(multiple_frame)
    reset_particles()
    menuOverlay.place_forget()
    calculate_multiple()


    
if mainMenu:
    menuOverlay = tk.Frame(root, bg=BG_COLOR)
    #  place(relwidth=1, relheight=1) to stretch across 100% of parent width and height
    menuOverlay.place(relx=0, rely=0, relwidth=1, relheight=1.0)
    lbl = tk.Label(menuOverlay, text="Alan's Spectacular Steady\nState Steady Flow Systems", fg=TEXT_COLOR, bg=BG_COLOR, font=("Arial", 50, "bold"))
    lbl.pack(pady = 200)

    freePlayButton = tk.Button(menuOverlay, text="Free Play", padx=20, pady=10, command=freeplayon)
    freePlayButton.pack()
    missionButton = tk.Button(menuOverlay, text="Mission Mode", padx=20, pady=10, command=missionon)
    missionButton.pack()
    multiplePlayButton = tk.Button(menuOverlay, text="Multiple Mode", padx=20, pady=10, command=multipleon)
    multiplePlayButton.pack()



calculate()
root.after(16, update_particles)
root.mainloop()
