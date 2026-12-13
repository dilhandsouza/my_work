# What to Handwrite for PS15

The assignment requires a **handwritten design document**, scanned as one PDF and
named `designPSXX_<group id>.pdf`. Write the following material clearly, keep the
report within four pages, then scan it. This Markdown file is a checklist and is
not a substitute for the handwritten, scanned PDF.

## Suggested contents

1. **Title and problem formulation**
   - Assignment 1, PS15: Relief Drone Routing; add your group ID and member details.
   - A chromosome is a permutation of all camps. Each camp is delivered once.
   - A trip starts and ends at the depot; add camps in chromosome order and start
     a new trip before adding a camp that would exceed payload capacity.
   - The objective is to minimize the sum of trip distances.

2. **Graph and shortest paths**
   - Model approved corridors as an undirected, weighted graph.
   - Explain that Dijkstra's algorithm finds the shortest distance between the
     depot/camps, including routes through intermediate locations.
   - Mention that a camp unreachable from the depot makes the input invalid.

3. **Genetic algorithm**
   - Initial population: randomly shuffled valid camp permutations, using the
     input random seed.
   - Fitness: total distance of all capacity-constrained trips; lower is better.
   - Selection: tournament selection.
   - Crossover: order crossover (OX), applied at the input crossover rate; when
     skipped, copy a selected parent.
   - Mutation: swap two camp positions, applied at the input mutation rate.
   - Elitism: preserve the best-so-far chromosome unchanged in every generation;
     replace it only on a strictly lower distance.
   - Generation 0 is the initial population. Report the first generation in which
     the best-so-far chromosome appeared.

4. **Validation, output, and complexity**
   - Read population size, generations, both rates, and random seed from input.
   - Reject malformed input, unreachable camps, and any camp demand above capacity.
   - Describe the output: best order, first-found generation, each trip and its
     load/distance, trip count, and total distance.
   - Approximate complexity: Dijkstra from each relevant source takes
     `O(V + E log V)` with a binary heap; GA work is `O(G * P * n)` fitness
     evaluations/operations (with this implementation's trip-distance lookup),
     where `G` is generations, `P` population size, and `n` camps.

5. **One alternate model and its performance**
   - An exact alternative is to enumerate all camp permutations and evaluate
     each one's greedy trip split. This gives an optimal answer but takes
     `O(n! * n)` time, so it becomes impractical as the number of camps grows.
   - Contrast this with the GA: it scales much better for larger instances but
     is stochastic and does not guarantee a globally optimal route.

## Final assignment checklist

- [ ] Handwrite and scan a single design PDF; do not submit this checklist instead.
- [ ] Keep the design report to four pages or fewer and include an alternate model
      with performance implications.
- [ ] Include one complete, modular Python implementation in a single `.py` file.
- [ ] Include the input file used and the corresponding generated output file.
- [ ] Create the contribution spreadsheet with exactly these columns:
      `Student Registration Number`, `Name`, `Percentage of contribution out of 100%`.
- [ ] Zip the required deliverables using
      `[Group id]_A1_PS15_ReliefDroneRouting.zip` and submit it through Taxila.
      Substitute a real `Gxxx` group ID; group/member information was not supplied
      for this workspace.

## PS15 genetic-algorithm note verification

| Requirement from the PS15 note | Covered in `relief_drone_routing.py` |
|---|---|
| Chromosome is a valid permutation of camp names | Yes: shuffled population and order-preserving crossover/swap mutation |
| Fitness is total distance over trips; lower is better | Yes |
| Selection and permutation-safe crossover/mutation | Yes: tournament, OX, swap |
| Crossover and mutation applied at input probabilities | Yes |
| Best-so-far chromosome copied unchanged each generation; update strictly on improvement | Yes |
| GA parameters and random seed read from input | Yes |
| Shortest corridor distances computed using Dijkstra | Yes |
| Generation 0 is initial population; generations 1 through configured count follow | Yes |
| First generation of the best chromosome is reported | Yes |
| Unreachable camps and over-capacity camp demand are invalid | Yes |
| Output includes order, generation, trips/load/distance, trip count, total | Yes |
| Both assignment sample cases tested | Yes; see the testcase output files |
