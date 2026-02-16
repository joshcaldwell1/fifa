#!/usr/bin/env python3
"""FC 26 SBC Optimizer - Find maximum squads from a card inventory for a target rating."""

import argparse
import math
import sys
from collections import Counter


def squad_rating(ratings):
    """Calculate squad rating using the FC correction factor formula.

    Formula: SR = floor((SUM + CF) / N)
    where CF = sum(max(0, rating_i - AVG)) for each player.
    """
    n = len(ratings)
    total = sum(ratings)
    avg = total / n
    cf = sum(max(0, r - avg) for r in ratings)
    return math.floor((total + cf) / n)


def squad_rating_details(ratings):
    """Calculate squad rating with full detail breakdown."""
    n = len(ratings)
    total = sum(ratings)
    avg = total / n
    cf = sum(max(0, r - avg) for r in ratings)
    sr = math.floor((total + cf) / n)
    return {"ratings": sorted(ratings), "sum": total, "avg": avg, "cf": cf, "sr": sr}


def parse_inventory(filepath):
    """Parse an inventory file (rating: count per line) into a {rating: count} dict."""
    inventory = Counter()
    try:
        with open(filepath) as f:
            for lineno, line in enumerate(f, 1):
                line = line.strip()
                if not line or line.startswith("#"):
                    continue
                if ":" not in line:
                    print(f"Error: invalid format on line {lineno}: {line!r}", file=sys.stderr)
                    sys.exit(1)
                parts = line.split(":", 1)
                try:
                    rating = int(parts[0].strip())
                    count = int(parts[1].strip())
                except ValueError:
                    print(f"Error: invalid numbers on line {lineno}: {line!r}", file=sys.stderr)
                    sys.exit(1)
                if rating < 1 or rating > 99:
                    print(f"Error: rating out of range (1-99) on line {lineno}: {rating}", file=sys.stderr)
                    sys.exit(1)
                if count < 0:
                    print(f"Error: negative count on line {lineno}: {count}", file=sys.stderr)
                    sys.exit(1)
                inventory[rating] += count
    except FileNotFoundError:
        print(f"Error: file not found: {filepath}", file=sys.stderr)
        sys.exit(1)
    return dict(inventory)


def build_one_squad(inventory, target, squad_size=11):
    """Build one squad meeting the target rating, minimizing card waste.

    Returns (squad_ratings_list, updated_inventory) or (None, inventory) if impossible.
    """
    # Expand inventory into a sorted list of available ratings
    available = []
    for rating in sorted(inventory):
        available.extend([rating] * inventory[rating])

    if len(available) < squad_size:
        return None, inventory

    # Start with the cheapest squad_size cards
    squad = available[:squad_size]
    remaining_pool = available[squad_size:]

    if squad_rating(squad) >= target:
        # Already meets target with the cheapest cards
        new_inv = Counter(inventory)
        for r in squad:
            new_inv[r] -= 1
            if new_inv[r] == 0:
                del new_inv[r]
        return squad, dict(new_inv)

    # Iteratively upgrade: replace the lowest card with the next available upgrade
    # remaining_pool is sorted ascending; we try upgrades from the pool
    pool_idx = 0  # next card to try from remaining_pool (ascending)

    while pool_idx < len(remaining_pool):
        upgrade_card = remaining_pool[pool_idx]

        # Replace the lowest card in the squad if the upgrade is actually higher
        squad_sorted = sorted(squad)
        lowest = squad_sorted[0]

        if upgrade_card <= lowest:
            pool_idx += 1
            continue

        # Swap: put lowest back into pool, take upgrade_card into squad
        squad.remove(lowest)
        squad.append(upgrade_card)

        # Remove used card from pool, add returned card back
        remaining_pool.pop(pool_idx)
        # Insert lowest back in sorted position
        insert_pos = 0
        for i, r in enumerate(remaining_pool):
            if r >= lowest:
                insert_pos = i
                break
            insert_pos = i + 1
        remaining_pool.insert(insert_pos, lowest)

        if squad_rating(squad) >= target:
            new_inv = Counter(inventory)
            for r in squad:
                new_inv[r] -= 1
                if new_inv[r] == 0:
                    del new_inv[r]
            return sorted(squad), dict(new_inv)

        # Continue trying upgrades - reset pool_idx to find next useful upgrade
        # Since we put a low card back, the pool is still sorted
        pool_idx = 0

    return None, inventory


