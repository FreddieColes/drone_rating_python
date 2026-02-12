"""
Test suite for UAV Exposure Rating Model.
Validates against known values from hx_Interview_Model.xlsm.
"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from modelling_case_study import (
    riebesell, calculate_hull, calculate_tpl, calculate_cameras,
    calculate_summary, apply_flight_limit, apply_camera_surplus,
    get_example_data, PARAMETERS,
)

Tolerance = 1e-3

def check(actual, expected, label=""):
    if abs(actual - expected) > Tolerance:
        raise AssertionError(f"{label}: expected {expected}, got {actual}")


# Riebesell ILF curve
def test_riebesell_at_base_limit():
    check(riebesell(1_000_000, 0.2, 1_000_000), 1.0)

def test_riebesell_at_zero():
    check(riebesell(1_000_000, 0.2, 0), 0.0)

def test_riebesell_at_5m():
    check(riebesell(1_000_000, 0.2, 5_000_000), 1.527)

def test_riebesell_at_10m():
    check(riebesell(1_000_000, 0.2, 10_000_000), 1.832)


# Layer ILFs
def test_ilf_aaa111():
    check(riebesell(1e6, 0.2, 1e6) - riebesell(1e6, 0.2, 0), 1.0)

def test_ilf_bbb222():
    check(riebesell(1e6, 0.2, 5e6) - riebesell(1e6, 0.2, 1e6), 0.527)

def test_ilf_ccc333():
    check(riebesell(1e6, 0.2, 10e6) - riebesell(1e6, 0.2, 5e6), 0.305)


# Hull premiums
def test_hull_aaa111():
    d = {"value": 10_000, "weight": "0 - 5kg"}
    calculate_hull(d, PARAMETERS)
    check(d["hull_final_rate"], 0.06)
    check(d["hull_premium"], 600.0)

def test_hull_bbb222():
    d = {"value": 12_000, "weight": "10 - 20kg"}
    calculate_hull(d, PARAMETERS)
    check(d["hull_final_rate"], 0.096)
    check(d["hull_premium"], 1152.0)

def test_hull_ccc333():
    d = {"value": 15_000, "weight": "5 - 10kg"}
    calculate_hull(d, PARAMETERS)
    check(d["hull_final_rate"], 0.072)
    check(d["hull_premium"], 1080.0)

def test_hull_zero_value():
    d = {"value": 0, "weight": "0 - 5kg"}
    calculate_hull(d, PARAMETERS)
    assert d["hull_premium"] is None

def test_hull_invalid_weight():
    try:
        calculate_hull({"value": 10_000, "weight": "100kg+"}, PARAMETERS)
        raise AssertionError("Should have raised ValueError")
    except ValueError:
        pass


# TPL premiums
def test_tpl_aaa111():
    d = {"value": 10_000, "tpl_limit": 1_000_000, "tpl_excess": 0}
    calculate_tpl(d, PARAMETERS)
    check(d["tpl_ilf"], 1.0)
    check(d["tpl_layer_premium"], 200.0)

def test_tpl_bbb222():
    d = {"value": 12_000, "tpl_limit": 4_000_000, "tpl_excess": 1_000_000}
    calculate_tpl(d, PARAMETERS)
    check(d["tpl_layer_premium"], 126.491)

def test_tpl_ccc333():
    d = {"value": 15_000, "tpl_limit": 5_000_000, "tpl_excess": 5_000_000}
    calculate_tpl(d, PARAMETERS)
    check(d["tpl_layer_premium"], 91.622)


# Camera premiums
def test_camera_premiums():
    m = get_example_data()
    for d in m["drones"]:
        calculate_hull(d, PARAMETERS)
        calculate_tpl(d, PARAMETERS)
    calculate_cameras(m, PARAMETERS)
    expected = {"ZZZ-999": 360.0, "YYY-888": 180.0, "XXX-777": 108.0, "WWW-666": 144.0}
    for c in m["detachable_cameras"]:
        check(c["hull_premium"], expected[c["serial_number"]], c["serial_number"])


# Base model summary
def test_base_model_summary():
    m = get_example_data()
    m["max_drones_in_air"] = 999
    for d in m["drones"]:
        calculate_hull(d, PARAMETERS)
        calculate_tpl(d, PARAMETERS)
    calculate_cameras(m, PARAMETERS)
    calculate_summary(m)
    check(m["net_prem"]["drones_hull"], 2832.0)
    check(m["net_prem"]["drones_tpl"], 418.114)
    check(m["net_prem"]["cameras_hull"], 792.0)
    check(m["net_prem"]["total"], 4042.114)
    check(m["gross_prem"]["total"], 5774.449)


# Extension 1: flight limit
def test_flight_limit():
    m = get_example_data()
    m["max_drones_in_air"] = 2
    for d in m["drones"]:
        calculate_hull(d, PARAMETERS)
        calculate_tpl(d, PARAMETERS)
    apply_flight_limit(m, PARAMETERS)
    by_sn = {d["serial_number"]: d for d in m["drones"]}
    check(by_sn["AAA-111"]["hull_premium"], 150.0, "grounded hull")
    check(by_sn["AAA-111"]["tpl_layer_premium"], 0.0, "grounded tpl")
    check(by_sn["BBB-222"]["hull_premium"], 1152.0, "flying BBB-222")
    check(by_sn["AAA-123"]["hull_premium"], 1080.0, "flying AAA-123")

def test_flight_limit_all_fly():
    m = get_example_data()
    m["max_drones_in_air"] = 10
    for d in m["drones"]:
        calculate_hull(d, PARAMETERS)
        calculate_tpl(d, PARAMETERS)
    apply_flight_limit(m, PARAMETERS)
    aaa = next(d for d in m["drones"] if d["serial_number"] == "AAA-111")
    check(aaa["hull_premium"], 600.0, "no adjustment when all fly")


# Extension 2: camera surplus
def test_camera_surplus():
    m = get_example_data()
    m["max_drones_in_air"] = 999
    for d in m["drones"]:
        calculate_hull(d, PARAMETERS)
        calculate_tpl(d, PARAMETERS)
    calculate_cameras(m, PARAMETERS)
    apply_camera_surplus(m, PARAMETERS)
    by_sn = {c["serial_number"]: c for c in m["detachable_cameras"]}
    check(by_sn["ZZZ-999"]["hull_premium"], 360.0)
    check(by_sn["YYY-888"]["hull_premium"], 180.0)
    check(by_sn["WWW-666"]["hull_premium"], 50.0)
    check(by_sn["XXX-777"]["hull_premium"], 50.0)


if __name__ == "__main__":
    tests = [v for k, v in globals().items() if k.startswith("test_") and callable(v)]
    passed = failed = 0
    for t in tests:
        try:
            t()
            passed += 1
            print(f"  ✓ {t.__name__}")
        except Exception as e:
            failed += 1
            print(f"  ✗ {t.__name__}: {e}")
    print(f"\n  {passed} passed, {failed} failed, {passed + failed} total")