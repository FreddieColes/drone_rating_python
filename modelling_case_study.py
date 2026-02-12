"""
Drone Exposure Rating Model

Calculates hull and third-party liability (TPL) premiums for a fleet of drones
and their detachable cameras.

Key Pricing Components
- Hull: Property damage cover for the drone itself. Rated on drone value,
  adjusted by maximum take-off weight category.
- TPL: Third-party liability cover. Uses the Riebesell Increased Limit Factor
  (ILF) curve to price layers of liability cover (excess + limit).
- Camera Hull: Detachable cameras rated at the highest hull rate among
  camera enabled drones.

Extensions
1. Flight Limit: When a fleet warrants a maximum number of drones airborne
   simultaneously, the most expensive drones are charged at full rate and the
   remainder receive a flat ground-risk premium (£150).
2. Camera Surplus: When cameras outnumber camera enabled drones, the most
   valuable cameras are charged at full rate and the remainder receive a flat
   storage premium (£50).
"""

import math
import json

# RatingParameters
# Sourced from the Parameters sheet of hx_Interview_Model.xlsm.

PARAMETERS = {
    # Base rates (gross)
    "hull_base_rate": 0.06,
    "tpl_base_rate": 0.02,

    # Riebesell ILF curve parameters
    "riebesell_base_limit": 1_000_000,
    "riebesell_z": 0.2,

    # Maximum take-off weight adjustments
    "weight_adjustments": {
        "0 - 5kg":   1.0,
        "5 - 10kg":  1.2,
        "10 - 20kg": 1.6,
        "> 20kg":    2.5,
    },

    # Extension flat premiums
    "grounded_drone_premium": 150,   # Extension 1: ground-risk only
    "spare_camera_premium": 50,      # Extension 2: storage-risk only
}


# Rating Functions
def riebesell(base_limit, z, x):
    exponent = math.log(1 + z, 2)
    return (x / base_limit) ** exponent
    

def calculate_hull(drone, params):
    """
    Calculate hull premium components for a single drone.

    ValueError
        If the drone's weight category is not found in the parameters table.
    """
    if drone["value"] == 0:
        drone["hull_base_rate"] = None
        drone["hull_weight_adjustment"] = None
        drone["hull_final_rate"] = None
        drone["hull_premium"] = None
        return

    weight = drone["weight"]
    if weight not in params["weight_adjustments"]:
        raise ValueError(
            f"Unknown weight category: '{weight}'. "
            f"Valid categories: {list(params['weight_adjustments'].keys())}"
        )

    base_rate = params["hull_base_rate"]
    weight_adj = params["weight_adjustments"][weight]
    final_rate = base_rate * weight_adj
    premium = drone["value"] * final_rate

    drone["hull_base_rate"] = base_rate
    drone["hull_weight_adjustment"] = weight_adj
    drone["hull_final_rate"] = final_rate
    drone["hull_premium"] = premium


def calculate_tpl(drone, params):
    """
    Calculate third-party liability premium components for a single drone.
    
    ILF for the layer = ILF at top of layer minus ILF at bottom
    Top of layer = limit + excess
    Bottom of layer = excess
    """
    if drone["value"] == 0:
        drone["tpl_base_rate"] = None
        drone["tpl_base_layer_premium"] = None
        drone["tpl_ilf"] = None
        drone["tpl_layer_premium"] = None
        return

    base_limit = params["riebesell_base_limit"]
    z = params["riebesell_z"]
    base_rate = params["tpl_base_rate"]

    base_layer_premium = drone["value"] * base_rate

    ilf = (riebesell(base_limit, z, drone["tpl_limit"] + drone["tpl_excess"])
           - riebesell(base_limit, z, drone["tpl_excess"]))

    layer_premium = base_layer_premium * ilf

    drone["tpl_base_rate"] = base_rate
    drone["tpl_base_layer_premium"] = base_layer_premium
    drone["tpl_ilf"] = ilf
    drone["tpl_layer_premium"] = layer_premium


def calculate_cameras(model_data, params):
    """
    Calculate hull premiums for detachable cameras.

    Must be called AFTER calculate_hull() has been run for all drones.    
    """
    
    # Max hull_final_rate where has_detachable_camera=True and value>0
    camera_capable_rates = [
        d["hull_final_rate"]
        for d in model_data["drones"]
        if d["has_detachable_camera"]
        and d["value"] > 0
        and d["hull_final_rate"] is not None
    ]

    camera_rate = max(camera_capable_rates) if camera_capable_rates else 0

    for camera in model_data["detachable_cameras"]:
        if camera["value"] == 0:
            camera["hull_rate"] = None
            camera["hull_premium"] = None
        else:
            camera["hull_rate"] = camera_rate
            camera["hull_premium"] = camera["value"] * camera_rate


