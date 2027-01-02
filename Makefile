.PHONY: demo test replay
demo:
	python3 lab.py
test:
	python3 -m unittest -v
replay:
	python3 alarms.py < webhook.json

.PHONY: split
split:
	@set -eu; \
	export COMPOSE_PROJECT_NAME=rp-drill-$$$$; \
	trap 'docker compose -f compose.split.yaml down --timeout 2' EXIT; \
	docker compose -f compose.split.yaml up --abort-on-container-exit --exit-code-from probe

.PHONY: kind
kind:
	bash kind-drill.sh

.PHONY: trace
trace:
	python3 -m unittest -v trace_checks
	python3 trace_drill.py

.PHONY: slo
slo:
	@mkdir -p results
	python3 examples/generate_slo_fixture.py > results/slo_fixture.jsonl
	python3 slo_replay.py results/slo_fixture.jsonl --as-of 1700023400
	python3 slo_replay.py results/slo_fixture.jsonl --as-of 1700025200
