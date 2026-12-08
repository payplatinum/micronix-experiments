#!/usr/bin/env python3
"""Reproduce the four worked examples with Python's standard library."""

import argparse
from dataclasses import dataclass
from decimal import Decimal, ROUND_CEILING
import heapq
import json
import math
from pathlib import Path
from statistics import median


ROOT = Path(__file__).parent
CENT = Decimal("0.01")


def decimal(value):
    return Decimal(str(value))


def round_two(value):
    return float(value.quantize(CENT))


def percentile(values, proportion):
    return sorted(values)[math.ceil(len(values) * proportion) - 1]


@dataclass(frozen=True)
class Request:
    sequence: int
    arrival_ms: int
    enterprise: bool


class Workers:
    def __init__(self, slots):
        self.available_at = [0] * slots

    def finish_at(self, arrival_ms, service_ms):
        ready_at = max(arrival_ms, self.available_at[0]) + service_ms
        heapq.heapreplace(self.available_at, ready_at)
        return ready_at


def arrivals(data, peak):
    sequence = 0
    result = []
    standard_rate = data["standard_requests_per_s"] * data["standard_customers"]
    for second in range(data["duration_s"]):
        enterprise_rate = data["enterprise_base_per_s"]
        if peak and data["peak_start_s"] <= second < data["peak_end_s"]:
            enterprise_rate = data["enterprise_peak_per_s"]
        for is_enterprise, rate in ((False, standard_rate), (True, enterprise_rate)):
            for position in range(rate):
                result.append(Request(sequence, second * 1000 + position * 1000 // rate, is_enterprise))
                sequence += 1
    return sorted(result, key=lambda request: (request.arrival_ms, request.sequence))


def simulate(data, variant, requests):
    def pools(stage):
        shared = Workers(variant[f"shared_{stage}_slots"])
        slots = variant[f"enterprise_{stage}_slots"]
        return {False: shared, True: Workers(slots) if slots else shared}

    application, database = pools("app"), pools("db")
    web_latencies, db_latencies = data["app_service_ms"], data["database_service_ms"]
    completions = []
    for request in requests:
        web_ms = web_latencies[request.sequence % len(web_latencies)]
        web_done = application[request.enterprise].finish_at(request.arrival_ms, web_ms)
        completions.append((web_done, request.sequence, request))

    # Requests join the database queue when application processing ends.
    # Include completions after the end of the observation window.
    response_times = {False: [], True: []}
    start, end = data["peak_start_s"] * 1000, data["peak_end_s"] * 1000
    for web_done, sequence, request in sorted(completions):
        db_ms = db_latencies[sequence % len(db_latencies)]
        finished = database[request.enterprise].finish_at(web_done, db_ms)
        if start <= request.arrival_ms < end:
            response_times[request.enterprise].append(finished - request.arrival_ms)
    return {key: percentile(times, 0.95) for key, times in response_times.items()}


def price_for(variant, data, support_hours):
    infra = decimal(variant["infra_delta"])
    setup_monthly = decimal(variant["setup"]) / data["term_months"]
    monthly = infra + decimal(data["support_hourly_cost"]) * decimal(support_hours) + setup_monthly
    margin = decimal(data["uplift_margin_percent"]) / 100
    surcharge = (monthly / (1 - margin)).quantize(CENT, rounding=ROUND_CEILING)
    return {
        "monthly_incremental": round_two(monthly),
        "minimum_surcharge": float(surcharge),
        "minimum_total_price": float(surcharge + data["base_monthly_price"]),
    }


def saas(data):
    regular, peak = arrivals(data, False), arrivals(data, True)
    latency, price = {}, {}
    for name, variant in data["alternatives"].items():
        baseline = simulate(data, variant, regular)
        burst = simulate(data, variant, peak)
        latency[name] = {
            "base_standard": baseline[False], "base_enterprise": baseline[True],
            "peak_standard": burst[False], "peak_enterprise": burst[True],
            "pass": burst[False] <= data["standard_p95_limit_ms"] and burst[True] <= data["enterprise_p95_limit_ms"],
        }
        price[name] = price_for(variant, data, variant["support_hours"])
    dedicated = data["alternatives"]["dedicated"]
    offer = decimal(data["offer_surcharge"])
    margin = decimal(data["uplift_margin_percent"]) / 100
    support_limit = (
        offer * (1 - margin) - decimal(dedicated["infra_delta"])
        - decimal(dedicated["setup"]) / data["term_months"]
    ) / decimal(data["support_hourly_cost"])
    stress = price_for(dedicated, data, data["dedicated_stress_support_hours"])
    stress["offer_margin_percent"] = round_two(100 * (1 - decimal(stress["monthly_incremental"]) / offer))
    return {
        "latency": latency, "price": price, "dedicated_support_stress": stress,
        "max_support_hours_at_offer": round_two(support_limit),
        "offered_total_price": float(offer + data["base_monthly_price"]),
    }


def debt(data):
    def compare(changes):
        costs = {}
        for name, option in data["alternatives"].items():
            residual = changes * option["extra_hours_per_change"] + option["monthly_incident_hours"]
            costs[name] = {
                "residual_per_month": residual,
                "total_hours": option["setup_hours"] + residual * data["period_months"],
                "fits_quarter": option["setup_hours"] <= data["quarter_capacity_hours"],
            }
        baseline = costs["keep"]["total_hours"]
        for option in costs.values():
            option["net_saved_hours"] = baseline - option["total_hours"]
        return costs

    base = compare(data["changes_per_month"])
    saved_per_month = base["keep"]["residual_per_month"] - base["replace"]["residual_per_month"]
    return {
        "base": base, "low": compare(data["low_changes_per_month"]),
        "defer_three_months_hours": saved_per_month * 3,
        "defer_three_months_capacity_value": saved_per_month * 3 * data["hourly_cost"],
    }


def platform(data):
    def cohort(first_release, support_requests):
        return {
            "median_h": median(first_release), "p90_h": percentile(first_release, 0.9),
            "support_per_onboarding": float(
                (decimal(support_requests) / len(first_release)).quantize(Decimal("0.001"))
            ),
        }

    def rollout(onboardings):
        saved = decimal(data["baseline_staff_hours_per_onboarding"]) - decimal(data["pilot_staff_hours_per_onboarding"])
        net = onboardings * saved - data["platform_maintenance_hours_per_month"]
        return {
            "net_staff_hours_monthly": round_two(net),
            "payback_months": round_two(decimal(data["setup_hours"]) / net) if net > 0 else None,
        }

    return {
        "baseline": cohort(data["baseline_first_release_hours"], data["baseline_support_requests"]),
        "pilot": cohort(data["pilot_first_release_hours"], data["pilot_support_requests"]),
        "reuse_percent": round_two(decimal(100 * data["teams_using_platform_again"]) / data["teams_with_next_eligible_change"]),
        "base": rollout(data["onboardings_per_month"]),
        "low": rollout(data["low_onboardings_per_month"]),
    }


def diligence(data):
    scope = data["one_time_estimates_kusd"].values()
    one_time = [sum(column) for column in zip(*scope, strict=True)]
    with_reserve = [decimal(value) * (1 + decimal(data["one_time_contingency_percent"]) / 100) for value in one_time]
    overlap = [months * data["parallel_operation_monthly_kusd"] for months in data["parallel_operation_months"]]
    total = [cost + operating for cost, operating in zip(with_reserve, overlap, strict=True)]
    remaining = [data["investigation_budget_kusd"] - value for value in total]
    return {
        "one_time": one_time, "with_reserve": list(map(round_two, with_reserve)),
        "overlap": overlap, "total": list(map(round_two, total)), "remaining": list(map(round_two, remaining)),
        "total_evidence": sum(data["evidence_status"].values()),
    }


EXAMPLES = {"saas": saas, "debt": debt, "platform": platform, "diligence": diligence}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("example", choices=EXAMPLES, nargs="?")
    args = parser.parse_args()
    data = json.loads((ROOT / "dataset.json").read_text(encoding="utf-8"))
    if args.example:
        output = EXAMPLES[args.example](data[args.example])
    else:
        output = {key: calculate(data[key]) for key, calculate in EXAMPLES.items()}
    print(json.dumps(output, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
