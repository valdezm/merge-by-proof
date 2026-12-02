|Name|Compiled|Explicit Assumption|Extern|Issue|Mitigation|
|----|--------|-------------------|------|-----|----------|
| M.L | False | False | False | Ghost declaration has no body and has an ensures clause. | Provide a body or add `{:axiom}`. |
| A | True | False | False | Definition has `assume` statement in body. | Replace with `assert` and prove or add `{:axiom}`. |
| B | False | True | False | Declaration has explicit `{:axiom}` attribute. | Provide a proof or test. |
| C | True | False | False | Declaration has `{:verify false}` attribute. | Remove `{:verify false}` attribute and prove if possible. |
| D | True | False | False | Method may not terminate (uses `decreases *`). | Provide a valid `decreases` clause. |