def optimize_all_squads(inventory, target, squad_size=11):
    """Build as many squads as possible meeting the target rating.

    Returns (list_of_squads, remaining_inventory).
    """
    squads = []
    current_inv = dict(inventory)

    while sum(current_inv.values()) >= squad_size:
        squad, current_inv = build_one_squad(current_inv, target, squad_size)
        if squad is None:
            break
        squads.append(sorted(squad))

    return squads, current_inv


def format_squad_compact(ratings):
    """Format a squad as compact string like '10x84 + 1x90'."""
    counts = Counter(ratings)
    parts = []
    for rating in sorted(counts):
        parts.append(f"{counts[rating]}x{rating}")
    return " + ".join(parts)


def display_results(squads, remaining, original_inv, target, squad_size, verbose):
    """Display optimization results."""
    total_cards = sum(original_inv.values())
    ratings_range = f"{min(original_inv)}-{max(original_inv)}" if original_inv else "none"

    print("FC 26 SBC Optimizer")
    print("===================")
    print(f"Inventory: {total_cards} cards ({ratings_range} rated)")
    print(f"Target: {target} rated squad ({squad_size} players)")
    print()

    if not squads:
        print("Result: 0 squads possible")
        if total_cards < squad_size:
            print(f"\n  Not enough cards (need {squad_size}, have {total_cards})")
        else:
            print(f"\n  Cannot build any squad meeting target rating {target}")
    else:
        print(f"Result: {len(squads)} squad{'s' if len(squads) != 1 else ''} possible")
        print()
        for i, squad in enumerate(squads, 1):
            compact = format_squad_compact(squad)
            sr = squad_rating(squad)
            print(f"  Squad {i}: {compact}  (SR {sr})")
            if verbose:
                details = squad_rating_details(squad)
                print(f"           SUM={details['sum']}  AVG={details['avg']:.2f}  CF={details['cf']:.2f}")

    remaining_total = sum(remaining.values())
    print(f"\nRemaining: {remaining_total} cards")
    if remaining:
        for rating in sorted(remaining):
            print(f"  {rating}: {remaining[rating]}")


def main():
    parser = argparse.ArgumentParser(
        description="FC 26 SBC Optimizer - maximize squads from card inventory"
    )
    parser.add_argument(
        "--inventory", "-i", required=True, help="path to inventory file (rating: count per line)"
    )
    parser.add_argument(
        "--target", "-t", required=True, type=int, help="target squad rating"
    )
    parser.add_argument(
        "--squad-size", "-s", type=int, default=11, help="players per squad (default: 11)"
    )
    parser.add_argument(
        "--verbose", "-v", action="store_true", help="show detailed squad breakdowns"
    )
    args = parser.parse_args()

    if args.squad_size < 1:
        print("Error: squad size must be at least 1", file=sys.stderr)
        sys.exit(1)

    inventory = parse_inventory(args.inventory)

    if not inventory:
        print("FC 26 SBC Optimizer")
        print("===================")
        print("Inventory: 0 cards")
        print(f"Target: {args.target} rated squad ({args.squad_size} players)")
        print("\nResult: 0 squads possible")
        print(f"\n  Not enough cards (need {args.squad_size}, have 0)")
        print("\nRemaining: 0 cards")
        return

    squads, remaining = optimize_all_squads(inventory, args.target, args.squad_size)
    display_results(squads, remaining, inventory, args.target, args.squad_size, args.verbose)


if __name__ == "__main__":
    main()
