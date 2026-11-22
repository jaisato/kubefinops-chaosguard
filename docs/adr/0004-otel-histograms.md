# 4. OTLP exponential histograms and metric cardinality

Accepted. Send k6 metrics through OTLP and make the histogram aggregation explicit. Compare telemetry quantiles against per-request samples from the same run and verify that Prometheus stores the intended histogram form. Use fixed metric dimensions, suppress URL and request identifiers before exporting metrics, and retain logs and traces under short bounded retention.
