FROM eclipse-temurin:21-jdk-jammy AS jdk
FROM python:3.13-bookworm
COPY --from=jdk /opt/java/openjdk /opt/java/openjdk
ENV JAVA_HOME=/opt/java/openjdk
ENV PATH="/opt/java/openjdk/bin:${PATH}"
RUN pip install --no-cache-dir uv==0.13.9
WORKDIR /project
COPY pyproject.toml uv.lock ./
COPY src src
COPY scripts/prepare_phase1.py scripts/
COPY integrations/rcrs-java integrations/rcrs-java
COPY server /upstream/server
COPY sample /upstream/sample
RUN python scripts/prepare_phase1.py /upstream/server /upstream/sample /runtime \
    && python -c 'import tomllib; names = {"pettingzoo", "gymnasium", "numpy", "cloudpickle", "typing-extensions", "farama-notifications"}; packages = tomllib.load(open("uv.lock", "rb"))["package"]; print("\n".join(p["name"] + "==" + p["version"] for p in packages if p["name"] in names))' > /tmp/worker-requirements.txt \
    && uv pip install --python /runtime/adf/.venv/bin/python --no-deps -r /tmp/worker-requirements.txt
ENV PYTHONPATH=/project/src
ENV JAVA_TOOL_OPTIONS="-Xmx512m -XX:ActiveProcessorCount=2"
ENV OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
ENTRYPOINT ["/runtime/adf/.venv/bin/python", "-m", "rcrs_marl.simulation.container_worker"]
