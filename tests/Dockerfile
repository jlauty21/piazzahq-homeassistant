# Real Home Assistant core + the standard custom-integration test harness, so the integration is tested
# against the real thing instead of guessed at. Build once, then run from the repo root:
#   docker build -t piazzahq-hacs-tests -f tests/Dockerfile .
#   docker run --rm -v "$PWD:/repo" -w /repo piazzahq-hacs-tests
FROM python:3.13-slim
RUN apt-get update -qq && apt-get install -y -qq build-essential >/dev/null && rm -rf /var/lib/apt/lists/*
COPY requirements_test.txt /tmp/requirements_test.txt
RUN pip install -q -r /tmp/requirements_test.txt
CMD ["python", "-m", "pytest", "-q", "-p", "no:cacheprovider", "--tb=short"]
