# Cost governance

The Hetzner PR check prices incremental inventory in euros and blocks a positive monthly delta, missing prices, or missing labels. Review rates against the VPS invoice before a proposed billable change. OpenCost uses measured Kubernetes usage and configured prices, with its USD-to-EUR conversion kept explicit.

## Run the Infracost evidence PR

The AWS fixture prices an OpenTofu resource without provisioning it. This check uses the Cloud Pricing API key accepted by Infracost CLI v0.10.42. Create it through that version's browser login or use your existing Cloud Pricing API key. The workflow reads it as the GitHub Actions repository secret `INFRACOST_API_KEY`. A newer Infracost CI authentication token uses a different workflow. [Cloud Pricing API key](https://www.infracost.io/docs/supported_resources/cloud_pricing_api/) · [Actions repository secrets](https://github.com/jaisato/kubefinops-chaosguard/settings/secrets/actions)

From the project directory on WSL2, use the matching CLI and pipe the key directly into GitHub:

```sh
mkdir -p artifacts/infracost-cli
curl -fsSL https://github.com/infracost/infracost/releases/download/v0.10.42/infracost-linux-amd64.tar.gz \
  | tar xz -C artifacts/infracost-cli
artifacts/infracost-cli/infracost-linux-amd64 auth login
artifacts/infracost-cli/infracost-linux-amd64 configure get api_key \
  | gh secret set INFRACOST_API_KEY --repo jaisato/kubefinops-chaosguard
```

Use the open [evidence PR](https://github.com/jaisato/kubefinops-chaosguard/pull/5) after adding the secret. Under **Checks → Cost**, rerun the `infracost` job. Verify that the job prints the real EUR estimate and fails because it exceeds EUR 10/month. Leave the evidence PR unmerged. The original missing-key failure verifies that the workflow fails closed when pricing is unavailable.

## OpenAI evaluation

Create a dedicated OpenAI API project and an API key for the evaluation. The project needs API billing and access to `gpt-4.1` and `gpt-4.1-mini`. Copy the template locally and edit only the ignored `.env.eval` file. Keep permissions at 0600. [API keys](https://platform.openai.com/api-keys) · [GPT-4.1 pricing](https://developers.openai.com/api/docs/models/gpt-4.1) · [GPT-4.1 mini pricing](https://developers.openai.com/api/docs/models/gpt-4.1-mini)

```sh
test -e .env.eval || install -m 0600 .env.eval.example .env.eval
${EDITOR:-nano} .env.eval
```

Set `OPENAI_API_KEY` in that file. The template uses EUR per million tokens, in the order uncached input, cached input and output. It applies a 1.5 multiplier to the published USD values. Check that the configured EUR amounts cover your exchange rate and tax before the run. The database enforces the EUR 5 lifetime internal cap. Keep the same evaluation database across retries and use the key exclusively for this run. Timeouts keep their reservations until reconciliation.

```sh
mkdir -p artifacts
docker compose -p kubefinops-eval --env-file .env.eval up --build --wait
python3 scripts/evaluate.py http://127.0.0.1:48002 | tee artifacts/openai-evaluation.json
docker compose -p kubefinops-eval --env-file .env.eval stop
```

Compare the provider's billing export with the priced usage in the results and review the quality comparison. Keep the key out of Git, GitHub Actions and portfolio reports.

## Reproduce the simulated cost comparison

Send 48 requests per variant to the default Compose gateway. For index 0–47, use prompt `Portfolio inference fixture {index}` and append 80 repetitions of ` sample context ` when the index is divisible by three. Use `complex` for every baseline request. Use `simple` for other indices in the optimized variant and retain `complex` for the longer prompts. Check that each response echoes the input and divide the sum of `cost_micros` by 48,000 for EUR per 1,000 requests.