# Extension Functions
def apply_flight_limit(model_data, params):
    """
    Apply maximum-drones-in-air pricing adjustment.

    n drones with the highest total premium (hull + TPL) are charged
    full rate. The remaining drones get a flat ground-risk premium of £150.
    """
    n = model_data["max_drones_in_air"]
    active_drones = [d for d in model_data["drones"] if d["value"] > 0]

    # If all drones can fly
    if n >= len(active_drones):
        return  

    active_drones.sort(
        key=lambda d: (d["hull_premium"] or 0) + (d["tpl_layer_premium"] or 0),
        reverse=True
    )

    ground_premium = params["grounded_drone_premium"]

    for i, drone in enumerate(active_drones):
        if i >= n:
            drone["hull_premium"] = ground_premium
            drone["tpl_layer_premium"] = 0


def apply_camera_surplus(model_data, params):
    """
    Apply camera surplus pricing adjustment.

    Excess cameras are not in the air. The n most valuable cameras are charged full rate. The
    remainder get a flat premium of £50.
    """
    n_slots = sum(
        1 for d in model_data["drones"]
        if d["has_detachable_camera"] and d["value"] > 0
    )

    active_cameras = [c for c in model_data["detachable_cameras"] if c["value"] > 0]

    if n_slots >= len(active_cameras):
        return

    active_cameras.sort(key=lambda c: c["value"], reverse=True)

    spare_premium = params["spare_camera_premium"]

    for i, camera in enumerate(active_cameras):
        if i >= n_slots:
            camera["hull_premium"] = spare_premium


# Premium Summary
def calculate_summary(model_data):
    """
    Calculate net and gross premium totals.
    """
    brokerage = model_data["brokerage"]

    drones_hull = sum(
        d["hull_premium"] for d in model_data["drones"]
        if d["hull_premium"] is not None
    )
    drones_tpl = sum(
        d["tpl_layer_premium"] for d in model_data["drones"]
        if d["tpl_layer_premium"] is not None
    )
    cameras_hull = sum(
        c["hull_premium"] for c in model_data["detachable_cameras"]
        if c["hull_premium"] is not None
    )

    net_total = drones_hull + drones_tpl + cameras_hull

    model_data["net_prem"] = {
        "drones_hull": drones_hull,
        "drones_tpl": drones_tpl,
        "cameras_hull": cameras_hull,
        "total": net_total,
    }
    model_data["gross_prem"] = {
        "drones_hull": drones_hull / (1 - brokerage),
        "drones_tpl": drones_tpl / (1 - brokerage),
        "cameras_hull": cameras_hull / (1 - brokerage),
        "total": net_total / (1 - brokerage),
    }


# Output
def print_report(model_data):
    """Print a formatted premium summary report to stdout."""
    print(f"  PREMIUM REPORT: {model_data['insured']}")
    print(f"  Underwriter: {model_data['underwriter']}")
    print(f"  Broker: {model_data['broker']} ({model_data['brokerage']:.0%} brokerage)")
    print(f"  Max drones in air: {model_data['max_drones_in_air']}")

    # --- Drone detail ---
    print("\n  DRONE PREMIUMS")
    print(f"  {'Serial':<12} {'Value':>8} {'Weight':<12} "
          f"{'Hull Rate':>10} {'Hull':>10} {'TPL':>10} {'Total':>10}")
    for d in model_data["drones"]:
        hull = d["hull_premium"] or 0
        tpl = d["tpl_layer_premium"] or 0
        rate = f"{d['hull_final_rate']:.3%}" if d["hull_final_rate"] else "N/A"
        print(f"  {d['serial_number']:<12} "
              f"£{d['value']:>7,} "
              f"{d['weight']:<12} "
              f"{rate:>10} "
              f"£{hull:>9,.2f} "
              f"£{tpl:>9,.2f} "
              f"£{hull + tpl:>9,.2f}")

    # --- Camera detail ---
    print("\n  CAMERA PREMIUMS")
    print(f"  {'Serial':<12} {'Value':>8} {'Rate':>10} {'Premium':>10}")
    for c in model_data["detachable_cameras"]:
        prem = c["hull_premium"] or 0
        rate = f"{c['hull_rate']:.3%}" if c["hull_rate"] else "N/A"
        print(f"  {c['serial_number']:<12} "
              f"£{c['value']:>7,} "
              f"{rate:>10} "
              f"£{prem:>9,.2f}")

    # --- Summary ---
    net = model_data["net_prem"]
    gross = model_data["gross_prem"]
    print("\n  PREMIUM SUMMARY")
    print(f"  {'':20} {'Net':>12} {'Gross':>12}")
    print(f"  {'Drone - Hull':20} £{net['drones_hull']:>11,.2f} £{gross['drones_hull']:>11,.2f}")
    print(f"  {'Drone - TPL':20} £{net['drones_tpl']:>11,.2f} £{gross['drones_tpl']:>11,.2f}")
    print(f"  {'Camera - Hull':20} £{net['cameras_hull']:>11,.2f} £{gross['cameras_hull']:>11,.2f}")
    print(f"  {'TOTAL':20} £{net['total']:>11,.2f} £{gross['total']:>11,.2f}")


