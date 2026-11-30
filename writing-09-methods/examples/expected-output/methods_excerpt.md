<!-- EXAMPLE OUTPUT, not a submission: first 2600 characters of methods.md -->

## Methods

> Source markers have the form `^[src:<file>:<line>]` and point at the exact material line a value was read from. `^[calc:<file>]` marks a number the pipeline computed from rows of that file (the formula is stated inline). `^[conflict:C1]` points at a material disagreement reported in "Material conflicts" below; such values are reported, never silently resolved.

### Procedure (ordered, executable)

**Step 1. Configure the optimizer and the training loop** ^[src:config.yaml:10] ^[src:config.yaml:8] ^[src:config.yaml:7] ^[src:config.yaml:9]

- Inputs: model; train split ^[src:config.yaml:10] ^[src:config.yaml:8]
- Operation: Configure the optimizer and the training loop
- Output: optimizer state; training loop ^[src:config.yaml:10] ^[src:config.yaml:8]
- Gate / condition: optimizer=adamw, lr=0.0005, weight_decay=None, batch_size=32, epochs=12 ^[src:config.yaml:10] ^[src:config.yaml:8]

**Step 2. Run training once per seed** ^[src:config.yaml:2] ^[src:config.yaml:3]

- Inputs: configured optimizer; train split; seed list ^[src:config.yaml:2] ^[src:config.yaml:3]
- Operation: Run training once per seed
- Output: one trained checkpoint per seed ^[src:config.yaml:2] ^[src:config.yaml:3]
- Gate / condition: seeds=[5, 17] (base seed 5); one full run per seed, nothing else varies ^[src:config.yaml:2] ^[src:config.yaml:3]

**Step 3. Select the checkpoint**

- Inputs: per-epoch validation metrics
- Operation: Select the checkpoint
- Output: one checkpoint per seed
- Gate / condition: not stated in the materials: which split and which metric choose the checkpoint

**Step 4. Evaluate the selected checkpoint on the test split**

- Inputs: best checkpoint per seed; test split
- Operation: Evaluate the selected checkpoint on the test split
- Output: test accuracy and macro-F1 per seed
- Gate / condition: the test split is touched once per seed, after checkpoint selection; evaluation batch size not stated

**Step 5. Aggregate over seeds and compare with the baselines**

- Inputs: per-seed test metrics
- Operation: Aggregate over seeds and compare with the baselines
- Output: mean and standard deviation over seeds; baseline comparison
- Gate / condition: aggregation rule not stated in the materials

### Experimental setup, split by phase

- **Training**: split=train; batch_size=32; epochs=12; learning_rate=0.0005; optimizer=adamw; usage=fitting model parameters; z-score statistics fitted here only ^[src:config.yaml:8] ^[src:config.yaml:7] ^[src:config.yaml:10].
- **Validation**: split=validation; metric=accuracy; frequency=not stated; usage=per-epoch model se

<!-- truncated -->
