# PS15 - Relief Drone Routing: Handwritten Design

The four sections below are the complete text to handwrite, with diagrams or
spacing as needed. Keep the handwritten report within **four pages**, scan all
pages into one PDF, and name it `designPS15_<group id>.pdf`. Replace the group
ID and member details with your own. This typed file is not the required
handwritten scan.

---

## Page 1 - Problem and design

**Assignment 1, PS15: Relief Drone Routing**

**Group ID:** __________  **Members:** ______________________________

The objective is to find a delivery order for a drone that serves each relief
camp once and minimizes the total distance flown. Each trip starts and ends at
the depot. Camps are served in the chosen order: a camp is added to the current
trip if its demand fits; otherwise, the drone returns to the depot and starts a
new trip with that camp. The load of every trip must be at most the payload
capacity.

We represent the approved corridors as an undirected, weighted graph. Vertices
represent the depot, camps, and any intermediate locations; a positive edge
weight is the corridor length in kilometres. The graph is stored as an adjacency
map. A corridor can be travelled in either direction. If repeated corridors
connect the same pair of locations, the shortest length is used.

For each depot or camp vertex, Dijkstra's algorithm computes the shortest
distance to every reachable vertex. Its min-heap selects the currently nearest
vertex, and relaxing an edge updates a neighbour when a shorter route is found.
Distances may therefore include intermediate vertices even though the output
lists only the depot and camps in service order. A flight path may pass through
a camp without serving it; delivery occurs at its position in the service order.

For example, if the only corridors from the depot to camp A go through an
intermediate point X, with lengths 3 km and 4 km, the depot-to-A distance is
7 km; a trip serving A alone has distance 14 km.

## Page 2 - Genetic algorithm and trip evaluation

A **chromosome** is a permutation of all camp names; each gene occurs exactly
once and represents one delivery. For example, `[C2, C3, C1]` serves C2 first,
then C3, then C1. The input supplies population size `P`, number of generations
`G`, crossover probability, mutation probability and the random seed. The seed
makes a run repeatable for the same input and implementation.

**Fitness:** Decode a chromosome from left to right. Maintain the current
trip's load and the last served location. Before adding a camp whose demand would
exceed capacity, add the distance back to the depot and begin the next trip.
Add the shortest distance for each leg, including the final return to the depot.
The sum of all trip distances is the fitness; a smaller fitness is better.

**Initial population:** Randomly shuffle the camp list `P` times. This is
generation 0. Evaluate the chromosomes and record the best order, its distance
and generation number 0.

**Selection:** For each parent, randomly select up to three chromosomes from
the current population and choose the one with the smallest fitness. This is
tournament selection.

**Crossover:** With the input crossover probability, apply order crossover:
copy a randomly selected inclusive segment from parent 1 into the child; then
scan parent 2 from just after that segment, wrapping around, and fill the
remaining positions in the same cyclic order, skipping camps already copied.
If crossover is not applied, copy parent 1. The result remains a permutation.

**Mutation:** With the input mutation probability, swap two distinct positions
in the child. For a single camp the order is unchanged. This preserves all camps.

## Page 3 - Procedure, validation, and output

**Procedure**

1. Read and validate the input. Build the graph, compute shortest distances
   using Dijkstra, and reject any camp that is unreachable from the depot.
2. Create and evaluate generation 0; record its best chromosome.
3. For each generation from 1 through `G`, copy the best-so-far chromosome
   unchanged into the new population. Fill the remaining places using
   tournament selection, crossover and mutation.
4. Evaluate the new generation. Replace the best-so-far chromosome and record
   the generation only if its distance is **strictly smaller**. Equal-fitness
   candidates do not replace it; therefore its first occurrence is retained.
5. Decode the final best chromosome and write the delivery order, first-found
   generation, each trip and its load and distance, number of trips and total.

**Input validation:** The parser rejects missing or duplicate required fields or
sections, malformed records, duplicate camp names, non-positive integer
parameters, demands or corridor lengths, and rates outside `[0, 1]` or non-finite.
It rejects empty camp/corridor sections, a depot also listed as a camp,
self-loop corridors and camp demand above payload capacity. A missing, unreadable
or non-UTF-8 input file is reported as invalid. Dijkstra detects any camp
disconnected from the depot. Intermediate vertices are allowed; an unused
component that contains no required camp does not affect a route.

For invalid input, the program writes one line:
`Invalid Input: <reason>`. Otherwise, trip distances are calculated using
shortest paths, while the printed trips show the depot and served camps only.
Output-file write failures are reported by Python rather than silently ignored.

## Page 4 - Results, complexity, alternate model and conclusion

**Sample verification:** For test case 1 the program found order
`C5 C6 C4 C3 C7 C2 C1` in generation 0. Trip loads are 30, 29 and 12 kg;
distances are 31, 33 and 10 km, giving **74 km** over three trips.
For test case 2 it found `K1 K3 K5 K6 K4 K2` in generation 5. Trip loads are
22, 22 and 7 kg; distances are 22, 31 and 8 km, giving **61 km** over three
trips. These totals match the sample outputs. Orders and generations may differ
because the assignment permits different randomized GA results.

**Performance:** Let `n` be the number of camps, `V` graph vertices, `E`
corridors, `P` population size and `G` generations. Dijkstra from `n+1` sources
using this lazy binary heap takes `O((n+1)(V+E) log(V+E))` worst-case time.
Fitness evaluation scans `n` camps in `O(n)` time. This implementation's order
crossover can take `O(n^2)` because membership is checked in a list; therefore
the GA worst-case time is `O(Pn + GPn^2)`. The graph, distance maps, population
and working heap use `O(V+E + (n+1)V + Pn)` space.

**Alternate model - subset dynamic programming:** Represent a partial solution
by `(S, last, load)`, where `S` is the set of camps already served, `last` is
the last camp served and `load` is the current trip's load. Store the minimum
distance travelled so far for each state. Initially, visit each possible first
camp from the depot. To add an unserved camp, either fly directly from `last` if
it fits, or return to the depot and start a trip to that camp if it does not.
Update `S`, `last` and `load`, retaining the least-cost value for each resulting
state. After all camps are served, add the distance back to the depot and take
the minimum. Distances here are the same precomputed shortest-path distances.

This exact model obeys the required greedy splitting rule and guarantees an
optimal order. With integer capacity `Q`, it has at most `O(2^n n Q)` states and
`O(2^n n^2 Q)` transitions, so its time and memory grow rapidly as `n` and `Q`
increase. The GA instead uses a bounded population over `G` generations and can
scale better, but is a heuristic and cannot guarantee the global optimum.

**Conclusion:** Dijkstra supplies valid corridor distances, while the genetic
algorithm searches possible service orders under the capacity rule. Elitism
prevents the best recorded distance from worsening, and validation prevents
invalid or unreachable deliveries from being presented as valid routes.