# Example Data
def get_example_data():
    """
    Return an example data structure containing the inputs and placeholder outputs for the drone pricing model
    """
    return {
        "insured": "Drones R Us",
        "underwriter": "Michael",
        "broker": "AON",
        "brokerage": 0.3,
        "max_drones_in_air": 2,
        "drones": [
            {
                "serial_number": "AAA-111",
                "value": 10_000,
                "weight": "0 - 5kg",
                "has_detachable_camera": True,
                "tpl_limit": 1_000_000,
                "tpl_excess": 0,
                "hull_base_rate": None,
                "hull_weight_adjustment": None,
                "hull_final_rate": None,
                "hull_premium": None,
                "tpl_base_rate": None,
                "tpl_base_layer_premium": None,
                "tpl_ilf": None,
                "tpl_layer_premium": None,
            },
            {
                "serial_number": "BBB-222",
                "value": 12_000,
                "weight": "10 - 20kg",
                "has_detachable_camera": False,
                "tpl_limit": 4_000_000,
                "tpl_excess": 1_000_000,
                "hull_base_rate": None,
                "hull_weight_adjustment": None,
                "hull_final_rate": None,
                "hull_premium": None,
                "tpl_base_rate": None,
                "tpl_base_layer_premium": None,
                "tpl_ilf": None,
                "tpl_layer_premium": None,
            },
            {
                "serial_number": "AAA-123",
                "value": 15_000,
                "weight": "5 - 10kg",
                "has_detachable_camera": True,
                "tpl_limit": 5_000_000,
                "tpl_excess": 5_000_000,
                "hull_base_rate": None,
                "hull_weight_adjustment": None,
                "hull_final_rate": None,
                "hull_premium": None,
                "tpl_base_rate": None,
                "tpl_base_layer_premium": None,
                "tpl_ilf": None,
                "tpl_layer_premium": None,
            },
        ],
        "detachable_cameras": [
            {"serial_number": "ZZZ-999", "value": 5_000,
             "hull_rate": None, "hull_premium": None},
            {"serial_number": "YYY-888", "value": 2_500,
             "hull_rate": None, "hull_premium": None},
            {"serial_number": "XXX-777", "value": 1_500,
             "hull_rate": None, "hull_premium": None},
            {"serial_number": "WWW-666", "value": 2_000,
             "hull_rate": None, "hull_premium": None},
        ],
        "gross_prem": {
            "drones_hull": None, "drones_tpl": None,
            "cameras_hull": None, "total": None,
        },
        "net_prem": {
            "drones_hull": None, "drones_tpl": None,
            "cameras_hull": None, "total": None,
        },
    }


# Main Pipeline

def main():
    """
    Perform the rating calculations replicating
    
    1. Drone hull premiums    (independent)
    2. Drone TPL premiums     (independent)
    3. Camera hull premiums   (depends on drone hull final rates)
    4. Flight limit extension (adjusts drone premiums)
    5. Camera surplus ext.    (adjusts camera premiums)
    6. Premium summary        (aggregates adjusted premiums)
    """
    model_data = get_example_data()

    for drone in model_data["drones"]:
        calculate_hull(drone, PARAMETERS)
        calculate_tpl(drone, PARAMETERS)

    calculate_cameras(model_data, PARAMETERS)

    apply_flight_limit(model_data, PARAMETERS)
    apply_camera_surplus(model_data, PARAMETERS)

    calculate_summary(model_data)

    print_report(model_data)

    print("\nFull data structure (all intermediate values):")
    print(json.dumps(model_data, indent=2, default=str))


if __name__ == "__main__":
    main()
