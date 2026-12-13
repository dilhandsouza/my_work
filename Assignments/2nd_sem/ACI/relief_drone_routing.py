"""Plan relief-drone trips with Dijkstra's algorithm and a genetic algorithm.

Run without arguments to read inputPS15.txt and write outputPS15.txt in the
current directory. Alternatively, pass the input and output paths in that order.
The genetic algorithm searches for a good route but cannot guarantee the optimum.
"""

from __future__ import annotations

import heapq
import math
import random
import re
import sys
from dataclasses import dataclass
from pathlib import Path


class InputError(ValueError):
    """Raised when an input file does not describe a valid PS15 instance."""


@dataclass(frozen=True)
class Problem:
    """Input parameters, camp demands, and undirected corridor lengths."""

    population_size: int
    generations: int
    crossover_rate: float
    mutation_rate: float
    random_seed: int
    depot: str
    capacity: int
    demands: dict[str, int]
    corridors: list[tuple[str, str, int]]


@dataclass(frozen=True)
class Trip:
    """A depot-to-depot trip, storing camps in service order."""

    camps: list[str]
    load: int
    distance: int


HEADER_NAMES = {
    "Population Size": "population_size",
    "Generations": "generations",
    "Crossover Rate": "crossover_rate",
    "Mutation Rate": "mutation_rate",
    "Random Seed": "random_seed",
    "Depot": "depot",
    "Payload Capacity": "capacity",
}


def parse_input(text: str) -> Problem:
    """Parse and validate the assignment's labelled input-file format.

    Section records are slash-separated; empty lines are ignored. Invalid
    fields, repeated sections or camps, and demands above capacity raise
    InputError. Graph reachability is checked later by shortest_distances().
    """
    headers: dict[str, str] = {}
    demands: dict[str, int] = {}
    corridors: list[tuple[str, str, int]] = []
    seen_sections: set[str] = set()
    section: str | None = None

    for line_number, raw_line in enumerate(text.splitlines(), start=1):
        line = raw_line.strip()
        if not line:
            continue

        # Track the active section so the same slash syntax is interpreted
        # correctly as either a camp demand or a corridor.
        if line in ("Camp Demands:", "Corridors:"):
            section_name = line[:-1]
            if section_name in seen_sections:
                raise InputError(f"duplicate {section_name} section")
            seen_sections.add(section_name)
            section = "demands" if section_name == "Camp Demands" else "corridors"
            continue

        match = re.fullmatch(r"([^:]+):\s*(.*?)\s*", line)
        if match and match.group(1) in HEADER_NAMES:
            label, value = match.groups()
            key = HEADER_NAMES[label]
            if key in headers:
                raise InputError(f"duplicate {label}")
            if not value:
                raise InputError(f"missing value for {label}")
            headers[key] = value
            section = None
            continue

        if section == "demands":
            parts = [part.strip() for part in line.split("/")]
            if len(parts) != 2 or not parts[0]:
                raise InputError(f"malformed camp demand on line {line_number}")
            camp = parts[0]
            if camp in demands:
                raise InputError(f"duplicate camp {camp}")
            demands[camp] = _positive_int(parts[1], f"demand for {camp}")
        elif section == "corridors":
            parts = [part.strip() for part in line.split("/")]
            if len(parts) != 3 or not parts[0] or not parts[1]:
                raise InputError(f"malformed corridor on line {line_number}")
            first, second = parts[0], parts[1]
            if first == second:
                raise InputError(f"corridor cannot connect {first} to itself")
            length = _positive_int(parts[2], f"length of corridor {first}/{second}")
            corridors.append((first, second, length))
        else:
            raise InputError(f"unexpected content on line {line_number}")

    # Validate presence before converting values; this produces useful errors
    # instead of silently supplying defaults for missing input.
    required = set(HEADER_NAMES.values())
    missing = required - headers.keys()
    if missing:
        labels = [name for name, key in HEADER_NAMES.items() if key in missing]
        raise InputError(f"missing required field(s): {', '.join(labels)}")
    if "Camp Demands" not in seen_sections:
        raise InputError("missing Camp Demands section")
    if "Corridors" not in seen_sections:
        raise InputError("missing Corridors section")
    if not demands:
        raise InputError("at least one camp is required")
    if not corridors:
        raise InputError("at least one corridor is required")

    population_size = _positive_int(headers["population_size"], "Population Size")
    generations = _positive_int(headers["generations"], "Generations")
    random_seed = _positive_int(headers["random_seed"], "Random Seed")
    capacity = _positive_int(headers["capacity"], "Payload Capacity")
    crossover_rate = _rate(headers["crossover_rate"], "Crossover Rate")
    mutation_rate = _rate(headers["mutation_rate"], "Mutation Rate")
    depot = headers["depot"]
    if not depot:
        raise InputError("Depot cannot be empty")
    if depot in demands:
        raise InputError("Depot cannot also be a camp")

    for camp, demand in demands.items():
        if demand > capacity:
            raise InputError(f"demand of camp {camp} exceeds Payload Capacity")

    return Problem(
        population_size=population_size,
        generations=generations,
        crossover_rate=crossover_rate,
        mutation_rate=mutation_rate,
        random_seed=random_seed,
        depot=depot,
        capacity=capacity,
        demands=demands,
        corridors=corridors,
    )


