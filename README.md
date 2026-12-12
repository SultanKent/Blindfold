# BLINDFOLD

**Can you pass a language test with every word hidden?**

[Try the interactive experiment](https://sultankent.github.io/Blindfold/) · [Read the graph query](paths.cypher) · [Open the tiny dataset](example)

## Use case

When the same questions appear in different pairs across splits, a benchmark may reward following connections. BLINDFOLD gives dataset maintainers a way to find a specific shortcut, inspect the training rows behind it, and test a proposed repair before changing anything.

**On 363,846 training rows we found 49,560 two-link shortcuts. The smallest removal plan for this rule sets aside 21,523 rows, keeping 680 more examples than the greedy approach.** A fresh Relate graph verified zero surviving paths.

## How it uses Relate

- **Mode** — The Python audit saves each graph as a single file. The interactive browser demo uses Relate in memory.
- **Why this mode** — You can copy the two files to another computer and rerun the same Cypher query on both graphs without a server. In the browser, edits are temporary and your data stays in the tab.
- **What the graph models** — Each question is a node. Training edges carry labels, while test edges identify the pairs to check. Relate finds pairs whose endpoints share a training neighbor.

## Where the data lives

Open [example/before.rl](example/before.rl) and [example/after.rl](example/after.rl) with the [Python check below](#inspect-the-saved-graphs). The same query returns four paths before the repair and zero after it.

## Quick start

**30 seconds, no setup.** [Play the five-row challenge](https://sultankent.github.io/Blindfold/#challenge). Try greedy, then find the best cut. Each click queries a real in-memory Relate database in your browser. The case is a complete connected component of the QQP conflict graph. At [Try yours](https://sultankent.github.io/Blindfold/#try) paste your own pairs to get a filtered CSV and a JSON report.

To run the browser edition locally with no packages, use `python start-demo.py`. It starts a loopback-only server and opens the app in your default browser.

Tested with Python 3.12 on Windows. For the full CLI and Python live mode, run these commands in a fresh environment from the project directory.

```sh
python -m pip install -r requirements.txt
python blindfold.py
python -m unittest -v
python lab.py
```

Open [the local lab](http://127.0.0.1:8765/?live=1). Select **Conflict**, then remove a green link in the lower path. The answer changes from a conflict to “different”. Remove a link in the upper path too. Now neither path works. Stop the server with Ctrl+C.

In Python live mode every click on a link runs the Cypher query on [before.rl](example/before.rl) with the disabled row IDs excluded. The [browser edition](https://sultankent.github.io/Blindfold/) runs the same pattern in a Web Worker using Relate WebAssembly. If the engine fails to load, the illustration falls back to a labeled replay of the exported example. The ferry example deliberately contains a bad label. The chart replays measured QQP results. No cloud database, language model, API key or account is needed.

### Browser workbench

Open **Try yours** and press **Run audit**. This builds a graph, finds three paths in the sample, sets aside two of five rows and verifies a second graph. Paste up to 150 training rows and 40 unlabeled test pairs. Use one record per line, double quotes around values containing commas and exact spelling including spaces. Only numeric IDs and training labels reach the local worker. No input leaves the tab. Expand a verdict to inspect paths, then download the JSON for all paths. Displayed row numbers start at 1. Downloaded IDs start at 0. This feature requires WebAssembly and an HTTP origin.

For a browser-only setup run `python -m http.server 8765 --bind 127.0.0.1 --directory docs` and open [localhost](http://127.0.0.1:8765/). With Node 20+ run `node test-browser.mjs` to check every one of the 256 edge subsets of the small example against the exported Python results, including repair verification.

The browser runtime files under [docs/vendor/relate](docs/vendor/relate) are an unmodified subset of [@relate/relate-wasm 1.6.0](https://www.npmjs.com/package/@relate/relate-wasm/v/1.6.0), distributed under [Apache 2.0](docs/vendor/relate/LICENSE).

### Inspect the saved graphs

The example has 8 training rows, 4 validation pairs, 4 paths, 1 conflict, 2 unambiguous predictions and 0 paths after repair. Inspect the included databases directly with Python from the project directory.

```python
import relate
from blindfold import QUERY
for phase in ("before", "after"):
    db = relate.connect(f"example/{phase}.rl")
    print(phase, list(db.execute(QUERY)))
    db.close()
```

## Run a real audit

```sh
python blindfold.py --qqp
python blindfold.py --csv train.csv validation.csv
```

The first command downloads the [GLUE QQP train and validation splits](https://huggingface.co/datasets/nyu-mll/glue/viewer/qqp/validation), verifies both SHA-256 digests, then reads the Parquet files using DuckDB. Subsequent runs use the cache. Pass `--data DIRECTORY` to use existing `train.parquet` and `validation.parquet`. The second command uses your own UTF-8 files with the same three columns as [train.csv](example/train.csv). Labels are 1 for equivalent and 0 for different. Use an equivalence relation such as duplicate questions, not an arbitrary similarity score. No trimming or approximate matching. Use stable item IDs instead of text if available.

Each run creates a new directory under `runs/` (override with `--out`). Input files are never modified.

| Output | How to use it |
| --- | --- |
| before.rl / after.rl | Open the two graphs to verify the intervention |
| witnesses.csv | Trace each prediction to two training row IDs and the shared node |
| predictions.csv | Check each prediction, fallback flag and held-out answer |
| quarantine.csv | Review training row IDs in proposed removal order, with remaining path count |
| report.json | Compare metrics, confusion counts, control runs and verification |

CSV row IDs start at zero after the header. QQP uses the original idx field. The included graph files contain only the hand-written example. Real runs stay local. Numeric identifiers can still reveal structural information. Treat outputs as sensitive if the data is sensitive.

## What Relate does

The embedded engine stores Question nodes and two kinds of edges. TRAIN carries the training row ID and label. PROBE carries only the validation row ID. Exact text equality assigns an opaque integer to each question before graph construction. No words or validation labels enter either graph.

[One Cypher pattern](paths.cypher) joins a directed probe to two undirected training edges through a third question. Both training edges must touch a validation endpoint, so we can omit all other training edges and self-loops. On QQP this leaves 115,235 nodes and 90,528 training edges plus 40,430 probes.

| Training links | Vote |
| --- | --- |
| same + same | same |
| same + different, either order | different |
| different + different | no information |
| contradictory paths or no path | abstain |

Training annotations can be wrong. The score uses “different” on every abstention. The answer key stays outside the prediction and repair functions. A regression test flips all validation answers and checks that paths and proposed removals remain byte-identical.

## Results on Quora Question Pairs

GLUE validation, 40,430 pairs. This is a diagnostic on a public split, not a hidden-test leaderboard result.

| Prediction rule | Correct | Accuracy |
| --- | ---: | ---: |
| Always different | 25,545 | 63.18% |
| Same whenever a unanimous vote exists, different otherwise | 34,018 | 84.14% |
| Actual unanimous vote, different otherwise | 34,160 | 84.49% |

**The useful surprise is the middle row.** Almost the whole jump comes from *where* the graph has a clear vote. There are 49,560 qualifying paths over 8,849 validation pairs. Of those, 60 have contradictory evidence. The remaining 8,789 represent 21.74% coverage. Of those, 8,631 are positive and 8,773 predictions are correct. Across the full split there are 8,624 true positives, 25,536 true negatives, 9 false positives and 6,261 false negatives.

## A reversible repair

Build a second graph in Python where vertices are training row IDs and edges are distinct pairs of rows that create shortcuts. Set aside the row with the most remaining neighbors, breaking ties by smaller row ID. Repeat until every edge is covered. This greedy vertex cover is deterministic but may exceed the minimum. Then build an independent Relate database and rerun the original query. The program raises an error if any qualifying path remains.

| Same budget of 22,203 rows | Paths remaining |
| --- | ---: |
| Random among all 363,846 training rows | 43,664 |
| Random among the 45,273 implicated rows | 13,045 |
| Greedy plan verified by re-query | **0** |

Both controls use one draw with Python seed 42. Their counts are computed by checking which original paths survive. Removing edges cannot create new paths of this pattern. The plan retains 341,643 training rows. Review its effects on label balance and downstream quality before adopting it. It deliberately uses validation endpoints. Other shortcuts, such as direct duplicates, longer chains and wording cues, can remain. This audit cannot establish that any particular model exploited these paths.

## Proving the minimum

```sh
python -m pip install -r requirements-optimize.txt
python -m unittest -v
python blindfold.py --qqp --optimize
```

Then pass the printed audit folder to `python verify.py runs/audit-EXAMPLE --qqp`. This separate Python implementation intersects neighbor sets directly, verifies every witness against the input, checks both cut lists, and counts exactly how many paths would return if each selected row alone were restored. It checks feasibility and explanations, not solver optimality.

The optimization minimizes the number of training rows set aside, with all validation pairs fixed. For each witnessed pair of training rows i and j, at least one must be set aside. This is minimum vertex cover. We apply three exact reductions in [optimize.py](optimize.py) before handing remaining components to SCIP via OR-Tools.

1. **One neighbor.** A cover containing a leaf can swap it for its neighbor without increasing cost. Pick the neighbor and remove the covered edges.
2. **Two adjacent neighbors.** A triangle requires two vertices. Choose both neighbors because they cover all external edges incident to this triangle.
3. **Two nonadjacent neighbors.** An optimum takes the center alone or both neighbors. Replace the triple with a virtual vertex touching the neighbors' other edges. If selected, expand it into the two neighbors. Otherwise take the center. Both cases add one to the reduced cost.

These operations preserve the minimum up to known offsets. The solver deals with each remaining independent component separately, then the code reverses the reductions. A 90-second budget per residual component is configurable via `--seconds`. If time runs out, the report separates a feasible solution from the lower bound and does not claim optimality unless both meet. Choices between equal-cost covers may vary by machine. The objective is only the number of rows, without class or domain constraints.

| QQP optimized run | Result |
| --- | ---: |
| Residual components | 56 |
| Solver lower bound after expansion | 21,523 |
| Feasible removals | 21,523 |
| Training rows kept | 342,323 (94.08%) |
| Qualifying paths in optimized.rl | 0 |

`review.csv` lists every optimized removal with an example path and its effect if restored. `components.csv` contains the reduced component bounds. Negative component IDs denote virtual vertices. `optimized.rl` is built independently of both earlier databases.

The small browser workbench runs a bounded branch-and-bound search with a disjoint-edge lower bound. It branches on either selecting a row or selecting every neighbor. Above 900 unique constraints or after 24,000 search nodes it labels the plan as unproved. Every plan gets checked in a second Relate graph. The chart is the original greedy experiment, so that its random control and greedy plan always have equal budgets.

Run `python lab.py --export` to rebuild the tiny graphs and example export. Run `python blindfold.py --qqp --optimize --export-web` to rebuild the benchmark export. The two commands replace only the corresponding generated artifacts in addition to creating normal run outputs.

## Stress test beyond two links

**A perfect two-link repair still leaves 5,730 validation pairs connected by longer evidence.** [Replay QQP pair 21](https://sultankent.github.io/Blindfold/#detour). Training rows 110677 and 115178 provide a short path. After 115178 is set aside, rows 51853, 10636 and 275855 still link the endpoints. The extended plan also sets aside 275855 in this run.

Run the following in a Python 3.12 environment. Replace the example folder with the one printed by the optimized QQP run. Use the same split and folder throughout.

```sh
python -m pip install -r requirements-stress.txt
python chains.py runs/audit-EXAMPLE --qqp
python stress.py runs/audit-EXAMPLE
```

| Plan | Training rows kept | Positive share | Exposed validation pairs | Fixed classifier accuracy |
| --- | ---: | ---: | ---: | ---: |
| Original | 363,846 | 36.93% | 9,041 | 85.03% |
| Minimum two-link | 342,323 | 32.99% | 5,730 | 78.86% |
| Extended | 330,979 | 30.72% | 0 | 68.28% |

Exposure here includes conflicting evidence. We group questions linked by positive training edges. A pair is exposed if both endpoints are in one group or their groups have a negative edge between them. This captures any number of positive links and at most one negative bridge. Self-probes require separate review. Negative self-loops are ignored.

Starting from review.csv, [chains.py](chains.py) processes positive rows in order. It skips each merge that would place a validation pair together. Then it removes negative links spanning a validation pair's groups. It never reads held-out answers when deciding cuts. A separate depth-first traversal reconstructs the groups. Cypher checks both cases on fresh compressed Relate graphs in chain-check-* folders. Outputs are extended.csv and chains.json. The extended plan is order-dependent, with no claim of minimality. It can change if the preceding solver chooses a different optimum.

[stress.py](stress.py) fits a separate gradient-boosted classifier on three disjoint blocks of training rows. Each block is featurized using the other training rows, excluding its own labels. Features include degrees, counts of shared neighbors and paths, and properties of connected groups. No raw text, numeric node IDs, row positions or validation labels are predictors. A single frozen model scores validation on each graph. Its score on the original graph is 216 correct answers higher than the basic two-link rule. It loses 6,769 correct answers under the extended intervention. This is a diagnostic on a changing input distribution, not a result for a retrained model. Class balance also shifts substantially. Other signals remain, and an accuracy drop alone does not prove that a benchmark improves. The CLI saves stress_predictions.csv and stress.json. Add `--export-web` to regenerate diagnostics.js.

## Credits and disclosure

Created for [Relate by Neo4j Hackathon](https://relate.devpost.com/). Uses [Relate](https://github.com/relatedb/relate) embedded through relate-db, Cypher, DuckDB, Python and vanilla browser code. The benchmark is Quora Question Pairs distributed through [GLUE](https://gluebenchmark.com/tasks) by Wang et al. and hosted on Hugging Face. Follow the dataset provider's terms. No Quora question text is redistributed here.

Development tools included OpenAI Codex for implementation, testing and documentation. Narration was generated with [Kokoro](https://huggingface.co/hexgrad/Kokoro-82M) (am_michael via kokoro-onnx). The graph audit needs no model. The optional stress test trains a local scikit-learn classifier. The demo uses original Python graphics rendered with Pillow and FFmpeg.
