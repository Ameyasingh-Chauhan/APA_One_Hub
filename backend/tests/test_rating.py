"""Motor rating on the India Motor Tariff structure: IDV, OD by class / cc / age, the IRDAI third-party tariff, compulsory PA,
add-ons on the IDV, NCB on OD only, GST 18%, and the suggested broker payout."""

from __future__ import annotations

from app.money import group, inr
from app.services.rating_service import RatingInput, build_options, compulsory_deductible, rate
from app.store.default_config import DEFAULT_CONFIG


def test_worked_example_private_car_comprehensive() -> None:
    """Maruti Swift 2023, 1197 cc, ex-showroom ₹7,50,000, comprehensive with zero depreciation and roadside assistance, in 2026."""
    b = rate(DEFAULT_CONFIG, RatingInput("comprehensive", 750_000, ["zero_dep", "rsa"], year_of_manufacture=2023, inception_year=2026,
                                         vehicle_type="four_wheeler", cubic_capacity=1197))
    assert b["idv"] == 525_000                                       # 3 years old: 30% depreciation (MP-IDV-01)
    assert b["basicPremium"] == 17_236                               # 3.283% (1000-1500 cc, up to 5 years) of the IDV
    lines = {e["key"]: e["amount"] for e in b["extras"]}
    assert lines == {"zero_dep": 2100, "rsa": 199, "third_party": 3416, "cpa": 750}
    assert b["subtotal"] == 17_236 + 2100 + 199 + 3416 + 750 == 23_701
    assert [x["key"] for x in b["levies"]] == ["gst"] and b["levies"][0]["amount"] == 4266   # 18% of the net premium
    assert b["totalPayable"] == 27_967
    assert b["commission"] == round((17_236 + 2299) * 0.15) + round((3416 + 750) * 0.025) == 3034
    assert b["commission"] + b["netToInsurer"] == b["totalPayable"]


def test_two_wheeler_new_and_third_party_only() -> None:
    bike = rate(DEFAULT_CONFIG, RatingInput("comprehensive", 270_000, [], year_of_manufacture=2026, inception_year=2026,
                                            vehicle_type="two_wheeler", cubic_capacity=349))
    assert bike["idv"] == 256_500 and bike["basicPremium"] == 4599 and bike["tpPremium"] == 1366 and bike["totalPayable"] == 7924
    tp = rate(DEFAULT_CONFIG, RatingInput("third_party", 0, [], vehicle_type="four_wheeler", cubic_capacity=1600))
    assert tp["idv"] == 0 and tp["basicPremium"] == 0 and tp["tpPremium"] == 7897 and tp["cpaPremium"] == 750
    company = rate(DEFAULT_CONFIG, RatingInput("third_party", 0, [], vehicle_type="four_wheeler", cubic_capacity=1600, individual_owner=False))
    assert company["cpaPremium"] == 0                                # compulsory PA is for an individual owner-driver only
    od_only = rate(DEFAULT_CONFIG, RatingInput("own_damage", 750_000, [], year_of_manufacture=2023, inception_year=2026, cubic_capacity=1197))
    assert od_only["tpPremium"] == 0 and od_only["cpaPremium"] == 0 and od_only["basicPremium"] == 17_236


def test_unknown_capacity_uses_the_lowest_band_and_says_so() -> None:
    b = rate(DEFAULT_CONFIG, RatingInput("comprehensive", 750_000, [], year_of_manufacture=2023, inception_year=2026))
    assert b["tpPremium"] == 2094 and b["notes"]


def test_old_vehicle_loading_and_anti_theft_discount() -> None:
    b = rate(DEFAULT_CONFIG, RatingInput("comprehensive", 400_000, [], year_of_manufacture=2008, inception_year=2026,
                                         anti_theft_device=True, cubic_capacity=998))
    keys = {item["key"]: item["amount"] for item in b["loadings"]}
    assert set(keys) == {"vehicleOver15Years", "antiTheftDiscount"} and keys["antiTheftDiscount"] < 0 and keys["antiTheftDiscount"] >= -500
    assert b["idv"] == 80_000                                        # agreed value beyond 5 years, capped at 80% depreciation


def test_ncb_applies_to_renewals_and_to_od_only() -> None:
    base = dict(cover_type="comprehensive", sum_insured=1_000_000, year_of_manufacture=2024, inception_year=2026, cubic_capacity=1199, claim_free_years=3)
    new = rate(DEFAULT_CONFIG, RatingInput(**base, business_type="new_business"))
    ren = rate(DEFAULT_CONFIG, RatingInput(**base, business_type="renewal"))
    assert new["ncd"]["amount"] == 0
    assert ren["ncd"]["rate"] == 0.35 and ren["ncd"]["amount"] == round(ren["basicPremium"] * 0.35)
    assert ren["tpPremium"] == new["tpPremium"]                      # NCB never touches the third-party premium


def test_options_and_deductible() -> None:
    opts = build_options(DEFAULT_CONFIG, RatingInput("comprehensive", 750_000, ["rsa"], year_of_manufacture=2023, inception_year=2026, cubic_capacity=1197))
    assert [o["coverType"] for o in opts] == ["comprehensive", "comprehensive", "third_party"]
    assert sum(o["recommended"] for o in opts) == 1 and opts[0]["sumInsured"] == 525_000
    assert opts[0]["excesses"]["compulsoryDeductible"] == "₹1,000 per claim"
    assert compulsory_deductible(DEFAULT_CONFIG, "four_wheeler", 1600) == 2000 and compulsory_deductible(DEFAULT_CONFIG, "two_wheeler", 349) == 100


def test_indian_money_formatting() -> None:
    assert group(185000) == "1,85,000" and group(12345678) == "1,23,45,678" and group(999) == "999"
    assert inr(10_000_000) == "₹1,00,00,000"