def _positive_int(value: str, label: str) -> int:
    """Convert a decimal positive integer or report which field is invalid."""
    if not re.fullmatch(r"\d+", value):
        raise InputError(f"{label} must be a positive integer")
    try:
        parsed = int(value)
    except ValueError as exc:
        raise InputError(f"{label} is too large to parse") from exc
    if parsed <= 0:
        raise InputError(f"{label} must be a positive integer")
    return parsed


def _rate(value: str, label: str) -> float:
    """Accept finite crossover/mutation probabilities in the range [0, 1]."""
    try:
        parsed = float(value)
    except ValueError as exc:
        raise InputError(f"{label} must be between 0 and 1") from exc
    if not math.isfinite(parsed) or not 0 <= parsed <= 1:
        raise InputError(f"{label} must be between 0 and 1")
    return parsed


def shortest_distances(problem: Problem) -> dict[str, dict[str, int]]:
    """Run Dijkstra from the depot and each camp over the corridor graph.

    Intermediate corridor locations need not be camps. Distances include those
    locations even though the printed trip lists only the depot and served camps.
    """
    graph: dict[str, dict[str, int]] = {}
    for first, second, length in problem.corridors:
        graph.setdefault(first, {})
        graph.setdefault(second, {})
        # Corridors are bidirectional; keep the shortest if a pair is repeated.
        graph[first][second] = min(length, graph[first].get(second, length))
        graph[second][first] = min(length, graph[second].get(first, length))
    graph.setdefault(problem.depot, {})
    for camp in problem.demands:
        graph.setdefault(camp, {})

    destinations = [problem.depot, *problem.demands]
    distances: dict[str, dict[str, int]] = {}
    for source in destinations:
        best = {source: 0}
        queue = [(0, source)]
        while queue:
            distance, location = heapq.heappop(queue)
            # A shorter route may have been queued after this entry was added.
            if distance != best[location]:
                continue
            for neighbor, length in graph[location].items():
                candidate = distance + length
                if candidate < best.get(neighbor, math.inf):
                    best[neighbor] = candidate
                    heapq.heappush(queue, (candidate, neighbor))
        distances[source] = best

    # In an undirected graph, depot reachability also ensures every camp can
    # reach every other camp through the depot if necessary.
    for camp in problem.demands:
        if camp not in distances[problem.depot]:
            raise InputError(f"camp {camp} is unreachable from depot {problem.depot}")
    return distances


def make_trips(
    problem: Problem,
    order: list[str],
    distances: dict[str, dict[str, int]],
) -> list[Trip]:
    """Split an order greedily into capacity-limited trips and calculate costs.

    The next camp always remains next in the order: if it does not fit, the
    drone returns to the depot before serving it. Each leg uses a precomputed
    shortest-path distance rather than requiring a direct corridor.
    """
    groups: list[list[str]] = []
    current: list[str] = []
    load = 0
    for camp in order:
        demand = problem.demands[camp]
        if current and load + demand > problem.capacity:
            groups.append(current)
            current = []
            load = 0
        current.append(camp)
        load += demand
    if current:
        groups.append(current)

    # Include the depot at both ends when summing each trip's route distance.
    trips = []
    for camps in groups:
        route = [problem.depot, *camps, problem.depot]
        distance = sum(
            distances[first][second]
            for first, second in zip(route, route[1:])
        )
        trips.append(Trip(camps=camps, load=sum(problem.demands[c] for c in camps), distance=distance))
    return trips


def fitness(
    problem: Problem,
    order: list[str],
    distances: dict[str, dict[str, int]],
) -> int:
    """Return total distance across all trips; lower fitness is better."""
    return sum(trip.distance for trip in make_trips(problem, order, distances))


def order_crossover(first: list[str], second: list[str], rng: random.Random) -> list[str]:
    """Create a valid permutation using order crossover (OX).

    Copy an inclusive segment from the first parent. Starting after that segment
    and wrapping around, fill empty positions with the second parent's camps in
    order, skipping camps already copied. No camp is added twice.
    """
    if len(first) < 2:
        return first.copy()
    left, right = sorted(rng.sample(range(len(first)), 2))
    child: list[str | None] = [None] * len(first)
    child[left : right + 1] = first[left : right + 1]
    remaining = [gene for gene in second[right + 1 :] + second[: right + 1] if gene not in child]
    positions = list(range(right + 1, len(first))) + list(range(0, left))
    for position, gene in zip(positions, remaining):
        child[position] = gene
    return [gene for gene in child if gene is not None]


