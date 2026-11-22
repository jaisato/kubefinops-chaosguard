# Cost governance

The Hetzner PR check prices incremental inventory in euros and blocks a positive monthly delta, missing prices, or missing labels. Review rates against the VPS invoice before a proposed billable change. OpenCost uses measured Kubernetes usage and configured prices, with its USD-to-EUR conversion kept explicit.

The AWS fixture exercises Infracost against a supported OpenTofu resource without deploying anything. Set repository secret `INFRACOST_API_KEY` before opening a trusted branch PR that changes its instance type. Use a billable type above EUR 10/month to verify that GitHub blocks the merge on the required check. Keep cost-increase evidence PRs unmerged.

## OpenAI evaluation

Use a project-scoped API key dedicated to this evaluation and a fresh isolated Compose project. Set `MODEL_RATES_EUR` to a JSON object keyed by `gpt-4.1-mini` and `gpt-4.1`, with arrays of uncached input, cached input and output prices in EUR per million tokens. Convert current provider rates conservatively, including applicable tax and exchange buffer. Supply secrets using a local mode-0600 env file.

```sh
docker compose -p kubefinops-eval --env-file .env.eval up --build --wait
python3 scripts/evaluate.py http://127.0.0.1:48002 > artifacts/openai-evaluation.json
```

Set `INFERENCE_PROVIDER=openai` and distinct `GATEWAY_PORT=48002` and `POSTGRES_PORT=45434` in the env file. The database enforces the 5 EUR lifetime internal cap. Keep it across retries and use the key exclusively for this experiment. Timeouts keep their reservations until reconciliation. Compare the provider billing export with the recorded usage before treating priced usage as billed cost.

## Reproduce the simulated cost comparison

Send 48 requests per variant to the default Compose gateway. For index 0–47, use prompt `Portfolio inference fixture {index}` and append 80 repetitions of ` sample context ` when the index is divisible by three. Use `complex` for every baseline request. Use `simple` for other indices in the optimized variant and retain `complex` for the longer prompts. Check that each response echoes the input and divide the sum of `cost_micros` by 48,000 for EUR per 1,000 requests.
