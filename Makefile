.PHONY: demo test replay
demo:
	python3 lab.py
test:
	python3 -m unittest -v
replay:
	python3 alarms.py < webhook.json