def mutate(order: list[str], rng: random.Random) -> list[str]:
    """Swap two distinct positions without changing the set of camps."""
    result = order.copy()
    if len(result) >= 2:
        first, second = rng.sample(range(len(result)), 2)
        result[first], result[second] = result[second], result[first]
    return result


def solve(problem: Problem) -> tuple[list[str], int, list[Trip]]:
    """Evolve delivery-order permutations and return the best route found.

    Population size, generation count, probabilities and random seed come from
    the input. The first generation of the retained best chromosome is returned
    alongside its order and decoded trips.
    """
    distances = shortest_distances(problem)
    rng = random.Random(problem.random_seed)
    camps = list(problem.demands)

    # Generation 0 consists solely of random permutations. A local seeded
    # generator makes repeated runs with the same input reproducible.
    population = []
    for _ in range(problem.population_size):
        chromosome = camps.copy()
        rng.shuffle(chromosome)
        population.append(chromosome)

    best_order = min(population, key=lambda order: fitness(problem, order, distances)).copy()
    best_fitness = fitness(problem, best_order, distances)
    found_generation = 0

    for generation in range(1, problem.generations + 1):
        # Elitism: place an unchanged copy of the best-so-far chromosome in
        # every new population before creating any offspring.
        new_population = [best_order.copy()]
        while len(new_population) < problem.population_size:
            parent_a = _tournament(population, problem, distances, rng)
            parent_b = _tournament(population, problem, distances, rng)
            # Skipping crossover copies a parent; mutation is an independent
            # probability check and can still be applied to that copy.
            if rng.random() < problem.crossover_rate:
                child = order_crossover(parent_a, parent_b, rng)
            else:
                child = parent_a.copy()
            if rng.random() < problem.mutation_rate:
                child = mutate(child, rng)
            new_population.append(child)

        population = new_population
        generation_best = min(
            population, key=lambda order: fitness(problem, order, distances)
        )
        generation_fitness = fitness(problem, generation_best, distances)
        # Ties do not replace the incumbent, preserving its first-found
        # generation. Only a strictly shorter route becomes the new best.
        if generation_fitness < best_fitness:
            best_order = generation_best.copy()
            best_fitness = generation_fitness
            found_generation = generation

    return best_order, found_generation, make_trips(problem, best_order, distances)


def _tournament(
    population: list[list[str]],
    problem: Problem,
    distances: dict[str, dict[str, int]],
    rng: random.Random,
) -> list[str]:
    """Select the lowest-distance chromosome from up to three random candidates."""
    competitors = rng.sample(population, min(3, len(population)))
    return min(competitors, key=lambda order: fitness(problem, order, distances))


def format_output(
    problem: Problem, order: list[str], generation: int, trips: list[Trip]
) -> str:
    """Format the selected order and trip details as required by PS15."""
    lines = [
        f"Best Delivery Order: {' '.join(order)}",
        f"Found In Generation: {generation}",
    ]
    for number, trip in enumerate(trips, start=1):
        route = " -> ".join([problem.depot, *trip.camps, problem.depot])
        lines.append(
            f"Trip {number}: {route} | Load = {trip.load} kg | "
            f"Distance = {trip.distance} km"
        )
    lines.extend(
        [
            f"Number of Trips: {len(trips)}",
            f"Total Distance: {sum(trip.distance for trip in trips)} km",
        ]
    )
    return "\n".join(lines) + "\n"


def run(input_path: Path, output_path: Path) -> None:
    """Read one problem and write either its plan or one invalid-input line."""
    try:
        try:
            text = input_path.read_text(encoding="utf-8")
        except UnicodeDecodeError as exc:
            raise InputError("input file is not valid UTF-8") from exc
        except OSError as exc:
            raise InputError(f"cannot read input file: {exc.strerror or str(exc)}") from exc
        problem = parse_input(text)
        order, generation, trips = solve(problem)
        result = format_output(problem, order, generation, trips)
    except InputError as exc:
        result = f"Invalid Input: {exc}\n"
    output_path.write_text(result, encoding="utf-8")


def main() -> None:
    """Use optional input/output paths or the assignment's default filenames."""
    input_path = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("inputPS15.txt")
    output_path = Path(sys.argv[2]) if len(sys.argv) > 2 else Path("outputPS15.txt")
    run(input_path, output_path)


if __name__ == "__main__":
    main()
