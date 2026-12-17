# Private deployment guide

## Local setup

Use the repository root for all commands. Install [uv](https://docs.astral.sh/uv/) and Python 3.12. A recent Docker Compose V2 with optional env_file support is needed for the container path. The default configuration uses no paid services.

```sh
uv sync --locked --extra dev
uv run --no-sync python -m scripts.init_db
uv run --no-sync python -m scripts.seed_db
uv run --no-sync uvicorn src.api.main:app --host 127.0.0.1 --port 8000 --limit-concurrency 32
```

The two database preparation commands are optional because default startup seeds idempotently. In a second terminal run `uv run --no-sync streamlit run streamlit_app.py --server.address 127.0.0.1`. Verify http://127.0.0.1:8000/health and http://127.0.0.1:8000/ready before connecting from http://127.0.0.1:8501.

To customize a fresh checkout, use `Copy-Item .env.example .env` in PowerShell or `cp -n .env.example .env` on Linux only if no local .env exists. Protect it using account permissions. Never commit it. Environment variables take precedence over dotenv and the ordinary numeric defaults in config.yaml.

| Variable | Use |
| --- | --- |
| DEMO, DATA_DIR, API_URL | Demo defaults true. State defaults to data. Streamlit calls localhost port 8000 by default. |
| API_KEYS | Comma-separated random tokens of 24 or more characters. Generate independently using `python -c "import secrets; print(secrets.token_urlsafe(32))"`. First token is admin. Required outside demo and for external SQL or Groq. |
| DATABASE_URL, TABLES | A server-held read-only URL and JSON map such as `{"sales":["region","revenue"]}`. Set a single trusted search path and remove CREATE privileges. Only unqualified simple identifiers are supported. |
| GROQ_API_KEY, SQL_MODEL | Enable model SQL generation including on demo data. Check model availability on your account. |
| REVIEW_EXCERPTS | Off by default. With Groq enabled, true sends filtered question and retrieved passage text for evidence selection. |
| EMBEDDING_URL, EMBEDDING_MODEL | Optional trusted Ollama base URL and installed model. Configure a new data directory when changing vector spaces. |
| INPUT_PER_MILLION, OUTPUT_PER_MILLION | Set both using current prices in one currency. Leave unset for unknown cost. |
| LANGFUSE_HOST, LANGFUSE_PUBLIC_KEY, LANGFUSE_SECRET_KEY | Optional HTTPS ingestion host and credentials for operational metadata. |
| CORS, RATE, TIMEOUT | JSON origin array, per-token requests per minute and request deadline in seconds. Defaults are [], 60 and 20. |
| MAX_ROWS, MAX_BYTES, CHUNK_SIZE, CHUNK_OVERLAP, TOP_K, MIN_SCORE | Defaults are 100, 5000000, 512, 50, 5 and 0.24. Chunks use characters. |
| ALLOW_LOCAL_PG_FIXTURE | Keep false except on the disposable PostgreSQL seed. |

For a managed PostgreSQL URL use the psycopg2 driver, sslmode=verify-full and a trusted root certificate. MySQL uses PyMySQL and requires ssl_ca. Pass only secrets from your operator-controlled environment. Make grants explicitly read-only on the selected tables and columns. Use the Database view to connect the configured source. The remote connection is not accepted from client-supplied hostnames. A successful readiness response checks the local index only. Inspect the permitted schema after connecting.

## Containers

```sh
docker compose config --quiet
docker compose up --build
docker compose ps
docker compose exec backend python -m scripts.run_evaluation
docker compose down
```

The frontend and backend use separate non-root processes. Only loopback ports are published. State and evaluation output persist in volumes. The frontend mounts both read-only so this layout is for a trusted local machine. Use separate storage boundaries before broader hosting. Keep one backend worker. Startup failures commonly indicate a port conflict, invalid key length or unwritable state directory. Review `docker compose logs backend` locally after checking for sensitive data.

The optional PostgreSQL overlay uses an isolated socket volume and three synthetic sales rows. Generate a new local secret in a fresh checkout and configure API_KEYS in .env. The command below refuses to overwrite an existing secret.

```sh
python -c "from pathlib import Path; import secrets; Path('private').mkdir(exist_ok=True); Path('private/pg-password.txt').open('x').write(secrets.token_urlsafe(32))"
docker compose -f docker-compose.yml -f compose.postgres.yml up --build
```

Enter the first configured token, connect the configured source and ask for total revenue for North. The fixture supports the local aggregate parser. Its reader is restricted to approved columns. Use only disposable data here. This Compose variant has not been executed in this workspace.

## Private VM option

For a low-cost demo, prefer an existing Linux machine. If using a previously authorized Ubuntu EC2 instance, confirm compute, storage and network costs before starting. Check instance health, key permissions and inbound SSH rules for your IP. Use the [AWS SSH instructions](https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/connect-linux-inst-ssh.html) and the [official Ubuntu Docker Engine installation](https://docs.docker.com/engine/install/ubuntu/). Install the Compose plugin, copy the reviewed source without secrets and configure private values on the host. Do not publish the API or UI ports.

Run `docker compose up --build -d` on the VM. Verify both health endpoints there, then on your own machine run `ssh -i KEY_FILE -N -L 8501:127.0.0.1:8501 ubuntu@HOST`. Open http://127.0.0.1:8501 locally. Replace KEY_FILE and HOST with your values. To roll back, stop the services and restart from a previously reviewed source version after backing up state. Check for ongoing cloud costs. No cloud environment was deployed or tested.

For a public service, add identity management, TLS ingress, body and concurrency enforcement before multipart parsing, sandboxed file processing, durable audit storage, stronger PII controls, data retention and independent security review.
